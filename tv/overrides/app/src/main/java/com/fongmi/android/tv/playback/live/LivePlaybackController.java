package com.fongmi.android.tv.playback.live;

import android.text.TextUtils;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaMetadata;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.playback.PlaybackResult;
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.setting.LiveSetting;
import com.fongmi.android.tv.utils.ResUtil;

public class LivePlaybackController {

    private final LivePlaybackHost host;
    private final LiveDataSource dataSource;
    private final LivePlaybackState state;

    public LivePlaybackController(LivePlaybackHost host, LiveDataSource dataSource, LivePlaybackState state) {
        this.host = host;
        this.dataSource = dataSource;
        this.state = state;
    }

    public void reset() {
        dataSource.cancelUrl();
        state.reset();
    }

    public void selectGroup(Group group) {
        state.setGroup(group);
        host.renderGroupSelection(group);
        host.renderGroupChannels(group);
    }

    public void selectChannel(Channel channel) {
        if (channel == null) return;
        LivePlayRequest activeRequest = state.getActiveRequest();
        boolean restore = activeRequest != null && activeRequest.matches(channel);
        state.setChannel(channel);
        host.renderChannelSelection(channel);
        if (restore) restorePlaybackIfNeeded();
        else requestLive(false);
    }

    public boolean selectEpg(EpgData data) {
        return selectEpg(data, C.TIME_UNSET);
    }

    public boolean selectEpg(EpgData data, long startPositionMs) {
        return selectEpg(data, startPositionMs, data != null && data.isSelected());
    }

    private boolean selectEpg(EpgData data, long startPositionMs, boolean sameAiring) {
        Channel channel = state.getChannel();
        if (channel == null || data == null || !data.isValidRange()) return false;
        LivePlayRequest active = state.getActiveRequest();
        if (shouldResumeLive(channel, data, active)) {
            if (active.isCatchup() && !requestLive(false)) return false;
            host.renderEpgSelection(data);
            host.hideProgramGuide();
            return true;
        }
        if (!sameAiring) {
            if (!channel.hasCatchup() && !channel.isRtsp()) return false;
            host.renderEpgSelection(data);
            startPositionMs = C.TIME_UNSET;
        }
        return requestPlayback(LivePlayRequest.catchup(channel, data, startPositionMs), false, false);
    }

    private boolean shouldResumeLive(Channel channel, EpgData data, @Nullable LivePlayRequest active) {
        return data.isInRange() && active != null && active.matches(channel) && (active.isCatchup() || active == state.getPendingRequest());
    }

    public void onPlaybackResult(PlaybackResult<LivePlayRequest> playback) {
        if (playback == null || cannotApply(playback)) return;
        applyPlaybackResult(playback.result(), playback.request());
    }

    private void applyPlaybackResult(Result result, LivePlayRequest request) {
        String realUrl = result.getRealUrl();
        if (result.hasMsg() || TextUtils.isEmpty(realUrl)) failPlayback(result.getMsg());
        else if (Source.isPush(result.getUrl().v())) redirectPush(result.getUrl().v());
        else startResolvedPlayback(result, request, realUrl);
    }

    public void redirectPush(String url) {
        String target = url.substring("push://".length());
        dataSource.cancelUrl();
        state.clearPlayback();
        host.stopPlaybackForRefresh();
        if (target.isEmpty()) playbackError(ResUtil.getString(R.string.error_play_url));
        else host.openPush(target);
    }

    private void startResolvedPlayback(Result result, LivePlayRequest request, String realUrl) {
        long position = result.hasPosition() ? result.getPosition() : request.getPosition();
        state.setPlayingRequest(request, realUrl);
        host.startPlayback(result, position, publishPlaybackMetadata(getEpgData(request)));
    }

    private void failPlayback(String msg) {
        state.clearPlayback();
        host.stopPlaybackForRefresh();
        playbackError(msg);
    }

    public boolean hasPlaybackSelection() {
        return state.getChannel() != null || state.getActiveRequest() != null;
    }

    public boolean idleWithoutErrorFallback() {
        Channel channel = state.getChannel();
        return state.getPendingRequest() == null && channel != null && (!LiveSetting.isChange() || channel.isLast());
    }

