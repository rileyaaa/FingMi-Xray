// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player;

import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;

import java.util.Objects;

/** One Leanback dialog confirmation on the application looper, not a stored player setting. */
public final class SubtitleResetScope {
    private final Player owner;
    private final MediaItem item;
    private final String playbackId;
    private final long attempt;
    private final long subtitleRevision;
    private boolean spent;

    public SubtitleResetScope(Player owner, MediaItem item, String playbackId, long attempt, long subtitleRevision) {
        this.owner = owner;
        this.item = item;
        this.playbackId = playbackId;
        this.attempt = attempt;
        this.subtitleRevision = subtitleRevision;
    }

    public void close() {
        spent = true;
    }

    /** Even a rejected click cannot be retried later with a formerly matching frame. */
    public boolean take(Player current, String currentPlaybackId, long currentAttempt, long currentRevision) {
        if (spent) return false;
        close();
        return current != null && current == owner && item != null && playbackId != null &&
                playbackId.equals(currentPlaybackId) && attempt == currentAttempt && subtitleRevision == currentRevision &&
                current.getPlaybackState() != Player.STATE_IDLE &&
                current.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) &&
                Objects.equals(item, current.getCurrentMediaItem());
    }
}
