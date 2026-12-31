// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player;

import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;

import java.io.InterruptedIOException;
import java.net.ProtocolException;
import java.net.SocketTimeoutException;
import java.security.cert.CertificateException;
import java.util.Objects;

import javax.net.ssl.SSLException;

/** A single, foreground-only retry of the original, already installed MediaSource. */
final class NetworkWakeRetry {
    private Scope playing;
    private Scope spent;
    private Pending pending;

    record Scope(Object foregroundOwner, Player player, MediaItem item, Object source, Object route, String occurrence, long attempt) {
        boolean same(Scope other) {
            return other != null && item == other.item && sameAttempt(other);
        }

        boolean sameAttempt(Scope other) {
            return other != null && foregroundOwner == other.foregroundOwner && player == other.player && source == other.source &&
                    Objects.equals(route, other.route) && occurrence.equals(other.occurrence) && attempt == other.attempt;
        }
    }

    static final class Pending {
        private Scope scope;
        private final Object owner;
        private final PlaybackException failure;

        Pending(Scope scope, Object owner, PlaybackException failure) {
            this.scope = scope;
            this.owner = owner;
            this.failure = failure;
        }

        Scope scope() { return scope; }
        Object owner() { return owner; }
        PlaybackException failure() { return failure; }
    }

    /** Transfer only after PlayerManager installed an exact metadata-only replacement. */
    void metadataUpdated(Scope before, Scope after) {
        if (!before.sameAttempt(after) || before.item() == after.item() ||
                !before.item().mediaId.equals(after.item().mediaId)) return;
        if (before.same(playing)) playing = after;
        if (before.same(spent)) spent = after;
        // Keep the already scheduled expiry token and the original failure.
        if (pending != null && before.same(pending.scope())) pending.scope = after;
    }

    void observedPlaying(Scope live) {
        if (live == null || !live.player().isPlaying()) return;
        playing = live;
        if (pending != null && !live.same(pending.scope())) pending = null;
    }

    void invalidate() {
        playing = null;
        pending = null;
        // Keep spent for this exact attempt, even if an explicit pause/play restored it briefly.
    }

    void reset() {
        invalidate();
        spent = null;
    }

    boolean alreadyDeferred(Scope live, PlaybackException error) {
        return pending != null && pending.failure() == error && pending.scope().same(live) && originalFailure(live, error);
    }

    boolean eligible(Scope live, PlaybackException error) {
        return live != null && live.same(playing) && !live.same(spent) && pending == null &&
                networkError(error) && originalFailure(live, error);
    }

    Pending claim(Scope scope, PlaybackException error, Object owner) {
        if (owner == null || scope == null || owner != scope.foregroundOwner() || !eligible(scope, error)) return null;
        spent = scope;
        return pending = new Pending(scope, owner, error);
    }

    boolean retry(Scope live, Object owner) {
        Pending token = pending;
        if (!matches(token, live, owner)) return false;
        pending = null; // Player callbacks may run synchronously, so spend before preparing.
        live.player().prepare(); // No setMediaItem(), seek, synthetic play intent or fallback.
        return true;
    }

    boolean expire(Pending token, Scope live) {
        if (token == null || token != pending) return false;
        pending = null;
        return token.scope().same(live) && originalFailure(live, token.failure());
    }

    private boolean matches(Pending token, Scope live, Object owner) {
        return token != null && token == pending && token.owner() == owner &&
                token.scope().same(live) && originalFailure(live, token.failure());
    }

    private static boolean originalFailure(Scope live, PlaybackException error) {
        Player p = live.player();
        return p.getCurrentMediaItem() == live.item() && p.getMediaItemCount() == 1 &&
                p.isCommandAvailable(Player.COMMAND_PREPARE) && p.getPlayWhenReady() &&
                p.getPlaybackState() == Player.STATE_IDLE && p.getPlayerError() == error;
    }

    static boolean networkError(PlaybackException error) {
        if (error.errorCode != PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED &&
                error.errorCode != PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT) return false;
        Throwable current = error.getCause();
        for (int depth = 0; current != null && depth < 16; ++depth, current = current.getCause()) {
            if (current instanceof SSLException || current instanceof CertificateException ||
                    current instanceof ProtocolException || current instanceof InterruptedException ||
                    (current instanceof InterruptedIOException && !(current instanceof SocketTimeoutException))) return false;
        }
        return current == null; // Too deep/cyclic: do not claim it as a transient failure.
    }
}