    public void playbackError(String msg) {
        if (state.getPendingRequest() != null) return;
        host.resetPlaybackForError(msg);
        fallbackAfterError();
    }

    public void playbackEnded() {
        // The outgoing player can still end after URL resolution but before
        // the new player attaches. It must not advance the new selection.
        if (state.getPendingRequest() != null || state.isAwaitingPlayer()) return;
        if (host.isPlayerLive()) playNextProgram();
        else nextChannel();
    }

    /** Leanback guide refreshes mark the current time even during catch-up. */
    public void restoreCatchupSelection(Channel channel) {
        if (channel == null || state.getChannel() != channel) return;
        LivePlayRequest active = state.getActiveRequest();
        if (active == null || !active.isCatchup() || active.getChannel() != channel || !active.matches(channel)) return;
        host.renderEpgSelection(active.getCatchupData());
    }

    /** A resolved URL may still be waiting for the TV media client to attach. */
    public void deferPlaybackInstall(boolean waiting) {
        state.setAwaitingPlayer(waiting);
    }

    public boolean canResumePosition() {
        return state.getPendingRequest() == null && !state.isAwaitingPlayer();
    }

    public void selectGuideItem(Channel channel, EpgData item, long position) {
        if (channel == null || item == null || state.getChannel() != channel) return;
        EpgData liveAiring;
        synchronized (channel) {
            Epg guide = channel.getGuide(host.getZoneId());
            // The earlier row click may be delivered after a day/provider refresh.
            if (item.isFuture() || guide.getList().stream().noneMatch(row -> row == item)) return;
            int current = guide.getInRange();
            liveAiring = current >= 0 && current < guide.getList().size() ? guide.getList().get(current) : null;
        }
        LivePlayRequest pending = state.getActiveRequest();
        boolean replay = pending != null && pending.isCatchup()
                && pending.getChannel() == channel && pending.matches(channel);
        EpgData active = replay ? pending.getCatchupData() : liveAiring;
        boolean sameAiring = active != null && (replay ? active.sameAiring(item) : active == item);
        // Restore the actual active airing before deciding whether this click
        // can reuse its playback position, even after a quiet time boundary.
        if (replay) restoreCatchupSelection(channel);
        else if (active == null || !active.isSelected() || item.isSelected() != sameAiring) {
            host.renderEpgSelection(active == null ? new EpgData() : active);
        }
        if (pending != null && !canResumePosition()) {
            // The previous player can still report a position through extraction and install.
            position = pending.isCatchup() && pending.getChannel() == channel && pending.matches(channel)
                    ? pending.getPosition() : C.TIME_UNSET;
        }
        selectEpg(item, position, sameAiring);
    }

    public void onEpgChanged(@Nullable EpgData data) {
        if (state.getChannel() != null && state.getPendingRequest() == null) publishPlaybackMetadata(data);
    }

    @Nullable
    public EpgData getGuideSelection(@Nullable EpgData current) {
        LivePlayRequest request = state.getActiveRequest();
        return request != null && request.isCatchup() && request.matches(state.getChannel()) ? request.getCatchupData() : current;
    }

    public void refresh() {
        refresh(false);
    }

    public boolean refreshAfterError() {
        return state.getPendingRequest() != null || refresh(true);
    }

    private boolean refresh(boolean retry) {
        Channel channel = state.getChannel();
        if (channel == null) return false;
        LivePlayRequest request = state.getActiveRequest();
        if (request != null && request.isCatchup() && request.getCatchupData().isValidRange() && request.matches(channel)) {
            long position = host.getPlayerPosition();
            long startPositionMs = host.hasPlaybackSession() && position != C.TIME_UNSET ? position : request.getPosition();
            return requestPlayback(LivePlayRequest.catchup(channel, request.getCatchupData(), startPositionMs), true, retry);
        }
        return requestLive(retry);
    }

