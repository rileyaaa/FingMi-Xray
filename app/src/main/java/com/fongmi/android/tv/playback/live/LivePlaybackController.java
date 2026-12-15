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
        else requestLive();
    }

    public boolean selectEpg(EpgData data) {
        return selectEpg(data, C.TIME_UNSET);
    }

    public boolean selectEpg(EpgData data, long startPositionMs) {
        Channel channel = state.getChannel();
        if (channel == null || data == null) return false;
        if (data.isSelected()) return requestCatchup(data, startPositionMs);
        if (!channel.hasCatchup() && !channel.isRtsp()) return false;
        host.renderEpgSelection(data);
        return requestCatchup(data, C.TIME_UNSET);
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
        if (channel == null || state.getChannel() != channel) return;
        // A refresh may have recomputed the live row before the UI callback.
        restoreCatchupSelection(channel);
        LivePlayRequest pending = state.getActiveRequest();
        if (pending != null && !canResumePosition()) {
            // The previous player can still report a position through extraction and install.
            position = pending.isCatchup() && pending.getChannel() == channel && pending.matches(channel)
                    ? pending.getPosition() : C.TIME_UNSET;
        }
        selectEpg(item, position);
    }

    public void onEpgChanged(EpgData data) {
        if (state.getChannel() != null && state.getPendingRequest() == null) publishPlaybackMetadata(data);
    }

    public void refresh() {
        Channel channel = state.getChannel();
        if (channel == null) return;
        LivePlayRequest request = state.getActiveRequest();
        if (request != null && request.isCatchup() && request.matches(channel)) {
            long position = host.getPlayerPosition();
            long startPositionMs = host.hasPlaybackSession() && position != C.TIME_UNSET ? position : request.getPosition();
            requestPlayback(LivePlayRequest.catchup(channel, request.getCatchupData(), startPositionMs), true);
        } else {
            requestLive();
        }
    }

    public void onPlaybackServiceReady() {
        if (!state.isAwaitingPlayer()) host.restorePlaybackKey(state.getPlaybackKey());
        syncPlaybackMetadata();
        if (restorePlaybackIfNeeded()) return;
        LivePlayRequest request = state.getActiveRequest();
        if (state.getChannel() == null) return;
        if (request == null || !request.matches(state.getChannel())) {
            requestLive();
        } else if (state.getPendingRequest() != null && !dataSource.ownsPendingUrl(request)) {
            // The ViewModel survived, but the old screen retired its extraction.
            // Re-admit this selection just once, keeping the requested replay offset.
            if (request.isCatchup()) requestCatchup(request.getCatchupData(), request.getPosition());
            else requestLive();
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
        requestLive();
    }

    private void moveChannel(int delta) {
        Group group = state.getGroup();
        if (group == null || group.isEmpty()) return;
        int size = group.getChannel().size();
        int position = group.getPosition() + delta;
        boolean limit = position < 0 || position >= size;
        if (LiveSetting.isAcross() && limit) moveGroup(delta);
        else group.setPosition(limit ? wrap(position, size) : position);
        group = state.getGroup();
        if (group != null && !group.isEmpty()) selectChannel(group.current());
    }

    private void moveGroup(int delta) {
        int count = host.getGroupCount();
        if (count <= 1) return;
        Group current = state.getGroup();
        int position = host.getGroupPosition();
        // Focus can still point to the previous section between two remote presses.
        if (position < 0 || position >= count || host.getGroup(position) != current) {
            position = 0;
            while (position < count && host.getGroup(position) != current) position++;
            if (position == count) return;
        }
        for (int i = 0; i < count; i++) {
            position = wrap(position + delta, count);
            Group target = host.getGroup(position);
            if (target.skip() || target.isEmpty()) continue;
            target.setPosition(delta > 0 ? 0 : target.getChannel().size() - 1);
            if (target == current) return; // Wrap locally when no other section is playable.
            state.setGroup(target);
            host.renderGroupSelection(target);
            host.renderGroupChannels(target);
            return;
        }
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
        requestLive();
    }

    private void requestLive() {
        Channel channel = state.getChannel();
        if (channel == null) return;
        LiveConfig.get().setKeep(channel);
        requestPlayback(LivePlayRequest.live(channel, C.TIME_UNSET), true);
    }

    private boolean requestCatchup(EpgData data, long startPositionMs) {
        Channel channel = state.getChannel();
        if (channel == null) return false;
        requestPlayback(LivePlayRequest.catchup(channel, data, startPositionMs), false);
        return true;
    }

    private void requestPlayback(LivePlayRequest request, boolean showProgress) {
        if (!host.isPlaybackServiceReady()) return;
        state.setPendingRequest(request);
        host.preparePlaybackForRefresh();
        if (request.isCatchup()) host.onCatchupRequested();
        if (showProgress) host.showProgress();
        dataSource.getUrl(request);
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
            Epg epg = channel.getData(zone);
            int current = epg.getInRange();
            int selected = epg.getSelected();
            LivePlayRequest active = state.getPlayingRequest();
            if (active != null && active.isCatchup()) {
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
        var zone = host.getZoneId();
        synchronized (channel) {
            Epg epg = channel.getData(zone).selected();
            int position = epg.getSelected();
            return position >= 0 && position < epg.getList().size() ? epg.getList().get(position) : null;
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
