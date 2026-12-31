package com.github.catvod.net;

import androidx.collection.ArrayMap;

import com.github.catvod.net.interceptor.AuthInterceptor;
import com.github.catvod.net.interceptor.RequestInterceptor;
import com.github.catvod.net.interceptor.ResponseInterceptor;
import com.github.catvod.utils.Auth;
import com.google.common.net.HttpHeaders;

import java.net.Proxy;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.TimeUnit;

import okhttp3.Call;
import okhttp3.ConnectionPool;
import okhttp3.Dispatcher;
import okhttp3.Dns;
import okhttp3.FormBody;
import okhttp3.Headers;
import okhttp3.HttpUrl;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;

public class OkHttp {

    private static final long TIMEOUT = TimeUnit.SECONDS.toMillis(30);

    private final ResponseInterceptor responseInterceptor = new ResponseInterceptor();
    private final RequestInterceptor requestInterceptor = new RequestInterceptor();
    private final AuthInterceptor authInterceptor = new AuthInterceptor();
    private final OkDns dns = new OkDns();
    private OkAuthenticator authenticator;
    private OkProxySelector selector;
    private OkHttpClient client;
    private OkHttpClient player;

    public static OkHttp get() {
        return Loader.INSTANCE;
    }

    public static OkDns dns() {
        return get().dns;
    }

    public static ResponseInterceptor responseInterceptor() {
        return get().responseInterceptor;
    }

    public static RequestInterceptor requestInterceptor() {
        return get().requestInterceptor;
    }

    public static AuthInterceptor authInterceptor() {
        return get().authInterceptor;
    }

    public static synchronized OkAuthenticator authenticator() {
        if (get().authenticator != null) return get().authenticator;
        return get().authenticator = new OkAuthenticator(selector());
    }

    public static synchronized OkProxySelector selector() {
        if (get().selector != null) return get().selector;
        return get().selector = new OkProxySelector();
    }

    public static synchronized OkHttpClient client() {
        if (get().client != null) return get().client;
        return get().client = getBuilder().build();
    }

    public static synchronized OkHttpClient player() {
        if (get().player != null) return get().player;
        return get().player = isolatedBuilder().build();
    }

    public static Call.Factory player(Auth.Context auth) {
        OkHttpClient client = player();
        return auth == null ? client : request -> client.newCall(applyAuth(request, auth));
    }

    public static Call.Factory withPlaybackAuth(Call.Factory owner, Auth.Context auth) {
        return auth == null ? owner : request -> owner.newCall(applyAuth(request, auth));
    }

    static Request applyAuth(Request request, Auth.Context auth) {
        String authorization = request.header(HttpHeaders.AUTHORIZATION);
        Map<String, String> headers = authorization == null ? Map.of() : Map.of(HttpHeaders.AUTHORIZATION, authorization);
        String url = auth.getUrl(request.url().toString(), headers);
        Request.Builder builder = request.newBuilder().url(url).tag(Auth.Context.class, auth);
        auth.getHeaders(url, headers).forEach(builder::header);
        return builder.build();
    }

    public static OkHttpClient client(long timeout) {
        return client().newBuilder().connectTimeout(timeout, TimeUnit.MILLISECONDS).readTimeout(timeout, TimeUnit.MILLISECONDS).writeTimeout(timeout, TimeUnit.MILLISECONDS).build();
    }

    public static OkHttpClient noRedirect() {
        return noRedirect(TIMEOUT);
    }

    public static OkHttpClient noRedirect(long timeout) {
        return noRedirectBuilder().connectTimeout(timeout, TimeUnit.MILLISECONDS).readTimeout(timeout, TimeUnit.MILLISECONDS).writeTimeout(timeout, TimeUnit.MILLISECONDS).build();
    }

    public static OkHttpClient.Builder noRedirectBuilder() {
        return noRedirectBuilder(client().newBuilder());
    }

    static OkHttpClient.Builder noRedirectBuilder(OkHttpClient.Builder builder) {
        builder.followRedirects(false).followSslRedirects(false);
        builder.interceptors().removeIf(item -> item instanceof ProxyRedirectInterceptor);
        builder.networkInterceptors().replaceAll(item -> item instanceof ResponseInterceptor response ? response::interceptWithoutRedirects : item);
        return builder;
    }

    public static OkHttpClient.Builder isolatedBuilder() {
        return client().newBuilder().dispatcher(new Dispatcher()).connectionPool(new ConnectionPool());
    }

    public static OkHttpClient.Builder loopbackBuilder() {
        OkHttpClient.Builder builder = isolatedBuilder().proxy(Proxy.NO_PROXY).dns(Dns.SYSTEM).followRedirects(false).followSslRedirects(false);
        builder.interceptors().clear();
        builder.networkInterceptors().clear();
        return builder;
    }

    public static OkHttpClient client(boolean redirect, long timeout) {
        return redirect ? client(timeout) : noRedirect(timeout);
    }

    public static String string(String url) {
        if (!url.startsWith("http")) return "";
        try (Response res = newCall(url).execute()) {
            return res.body().string();
        } catch (Exception e) {
            System.err.println("Text request failed: " + e.getClass().getSimpleName());
            return "";
        }
    }

