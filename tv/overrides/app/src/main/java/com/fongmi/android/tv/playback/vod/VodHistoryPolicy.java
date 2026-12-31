package com.fongmi.android.tv.playback.vod;

import android.text.TextUtils;

import androidx.media3.common.C;

import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.utils.SourceUrl;
import com.github.catvod.utils.Task;

public class VodHistoryPolicy {

    private record HistoryWriteKey(int cid, String item) {}
    private static final class HistoryWriteFence {
        int pending;
        boolean retired;
    }
    private static final java.util.Map<HistoryWriteKey, HistoryWriteFence> historyWrites = new java.util.HashMap<>();

    private static HistoryWriteKey writeKey(History history) {
        return new HistoryWriteKey(history.getCid(), history.getKey());
    }

    public static History forgetHistory(History history) {
        history.withHistoryStore(() -> {
            forgetCurrentHistory(history);
            return true;
        });
        return history;
    }

    private static void forgetCurrentHistory(History history) {
        HistoryWriteFence previous;
        synchronized (historyWrites) {
            previous = historyWrites.remove(writeKey(history));
        }
        if (previous == null) {
            history.delete();
            return;
        }
        // Only writes for this exact history row share this fence.
        // An in-progress write finishes before the existing immediate
        // deletion; queued older writes cannot resurrect the forgotten row.
        synchronized (previous) {
            previous.retired = true;
            history.delete();
        }
    }

    private static void retireHistoryWrite(HistoryWriteKey key, HistoryWriteFence fence) {
        synchronized (historyWrites) {
            if (--fence.pending == 0) historyWrites.remove(key, fence);
        }
    }

    private static void writeHistory(History snapshot, boolean refresh, boolean merge) {
        if (!snapshot.ownsHistoryStore()) return;
        HistoryWriteKey key = writeKey(snapshot);
        HistoryWriteFence fence;
        synchronized (historyWrites) {
            fence = historyWrites.computeIfAbsent(key, ignored -> new HistoryWriteFence());
            fence.pending++;
        }
        try {
            Task.executeSerial(() -> {
                try {
                    boolean written = snapshot.withHistoryStore(() -> {
                        synchronized (fence) {
                            if (fence.retired) return false;
                            if (merge) snapshot.merge().save();
                            else snapshot.save();
                            return true;
                        }
                    });
                    if (written && refresh) RefreshEvent.history();
                } finally {
                    retireHistoryWrite(key, fence);
                }
            });
        } catch (java.util.concurrent.RejectedExecutionException rejected) {
            retireHistoryWrite(key, fence);
            throw rejected;
        }
    }

    public History findOrCreate(String key, String mark, Vod item, History history) {
        if (history != null && !history.ownsHistoryStore()) history = null;
        if (history == null) {
            history = History.find(key);
        } else if (!key.equals(history.getKey())) {
            history.setKey(key);
            history.setCid(VodConfig.getCid());
        }
        history = history == null ? create(key, item) : history;
        if (!TextUtils.isEmpty(mark)) history.setVodRemarks(mark);
        if (Setting.isIncognito()) forgetHistory(history);
        item.checkName(history.getVodName());
        history.setVodName(item.getName());
        history.setVodPic(item.getPic());
        return history;
    }

    private History create(String key, Vod item) {
        History history = new History();
        history.setKey(key);
        history.setCid(VodConfig.getCid());
        history.setVodName(item.getName());
        history.findEpisode(item.getFlags());
        return history;
    }

    public void save(History history) {
        save(history, false);
    }

    public void save(History history, boolean exit) {
        if (history == null || !history.canSave() || Setting.isIncognito()) return;
        History copy = copyForSave(history);
        writeHistory(copy, exit, true);
    }

    public void saveProgress(History history, boolean exit, long time, long position, long duration) {
        applyProgress(history, time, position, duration);
        save(history, exit);
    }

    public void saveVisit(History history, boolean exit, long time) {
        if (history == null || Setting.isIncognito()) return;
        history.setCreateTime(time);
        history.setPosition(C.TIME_UNSET);
        history.setDuration(C.TIME_UNSET);
        History copy = copyForSave(history);
        writeHistory(copy, exit, false);
    }

    public void saveDiscVisit(History history, boolean exit, long time) {
        if (history == null || Setting.isIncognito()) return;
        history.setCreateTime(time);
        History copy = copyForSave(history);
        writeHistory(copy, exit, false);
    }

    public void saveCurrent(History history) {
        saveCurrent(history, false);
    }

    public void saveCurrent(History history, boolean refresh) {
        if (history == null || Setting.isIncognito()) return;
        History copy = copyForSave(history);
        writeHistory(copy, refresh, false);
    }

    public void updateEpisode(History history, Flag flag, Episode episode) {
        updateEpisode(history, flag, episode, false);
    }

    public void updateEpisode(History history, Flag flag, Episode episode, boolean matchId) {
        if (history == null || flag == null || episode == null) return;
        boolean match = matchId ? episode.getUrl().equals(history.getEpisodeUrl()) : matchesEpisode(history, flag, episode);
        if (!match) history.setPosition(C.TIME_UNSET);
        if (!match) history.setDuration(C.TIME_UNSET);
        history.setVodFlag(flag.getFlag());
        history.setVodRemarks(episode.getName());
        history.setEpisodeUrl(episode.getUrl());
    }

    private boolean matchesEpisode(History history, Flag flag, Episode episode) {
        String previous = history.getEpisodeUrl();
        String current = episode.getUrl();
        boolean previousResolved = SourceUrl.isResolved(previous);
        boolean currentResolved = SourceUrl.isResolved(current);
        boolean sameLine = flag.getFlag().equals(history.getVodFlag());
        if (previousResolved || currentResolved) return previousResolved && currentResolved && sameLine && SourceUrl.same(previous, current);
        Episode saved = history.getEpisode();
        if (!sameLine || previous.isEmpty()) return episode.matchesName(saved);
        if (previous.equals(current)) {
            // Some providers reuse the same ID for different display rows. Do not merge their labels.
            return episode.getName().equals(saved.getName()) ||
                    flag.getEpisodes().stream().filter(row -> previous.equals(row.getUrl())).limit(2).count() == 1;
        }
        // Keep the old label fallback only when the provider replaced the ID and the label is unique.
        if (!episode.matchesName(saved)) return false;
        int matches = 0;
        for (Episode row : flag.getEpisodes()) {
            if (previous.equals(row.getUrl())) return false;
            if (row.matchesName(saved) && ++matches > 1) return false;
        }
        return true;
    }

    public void updateProgress(History history, long time, long position, long duration) {
        if (position < 0 || duration <= 0) return;
        applyProgress(history, time, position, duration);
        if (history != null && history.canSave() && history.canScheduleSave()) saveCurrent(history);
    }

    private void applyProgress(History history, long time, long position, long duration) {
        if (history == null || position < 0 || duration <= 0) return;
        history.setCreateTime(time);
        history.setPosition(position);
        history.setDuration(duration);
    }

    private History copyForSave(History history) {
        history.markSaveScheduled();
        return history.copy();
    }
}
