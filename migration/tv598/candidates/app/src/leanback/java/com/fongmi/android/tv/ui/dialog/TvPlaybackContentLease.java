package com.fongmi.android.tv.ui.dialog;

import androidx.media3.common.Player;

import com.fongmi.android.tv.player.PlayerManager;

/** The ordinary text content sheet's foreground capture. UI-thread only. */
final class TvPlaybackContentLease {

    private Object active;
    private PlayerManager captured;
    private Player source;

    void activate(Object owner) {
        active = owner;
    }

    boolean isActive(Object owner) {
        return active != null && active == owner;
    }

    void update(Object owner, PlayerManager player, boolean enabled) {
        if (!isActive(owner)) return;
        Player next = player == null || player.isReleased() ? null : player.getPlayer();
        if (!enabled || next == null) {
            releaseCapture();
            return;
        }
        // A replacement sheet observing this same player keeps the capture;
        // a different engine never inherits the previous sheet's release.
        if (captured == player && source == next) return;
        releaseCapture();
        player.setSubtitleContentEnabled(true);
        captured = player;
        source = next;
    }

    void stop(Object owner) {
        if (!isActive(owner)) return;
        active = null;
        releaseCapture();
    }

    private void releaseCapture() {
        PlayerManager old = captured;
        Player previous = source;
        captured = null;
        source = null;
        if (old != null && !old.isReleased() && old.getPlayer() == previous) old.setSubtitleContentEnabled(false);
    }
}
