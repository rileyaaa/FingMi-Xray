package com.fongmi.android.tv.playback.vod;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.PlaybackRegionObserver;
import androidx.media3.common.PlaybackRegionObserver.Region;
import androidx.media3.common.Player;
import androidx.media3.common.util.Clock;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.SiteApi;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.bean.Parse;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.SkipSegment;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.playback.PlaybackResult;
import com.fongmi.android.tv.player.extractor.SabrSource;
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.SourceUrl;
import com.github.catvod.utils.RuntimeModule;
import com.fongmi.android.tv.utils.Util;
import com.github.catvod.utils.Trans;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class VodPlaybackController {

    private static final String PUSH_PREFIX = "push://";
    private static final String SEARCH_PREFIX = "msearch:";

    private final VodPlaybackHost host;
    private final VodDataSource dataSource;
    private final VodPlaybackState state;
    private final VodHistoryPolicy historyPolicy;
    private final VodFallbackPolicy fallbackPolicy;
    private final VodPreloader preloader;
    private final VerificationRetryPolicy verificationRetry = new VerificationRetryPolicy();
    private History lastHistory;
    private SkipSegment activeSkip;
    private boolean manualEndingTriggered;
    private PlaybackRegionObserver<SkipSegment> nativeSkipObserver;
    private DeferredCatalogueDetail deferredCatalogueDetail;
    private record DeferredCatalogueDetail(VodPlayRequest request, VodDetailResult detail) {}

    public VodPlaybackController(VodPlaybackHost host, VodDataSource dataSource, VodPlaybackState state) {
        this.host = host;
        this.dataSource = dataSource;
        this.state = state;
        this.historyPolicy = new VodHistoryPolicy();
        this.fallbackPolicy = new VodFallbackPolicy(this, state, host, dataSource);
        this.preloader = new VodPreloader(host, dataSource, state);
    }

    public void reset() {
        verificationRetry.reset();
        deferredCatalogueDetail = null;
        dataSource.cancelContent();
        preloader.clear();
        state.reset();
        clearSkipState();
    }

    private void clearSkipState() {
        activeSkip = null;
        manualEndingTriggered = false;
        releaseNativeSkip();
    }

    public void releaseNativeSkip() {
        if (nativeSkipObserver != null) nativeSkipObserver.close();
        nativeSkipObserver = null;
    }

    public void checkId() {
        String id = resolveVodId();
        if (id.isEmpty() || id.startsWith(SEARCH_PREFIX)) detailEmpty(false);
        else if (!state.isDetailRequested(host.getVodKey(), id)) requestDetail();
    }

    private String resolveVodId() {
        String id = host.getVodId();
        if (!Source.isPush(id)) return id;
        host.usePushId(id);
        return host.getVodId();
    }

    public void requestDetail() {
        deferredCatalogueDetail = null;
        String key = host.getVodKey();
        String id = host.getVodId();
        state.setDetailRequest(key, id);
        state.setBuiltin(SiteApi.PUSH.equals(key) && Source.isBuiltin(id));
        dataSource.detailContent(key, id, state.isBuiltin());
    }

    public void onDetailResult(VodDetailResult detail) {
        if (detail == null || !detail.matches(host.getVodKey(), host.getVodId())) return;
        if (host.hasUncommittedCataloguePreload()) {
            var pending = state.getPreload();
            deferredCatalogueDetail = pending != null && !pending.isPending()
                    ? new DeferredCatalogueDetail(pending.request(), detail) : null;
            return;
        }
        deferredCatalogueDetail = null;
        Result result = detail.result();
        if (result.getList().isEmpty()) detailEmpty(result.hasMsg());
        else detailLoaded(result.getVod());
        host.showDetailMessage(result.getMsg());
    }

    private void updateVod(Vod item) {
        History history = state.getHistory();
        if (history == null) return;
        replaceVodId(history, item.getId());
        mergeFlags(item.getFlags());
        if (!item.getName().isEmpty()) item.checkName(history.getVodName());
        updateHistory(history, item);
        host.renderVodUpdate(item);
        publishActivePlaybackMetadata();
    }

    private void updateHistory(History history, Vod item) {
        String pic = item.getPic();
        String name = item.getName();
        boolean hasPic = !pic.isEmpty();
        boolean hasName = !name.isEmpty();
        if (hasPic) history.setVodPic(pic);
        if (hasName) history.setVodName(name);
        if (hasName || hasPic) historyPolicy.saveCurrent(history);
    }

    private void publishActivePlaybackMetadata() {
        Episode episode = findEpisode(state.getActiveRequest());
        if (episode != null) publishPlaybackMetadata(episode);
    }

    private void replaceVodId(History history, String id) {
        if (id.isEmpty()) return;
        if (Source.isPush(host.getVodId()) && !Source.isPush(id)) id = PUSH_PREFIX + id;
        if (id.equals(host.getVodId())) return;
        String oldKey = host.getHistoryKey();
        preloader.clear();
        host.setVodId(id);
        String newKey = host.getHistoryKey();
        history.withHistoryStore(() -> {
            VodHistoryPolicy.forgetHistory(history);
            history.setKey(newKey);
            Keep.replace(oldKey, newKey);
            return true;
        });
    }

    public void onPlaybackResult(PlaybackResult<VodPlayRequest> playback) {
        if (playback == null || cannotApply(playback)) return;
        VodPlayRequest request = playback.request();
        if (findEpisode(request) == null) {
            History history = state.getHistory();
            if (request.getKey().equals(host.getVodKey()) && ownsHistory(history)) showMissingEpisode(history, R.string.error_episode_missing);
            return;
        }
        applyPlaybackResult(playback.result(), request);
    }

    /** The screen may still show the previous title while a new detail request is in flight. */
    public boolean ownsHistory(History history) {
        return history != null && history == state.getHistory() && host.getHistoryKey().equals(history.getKey());
    }

    public boolean isCurrentResult(Result result) {
        return !host.isHostFinishing() && state.getPendingRequest() == null && state.getQuality() == result;
    }

    /** A resolved item may wait for its asynchronous scoped transport after the old player stops. */
    public ResolvedSource captureResolvedSource(Result result) {
        VodPlayRequest request = state.getPlayingRequest();
        return request != null && result != null && isCurrentResult(result) ? new ResolvedSource(request, result) : null;
    }

    public final class ResolvedSource {
        private final VodPlayRequest request;
        private final Result result;

        private ResolvedSource(VodPlayRequest request, Result result) {
            this.request = request;
            this.result = result;
        }

        public boolean owns(Result candidate) {
            return candidate == result && state.getPlayingRequest() == request && isCurrentResult(result);
        }
    }

    private boolean redirectPush(Result result) {
        if (result.hasMsg() || !Source.isPush(result.getUrl().v())) return false;
        redirectPush(result.getUrl().v());
        return true;
    }

    public void redirectPush(String url) {
        deferredCatalogueDetail = null;
        String target = url.substring(PUSH_PREFIX.length());
        dataSource.cancelContent();
        preloader.clear();
        state.clearPlayRequest();
        String id = host.getVodId();
        boolean sameVideo = SiteApi.PUSH.equals(host.getVodKey()) && Source.isPush(id) && id.substring(PUSH_PREFIX.length()).equals(target);
        if (target.isEmpty() || sameVideo) playbackError(ResUtil.getString(R.string.error_play_url));
        else host.openPush(target);
    }

    private void applyPlaybackResult(Result result, VodPlayRequest request) {
        Episode episode = findEpisode(request);
        if (episode == null) return;
        state.applyQuality(request, result);
        if (redirectPush(result)) return;
        if (!result.getResolvedEpisodes().isEmpty()) {
            resolveEpisodes(result, request);
            return;
        }
        long position = requestedStartPositionMs(result, request);
        applyPlaybackState(result, request, position);
        renderPlaybackResult(result, episode);
        startPlayback(result, position == C.TIME_UNSET ? startPositionMs() : position, episode);
        preloader.update(result);
    }

    private void resolveEpisodes(Result result, VodPlayRequest request) {
        updateResolvedVod(result);
        Flag flag = state.findFlag(host.getVodKey(), request);
        Episode parent = state.findEpisode(host.getVodKey(), flag, request);
        if (parent == null) {
            History history = state.getHistory();
            if (state.getPendingRequest() == request && request.getKey().equals(host.getVodKey()) && ownsHistory(history))
                showMissingEpisode(history, R.string.error_episode_missing);
            return;
        }
        Episode selected = updateResolvedEpisodes(flag, parent, result.getResolvedEpisodes());
        selectResolvedEpisode(flag, selected);
        requestResolvedPlayback(flag, selected, result, request);
    }

    private void updateResolvedVod(Result result) {
        if (result.getList().isEmpty()) return;
        updateVod(result.getVod());
        result.setList(List.of());
    }

    private Episode updateResolvedEpisodes(Flag flag, Episode parent, List<Episode> items) {
        List<Episode> episodes = new ArrayList<>(items);
        Episode selected = episodes.stream().filter(Episode::isSelected).findFirst().orElseThrow();
        if (state.getHistory().isRevSort()) Collections.reverse(episodes);
        VodEpisodeExpansion.replace(flag, parent, episodes);
        return selected;
    }

    private void requestResolvedPlayback(Flag flag, Episode episode, Result result, VodPlayRequest request) {
        VodPlayRequest next = request.withEpisode(flag, episode);
        state.setPendingRequest(next);
        host.renderEpisodes(flag.getEpisodes());
        host.renderEpisodeSelection(episode);
        dataSource.resolveContent(next, result);
        host.onPlaybackRequested();
    }

    private void selectResolvedEpisode(Flag flag, Episode episode) {
        flag.toggle(true, episode);
        preloader.clear();
        History history = state.getHistory();
        long position = history.getPosition();
        long duration = history.getDuration();
        historyPolicy.updateEpisode(history, flag, episode);
        history.setPosition(position);
        history.setDuration(duration);
    }

    private void renderPlaybackResult(Result result, Episode episode) {
        History history = state.getHistory();
        host.renderUseParse(state.isUseParse());
        host.renderQuality(result, hasQualityRow(result));
        if (result.hasDesc()) host.renderDescription(result.getDesc());
        host.renderArtwork(VodPlaybackMedia.artwork(history, result));
        host.loadDanmaku(result, history, episode);
    }

    private long requestedStartPositionMs(Result result, VodPlayRequest request) {
        if (request.isReplay()) return Math.max(0, VodSkipPolicy.openingPositionMs(state.getHistory(), result));
        return request.getStartPositionMs();
    }

    private void applyPlaybackState(Result result, VodPlayRequest request, long startPositionMs) {
        clearSkipState();
        state.setQuality(result);
        state.setPlayingRequest(request);
        state.setUseParse(result.isUseParse());
        if (startPositionMs != C.TIME_UNSET) state.getHistory().setPosition(startPositionMs);
        else if (result.hasPosition()) state.getHistory().setPosition(result.getPosition());
        if (!result.getList().isEmpty()) updateVod(result.getVod());
    }

    private void startPlayback(Result result, long startPositionMs, Episode episode) {
        MediaMetadata metadata = publishPlaybackMetadata(episode);
        host.startPlayback(result, state.isUseParse(), startPositionMs, metadata);
    }

    public void onSearchResult(Result result) {
        fallbackPolicy.onSearchResult(result);
    }

    public void selectFlag(Flag item) {
        selectFlag(item, false);
    }

    boolean autoSelectMatchingLine(Flag flag) {
        if (flag.isSelected() || host.isHostFinishing()) return false;
        History history = state.getHistory();
        if (!ownsHistory(history)) return false;
        String label = history.getVodRemarks();
        Episode target = uniqueFallbackEpisode(flag, label);
        if (target == null || target.isSelected()) return false;
        Flag previous = state.getFlag();
        preloader.clear();
        if (host.isHostFinishing() || !ownsHistory(history) || !label.equals(history.getVodRemarks())
                || !state.hasFlags() || state.getFlag() != previous
                || state.getFlags().stream().noneMatch(row -> row == flag)) return true;
        bindFlag(flag);
        if (!ownsFallbackChoice(history, label, flag, target)) return true;
        host.showSwitchLine(flag);
        if (!ownsFallbackChoice(history, label, flag, target)) return true;
        // The stored label can differ only by a verified episode number. Keep
        // the same progression policy as a genuine seamless line change.
        history.setVodRemarks(target.getName());
        selectEpisode(target);
        return true;
    }

    private boolean ownsFallbackChoice(History history, String label, Flag flag, Episode target) {
        return !host.isHostFinishing() && ownsHistory(history)
                && label.equals(history.getVodRemarks()) && state.hasFlags() && state.getFlag() == flag
                && flag.getEpisodes().stream().anyMatch(row -> row == target);
    }

    private static Episode uniqueFallbackEpisode(Flag flag, String label) {
        if (label == null || !visibleFallbackLabel(label)) return null;
        int number = Util.getNumber(label);
        boolean numericAlias = number >= 0 && explicitEpisodeOrdinal(label);
        Episode choice = null;
        int best = 0;
        boolean tied = false;
        for (Episode row : flag.getEpisodes()) {
            if (row.getUrl().isEmpty()) continue;
            if (!visibleFallbackLabel(row.getName())) continue;
            int score = row.getScore(label, number);
            // The existing 100/80 exact-label or episode-number signals are
            // usable. A sole row, an ordinal, or partial text is not proof.
            if (score < 80 || score < best) continue;
            if (score == 80 && (!numericAlias || !explicitEpisodeOrdinal(row.getName()))) continue;
            if (score == best) tied = true;
            else {
                best = score;
                choice = row;
                tied = false;
            }
        }
        return tied ? null : choice;
    }

    private static boolean visibleFallbackLabel(String label) {
        return label.codePoints().anyMatch(c -> !Character.isWhitespace(c) && !Character.isSpaceChar(c));
    }

    private static boolean explicitEpisodeOrdinal(String label) {
        // Using short unqualified episode aliases prevents S09E02 and S01E02
        // from matching just because the generic parser found the same number.
        String text = label.trim();
        return text.length() <= 32
                && text.matches("(?i)(?:(?:episode|ep|e) *[0-9]{1,4}|第 *[0-9]{1,4} *[集話话]|[0-9]{1,4})");
    }

    private void selectFlag(Flag item, boolean force) {
        if (!state.hasFlags()) return;
        Flag selected = resolveFlag(item);
        if (selected.isBlockedByMissingNewPipe()) {
            host.showDetailMessage(Notify.getMissingModuleMessage(RuntimeModule.NEWPIPE));
            return;
        }
        if (selected.isSelected()) return;
        activateFlag(selected);
        seamless(selected);
    }

    private void activateFlag(Flag selected) {
        preloader.clear();
        bindFlag(selected);
    }

    private void bindFlag(Flag selected) {
        for (Flag flag : state.getFlags()) flag.setSelected(selected);
        host.renderFlagSelection(selected);
        host.renderEpisodes(selected.getEpisodes());
        host.renderQualityVisible(false);
    }

    public void selectEpisode(Episode item) {
        deferredCatalogueDetail = null;
        if (!state.hasFlags()) return;
        boolean explicit = !host.getVodPlayId().isEmpty();
        if (explicit) host.clearVodPlayId();
        if (preloader.seek(item)) return;
        saveCurrentHistory();
        Flag selected = state.getFlag();
        for (Flag flag : state.getFlags()) flag.toggle(flag == selected, item);
        historyPolicy.updateEpisode(state.getHistory(), selected, item, explicit);
        host.renderEpisodeSelection(item);
        playEpisode(item);
    }

    public void onPreloadError(VodPlayRequest request) {
        preloader.onError(request);
    }

    public void onPreloadTransition(VodPlayRequest request, long oldPositionMs, long oldDurationMs) {
        VodPlaybackState.PreloadEntry preload = state.getPreload();
        if (preload == null || preload.isPending() || preload.request() != request) return;
        Flag selected = state.findFlag(host.getVodKey(), request);
        Episode episode = state.findEpisode(host.getVodKey(), selected, request);
        if (episode == null) return;
        saveHistory(false, System.currentTimeMillis(), oldPositionMs, oldDurationMs);
        state.consumePreload(host.getVodKey(), selected, episode);
        for (Flag flag : state.getFlags()) flag.toggle(flag == selected, episode);
        historyPolicy.updateEpisode(state.getHistory(), selected, episode);
        host.renderEpisodeSelection(episode);
        applyPlaybackState(preload.result(), request, requestedStartPositionMs(preload.result(), request));
        renderPlaybackResult(preload.result(), episode);
        publishPlaybackMetadata(episode);
        preloader.update(preload.result());
        bindNativeSkip();
        DeferredCatalogueDetail deferred = deferredCatalogueDetail;
        if (deferred == null || deferred.request() != request || state.getPlayingRequest() != request) {
            deferredCatalogueDetail = null;
        } else {
            // The manager still has normal post-transition work to finish.
            // Replay on the next UI turn, and only if nothing replaced this token.
            com.fongmi.android.tv.App.post(() -> {
                if (deferredCatalogueDetail != deferred) return;
                deferredCatalogueDetail = null;
                if (state.getPlayingRequest() == request && !host.isHostFinishing())
                    onDetailResult(deferred.detail());
            });
        }
    }

    private void playEpisode(Episode item) {
        VodPlaybackState.PreloadEntry preload = preloader.consume(item);
        host.stopPlaybackForEpisodeTransition();
        if (preload == null) {
            requestSelectedEpisode();
            return;
        }
        applyPlaybackResult(preload.result(), preload.request());
    }

    public void selectQuality(Result result) {
        selectQuality(result, null);
    }

    private void selectQuality(Result result, @Nullable VodPlayRequest.YouTubeQuality youTubeQuality) {
        if (!state.hasEpisode()) return;
        if (redirectPush(result)) return;
        long position = host.getPlayerPosition();
        saveCurrentHistory();
        if (result.getYouTubeDirectQuality() == null) state.setQualityPosition(result.getUrl().getPosition());
        preloader.clear();
        host.stopPlaybackForRefresh();
        requestPlayer(state.getFlag(), state.getEpisode(), position, youTubeQuality);
    }

    @Nullable
    public Result getYouTubeVideoQualities() {
        Result result = state.getQuality();
        return state.hasEpisode() && state.getPlayingRequest() != null && isCurrentResult(result) && result.getYouTubeDirectQuality() != null && result.getUrl().isMulti() ? result : null;
    }

    public boolean selectYouTubeVideoQuality(Result result, int position) {
        if (result == null || getYouTubeVideoQualities() != result || position < 0 || position >= result.getUrl().getValues().size()) return false;
        String videoId = result.getYouTubeQualityVideoId();
        if (videoId == null) return false;
        if (position != result.getUrl().getPosition()) selectQuality(result, new VodPlayRequest.YouTubeQuality(videoId, position));
        return true;
    }

    private boolean hasQualityRow(Result result) {
        return result.getYouTubeDirectQuality() == null && result.getUrl().isMulti();
    }

    public void selectParse(Parse item) {
        VodConfig.get().setParse(item);
        refresh();
    }

    private void mergeFlags(List<Flag> items) {
        if (items.isEmpty()) return;
        if (state.hasFlags()) {
            Flag activated = state.getFlag();
            for (Flag item : items) mergeFlag(activated, item);
        } else {
            state.setFlags(items);
        }
        host.renderFlags(state.getFlags());
    }

    public void selectQuickSource(Vod item) {
        // The TV adapter binds a row object, not a site-independent item ID.
        // A click can already be queued when this list is replaced.
        if (!state.getSources().removeIf(row -> row == item)) return;
        host.renderSources(state.getSources());
        selectSource(item);
    }

    public void selectSource(Vod item) {
        switchSource(item, false);
    }

    void fallbackSource(Vod item) {
        switchSource(item, true);
    }

    private void switchSource(Vod item, boolean autoFallback) {
        state.setAutoFallback(autoFallback);
        saveCurrentHistory();
        preloader.clear();
        if (Util.isLeanback()) {
            // Wake and service callbacks may arrive before the replacement
            // detail. Never submit an old episode with the new site's key.
            state.clearSourceState();
            clearSkipState();
        } else state.clearPlayRequest();
        host.prepareSource(item);
        requestDetail();
    }

    public void search(String keyword) {
        fallbackPolicy.search(keyword, false);
    }

    public void manualSwitchSource() {
        fallbackPolicy.manualSwitchSource();
    }

    public boolean idleWithoutErrorFallback() {
        return state.getPendingRequest() == null && !host.isSiteChangeable() && !isResolvedPlayback();
    }

    public void playbackError(String msg) {
        Result quality = state.getQuality();
        boolean verification = quality.getSabr() != null && SabrSource.verificationError(host.getNativePlaybackError()) != null;
        if (verification && (state.getPendingRequest() != null || retryVerification(quality))) return;
        String direct = verification ? quality.getYouTubeDirectQuality() : null;
        preloader.clear();
        if (isResolvedPlayback()) cancelResolvedPlayback();
        if (direct != null) msg = ResUtil.getString(R.string.error_youtube_quality, msg, direct);
        host.resetPlaybackForError(msg, !verification);
        if (!verification) fallbackPolicy.playbackError();
    }

    private boolean retryVerification(Result quality) {
        VodPlayRequest request = state.getPlayingRequest();
        if (!isCurrentResult(quality) || request == null || !state.hasEpisode() || isResolvedPlayback()) return false;
        if (!verificationRetry.tryAcquire(request.getKey(), request.getId())) return false;
        History history = state.getHistory();
        long position = host.getPlayerPosition();
        if (position > 0 && history != null) history.setPosition(position);
        reloadPlayback();
        return true;
    }

    private boolean isResolvedPlayback() {
        History history = state.getHistory();
        return history != null && SourceUrl.isResolved(history.getEpisodeUrl());
    }

    private void cancelResolvedPlayback() {
        dataSource.cancelContent();
        state.clearPlayRequest();
        Source.get().exit();
    }

    public void playbackEnded() {
        nextEpisode(true);
    }

    private boolean isPlaybackResolutionFailed() {
        Result result = state.getQuality();
        return result.hasMsg() && result.getUrl().isEmpty();
    }

    public void replay() {
        verificationRetry.reset();
        History history = state.getHistory();
        if (history != null) history.setPosition(C.TIME_UNSET);
        if (isResolvedPlayback() || isPlaybackResolutionFailed() || host.isPlayerEmpty()) reloadForReplay();
        else host.replay(openingPositionMs());
    }

    public Object resolvedIdentity() {
        VodPlayRequest request = state.getPlayingRequest();
        if (request == null) request = state.getActiveRequest();
        return request == null ? null : new Identity(request.getKey(), request.getFlag(), request.getId(), request.getQualityPosition());
    }

    private record Identity(String key, String line, String item, int quality) {
        @Override public String toString() { return "PlaybackIdentity[private]"; }
    }

    public void refresh() {
        saveCurrentHistory();
        reloadPlayback();
    }

    private void reloadPlayback() {
        if (preparePlaybackReload()) requestSelectedEpisode();
    }

    private void reloadForReplay() {
        if (!preparePlaybackReload() || !restoreSelectedEpisode()) return;
        Flag flag = state.getFlag();
        Episode episode = state.getEpisode();
        VodPlayRequest request = state.createRequest(host.getVodKey(), flag, episode, C.TIME_UNSET);
        requestPlayer(flag, episode, request.asReplay());
    }

    private boolean preparePlaybackReload() {
        if (host.isHostFinishing()) return false;
        boolean ordinary = !isResolvedPlayback();
        VodPlayRequest active = state.getActiveRequest();
        preloader.clear();
        host.stopPlaybackForRefresh();
        if (host.isHostFinishing() || state.getActiveRequest() != active) return false;
        if (ordinary) {
            if (!restorePlaybackSelection(active) && active != null) {
                showMissingEpisode(state.getHistory(), R.string.error_episode_missing);
                return false;
            }
        } else restorePlaybackSelection(state.getPlayingRequest());
        return true;
    }

    public void onPlaybackServiceReady() {
        MediaMetadata metadata = state.getPlaybackMetadata();
        if (metadata != null) host.renderPlaybackMetadata(metadata);
        VodPlayRequest request = state.getPlayingRequest();
        if (request == null) return;
        if (host.hasPlaybackSession()) {
            if (state.getPreload() == null) preloader.update(state.getQuality());
            return;
        }
        restorePlaybackSelection(request);
        requestSelectedEpisode();
    }

    private void requestSelectedEpisode() {
        if (restoreSelectedEpisode()) requestPlayer(state.getFlag(), state.getEpisode(), C.TIME_UNSET, null);
    }

    private boolean restoreSelectedEpisode() {
        History history = state.getHistory();
        if (state.hasFlags() && history != null && SourceUrl.isResolved(history.getEpisodeUrl())) return selectSavedEpisodeForPlayback(history);
        return state.hasEpisode();
    }

    public void nextEpisode(boolean notify) {
        boolean reversed = state.getHistory() != null && state.getHistory().isRevPlay();
        moveEpisode(reversed ? -1 : 1, notify, reversed);
    }

    public void prevEpisode(boolean notify) {
        boolean reversed = state.getHistory() != null && state.getHistory().isRevPlay();
        moveEpisode(reversed ? 1 : -1, notify, reversed);
    }

    private void moveEpisode(int offset, boolean notify, boolean reversed) {
        VodPlayRequest active = state.getActiveRequest();
        if (active != null) {
            // The highlighted line can be browsing-only: an unmatched line
            // does not replace the currently playing or requested episode.
            Flag owner = state.findFlag(host.getVodKey(), active);
            Episode current = state.findEpisode(host.getVodKey(), owner, active);
            if (current == null) return;
            List<Episode> episodes = owner.getEpisodes();
            int next = episodes.indexOf(current) + offset;
            if (next >= 0 && next < episodes.size()) {
                if ((owner != state.getFlag() || !current.isSelected()) && !restorePlaybackSelection(active)) return;
                selectEpisode(episodes.get(next));
                return;
            }
        } else {
            if (!state.hasEpisode()) return;
            Episode item = state.getRelativeEpisode(offset);
            if (!item.isSelected()) {
                selectEpisode(item);
                return;
            }
        }
        if (notify && offset > 0) host.showNoNext(reversed);
        else if (notify) host.showNoPrev(reversed);
    }

    public void reverseEpisode(boolean scroll) {
        if (!state.hasFlags()) return;
        for (Flag flag : state.getFlags()) reverseEpisodes(flag);
        host.renderReverseEpisodes(state.getFlag().getEpisodes(), scroll);
        if (state.getPlayingRequest() != null) preloader.update(state.getQuality());
    }

    private void reverseEpisodes(Flag flag) {
        List<Episode> episodes = flag.getEpisodes();
        int position = flag.getPosition();
        Collections.reverse(episodes);
        if (position >= 0 && position < episodes.size()) flag.setPosition(episodes.size() - position - 1);
    }

    private void saveCurrentHistory() {
        if (state.getPlayingRequest() == null || !host.canTrackPlaybackProgress()) historyPolicy.save(currentHistory());
        else saveHistory(false, System.currentTimeMillis(), host.getPlayerPosition(), host.getPlayerDuration());
    }

    public void saveHistory(boolean exit, long time, long position, long duration) {
        History history = exit ? historyForExit() : currentHistory();
        if (host.isLivePlayback()) historyPolicy.saveVisit(history, exit, time);
        else if (host.isIsoNavigationPlayback()) historyPolicy.saveDiscVisit(history, exit, time);
        else historyPolicy.saveProgress(history, exit, time, position, duration);
    }

    public void onPlayingChanged(boolean playing) {
        preloader.onPlayingChanged(playing);
    }

    public void onPlaybackSeek() {
        preloader.onPlayingChanged(host.isPlayerPlaying());
    }

    public void onPositionDiscontinuity(Player.PositionInfo oldPosition, Player.PositionInfo newPosition, int reason) {
        if (oldPosition.mediaItemIndex != newPosition.mediaItemIndex) return;
        if (reason == Player.DISCONTINUITY_REASON_SEEK || reason == Player.DISCONTINUITY_REASON_SEEK_ADJUSTMENT) onPlaybackSeek();
        else if (reason == Player.DISCONTINUITY_REASON_AUTO_TRANSITION) applyRepeatOpening(oldPosition, newPosition);
    }

    private void applyRepeatOpening(Player.PositionInfo oldPosition, Player.PositionInfo newPosition) {
        if (state.getPlayingRequest() == null || oldPosition.adGroupIndex != C.INDEX_UNSET || newPosition.adGroupIndex != C.INDEX_UNSET) return;
        History history = currentHistory();
        long opening = history == null ? 0 : history.getOpening();
        if (opening <= 0 || opening <= newPosition.positionMs || opening >= oldPosition.positionMs) return;
        Player player = getRepeatingPlayer();
        int index = newPosition.mediaItemIndex;
        if (player != null && player.getCurrentMediaItemIndex() == index && player.isCommandAvailable(Player.COMMAND_SEEK_TO_MEDIA_ITEM) && player.getCurrentPosition() < opening) player.seekTo(index, opening);
    }

    @Nullable
    private Player getRepeatingPlayer() {
        Player player = host.getNativeSkipPlayer();
        return player != null && player.getRepeatMode() == Player.REPEAT_MODE_ONE ? player : null;
    }

    public void bindNativeSkip() {
        VodPlayRequest request = state.getPlayingRequest();
        Player source = request == null ? null : host.getNativeSkipPlayer();
        if (isObservingNativeSkip(source)) return;
        releaseNativeSkip();
        if (source == null) return;
        List<Region<SkipSegment>> regions = getNativeSkipRegions();
        if (!regions.isEmpty()) nativeSkipObserver = new PlaybackRegionObserver<>(source, Clock.DEFAULT, regions, segment -> onNativeSkip(source, request, segment));
    }

    private boolean isObservingNativeSkip(Player player) {
        return nativeSkipObserver != null && nativeSkipObserver.isObserving(player);
    }

    private List<Region<SkipSegment>> getNativeSkipRegions() {
        List<Region<SkipSegment>> regions = new ArrayList<>();
        History history = currentHistory();
        for (SkipSegment segment : state.getQuality().getSkipSegments()) {
            if (!VodSkipPolicy.isEnabled(history, segment)) continue;
            long end = segment.isToEnd() ? C.TIME_UNSET : segment.getEnd();
            regions.add(new Region<>(segment.getStart(), end, segment));
        }
        return regions;
    }

    private boolean onNativeSkip(Player source, VodPlayRequest request, SkipSegment segment) {
        if (state.getPlayingRequest() != request || source != host.getNativeSkipPlayer()) return false;
        History history = currentHistory();
        long duration = host.getPlayerDuration();
        if (isFixedEndingReached(history, source.getCurrentPosition(), duration)) return false;
        if (segment.isToEnd()) return skipToEnd(history, duration, segment.getStart());
        host.seekPlayback(segment.getEnd());
        return true;
    }

    public void onTimeChanged(long time, long position, long duration) {
        VodPlayRequest request = state.getPlayingRequest();
        if (request == null) return;
        preloader.onTimeChanged();
        if (state.getPlayingRequest() != request) return;
        History history = currentHistory();
        historyPolicy.updateProgress(history, time, position, duration);
        if (isFixedEndingReached(history, position, duration)) {
            skipUnmanagedEnding(history, duration, request);
            return;
        }
        manualEndingTriggered = false;
        if (!isObservingNativeSkip(host.getNativeSkipPlayer())) skipSegment(history, position, duration, request);
    }

    private static boolean isFixedEndingReached(History history, long position, long duration) {
        long ending = history == null ? 0 : history.getEnding();
        return ending > 0 && ending < duration && position >= duration - ending;
    }

    private void skipUnmanagedEnding(History history, long duration, VodPlayRequest request) {
        if (host.isPlaybackEndingManaged() || manualEndingTriggered) return;
        boolean triggered = skipToEnd(history, duration, duration - (history == null ? 0 : history.getEnding()));
        if (state.getPlayingRequest() == request) manualEndingTriggered = triggered;
    }

    private void skipSegment(History history, long position, long duration, VodPlayRequest request) {
        SkipSegment segment = VodSkipPolicy.activeSegment(history, state.getQuality(), position);
        if (segment == null) {
            activeSkip = null;
            return;
        }
        if (segment == activeSkip) return;
        if (!segment.isToEnd()) {
            activeSkip = segment;
            host.seekPlayback(segment.getEnd());
            return;
        }
        if (skipToEnd(history, duration, segment.getStart()) && state.getPlayingRequest() == request) activeSkip = segment;
    }

    private boolean skipToEnd(History history, long duration, long endingStart) {
        if (!state.hasEpisode()) return false;
        if (host.isRepeatingEpisode()) {
            long opening = openingPositionMs();
            // Let native repeat finish this episode if restarting would land inside its ending.
            if (opening >= endingStart || (duration > 0 && opening >= duration)) return false;
            return host.seekWithinRepeatingEpisode(opening);
        }
        boolean reversed = history != null && history.isRevPlay();
        if (getRepeatingPlayer() == null && !state.getRelativeEpisode(reversed ? -1 : 1).isSelected()) {
            nextEpisode(false);
            return true;
        }
        if (duration <= 0) return false;
        host.seekPlayback(duration);
        return true;
    }

    public long startPositionMs() {
        History history = state.getHistory();
        return VodSkipPolicy.startPositionMs(history, state.getQuality(), history == null ? C.TIME_UNSET : history.getPosition());
    }

    public long openingPositionMs() {
        return Math.max(0, VodSkipPolicy.openingPositionMs(state.getHistory(), state.getQuality()));
    }

    private History currentHistory() {
        History history = state.getHistory();
        if (history != null) lastHistory = history;
        return history;
    }

    private History historyForExit() {
        History history = currentHistory();
        return history == null ? lastHistory : history;
    }

    public void onPreloadResult(PlaybackResult<VodPlayRequest> preload) {
        preloader.onResult(preload);
    }

    public void setOpening(long opening) {
        if (state.getHistory() != null) state.getHistory().setOpening(opening);
        activeSkip = null;
        preloader.onOpeningChanged();
        releaseNativeSkip();
        bindNativeSkip();
    }

    public void setEnding(long ending) {
        if (state.getHistory() != null) state.getHistory().setEnding(ending);
        clearSkipState();
        host.setPlaybackEnding(ending);
        bindNativeSkip();
    }

    public void setScale(int scale) {
        if (state.getHistory() != null) state.getHistory().setScale(scale);
    }

    public void setSpeed(float speed) {
        History history = state.getHistory();
        if (history == null || !host.getHistoryKey().equals(history.getKey()) || history.getSpeed() == speed) return;
        history.setSpeed(speed);
        historyPolicy.saveCurrent(history);
    }

    public void setRevSort(boolean revSort) {
        if (state.getHistory() != null) state.getHistory().setRevSort(revSort);
    }

    public void setRevPlay(boolean revPlay) {
        if (state.getHistory() != null) state.getHistory().setRevPlay(revPlay);
        if (state.getPlayingRequest() != null) preloader.update(state.getQuality());
    }

    private void detailEmpty(boolean shouldFinish) {
        if (!host.getVodPlayId().isEmpty()) {
            showMissingEpisode(state.getHistory(), R.string.error_episode_not_found);
            return;
        }
        if (shouldFinish || host.isFromCollect()) {
            host.finishVod();
            return;
        }
        String name = host.getVodName();
        if (name.isEmpty()) {
            host.renderEmptyDetail();
        } else {
            host.renderFallbackName(name);
            host.onDetailFallbackScheduled();
            fallbackPolicy.emptyDetail();
        }
    }

    private void detailLoaded(Vod item) {
        VodPlayRequest activeRequest = state.getActiveRequest();
        boolean continuing = activeRequest != null && state.getPlayingRequest() == activeRequest;
        if (continuing) preloader.clear();
        History history = applyDetail(item);
        if (state.hasFlags()) restoreDetail(activeRequest, history);
        else if (!host.getVodPlayId().isEmpty()) showMissingEpisode(history, R.string.error_episode_not_found);
        else fallbackPolicy.emptyFlag();
        // reverseEpisode already rebuilds the queue for reverse display.
        // Otherwise restart only for the exact still-selected playing item.
        if (continuing && !history.isRevSort() && state.getPlayingRequest() == activeRequest
                && !host.isHostFinishing() && host.hasPlaybackSession() && state.hasEpisode()
                && activeRequest.matches(host.getVodKey(), state.getFlag(), state.getEpisode()))
            preloader.update(state.getQuality());
    }

    private History applyDetail(Vod item) {
        item.checkPic(host.getVodPic());
        item.checkName(host.getVodName());
        List<Flag> flags = item.getFlags();
        if (host.getVodPlayId().isEmpty()) for (Flag flag : flags) restoreExpandedEpisodes(flag);
        state.setFlags(flags);
        History history = findHistory(item);
        state.setHistory(history);
        restoreSavedEpisode(history);
        lastHistory = history;
        host.renderDetail(item, history);
        host.renderFlags(flags);
        host.renderHistory(history);
        host.onDetailFallbackCancelled();
        return history;
    }

    private History findHistory(Vod item) {
        String key = host.getHistoryKey();
        History history = host.takeCastHistory();
        History current = state.getHistory();
        if (history == null && current != null && key.equals(current.getKey())) history = current;
        String mark = host.getVodPlayId().isEmpty() ? host.getVodMark() : "";
        return historyPolicy.findOrCreate(key, mark, item, history);
    }

    private void restoreExpandedEpisodes(Flag flag) {
        Flag previous = findFlag(flag);
        if (previous == null || previous == flag) return;
        VodEpisodeExpansion.restore(flag, previous, state.getHistory() != null && state.getHistory().isRevSort());
    }

    private void restoreSavedEpisode(History history) {
        if (!host.getVodPlayId().isEmpty() || !host.getVodMark().isEmpty()) return;
        Flag flag = state.getFlags().stream().filter(item -> item.getFlag().equals(history.getVodFlag())).findFirst().orElse(null);
        if (flag != null) VodEpisodeExpansion.restoreSaved(flag, history);
    }

    private void restoreDetail(VodPlayRequest activeRequest, History history) {
        if (!host.getVodPlayId().isEmpty()) requestPlayId(history);
        else if (restorePlaybackSelection(activeRequest)) publishPlaybackMetadata(state.getEpisode());
        else restoreHistorySelection(history);
        if (history.isRevSort()) reverseEpisode(true);
        if (state.getPlayingRequest() != null && !host.hasPlaybackSession()) requestSelectedEpisode();
    }

    private void restoreHistorySelection(History history) {
        Flag flag = findFlag(history.getFlag());
        if (host.getVodMark().isEmpty() && SourceUrl.isResolved(history.getEpisodeUrl()) && (flag == null || !flag.isBlockedByMissingNewPipe())) {
            if (selectSavedEpisodeForPlayback(history)) requestPlayer(state.getFlag(), state.getEpisode(), C.TIME_UNSET, null);
            return;
        }
        if (flag == null) flag = state.getFlags().get(0);
        if (flag.isBlockedByMissingNewPipe()) {
            Flag available = getAvailableFlag(flag);
            if (available != null) resumeAvailableFlag(available, history);
        } else {
            activateFlag(flag);
            seamless(flag);
        }
    }

    private void resumeAvailableFlag(Flag flag, History history) {
        Episode episode = findHistoryEpisode(flag, history);
        activateFlag(flag);
        selectEpisode(episode == null ? flag.getEpisodes().get(0) : episode);
    }

    private boolean selectSavedEpisodeForPlayback(History history) {
        VodPlayRequest request = VodPlayRequest.create(host.getVodKey(), history.getFlag(), history.getEpisode());
        if (restorePlaybackSelection(request)) return true;
        showMissingEpisode(history, R.string.error_episode_missing);
        return false;
    }

    private void requestPlayId(History history) {
        String value = host.getVodPlayId();
        Flag preferred = resolveFlag(history.getFlag());
        if (requestPlayId(preferred, value, true)) return;
        if (requestPlayId(preferred, Trans.s2t(value), false)) return;
        showMissingEpisode(history, R.string.error_episode_not_found);
    }

    private boolean requestPlayId(Flag preferred, String value, boolean matchId) {
        if (selectPlayId(preferred, value, matchId)) return true;
        for (Flag flag : state.getFlags()) if (flag != preferred && selectPlayId(flag, value, matchId)) return true;
        return false;
    }

    private boolean selectPlayId(Flag flag, String value, boolean matchId) {
        Episode episode = matchId ? flag.getEpisodes().stream().filter(item -> item.getUrl().equals(value)).findFirst().orElse(null) : flag.findByName(value);
        if (episode == null) return false;
        bindFlag(flag);
        selectEpisode(episode);
        return true;
    }

    private void showMissingEpisode(History history, int message) {
        if (history != null && state.hasFlags()) {
            Flag flag = getAvailableFlag(resolveFlag(history.getFlag()));
            if (flag != null) bindFlag(flag);
        }
        preloader.clear();
        cancelResolvedPlayback();
        host.resetPlaybackForError(ResUtil.getString(message), true);
    }

    private boolean restorePlaybackSelection(VodPlayRequest request) {
        Flag flag = state.findFlag(host.getVodKey(), request);
        Episode episode = state.findEpisode(host.getVodKey(), flag, request);
        if (flag == null || episode == null) return false;
        for (Flag item : state.getFlags()) item.setSelected(flag);
        for (Flag item : state.getFlags()) item.toggle(item == flag, episode);
        historyPolicy.updateEpisode(state.getHistory(), flag, episode);
        host.renderFlagSelection(flag);
        host.renderEpisodes(flag.getEpisodes());
        host.renderEpisodeSelection(episode);
        host.renderQualityVisible(hasQualityRow(state.getQuality()));
        return true;
    }

    private void requestPlayer(Flag flag, Episode episode, long startPositionMs, @Nullable VodPlayRequest.YouTubeQuality youTubeQuality) {
        VodPlayRequest request = state.createRequest(host.getVodKey(), flag, episode, startPositionMs);
        requestPlayer(flag, episode, youTubeQuality == null ? request : request.withYouTubeQuality(youTubeQuality));
    }

    private void requestPlayer(Flag flag, Episode episode, VodPlayRequest request) {
        deferredCatalogueDetail = null;
        clearSkipState();
        historyPolicy.updateEpisode(state.getHistory(), flag, episode);
        state.setPendingRequest(request);
        publishPlaybackMetadata(episode);
        dataSource.playerContent(request);
        host.onPlaybackRequested();
    }

    private Episode findEpisode(VodPlayRequest request) {
        return state.findEpisode(host.getVodKey(), request);
    }

    private MediaMetadata publishPlaybackMetadata(Episode episode) {
        History history = state.getHistory();
        Result result = state.getPlayingRequest() == null ? null : state.getQuality();
        Flag flag = state.getFlag();
        VodPlaybackInfo.update(history, flag, episode);
        MediaMetadata metadata = VodPlaybackMedia.metadata(history, flag, episode, result);
        state.setPlaybackMetadata(metadata);
        host.renderPlaybackMetadata(metadata);
        return metadata;
    }

    private void seamless(Flag flag) {
        History history = state.getHistory();
        Episode episode = findHistoryEpisode(flag, history);
        host.renderQualityVisible(episode != null && episode.isSelected() && hasQualityRow(state.getQuality()));
        if (episode == null || episode.isSelected()) return;
        String savedId = history.getEpisodeUrl();
        // Preserve the old label as evidence when choosing a replacement ID on the same line.
        if (!host.getVodMark().isEmpty() || !flag.getFlag().equals(history.getVodFlag()) || savedId.isEmpty() || SourceUrl.isResolved(savedId)) {
            history.setVodRemarks(episode.getName());
        }
        selectEpisode(episode);
    }

    private Episode findHistoryEpisode(Flag flag, History history) {
        if (history == null) return null;
        boolean strict = host.getVodMark().isEmpty();
        String savedId = history.getEpisodeUrl();
        if (strict && flag.getFlag().equals(history.getVodFlag()) && !savedId.isEmpty()) {
            // Opaque IDs distinguish same-title rows, unless a provider reuses the ID under several names.
            if (SourceUrl.isResolved(savedId)) return flag.getEpisodes().stream().filter(episode -> episode.getUrl().equals(savedId)).findFirst().orElse(null);
            Episode exact = null;
            int matches = 0;
            for (Episode row : flag.getEpisodes()) {
                if (!savedId.equals(row.getUrl())) continue;
                if (row.getName().equals(history.getVodRemarks())) return row;
                exact = row;
                matches++;
            }
            if (matches == 1) return exact;
        }
        return flag.find(history.getVodRemarks(), strict);
    }

    private void mergeFlag(Flag activated, Flag item) {
        Flag target = findFlag(item);
        boolean reversed = state.getHistory() != null && state.getHistory().isRevSort();
        if (target == null) {
            if (reversed) reverseEpisodes(item);
            state.getFlags().add(item);
        } else {
            restoreExpandedEpisodes(item);
            target.mergeEpisodes(item.getEpisodes(), reversed);
            if (target.equals(activated)) host.renderEpisodes(target.getEpisodes());
        }
    }

    private Flag resolveFlag(Flag item) {
        Flag flag = findFlag(item);
        return flag == null ? state.getFlags().get(0) : flag;
    }

    @Nullable
    private Flag getAvailableFlag(Flag flag) {
        return flag.isBlockedByMissingNewPipe() ? Flag.firstWithEpisodes(state.getFlags()) : flag;
    }

    private Flag findFlag(Flag item) {
        if (item != null) for (Flag flag : state.getFlags()) if (flag.equals(item)) return flag;
        return null;
    }

    private boolean cannotApply(PlaybackResult<VodPlayRequest> playback) {
        VodPlayRequest pending = state.getPendingRequest();
        VodPlayRequest request = playback.request();
        if (host.isHostFinishing() || pending == null || request == null) return true;
        return pending != request || !request.accepts(playback.result());
    }
}