    public static String string(String url, Map<String, String> headers) {
        if (!url.startsWith("http")) return "";
        try (Response res = newCall(url, headers).execute()) {
            return res.body().string();
        } catch (Exception e) {
            System.err.println("Text request failed: " + e.getClass().getSimpleName());
            return "";
        }
    }

    public static Call newCall(String url) {
        return client().newCall(new Request.Builder().url(url).build());
    }

    public static Call newCall(String url, String tag) {
        return client().newCall(new Request.Builder().url(url).tag(tag).build());
    }

    public static Call newCall(OkHttpClient client, String url) {
        return client.newCall(new Request.Builder().url(url).build());
    }

    public static Call newCall(OkHttpClient client, String url, String tag) {
        return client.newCall(new Request.Builder().url(url).tag(tag).build());
    }

    public static Call newCall(String url, Map<String, String> headers) {
        return client().newCall(new Request.Builder().url(url).headers(Headers.of(headers)).build());
    }

    public static Call newCall(String url, Map<String, String> headers, Auth.Context auth) {
        return client().newCall(new Request.Builder().url(url).headers(Headers.of(headers)).tag(Auth.Context.class, auth).build());
    }

    public static Call newCall(String url, Map<String, String> headers, ArrayMap<String, String> params) {
        return client().newCall(new Request.Builder().url(buildUrl(url, params)).headers(Headers.of(headers)).build());
    }

    public static Call newCall(String url, Map<String, String> headers, RequestBody body) {
        return client().newCall(new Request.Builder().url(url).headers(Headers.of(headers)).post(body).build());
    }

    public static Call newCall(String url, RequestBody body, String tag) {
        return client().newCall(new Request.Builder().url(url).post(body).tag(tag).build());
    }

    public static Call newCall(OkHttpClient client, String url, RequestBody body) {
        return client.newCall(new Request.Builder().url(url).post(body).build());
    }

    public static void cancel(String tag) {
        cancel(client(), tag);
    }

    public static void cancel(OkHttpClient client, String tag) {
        for (Call call : client.dispatcher().queuedCalls()) if (tag.equals(call.request().tag())) call.cancel();
        for (Call call : client.dispatcher().runningCalls()) if (tag.equals(call.request().tag())) call.cancel();
    }

    public static void cancelAll() {
        cancelAll(client());
    }

    public static void cancelAll(OkHttpClient client) {
        client.dispatcher().cancelAll();
    }

    public static FormBody toBody(ArrayMap<String, String> params) {
        FormBody.Builder body = new FormBody.Builder();
        for (Map.Entry<String, String> entry : params.entrySet()) body.add(entry.getKey(), entry.getValue());
        return body.build();
    }

    private static HttpUrl buildUrl(String url, ArrayMap<String, String> params) {
        HttpUrl.Builder builder = Objects.requireNonNull(HttpUrl.parse(url)).newBuilder();
        for (Map.Entry<String, String> entry : params.entrySet()) builder.addQueryParameter(entry.getKey(), entry.getValue());
        return builder.build();
    }

    private static OkHttpClient.Builder getBuilder() {
        OkProxySelector selector = selector();
        // Use OkHttp's platform trust manager and hostname checks for both
        // the API and the media client, including a fresh pool after standby.
        OkHttpClient.Builder builder = new OkHttpClient.Builder()
                .addInterceptor(requestInterceptor())
                .addInterceptor(authInterceptor())
                .addInterceptor(new ProxyRedirectInterceptor(selector))
                .addInterceptor(responseInterceptor()::interceptWebSocket)
                .addNetworkInterceptor(responseInterceptor())
                .connectTimeout(TIMEOUT, TimeUnit.MILLISECONDS)
                .readTimeout(TIMEOUT, TimeUnit.MILLISECONDS)
                .writeTimeout(TIMEOUT, TimeUnit.MILLISECONDS)
                .dns(dns()).followRedirects(false);
        builder.proxyAuthenticator(authenticator());
        builder.proxySelector(selector);
        return builder;
    }

    /** Establish a fresh ordinary API/player pool after Android TV network replacement. */
    public static void refreshForegroundNetwork(boolean homeRecovery) {
        OkHttpClient oldApi;
        OkHttpClient oldPlayer;
        synchronized (OkHttp.class) {
            OkHttp state = get();
            oldApi = homeRecovery ? state.client : null;
            oldPlayer = state.player;
            // A foreground refresh is not a configuration reload. Keep the
            // resolver and selection rules shared by current and future clients.
            if (state.dns != null) state.dns.renewTransport();
            if (homeRecovery) state.client = null;
            state.player = null;
        }
        if (oldApi != null) { cancelAll(oldApi); oldApi.connectionPool().evictAll(); }
        if (oldPlayer != null) oldPlayer.connectionPool().evictAll(); // active media is not cancelled here
    }

    public void clear() {
        cancelAll();
        dns().clear();
        selector().clear();
        authInterceptor().clear();
        requestInterceptor().clear();
        responseInterceptor().clear();
    }

    private static class Loader {
        static final OkHttp INSTANCE = new OkHttp();
    }
}
