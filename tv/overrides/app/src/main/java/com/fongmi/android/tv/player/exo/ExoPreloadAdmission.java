// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.exo;

import android.os.Bundle;

import androidx.media3.common.MediaItem;

import com.fongmi.android.tv.player.media.PlaybackNetworkScope;

import java.util.HashMap;
import java.util.Map;
import java.util.Objects;

/** A private identity per queued request, not a player ID, URI key or cache key. Main-thread only. */
final class ExoPreloadAdmission {
    private final MediaItem request;
    private final MediaItem tagged;
    private final Marker marker;
    private final Map<String, String> headers;
    private boolean enqueued;
    private boolean retired;

    private static final class Marker implements com.fongmi.android.tv.player.media.CmgSourceInfo.Provider {
        final Object routeTag;
        Marker(Object routeTag) { this.routeTag = routeTag; }
        @Override public com.fongmi.android.tv.player.media.CmgSourceInfo getCmgConfiguration() {
            return routeTag instanceof com.fongmi.android.tv.player.media.CmgSourceInfo.Provider provider ? provider.getCmgConfiguration() : null;
        }
    }

    ExoPreloadAdmission(MediaItem original) {
        if (original.localConfiguration == null || original.localConfiguration.tag instanceof Marker)
            throw new IllegalArgumentException("Preload requires a new local configuration");
        marker = new Marker(original.localConfiguration.tag);
        var metadata = original.requestMetadata;
        var extras = metadata.extras;
        request = original.buildUpon().setRequestMetadata(metadata.buildUpon()
                .setExtras(extras == null ? null : new Bundle(extras)).build()).build();
        headers = requestHeaders(request);
        tagged = request.buildUpon().setTag(marker).build();
    }

    MediaItem item() {
        return tagged;
    }

    boolean owns(MediaItem observed) {
        return !retired && observed != null && observed.localConfiguration != null &&
                observed.localConfiguration.tag == marker &&
                request.mediaId.equals(observed.mediaId) &&
                request.localConfiguration.uri.equals(observed.localConfiguration.uri) &&
                Objects.equals(request.localConfiguration.mimeType, observed.localConfiguration.mimeType) &&
                Objects.equals(request.requestMetadata.mediaUri, observed.requestMetadata.mediaUri) &&
                headers.equals(requestHeaders(observed));
    }

    /**
     * Before a normal, explicit replacement, a still-active caller may reuse only
     * the exact prepared request. A callback may never use this equivalence path.
     */
    boolean sameRequest(MediaItem candidate) {
        return !retired && candidate != null && candidate.localConfiguration != null &&
                !(candidate.localConfiguration.tag instanceof Marker) &&
                request.equals(candidate) &&
                sameRoute(marker.routeTag, candidate.localConfiguration.tag) &&
                headers.equals(requestHeaders(candidate));
    }

    boolean markEnqueued(MediaItem sourceItem) {
        if (enqueued || !owns(sourceItem)) return false;
        enqueued = true;
        return true;
    }

    boolean canConsume(MediaItem playerItem) {
        return enqueued && owns(playerItem);
    }

    void retire() {
        retired = true;
    }

    static Object routeTag(MediaItem item) {
        Object tag = item.localConfiguration == null ? null : item.localConfiguration.tag;
        return tag instanceof Marker owner ? owner.routeTag : tag;
    }

    static PlaybackNetworkScope scopedRoute(MediaItem item) {
        return routeTag(item) instanceof PlaybackNetworkScope scope ? scope : null;
    }

    private static boolean sameRoute(Object left, Object right) {
        if (left == right) return true;
        return left instanceof PlaybackNetworkScope a && right instanceof PlaybackNetworkScope b &&
                a.calls() == b.calls() && a.auth() == b.auth() && a.sourceTag() == b.sourceTag() && Objects.equals(a.cmg(), b.cmg());
    }

    static Map<String, String> requestHeaders(MediaItem item) {
        return androidx.media3.common.util.PlaybackRequestHeaders.from(item);
    }
}