    public void onPlaybackServiceReady() {
        if (!state.isAwaitingPlayer()) host.restorePlaybackKey(state.getPlaybackKey());
        syncPlaybackMetadata();
        if (restorePlaybackIfNeeded()) return;
        LivePlayRequest request = state.getActiveRequest();
        if (state.getChannel() == null) return;
        if (request == null || !request.matches(state.getChannel())) {
            requestLive(false);
        } else if (state.getPendingRequest() != null && !dataSource.ownsPendingUrl(request)) {
            // The ViewModel survived, but the old screen retired its extraction.
            // Re-admit this selection just once, keeping the requested replay offset.
            if (request.isCatchup()) requestCatchup(request.getCatchupData(), request.getPosition());
            else requestLive(false);
        }
    }

    private void syncPlaybackMetadata() {
        MediaMetadata metadata = state.getPlaybackMetadata();
        if (metadata != null) host.renderPlaybackMetadata(metadata);
    }

    private boolean restorePlaybackIfNeeded() {
        if (state.getPendingRequest() != null) return false;
        LivePlayRequest request = state.getPlayingRequest();
        if (request == null || !request.matches(state.getChannel()) || host.hasPlaybackSession()) return false;
        if (state.isAwaitingPlayer() && dataSource.ownsPendingUrl(request)) return false;
        refresh();
        return true;
    }

    public boolean isResolvedCatchup() {
        // The Live menu toggles the selection that refresh() will request,
        // even while its URL is pending and the previous player is visible.
        LivePlayRequest request = state.getActiveRequest();
        return request != null && request.isCatchup() && request.matches(state.getChannel());
    }

    public void prevChannel() {
        moveChannel(-1);
    }

    public void nextChannel() {
        moveChannel(1);
    }

    public void prevLine() {
        switchLine(false, true);
    }

    public void nextLine(boolean show) {
        switchLine(true, show);
    }

    private void switchLine(boolean next, boolean show) {
        Channel channel = state.getChannel();
        if (channel == null || channel.isOnly()) return;
        channel.switchLine(next);
        host.renderLineSelection(channel, show);
        requestLive(false);
    }

    private void moveChannel(int delta) {
        Group group = state.getGroup();
        if (group == null) return;
        int count = host.getGroupCount();
        int groupIndex = host.getGroupPosition();
        // The displayed selection may lag or a catalog may have been replaced.
        if (groupIndex < 0 || groupIndex >= count || host.getGroup(groupIndex) != group) {
            groupIndex = 0;
            while (groupIndex < count && host.getGroup(groupIndex) != group) groupIndex++;
            if (groupIndex == count) return;
        }
        int size = group.getChannel().size();
        int position = group.getPosition();
        if (size == 0) {
            // Deleting the last favourite does not stop its current stream.
            // With Across enabled the next/previous channel can leave the empty section.
            if (!LiveSetting.isAcross() || !moveGroup(delta, groupIndex)) return;
        } else if (position < 0 || position >= size) {
            group.setPosition(delta > 0 ? 0 : size - 1);
        } else {
            int next = position + delta;
            if (next >= 0 && next < size) group.setPosition(next);
            else if (!LiveSetting.isAcross() || !moveGroup(delta, groupIndex)) {
                group.setPosition(delta > 0 ? 0 : size - 1);
            }
        }
        group = state.getGroup();
        if (group != null && group.getPosition() >= 0 && group.getPosition() < group.getChannel().size()) {
            selectChannel(group.current());
        }
    }

    private boolean moveGroup(int delta, int position) {
        int count = host.getGroupCount();
        Group current = state.getGroup();
        for (int i = 0; i < count; i++) {
            position = wrap(position + delta, count);
            Group target = host.getGroup(position);
            if (target.skip() || target.isEmpty()) continue;
            target.setPosition(delta > 0 ? 0 : target.getChannel().size() - 1);
            if (target == current) return true;
            state.setGroup(target);
            host.renderGroupSelection(target);
            host.renderGroupChannels(target);
            return true;
        }
        return false;
    }

    private int wrap(int position, int size) {
        return ((position % size) + size) % size;
    }

    private void fallbackAfterError() {
        Channel channel = state.getChannel();
        if (!LiveSetting.isChange() || channel == null || channel.isLast()) return;
        nextLine(true);
    }

