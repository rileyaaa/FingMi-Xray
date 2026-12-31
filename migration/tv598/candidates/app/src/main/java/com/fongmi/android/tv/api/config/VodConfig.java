package com.fongmi.android.tv.api.config;

import android.text.TextUtils;

import androidx.annotation.Nullable;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.api.loader.BaseLoader;
import com.fongmi.android.tv.api.node.NodeRuntime;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Depot;
import com.fongmi.android.tv.bean.Parse;
import com.fongmi.android.tv.bean.Rule;
import com.fongmi.android.tv.bean.Service;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.bean.Doh;
import com.github.catvod.bean.Header;
import com.github.catvod.bean.Proxy;
import com.github.catvod.runtime.NodeRuntimeApi;
import com.github.catvod.utils.Decoder;
import com.github.catvod.utils.Json;
import com.google.gson.JsonObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.function.BooleanSupplier;
import java.util.function.Function;
import java.util.stream.Collectors;

public class VodConfig extends BaseConfig {

    private static final String TAG = VodConfig.class.getSimpleName();

    private final Object noticeLock = new Object();
    private long noticeOrder;
    private long noticeInvalidatedThrough;

    private record ParsedNotice(String text) {}

    private Site home;
    private String wall;
    private Parse parse;
    private List<Doh> doh;
    private List<Rule> rules;
    private List<Site> sites;
    private List<String> ads;
    private List<String> flags;
    private List<Parse> parses;

    public static VodConfig get() {
        return Loader.INSTANCE;
    }

    public static int getCid() {
        return get().getConfig().getId();
    }

    public static String getUrl() {
        return get().getConfig().getUrl();
    }

    public static String getDesc() {
        return get().getConfig().getDesc();
    }

    public static int getHomeIndex() {
        return get().getSites().indexOf(get().getHome());
    }

    public static boolean hasParse() {
        return !get().getParses().isEmpty();
    }

    public static void load(Config config, Callback callback) {
        get().clear().config(config).load(callback);
    }

    public static BooleanSupplier loadTracked(Config config, Callback callback) {
        return get().clear().config(config).loadOwned(config, callback);
    }

    public static void restoreSourceState(Runnable restore) {
        restoreSelections(restore);
    }

    public VodConfig init() {
        return config(Config.vod());
    }

    public VodConfig config(Config config) {
        changeLoadSelection(() -> {
            synchronized (noticeLock) {
                this.config = config;
                noticeInvalidatedThrough = ++noticeOrder;
            }
        });
        return this;
    }

    @Nullable
    public Config getSelectedConfig() {
        return config;
    }

    public Service getService() {
        Config selected = getSelectedConfig();
        return selected == null ? Service.EMPTY : selected.getService();
    }

    public VodConfig clear() {
        return clear(false);
    }

    public void destroy() {
        clear(true);
    }

    private VodConfig clear(boolean exiting) {
        // Retire the selection before returning, even if no replacement
        // will be loaded. Keep runtime disposal outside the load monitor.
        changeLoadSelection(() -> {
            ads = null;
            doh = null;
            home = null;
            wall = null;
            parse = null;
            sites = null;
            flags = null;
            rules = null;
            parses = null;
        });
        if (exiting) BaseLoader.get().destroy();
        else BaseLoader.get().clear();
        RuleConfig.get().invalidate();
        return this;
    }

    @Override
    protected String getTag() {
        return TAG;
    }

    @Override
    protected Config defaultConfig() {
        return Config.vod();
    }

    @Override
    protected void cancelLoad() {
        NodeRuntime.get().cancelLoad();
    }

    @Override
    protected void postEvent() {
        super.postEvent();
        ConfigEvent.vod();
    }

    @Override
    protected void load(Config config) throws Throwable {
        BooleanSupplier owner = loadOwner();
        if (this.config != config || !owner.getAsBoolean()) return;
        loadSynchronously(config, owner);
    }

