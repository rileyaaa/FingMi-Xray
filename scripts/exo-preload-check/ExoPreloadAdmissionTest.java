// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.exo;

import android.net.Uri;
import android.os.Bundle;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.preload.DefaultPreloadManager;

import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;

import java.net.Proxy;
import java.net.UnknownHostException;
import java.util.Map;

import okhttp3.OkHttpClient;

public final class ExoPreloadAdmissionTest {
    private static final String URI = "https://playback.example.org/episode";
    private static final String HEADER = "X-Preload-Fixture";

    private ExoPreloadAdmissionTest() {}

    public static void main(String[] args) {
        System.load(args[0]); // local Android-all property bootstrap only, not a Media3/Exo replacement
        var first = new OkHttpClient.Builder().proxy(Proxy.NO_PROXY).dns(host -> { throw new UnknownHostException(); }).build();
        var second = first.newBuilder().build();
        try {
            var auth = Auth.capture(URI, Map.of("Authorization", "Basic Zml4dHVyZTppbnB1dA=="), URI, "Basic Zml4dHVyZTppbnB1dA==");
            var otherAuth = Auth.capture(URI, Map.of("Authorization", "Basic Zml4dHVyZTppbnB1dA=="), URI, "Basic Zml4dHVyZTppbnB1dA==");
            check(auth != null && otherAuth != null && auth != otherAuth, "exact independent auth contexts");
            var scope = new PlaybackNetworkScope(auth, first);
            var episode = item(scope, "a");
            var sameKeyDifferentHeaders = item(scope, "b");
            check(episode.equals(sameKeyDifferentHeaders) && episode.hashCode() == sameKeyDifferentHeaders.hashCode(),
                    "actual stock MediaItem lets different header-only requests collide");

            var old = new ExoPreloadAdmission(episode);
            var next = new ExoPreloadAdmission(sameKeyDifferentHeaders);
            var identical = new ExoPreloadAdmission(item(scope, "a"));
            check(!old.item().equals(next.item()) && !old.item().equals(identical.item()), "per-request marker keys");
            check(!old.sameRequest(sameKeyDifferentHeaders) && !next.sameRequest(episode), "changed headers require fresh source");
            check(old.sameRequest(item(new PlaybackNetworkScope(auth, first), "a")), "exact explicit route keeps warm fast path");
            check(!old.sameRequest(item(new PlaybackNetworkScope(auth, second), "a")) &&
                    !old.sameRequest(item(new PlaybackNetworkScope(otherAuth, first), "a")) &&
                    !old.sameRequest(item(auth, "a")), "factory/auth identity and scoped versus direct cannot cross");
            check(ExoPreloadAdmission.scopedRoute(episode) == scope && ExoPreloadAdmission.scopedRoute(old.item()) == scope,
                    "protected original and replacement markers both retain actual owner and never use common disk route");
            check(ExoPreloadAdmission.scopedRoute(item(auth, "a")) == null &&
                    ExoPreloadAdmission.routeTag(new ExoPreloadAdmission(item(auth, "a")).item()) == auth,
                    "unscoped input retains auth tag without acquiring a scoped route");

            MediaItem cloned = old.item().buildUpon().build();
            check(cloned != old.item() && old.owns(cloned), "real MediaItem rebuild keeps exact marker");
            check(!old.owns(episode) && !old.owns(next.item()) && !old.owns(identical.item()) && !old.owns(null),
                    "matching URI/id, missing marker and stale same-item are not callback authority");
            check(!old.owns(cloned.buildUpon().setTag(scope).build()), "dropped marker");
            check(!old.owns(cloned.buildUpon().setMediaId("other").build()), "another item id");
            check(!old.owns(cloned.buildUpon().setUri(URI + "/other").build()), "another media URI");
            check(!old.owns(cloned.buildUpon().setRequestMetadata(cloned.requestMetadata.buildUpon()
                    .setMediaUri(Uri.parse(URI + "/other")).build()).build()), "another request URI");

            episode.requestMetadata.extras.putString(HEADER, "mutated-original");
            check("a".equals(old.item().requestMetadata.extras.getString(HEADER)) && old.owns(cloned), "snapshots original header bundle");
            var maliciousOrStale = new Bundle(cloned.requestMetadata.extras);
            maliciousOrStale.putString(HEADER, "changed");
            check(!old.owns(cloned.buildUpon().setRequestMetadata(cloned.requestMetadata.buildUpon()
                    .setExtras(maliciousOrStale).build()).build()), "same marker cannot carry a different request");

            check(!old.canConsume(cloned) && !old.markEnqueued(next.item()), "not ready, unrelated callback ignored");
            check(old.markEnqueued(cloned) && !old.markEnqueued(cloned) && old.canConsume(cloned), "one ready/paused enqueue");
            old.retire();
            check(!old.canConsume(cloned) && !old.markEnqueued(cloned) && !old.sameRequest(item(scope, "a")),
                    "consumed or retired request cannot reappear through later callback");
            check(next.markEnqueued(next.item()) && next.canConsume(next.item()) &&
                    !next.canConsume(old.item()), "late old callback cannot replace the current request");
            System.out.println("PASS real stock MediaItem collision and production admission: scope/auth/headers, cloned marker, stale/duplicate queue and retirement");
        } finally {
            first.dispatcher().executorService().shutdown();
            second.dispatcher().executorService().shutdown();
        }
    }

    private static MediaItem item(Object route, String header) {
        Bundle extras = new Bundle();
        extras.putString(HEADER, header);
        return new MediaItem.Builder().setMediaId("same-episode").setUri(URI).setTag(route)
                .setRequestMetadata(new MediaItem.RequestMetadata.Builder().setMediaUri(Uri.parse(URI))
                        .setExtras(extras).build()).build();
    }

    // Compile-only witness for the exact public manager methods used by the App-side patch.
    // Never called here: this process cannot run Android prepare/Looper/renderer callbacks.
    static MediaSource declaredManagerContract(DefaultPreloadManager manager, MediaSource source) {
        MediaItem key = source.getMediaItem();
        manager.add(source, 0);
        manager.invalidate();
        MediaSource preloaded = manager.getMediaSource(key);
        manager.remove(key);
        return preloaded;
    }

    static boolean declaredPlayerContract(Player player, ExoPreloadAdmission admission) {
        int next = player.getNextMediaItemIndex();
        return next != C.INDEX_UNSET && admission.canConsume(player.getMediaItemAt(next));
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
