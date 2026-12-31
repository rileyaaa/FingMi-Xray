package com.fingmi593.tv;

import com.fingmi593.policy.RemoteMediaAddress;

import java.io.IOException;
import java.util.Locale;
import java.util.function.BooleanSupplier;

import okhttp3.HttpUrl;
import okhttp3.Interceptor;
import okhttp3.Request;
import okhttp3.Response;

/** Guard before connecting through the local proxy, including any follow-up CDN URL. */
final class ScopedHttpRequests implements Interceptor {
    private static final int MAX_REDIRECTS = 5;
    // Only dormant owned-media probes carry this marker. Legacy scoped calls still follow approved redirects.
    enum ExactRepresentation { REQUIRED }
    private final BooleanSupplier scopeOpen;

    ScopedHttpRequests(BooleanSupplier scopeOpen) { this.scopeOpen=scopeOpen; }

    @Override public Response intercept(Chain chain) throws IOException {
        Request current=chain.request();
        for (int hops=0; ;hops++) {
            guard(current.url());
            Response response=chain.proceed(current);
            if (!response.isRedirect() || current.tag(ExactRepresentation.class) == ExactRepresentation.REQUIRED) return response;
            String location=response.header("Location");
            HttpUrl target=location==null ? null : current.url().resolve(location);
            response.close(); // release the previous response before another chain.proceed().
            if (hops==MAX_REDIRECTS || target==null || !safeRedirect(current,target))
                throw new IOException("PLAYBACK_SCOPE_REDIRECT_REQUIRES_ROUTE");
            Request.Builder next=current.newBuilder().url(target);
            if (!sameOrigin(current.url(),target)) {
                // A denylist cannot identify service-specific credentials.
                // Only ordinary playback negotiation crosses an origin;
                // same-origin requests preserve the original header set.
                for (String header : current.headers().names()) {
                    switch (header.toLowerCase(Locale.ROOT)) {
                        case "user-agent", "accept", "accept-language", "accept-encoding", "range", "if-range" -> {}
                        default -> next.removeHeader(header);
                    }
                }
            }
            current=next.build();
        }
    }

    Response checkNetwork(Chain chain) throws IOException {
        guard(chain.request().url());
        return chain.proceed(chain.request());
    }

    private void guard(HttpUrl url) throws IOException {
        if (!scopeOpen.getAsBoolean()) throw new IOException("PLAYBACK_SCOPE_EXPIRED");
        if (!RemoteMediaAddress.isPublicTarget(url.host())) throw new IOException("PLAYBACK_SCOPE_LOCAL_TARGET");
    }

    private static boolean safeRedirect(Request from,HttpUrl to) {
        return (from.method().equals("GET") || from.method().equals("HEAD")) &&
                (!from.url().isHttps() || to.isHttps()) &&
                to.encodedUsername().isEmpty() && to.encodedPassword().isEmpty() &&
                RemoteMediaAddress.isPublicTarget(to.host());
    }

    private static boolean sameOrigin(HttpUrl a,HttpUrl b) {
        return a.scheme().equals(b.scheme()) && a.host().equals(b.host()) && a.port()==b.port();
    }
}
