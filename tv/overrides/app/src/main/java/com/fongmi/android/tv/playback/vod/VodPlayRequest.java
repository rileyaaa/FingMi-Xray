package com.fongmi.android.tv.playback.vod;

import android.text.TextUtils;

import androidx.annotation.Nullable;
import androidx.media3.common.C;

import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.bean.Result;

import java.util.Objects;

public final class VodPlayRequest {

    private final String flag;
    private final String key;
    private final String id;
    private final String episodeName;
    private final boolean sharedId;
    private final boolean builtin;
    private final int qualityPosition;
    private final long startPositionMs;
    private final boolean replay;
    @Nullable private final YouTubeQuality youTubeQuality;

    private VodPlayRequest(String key, Flag flag, Episode episode, boolean builtin, int qualityPosition, long startPositionMs, boolean replay, @Nullable YouTubeQuality youTubeQuality) {
        this.flag = flag.getFlag();
        this.key = key == null ? "" : key;
        this.id = episode.getUrl();
        this.episodeName = episode.getName();
        this.sharedId = flag.getEpisodes().stream().filter(row -> id.equals(row.getUrl())).limit(2).count() > 1
                || flag.getEpisodes().stream().map(Episode::getExpansionParent).anyMatch(parent ->
                parent != null && id.equals(parent.row().getUrl()) && !episodeName.equals(parent.row().getName()));
        this.builtin = builtin;
        this.qualityPosition = qualityPosition;
        this.startPositionMs = startPositionMs;
        this.replay = replay;
        this.youTubeQuality = youTubeQuality;
    }

    public static VodPlayRequest create(String key, Flag flag, Episode episode) {
        return create(key, flag, episode, false);
    }

    public static VodPlayRequest create(String key, Flag flag, Episode episode, boolean builtin) {
        return create(key, flag, episode, builtin, 0, C.TIME_UNSET);
    }

    public static VodPlayRequest create(String key, Flag flag, Episode episode, boolean builtin, int qualityPosition, long startPositionMs) {
        return new VodPlayRequest(key, flag, episode, builtin, qualityPosition, startPositionMs, false, null);
    }

    public boolean isBuiltin() {
        return builtin;
    }

    public VodPlayRequest withEpisode(Flag line, Episode episode) {
        return new VodPlayRequest(key, line, episode, builtin, qualityPosition, startPositionMs, replay, youTubeQuality);
    }

    public VodPlayRequest withEpisode(Episode episode) {
        return new VodPlayRequest(this, episode.getUrl(), episode.getName(), sharedId, startPositionMs, replay, youTubeQuality);
    }

    private VodPlayRequest(VodPlayRequest source, String id, String episodeName, boolean sharedId,
                           long startPositionMs, boolean replay, @Nullable YouTubeQuality youTubeQuality) {
        this.key = source.key;
        this.flag = source.flag;
        this.id = id;
        this.episodeName = episodeName;
        this.sharedId = sharedId;
        this.builtin = source.builtin;
        this.qualityPosition = source.qualityPosition;
        this.startPositionMs = startPositionMs;
        this.replay = replay;
        this.youTubeQuality = youTubeQuality;
    }

    VodPlayRequest withYouTubeQuality(YouTubeQuality selection) {
        return new VodPlayRequest(this, id, episodeName, sharedId, startPositionMs, replay, selection);
    }

    VodPlayRequest asReplay() {
        return new VodPlayRequest(this, id, episodeName, sharedId, C.TIME_UNSET, true, youTubeQuality);
    }

    boolean isReplay() {
        return replay;
    }

    void applyYouTubeQuality(Result result) {
        int position = youTubeQuality != null && youTubeQuality.videoId().equals(result.getYouTubeQualityVideoId()) ? youTubeQuality.position() : Result.YOUTUBE_SABR_QUALITY;
        result.selectYouTubeQuality(position);
    }

    public String getFlag() {
        return flag;
    }

    public String getKey() {
        return key;
    }

    public String getId() {
        return id;
    }

    public int getQualityPosition() {
        return qualityPosition;
    }

    public long getStartPositionMs() {
        return startPositionMs;
    }

    public boolean matches(String key, Flag flag, Episode episode) {
        return episode != null && findEpisode(key, flag) == episode;
    }

    @Nullable
    Episode findEpisode(String key, Flag flag) {
        if (!TextUtils.equals(this.key, key) || flag == null || !this.flag.equals(flag.getFlag())) return null;
        Episode unique = null;
        boolean ambiguous = false;
        for (Episode row : flag.getEpisodes()) {
            if (!id.equals(row.getUrl())) continue;
            if (episodeName.equals(row.getName())) return row;
            if (unique == null) unique = row;
            else ambiguous = true;
        }
        // Keep a metadata-only rename when the ID was and still is unique.
        // A retired label must never turn into its sibling just because the list shrank.
        return sharedId || ambiguous ? null : unique;
    }

    public boolean matches(VodPlayRequest request) {
        return request != null && builtin == request.builtin && qualityPosition == request.qualityPosition && Objects.equals(youTubeQuality, request.youTubeQuality) && TextUtils.equals(key, request.key) && TextUtils.equals(flag, request.flag) && TextUtils.equals(id, request.id) && episodeName.equals(request.episodeName);
    }

    public boolean accepts(Result result) {
        return result != null && (result.getFlag().isEmpty() || TextUtils.equals(flag, result.getFlag()));
    }

    record YouTubeQuality(String videoId, int position) {}
}
