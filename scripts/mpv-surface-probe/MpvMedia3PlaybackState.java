package com.fongmi.android.tv.probe;

import androidx.media3.common.C;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;

/** Stock Media3 state projection for the native fixture, not a full Player. */
public final class MpvMedia3PlaybackState {
    private final MpvSurfaceProbe runtime;
    private PlaybackException cachedError;
    private long cachedErrorMedia;
    private int cachedErrorCode;

    public MpvMedia3PlaybackState(MpvSurfaceProbe runtime) { this.runtime = runtime; }

    static int playbackState(int phase, boolean pausedForCache) {
        switch (phase) {
            case MpvSurfaceProbe.PlaybackStatus.READY:
                return pausedForCache ? Player.STATE_BUFFERING : Player.STATE_READY;
            case MpvSurfaceProbe.PlaybackStatus.BUFFERING:
                return Player.STATE_BUFFERING;
            case MpvSurfaceProbe.PlaybackStatus.ENDED:
                return Player.STATE_ENDED;
            case MpvSurfaceProbe.PlaybackStatus.ERROR:
            default:
                return Player.STATE_IDLE;
        }
    }

    /** Caller supplies the reason for its own play/pause action and a real playlist State.Builder. */
    public void applyToPublishedState(SimpleBasePlayer.State.Builder builder, int playWhenReadyReason) {
        final MpvSurfaceProbe.PlaybackStatus nativeState = runtime.playbackSnapshot();
        if (nativeState == null) return;
        final int state = playbackState(nativeState.phase, nativeState.pausedForCache);
        builder.setPlaybackState(state)
                .setIsLoading(state == Player.STATE_BUFFERING)
                .setPlayWhenReady(!nativeState.paused, playWhenReadyReason)
                .setPlayerError(error(nativeState))
                .setContentPositionMs(() -> {
                    // The owner has the actual observed mpv sample. Do not
                    // extrapolate through a pause, blocked source, or seek.
                    MpvSurfaceProbe.PlaybackStatus current = runtime.playbackSnapshot();
                    if (current == null || current.media != nativeState.media)
                        return nativeState.positionMs >= 0 ? nativeState.positionMs : C.TIME_UNSET;
                    return current.positionMs >= 0 ? current.positionMs : C.TIME_UNSET;
                });
    }

    public static boolean hasConfirmedSeek(MpvSurfaceProbe.PlaybackStatus state, long media, long request) {
        return state != null && state.media == media && request != 0 && state.completedSeek == request;
    }

    private PlaybackException error(MpvSurfaceProbe.PlaybackStatus state) {
        if (state.phase != MpvSurfaceProbe.PlaybackStatus.ERROR) {
            cachedError = null;
            return null;
        }
        if (cachedError == null || cachedErrorMedia != state.media || cachedErrorCode != state.error) {
            // A generic native failure cannot be inferred to be DRM, an HTTP
            // error, or natural EOF. Never include a private media locator.
            cachedError = new PlaybackException("MPV fixture playback failed (" + state.error + ")",
                    null, PlaybackException.ERROR_CODE_UNSPECIFIED);
            cachedErrorMedia = state.media;
            cachedErrorCode = state.error;
        }
        return cachedError;
    }
}
