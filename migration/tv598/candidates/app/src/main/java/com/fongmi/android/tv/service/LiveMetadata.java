package com.fongmi.android.tv.service;

import android.util.Log;

import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaMetadata;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.browse.BrowseTree;
import com.fongmi.android.tv.player.PlayerManager;
import com.github.catvod.utils.Task;

import java.util.concurrent.Future;

final class LiveMetadata {

    private final PlayerManager player;
    private final BrowseLibrary library;

    private Runnable refreshTask;
    private Future<?> request;
    private volatile long generation;

    LiveMetadata(PlayerManager player, BrowseLibrary library) {
        this.player = player;
        this.library = library;
    }

    void refresh() {
        cancel();
        MediaItem item = player.getCurrentMediaItem();
        if (item == null || !item.mediaId.startsWith("LC:")) return;
        BrowseTree.LiveGuide guide = BrowseTree.captureLiveGuide(item.mediaId);
        if (guide != null) start(item.mediaId, generation, guide);
    }

    private boolean active(String id, long turn, BrowseTree.LiveGuide guide) {
        if (generation != turn) return false;
        MediaItem current = player.getCurrentMediaItem();
        return current != null && id.equals(current.mediaId) && guide.current();
    }

    private void start(String id, long turn, BrowseTree.LiveGuide guide) {
        if (generation != turn) return;
        refreshTask = null;
        if (!active(id, turn, guide)) return;
        request = Task.submit(() -> {
            if (generation != turn || Thread.currentThread().isInterrupted()) return;
            MediaMetadata metadata = loadMetadata(guide);
            App.post(() -> onLoaded(id, turn, guide, metadata));
        });
    }

    private MediaMetadata loadMetadata(BrowseTree.LiveGuide guide) {
        try {
            return guide.load();
        } catch (Exception error) {
            Log.w("LiveMetadata", "Unable to load live programme information", error);
            return null;
        }
    }

    private void onLoaded(String id, long turn, BrowseTree.LiveGuide guide, MediaMetadata metadata) {
        if (!active(id, turn, guide)) return;
        if (metadata != null) player.setMetadata(metadata);
        String parent = BrowseTree.getLiveGroupId(id);
        if (parent != null) library.notifyChildrenChanged(parent);
        library.notifyChildrenChanged(BrowseTree.LIVE_KEEP);
        if (!active(id, turn, guide)) return;
        refreshTask = () -> start(id, turn, guide);
        App.post(refreshTask, 30_000);
    }

    void cancel() {
        generation++;
        if (refreshTask != null) App.removeCallbacks(refreshTask);
        refreshTask = null;
        if (request != null) request.cancel(true);
        request = null;
    }
}
