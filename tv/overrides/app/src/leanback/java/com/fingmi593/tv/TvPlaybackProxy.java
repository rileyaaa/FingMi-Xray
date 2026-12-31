// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import androidx.media3.common.MediaItem;
import androidx.media3.exoplayer.rtsp.RtspMediaSource;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.TvMediaPolicy;

import java.util.function.BooleanSupplier;

import okhttp3.Authenticator;
import okhttp3.Call;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.Route;

/** Keep the per-client route identity. No process-wide socket or credential registry. */
public final class TvPlaybackProxy implements Authenticator {
    private final String authorization;
    private final int port;
    private final TvRtspLease lease;
    private final BooleanSupplier current;

    TvPlaybackProxy(int port, String authorization, BooleanSupplier current) {
        this.port = port;
        this.authorization = authorization;
        this.current = current;
        lease = new TvRtspLease(port, authorization, current);
    }

    TvPlaybackProxy next(BooleanSupplier open) {
        return new TvPlaybackProxy(port, authorization, open);
    }

    void retire() { lease.close(); }

    @Override public Request authenticate(Route route, Response response) {
        if (!current.getAsBoolean() || response.request().header("Proxy-Authorization") != null) return null;
        return response.request().newBuilder().header("Proxy-Authorization", authorization).build();
    }

    public static boolean accepts(String url) {
        try {
            TvRtspLease.endpoint(url);
            return true;
        } catch (IllegalArgumentException invalid) {
            return false;
        }
    }

    public static MediaSource rtsp(MediaItem item, Call.Factory calls) {
        var local = item.localConfiguration;
        if (local == null || !TvMediaPolicy.rtsp(local.uri.getScheme())) return null;
        var sockets = TvRtspLease.denied();
        if (calls instanceof OkHttpClient client && client.proxyAuthenticator() instanceof TvPlaybackProxy proxy
                && proxy.current.getAsBoolean() && local.drmConfiguration == null && local.subtitleConfigurations.isEmpty()
                && accepts(local.uri.toString())) {
            sockets = proxy.lease.forItem(local.uri.toString());
        }
        // Interleaving keeps both RTSP and RTP on the same owned connection.
        var factory = new RtspMediaSource.Factory().setForceUseRtpTcp(true)
                .setSocketFactory(sockets);
        var normalized = local.uri.buildUpon().scheme("rtsp").build();
        return factory.createMediaSource(item.buildUpon().setUri(normalized).build());
    }
}
