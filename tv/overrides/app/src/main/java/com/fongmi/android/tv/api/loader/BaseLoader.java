package com.fongmi.android.tv.api.loader;

import android.net.Uri;
import android.text.TextUtils;
import android.util.Log;

import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.utils.UrlUtil;
import com.fongmi.android.tv.utils.Util;
import com.github.catvod.crawler.Spider;
import com.github.catvod.crawler.SpiderNull;
import com.github.catvod.utils.Crypto;
import com.github.catvod.utils.RuntimeModule;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Stream;

import dalvik.system.DexClassLoader;

public class BaseLoader {

    private final TvLoaderRetirement retirement = new TvLoaderRetirement();
    private volatile JarLoader jarLoader;
    private volatile NodeLoader nodeLoader;
    private volatile PyLoader pyLoader;
    private volatile JsLoader jsLoader;

    private BaseLoader() {
        jarLoader = new JarLoader();
        nodeLoader = new NodeLoader();
    }

    public static BaseLoader get() {
        return Loader.INSTANCE;
    }

    private static boolean isJs(String api) {
        return api.contains(".js");
    }

    private static boolean isPy(String api) {
        return api.contains(".py");
    }

    private static boolean isNode(String api) {
        return api.startsWith("node:");
    }

    private static boolean isCsp(String api) {
        return api.startsWith("csp_");
    }

    private synchronized JsLoader getJsLoader() {
        RuntimeModule.QUICKJS.require();
        if (jsLoader == null) jsLoader = new JsLoader();
        return jsLoader;
    }

    private synchronized PyLoader getPyLoader() {
        RuntimeModule.PYTHON.require();
        if (pyLoader == null) pyLoader = new PyLoader();
        return pyLoader;
    }

    public void clear() {
        clear(false);
    }

    public void destroy() {
        clear(true);
    }

    private synchronized void clear(boolean exiting) {
        List<SpiderLoader> previous = Stream.of(nodeLoader, jarLoader, pyLoader, jsLoader).filter(Objects::nonNull).toList();
        List<Runnable> jobs = previous.stream().<Runnable>map(loader -> () -> retireLoader(loader)).toList();
        boolean accepted = retirement.submit(jobs, exiting, () -> {
            // Prepare replacements before closing old admission; a failed constructor
            // must not leave the currently usable generation half-detached.
            JarLoader jar = new JarLoader();
            NodeLoader node = new NodeLoader();
            PyLoader py = exiting || pyLoader == null ? null : new PyLoader(pyLoader);
            JsLoader js = exiting || jsLoader == null ? null : new JsLoader(jsLoader);
            for (SpiderLoader loader : previous) loader.detachForRetirement();
            jarLoader = jar;
            nodeLoader = node;
            pyLoader = py;
            jsLoader = js;
        });
        if (!accepted) Log.w("TV", "Previous source cleanup is still pending; source reset deferred");
    }

    private void retireLoader(SpiderLoader loader) {
        try {
            // A detached source will never be reused. Release it fully rather than
            // retaining every old plugin until application exit.
            loader.destroy();
        } catch (RuntimeException | Error failure) {
            if (recoverableRetirement(failure)) {
                Log.w("TV", "Previous source cleanup failed");
                return;
            }
            throw failure;
        }
    }

    // The first plugin failure can mask a second, fatal error aggregated by another loader.
    private static boolean recoverableRetirement(Throwable failure) {
        Set<Throwable> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        ArrayDeque<Throwable> pending = new ArrayDeque<>();
        pending.add(failure);
        while (!pending.isEmpty()) {
            Throwable next = pending.remove();
            if (!seen.add(next)) continue;
            if (!(next instanceof RuntimeException || next instanceof LinkageError || next instanceof AssertionError)) return false;
            Collections.addAll(pending, next.getSuppressed());
        }
        return true;
    }

    public Spider getSpider(String key, String api, String ext, String jar) {
        if (isNode(api)) {
            RuntimeModule.NODEJS.require();
            return nodeLoader.getSpider(key, api, ext);
        } else if (isPy(api)) {
            return getPyLoader().getSpider(key, api, ext);
        } else if (isJs(api)) {
            return getJsLoader().getSpider(key, api, ext, jar);
        } else if (isCsp(api)) {
            return jarLoader.getSpider(key, api, ext, jar);
        } else {
            return new SpiderNull();
        }
    }

    public Spider getSpider(String key) {
        if (SpiderTestSession.isKey(key)) return SpiderTestSession.require(key);
        Site site = VodConfig.get().getSite(key);
        Live live = LiveConfig.get().getLive(key);
        if (!site.isEmpty()) return site.spider();
        if (!live.isEmpty()) return live.spider();
        return new SpiderNull();
    }

    public void setRecent(String key, String api, String jar) {
        if (isNode(api)) return;
        if (isJs(api)) getJsLoader().setRecent(key);
        else if (isPy(api)) getPyLoader().setRecent(key);
        else if (isCsp(api)) jarLoader.setRecent(Crypto.md5(jar));
    }

    public Object[] proxy(Map<String, String> params) throws Exception {
        if (params.containsKey("siteKey")) return getSpider(params.get("siteKey")).proxy(params);
        if ("js".equals(params.get("do"))) return getJsLoader().proxy(params);
        if ("py".equals(params.get("do"))) return getPyLoader().proxy(params);
        return jarLoader.proxy(params);
    }

    public void requireProxy(String url) {
        Uri uri = getProxyUri(url);
        if (uri == null) return;
        String key = uri.getQueryParameter("siteKey");
        if (key != null) requireSite(key);
        else if ("py".equals(uri.getQueryParameter("do"))) RuntimeModule.PYTHON.require();
        else if ("js".equals(uri.getQueryParameter("do"))) RuntimeModule.QUICKJS.require();
    }

    private Uri getProxyUri(String url) {
        String prefix = UrlUtil.getProxyPrefix();
        url = UrlUtil.resolveProxy(url);
        return url.startsWith(prefix) ? Uri.parse(url) : null;
    }

    private void requireSite(String key) {
        if (SpiderTestSession.isKey(key)) {
            SpiderTestSession.require(key);
            return;
        }
        Site site = VodConfig.get().getSite(key);
        Live live = LiveConfig.get().getLive(key);
        requireRuntime(!site.isEmpty() ? site.getApi() : live.getApi());
    }

    private void requireRuntime(String api) {
        if (isNode(api)) RuntimeModule.NODEJS.require();
        else if (isPy(api)) RuntimeModule.PYTHON.require();
        else if (isJs(api)) RuntimeModule.QUICKJS.require();
    }

    public void parseJar(String jar, boolean recent) {
        if (TextUtils.isEmpty(jar)) return;
        String key = Crypto.md5(jar);
        JarLoader loader = jarLoader;
        loader.parseJar(key, jar);
        if (recent) loader.setRecent(key);
    }

    public DexClassLoader dex(String jar) {
        return jarLoader.dex(jar);
    }

    public JSONObject jsonExt(String key, LinkedHashMap<String, String> jxs, String url) throws Throwable {
        return jarLoader.jsonExt(key, jxs, url);
    }

    public JSONObject jsonExtMix(String flag, String key, String name, LinkedHashMap<String, HashMap<String, String>> jxs, String url) throws Throwable {
        return jarLoader.jsonExtMix(flag, key, name, jxs, url);
    }

    private static class Loader {
        static volatile BaseLoader INSTANCE = new BaseLoader();
    }
}