    @Override
    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        // A successful synchronous load can supersede an older queued async notice.
        long order;
        synchronized (noticeLock) {
            order = ++noticeOrder;
        }
        readConfig(config, current);
        synchronized (noticeLock) {
            noticeInvalidatedThrough = Math.max(noticeInvalidatedThrough, order);
        }
    }

    @Override
    protected NoticeLoad noticeLoad() {
        synchronized (noticeLock) {
            Config requested = config;
            long order = ++noticeOrder;
            return (input, isCurrent) -> {
                ParsedNotice result = readConfig(input, isCurrent);
                return () -> {
                    synchronized (noticeLock) {
                        // Legacy Depot writes can arrive from an older or failed attempt.
                        // Keep submission identity, explicit/sync invalidation, and task cancellation.
                        if (input == requested && noticeInvalidatedThrough < order && isCurrent.getAsBoolean()) {
                            Notify.show(result.text());
                        }
                    }
                };
            };
        }
    }

    private ParsedNotice readConfig(Config config, BooleanSupplier current) throws Throwable {
        boolean node = NodeRuntime.isConfig(config.getUrl());
        NodeRuntime runtime = NodeRuntime.get();
        if (!node) runtime.clear();
        NodeRuntimeApi.LoadedConfig loaded = null;
        try {
            if (node) loaded = runtime.loadConfig(config.getUrl());
            Decoder.Content response = node ? null : Decoder.load(UrlUtil.convert(config.getUrl()), TAG);
            String json = node ? loaded.json() : response.text();
            runtime.prune(loaded, Config.getAll(VOD).stream().map(Config::getUrl).toList(), config.getUrl());
            JsonObject object = Json.parse(json).getAsJsonObject();
            // A server-side HTTP failure may carry syntactically valid stale
            // data. Do not let ordinary failed catalogues choose a profile.
            // Keep the existing explicit provider message error path.
            if (!node && !response.successful() && !object.has("msg")) throw new java.io.IOException();
            return checkJson(config, object, loaded, current);
        } catch (Throwable e) {
            if (node) runtime.fail(loaded);
            throw e;
        }
    }

    @Override
    protected boolean isLoaded() {
        return !getSites().isEmpty();
    }

    private ParsedNotice checkJson(Config config, JsonObject object, NodeRuntimeApi.LoadedConfig loaded, BooleanSupplier current) throws Throwable {
        if (object.has("msg")) throw new Exception(object.get("msg").getAsString());
        if (object.has("urls")) {
            List<Depot> items = Depot.arrayFrom(object.getAsJsonArray("urls").toString());
            if (items.isEmpty()) throw new Exception("Depot urls is empty");
            if (loaded != null) NodeRuntime.get().accept(loaded);
            return parseDepot(config, items, current, loaded == null);
        }
        ParsedNotice result = parseConfig(config, object, loaded == null, current);
        if (loaded != null) NodeRuntime.get().accept(loaded);
        return result;
    }

    private ParsedNotice parseDepot(Config config, List<Depot> items, BooleanSupplier current, boolean direct) throws Throwable {
        List<Config> configs = new ArrayList<>();
        for (Depot item : items) configs.add(direct ? publishLoad(current, () -> Config.find(item, VOD)) : Config.find(item, VOD));
        Config child = configs.get(0);
        Runnable selectChild = () -> {
            synchronized (noticeLock) {
                this.config = child;
            }
        };
        if (direct) publishLoad(current, () -> {
            selectChild.run();
            return null;
        });
        else selectChild.run();
        ParsedNotice result = readConfig(child, current);
        if (direct) publishLoad(current, () -> {
            Config.delete(config.getUrl(), VOD);
            return null;
        });
        else Config.delete(config.getUrl(), VOD);
        return result;
    }

    private ParsedNotice parseConfig(Config config, JsonObject object, boolean ordinary, BooleanSupplier current) {
        if (ordinary) initOwnedOptions(object, current);
        else initList(object);
        initLive(config, object, ordinary, current);
        if (ordinary && Json.safeString(object, "spider").isEmpty())
            return publishLoad(current, () -> publishCatalogue(config, object));
        return publishCatalogue(config, object);
    }

    private ParsedNotice publishCatalogue(Config config, JsonObject object) {
        initWall(config, object);
        initSite(config, object);
        initParse(config, object);
        config.setLogo(Json.safeString(object, "logo"));
        String notice = Json.safeString(object, "notice");
        config.setNotice(notice);
        config.setDanmaku(Json.safeString(object, "danmaku"));
        config.setService(Service.objectFrom(object.get("service")));
        return new ParsedNotice(notice);
    }

    private void initOwnedOptions(JsonObject object, BooleanSupplier current) {
        var headers = Header.arrayFrom(fetchArray(object, "headers"));
        applyOption(current, () -> setHeaders(headers));
        var proxy = Proxy.arrayFrom(fetchArray(object, "proxy"));
        applyOption(current, () -> setProxy(proxy));
        var rules = Rule.arrayFrom(fetchArray(object, "rules"));
        applyOption(current, () -> setRules(rules));
        var doh = Doh.arrayFrom(fetchArray(object, "doh"));
        applyOption(current, () -> setDoh(doh));
        var flags = Json.safeListString(object, "flags");
        applyOption(current, () -> setFlags(flags));
        var hosts = Json.safeListString(object, "hosts");
        applyOption(current, () -> setHosts(hosts));
        var ads = Json.safeListString(object, "ads");
        applyOption(current, () -> setAds(ads));
    }

    private void applyOption(BooleanSupplier current, Runnable publication) {
        publishLoad(current, () -> {
            publication.run();
            return null;
        });
    }

    private void initList(JsonObject object) {
        setHeaders(Header.arrayFrom(fetchArray(object, "headers")));
        setProxy(Proxy.arrayFrom(fetchArray(object, "proxy")));
        setRules(Rule.arrayFrom(fetchArray(object, "rules")));
        setDoh(Doh.arrayFrom(fetchArray(object, "doh")));
        setFlags(Json.safeListString(object, "flags"));
        setHosts(Json.safeListString(object, "hosts"));
        setAds(Json.safeListString(object, "ads"));
    }

    private void initLive(Config config, JsonObject object, boolean ordinary, BooleanSupplier current) {
        if (Json.isEmpty(object, "lives")) return;
        if (ordinary && LiveConfig.get().adoptOrdinaryVodLives(config, object, current)) return;
        Config temp = Config.find(config, LIVE).save();
        boolean sync = LiveConfig.get().needSync(config.getUrl());
        if (sync) LiveConfig.get().config(temp.update()).parse(object);
    }

    private void initWall(Config config, JsonObject object) {
        if (Json.isEmpty(object, "wallpaper")) return;
        this.wall = Json.safeString(object, "wallpaper");
        Config temp = Config.find(wall, config.getName(), WALL).save();
        boolean sync = WallConfig.get().needSync(wall);
        if (sync) WallConfig.get().config(temp.update());
    }

    private void initSite(Config config, JsonObject object) {
        String spider = Json.safeString(object, "spider");
        BaseLoader.get().parseJar(spider, true);
        setSites(Json.safeListElement(object, "sites").stream().map(e -> Site.objectFrom(e, spider)).distinct().collect(Collectors.toCollection(ArrayList::new)));
        Map<String, Site> items = Site.findAll().stream().collect(Collectors.toMap(Site::getKey, Function.identity()));
        getSites().forEach(site -> site.sync(items.get(site.getKey())));
        setHome(config, getSites().isEmpty() ? new Site() : getSites().stream().filter(item -> item.getKey().equals(config.getHome())).findFirst().orElse(getSites().get(0)), false);
    }

    private void initParse(Config config, JsonObject object) {
        setParses(Json.safeListElement(object, "parses").stream().map(Parse::objectFrom).distinct().collect(Collectors.toCollection(ArrayList::new)));
        setParse(config, getParses().isEmpty() ? new Parse() : getParses().stream().filter(item -> item.getName().equals(config.getParse())).findFirst().orElse(getParses().get(0)), false);
    }

    public List<Site> getSites() {
        return sites == null ? Collections.emptyList() : sites;
    }

    private void setSites(List<Site> sites) {
        this.sites = sites;
    }

    public List<Parse> getParses() {
        return parses == null ? Collections.emptyList() : parses;
    }

    private void setParses(List<Parse> parses) {
        if (!parses.isEmpty()) parses.add(0, Parse.god());
        this.parses = parses;
    }

    public List<Doh> getDoh() {
        List<Doh> items = Doh.get(App.get());
        if (doh == null) return items;
        items.removeAll(doh);
        items.addAll(doh);
        return items;
    }

    private void setDoh(List<Doh> doh) {
        this.doh = doh;
    }

    public List<Rule> getRules() {
        return rules == null ? Collections.emptyList() : rules;
    }

    private void setRules(List<Rule> rules) {
        this.rules = rules;
        RuleConfig.get().invalidate();
    }

    public List<Parse> getParses(int type) {
        return getParses().stream().filter(item -> item.getType() == type).toList();
    }

    public List<Parse> getParses(int type, String flag) {
        List<Parse> items = getParses(type);
        List<Parse> filter = items.stream().filter(item -> item.getExt().getFlag().contains(flag)).toList();
        return filter.isEmpty() ? items : filter;
    }

    public List<String> getFlags() {
        return flags == null ? Collections.emptyList() : flags;
    }

    private void setFlags(List<String> flags) {
        this.flags = flags;
    }

    public List<String> getAds() {
        return ads == null ? Collections.emptyList() : ads;
    }

    private void setAds(List<String> ads) {
        this.ads = ads;
        RuleConfig.get().invalidate();
    }

    public Parse getParse() {
        return parse == null ? new Parse() : parse;
    }

    public void setParse(Parse parse) {
        setParse(getConfig(), parse, true);
    }

    public Site getHome() {
        return home == null ? new Site() : home;
    }

    public void setHome(Site site) {
        setHome(getConfig(), site, true);
        RefreshEvent.home();
    }

    public String getWall() {
        return TextUtils.isEmpty(wall) ? "" : wall;
    }

    public Parse getParse(String name) {
        return getParses().stream().filter(item -> item.getName().equals(name)).findFirst().orElse(new Parse());
    }

    public Site getSite(String key) {
        return getSites().stream().filter(item -> item.getKey().equals(key)).findFirst().orElse(new Site());
    }

    private void setParse(Config config, Parse parse, boolean save) {
        this.parse = parse;
        this.parse.setSelected(true);
        config.setParse(parse.getName());
        getParses().forEach(item -> item.setSelected(parse));
        if (save) config.save();
    }

    private void setHome(Config config, Site site, boolean save) {
        home = site;
        home.setSelected(true);
        config.setHome(home.getKey());
        if (save) config.save();
        getSites().forEach(item -> item.setSelected(home));
    }

    private static class Loader {
        static volatile VodConfig INSTANCE = new VodConfig();
    }
}