    private void playNextProgram() {
        Channel channel = state.getChannel();
        if (channel == null) return;
        EpgData data = getNextEpgData(channel);
        if (data != null && selectEpg(data)) return;
        data = getCurrentEpgData(channel);
        if (data != null) host.renderEpgSelection(data);
        // The live player ended with no eligible next programme. A refresh
        // would re-submit the just-finished replay and its terminal offset.
        requestLive(false);
    }

    private boolean requestCatchup(EpgData data, long position) {
        Channel channel = state.getChannel();
        if (channel == null || data == null || !data.isValidRange()) return false;
        return requestPlayback(LivePlayRequest.catchup(channel, data, position), false, false);
    }

    private boolean requestLive(boolean retry) {
        Channel channel = state.getChannel();
        if (channel == null) return false;
        LiveConfig.get().setKeep(channel);
        return requestPlayback(LivePlayRequest.live(channel, C.TIME_UNSET), true, retry);
    }

    private boolean requestPlayback(LivePlayRequest request, boolean showProgress, boolean retry) {
        if (!host.isPlaybackServiceReady()) return false;
        state.setPendingRequest(request);
        host.preparePlaybackForRefresh(retry);
        if (request.isCatchup()) host.hideProgramGuide();
        if (showProgress) host.showProgress();
        dataSource.getUrl(request);
        return true;
    }

    private EpgData getEpgData(LivePlayRequest request) {
        return request.isCatchup() ? request.getCatchupData() : getCurrentEpgData(request.getChannel());
    }

    @Nullable
    private EpgData getNextEpgData(Channel channel) {
        if (channel == null) return null;
        var zone = host.getZoneId();
        // Hold the same monitor as the XMLTV and JSON publishers while
        // choosing a row. getData() also walks adjacent days at midnight.
        synchronized (channel) {
            Epg epg = channel.getGuide(zone);
            int current = epg.getInRange();
            int selected = epg.getSelected();
            LivePlayRequest active = state.getPlayingRequest();
            if (active == null || !active.isCatchup()) return null;
            {
                // Publishing a new guide also recomputes the live highlight. Its UI
                // callback may not have restored the replay row when playback ends.
                if (active.getChannel() != channel || !active.matches(channel)) return null;
                selected = -1;
                for (int i = 0; i < epg.getList().size(); i++) {
                    if (!active.getCatchupData().sameAiring(epg.getList().get(i))) continue;
                    selected = i;
                    break;
                }
            }
            int position = selected + 1;
            return position <= current && position > 0 && position < epg.getList().size() ? epg.getList().get(position) : null;
        }
    }

    @Nullable
    private EpgData getCurrentEpgData(Channel channel) {
        if (channel == null) return null;
        synchronized (channel) {
            return channel.getData(host.getZoneId()).getCurrent();
        }
    }

    private MediaMetadata publishPlaybackMetadata(@Nullable EpgData liveData) {
        LivePlayRequest request = state.getActiveRequest();
        boolean catchup = request != null && request.isCatchup();
        Channel channel = request == null ? state.getChannel() : request.getChannel();
        EpgData data = catchup ? request.getCatchupData() : liveData;
        int mediaType = catchup ? MediaMetadata.MEDIA_TYPE_VIDEO : MediaMetadata.MEDIA_TYPE_TV_CHANNEL;
        MediaMetadata metadata = buildPlaybackMetadata(channel, data).buildUpon().setMediaType(mediaType).build();
        state.setPlaybackMetadata(metadata);
        host.renderPlaybackMetadata(metadata);
        return metadata;
    }

    private MediaMetadata buildPlaybackMetadata(Channel channel, EpgData data) {
        String title = channel == null ? "" : channel.getShow();
        String logo = channel == null || !host.allowLiveArtwork() ? "" : channel.getLogo();
        return MediaItemFactory.buildLiveMetadata(title, data, logo);
    }

    private boolean cannotApply(PlaybackResult<LivePlayRequest> playback) {
        LivePlayRequest pending = state.getPendingRequest();
        LivePlayRequest request = playback.request();
        return pending == null || pending != request || !request.matches(state.getChannel())
                || !dataSource.ownsPendingUrl(request);
    }
}
