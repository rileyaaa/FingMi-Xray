package com.fongmi.android.tv.ui.activity;

import com.fingmi593.policy.WarmResume;
import com.fingmi593.tv.TvNetworkRecovery;

import android.annotation.SuppressLint;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.ViewModelProvider;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.Player;
import androidx.media3.ui.PlayerSeekView;
import androidx.media3.ui.PlayerView;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.bumptech.glide.Glide;
import com.bumptech.glide.request.transition.Transition;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.databinding.ActivityLiveBinding;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.impl.ConfigListener;
import com.fongmi.android.tv.impl.CustomTarget;
import com.fongmi.android.tv.impl.LiveListener;
import com.fongmi.android.tv.impl.PassListener;
import com.fongmi.android.tv.model.LiveViewModel;
import com.fongmi.android.tv.playback.PlaybackAction;
import com.fongmi.android.tv.playback.PlaybackReset;
import com.fongmi.android.tv.playback.PlaybackResult;
import com.fongmi.android.tv.playback.live.LivePlayRequest;
import com.fongmi.android.tv.playback.live.LivePlaybackController;
import com.fongmi.android.tv.playback.live.LivePlaybackHost;
import com.fongmi.android.tv.playback.live.LiveSourceAdmission;
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.setting.LiveSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.ui.adapter.ChannelAdapter;
import com.fongmi.android.tv.ui.adapter.EpgDataAdapter;
import com.fongmi.android.tv.ui.adapter.GroupAdapter;
import com.fongmi.android.tv.ui.custom.LiveInput;
import com.fongmi.android.tv.ui.custom.CustomLiveListView;
import com.fongmi.android.tv.ui.dialog.HistoryDialog;
import com.fongmi.android.tv.ui.dialog.LiveDialog;
import com.fongmi.android.tv.ui.dialog.PassDialog;
import com.fongmi.android.tv.ui.dialog.PlayerEngineDialog;
import com.fongmi.android.tv.ui.dialog.DecoderSettingDialog;
import com.fongmi.android.tv.ui.dialog.SpeedSettingDialog;
import com.fongmi.android.tv.ui.dialog.TrackDialog;
import com.fongmi.android.tv.utils.Clock;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Traffic;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.function.BooleanSupplier;

public class LiveActivity extends PlaybackActivity implements GroupAdapter.OnClickListener, ChannelAdapter.OnClickListener, EpgDataAdapter.OnClickListener, LiveInput.Listener, CustomLiveListView.Callback, PassListener, ConfigListener, LiveListener, LivePlaybackHost {

    private ActivityLiveBinding mBinding;
    private LiveViewModel mViewModel;
    private boolean trafficRequiresBinding;
    private final com.fingmi593.tv.TvPlaybackPipe fingmiPipe = new com.fingmi593.tv.TvPlaybackPipe(this);
    private final LiveSourceAdmission.Owner liveSources = new LiveSourceAdmission.Owner();
    private LivePlaybackController mLive;
    private Live mRouteCatalog;
    private Live mParsedGuide;
    private LivePlayRequest mGuideRequest;
    private okhttp3.Call.Factory mGuideCalls;
    private BooleanSupplier retryLiveConfig, pendingLiveConfig, pendingLiveCatalog;
    private GroupAdapter mGroupAdapter;
    private ChannelAdapter mChannelAdapter;
    private EpgDataAdapter mEpgDataAdapter;
    private LiveInput mInput;
    private Clock mClock;
    private View mOldView;
    private View mFocus2;
    private final Runnable mControlFocus = this::restoreControlFocus;
    private Runnable mR0;
    private Runnable mR1;
    private Runnable mR2;
    private Runnable mR3;
    private Runnable mR4;
    private List<Group> mHides;
    private Group mGroup;
    private Channel mChannel;
    private CustomTarget<Drawable> mArtworkTarget;
    private String mArtworkLogo;
    private String mPlaybackKey;
    private int count;

    public static void start(Context context) {
        context.startActivity(new Intent(context, LiveActivity.class).putExtra("empty", LiveConfig.isEmpty()));
    }

    private boolean isEmpty() {
        return getIntent().getBooleanExtra("empty", true);
    }

    private Group getKeep() {
        return mGroupAdapter.get(0);
    }

    private Live getHome() {
        return LiveConfig.get().getHome();
    }

    @Override
    protected boolean customWall() {
        return false;
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityLiveBinding.inflate(getLayoutInflater());
    }

    @Override
    protected PlaybackService.NavigationCallback getNavigationCallback() {
        return mNavigationCallback;
    }

    @Override
    protected String getPlaybackKey() {
        return mPlaybackKey;
    }

    @Override
    protected PlayerView getPlayerView() {
        return mBinding.player;
    }

    @Override
    protected PlayerSeekView getSeekView() {
        return mBinding.control.seek;
    }

    @Override
    protected void onServiceConnected() {
        mLive.onPlaybackServiceReady();
        TvNetworkRecovery.ownerReady(this);
    }

    private void cancelLiveInput() {
        if (isScrubbing()) rememberControlFocus();
        cancelControlScrub();
        if (mInput == null) return;
        mInput.cancelPendingInput();
        mBinding.widget.digital.setVisibility(View.GONE);
    }

    @Override
    public void onServiceDisconnected(ComponentName name) {
        trafficRequiresBinding = true;
        App.removeCallbacks(mR2);
        cancelLiveInput();
        retireLiveSource();
        fingmiPipe.stop();
        super.onServiceDisconnected(name);
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        super.initView(savedInstanceState);
        mClock = Clock.create(mBinding.widget.clock);
        mInput = LiveInput.create(this, this);
        mHides = new ArrayList<>();
        mR0 = this::setSelected;
        mR1 = this::hideControl;
        mR2 = this::setTraffic;
        mR3 = this::hideInfo;
        mR4 = this::hideUI;
        setRecyclerView();
        setVideoView();
        setViewModel();
        checkLive();
    }

    @Override
    @SuppressLint("ClickableViewAccessibility")
    protected void initEvent() {
        mBinding.group.setListener(this);
        mBinding.channel.setListener(this);
        mBinding.epgData.setListener(this);
        mBinding.control.action.text.setOnClickListener(this::onTrack);
        mBinding.control.action.audio.setOnClickListener(this::onTrack);
        mBinding.control.action.video.setOnClickListener(this::onTrack);
        mBinding.control.action.home.setOnClickListener(view -> onHome());
        mBinding.control.action.line.setOnClickListener(view -> onLine());
        mBinding.control.action.scale.setOnClickListener(view -> onScale());
        mBinding.control.action.speed.setOnClickListener(view -> onSpeed());
        mBinding.control.action.speed.setUpListener(this::onSpeedAdd);
        mBinding.control.action.speed.setDownListener(this::onSpeedSub);
        mBinding.control.action.config.setOnClickListener(view -> onConfig());
        mBinding.control.action.playPause.setOnClickListener(view -> onAction());
        mBinding.control.action.invert.setOnClickListener(view -> onInvert());
        mBinding.control.action.across.setOnClickListener(view -> onAcross());
        mBinding.control.action.change.setOnClickListener(view -> onChange());
        mBinding.control.action.player.setOnClickListener(view -> onPlayer());
        mBinding.control.action.fingmiXray.setOnClickListener(view -> {
            if(mChannel==null || mLive==null)return;
            retireLiveSource();
            fingmiPipe.toggle(fingmiLiveIdentity(),fingmiLiveAuto());
            mLive.refresh();
        });
        mBinding.control.action.decoder.setOnClickListener(view -> onDecoder());
        mBinding.control.action.speed.setOnLongClickListener(view -> onSpeedLong());
        mBinding.video.setOnTouchListener((view, event) -> mInput.onTouchEvent(event));
        mBinding.group.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                if (position >= 0 && position < mGroupAdapter.getItemCount()) onChildSelected(child, mGroupAdapter.get(position));
            }
        });
    }

    private void setRecyclerView() {
        mBinding.group.setItemAnimator(null);
        mBinding.channel.setItemAnimator(null);
        mBinding.epgData.setItemAnimator(null);
        mBinding.group.setAdapter(mGroupAdapter = new GroupAdapter(this));
        mBinding.channel.setAdapter(mChannelAdapter = new ChannelAdapter(this));
        mBinding.epgData.setAdapter(mEpgDataAdapter = new EpgDataAdapter(this));
    }

    private void setVideoView() {
        setScale(LiveSetting.getScale());
        setSeekNextFocusDown(R.id.config);
        setActionFocusBoundary(mBinding.control.action.getRoot());
        PlayerEngineDialog.setText(mBinding.control.action.player);
        mBinding.control.action.invert.setSelected(LiveSetting.isInvert());
        mBinding.control.action.across.setSelected(LiveSetting.isAcross());
        mBinding.control.action.change.setSelected(LiveSetting.isChange());
    }

    private void setPlaybackMode() {
        if (isWebPlaybackActive()) return;
        PlaybackAction.setPlaybackMode(player(), mBinding.control.action.player);
    }

    private void setScale(int scale) {
        LiveSetting.putScale(scale);
        mBinding.player.setResizeMode(PlayerSetting.getScaleMode(scale));
        mBinding.control.action.scale.setText(ResUtil.getStringArray(R.array.select_scale)[scale]);
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(LiveViewModel.class);
        mLive = mViewModel.createPlaybackController(this,this::admitLiveSource,this::retireLiveSource);
        observeWhenServiceReady(mViewModel.playback(), this::onPlaybackObserved);
        observeWhenServiceReady(mViewModel.error(), this::onLoadErrorObserved);
        observeForever(mViewModel.epg(), this::onEpgLoaded);
        mViewModel.live().observe(this, this::onLiveParsed);
        mViewModel.xml().observe(this, this::onXmlParsed);
    }

    private void onLiveParsed(Live live) {
        if (live == null) return; // Replacement is pending, not an empty result.
        // A recreated observer can replay the last completed feed while the
        // new one is still loading. Preserve the empty parse-error placeholder.
        if (live != getHome() && (!live.isEmpty() || !live.getGroups().isEmpty())) return;
        // Different feeds can have identical display, group and station names.
        // Only a refresh of this same feed keeps a per-station manual choice.
        if (mRouteCatalog != live) fingmiPipe.clearManualSelection();
        mRouteCatalog = live;
        mParsedGuide = null; // Defer guide traffic until the selected line has an owner.
        setGroup(live);
        setWidth(live);
        initialCatalogDelivered();
    }

    private void onPlaybackObserved(PlaybackResult<LivePlayRequest> result) {
        mLive.onPlaybackResult(result);
    }

    private void onLoadErrorObserved(String msg) {
        if (msg == null || msg.isEmpty()) return;
        resetPlaybackForError(msg);
        initialCatalogDelivered();
    }

    private void checkLive() {
        if (isEmpty()) loadInitialConfig(LiveConfig.get().init());
        else getLive();
    }

    private void loadInitialConfig(LiveConfig source) {
        showProgress();
        Config selected = source.getConfig();
        String address = selected.getUrl();
        boolean remote = address != null && (address.regionMatches(true, 0, "https://", 0, 8)
                || address.regionMatches(true, 0, "http://", 0, 7));
        retryLiveConfig = pendingLiveConfig = null;
        source.loadWithNetworkNotice(getCallback(), () -> {
            if (isFinishing() || isDestroyed() || !remote) return;
            BooleanSupplier owner = source.currentLoad(selected);
            retryLiveConfig = () -> owner.getAsBoolean() && address.equals(selected.getUrl()) && LiveConfig.isEmpty();
        });
        if (remote) {
            BooleanSupplier owner = source.currentLoad(selected);
            pendingLiveConfig = () -> owner.getAsBoolean() && address.equals(selected.getUrl());
        }
    }

    // The playback binding can be ready before an initial HTTP error reaches
    // the UI. Do not consume the sole renewal before that request settles.
    private boolean canRecoverLive() {
        if (mLive == null || !isBindingOwner()) return false;
        if (mChannel != null || mLive.hasPlaybackSelection() || hasActivePlaybackSession()) return true;
        return (pendingLiveConfig == null || !pendingLiveConfig.getAsBoolean())
                && (pendingLiveCatalog == null || !pendingLiveCatalog.getAsBoolean());
    }

    private void initialConfigDelivered() {
        pendingLiveConfig = null;
        TvNetworkRecovery.ownerReady(this);
    }

    private boolean retryInitialConfig() {
        BooleanSupplier retry = retryLiveConfig;
        retryLiveConfig = null;
        if (retry == null || !retry.getAsBoolean() || mLive.hasPlaybackSelection() || hasActivePlaybackSession()) return false;
        loadInitialConfig(LiveConfig.get());
        return true;
    }

    private Callback getCallback() {
        return new Callback() {
            @Override
            public void success() {
                // A completed config may outlive this Activity. Starting getLive
                // after teardown also starts a traffic timer nobody can retire.
                if (isFinishing() || isDestroyed()) return;
                initialConfigDelivered();
                getLive();
            }

            @Override
            public void error(String msg) {
                if (isFinishing() || isDestroyed()) return;
                // Retire the failed load before recovery can start another one.
                boolean ownsTraffic = isBindingOwner() && hasWindowFocus() && canUpdateTraffic(mBinding.progress.getRoot());
                showError(getString(R.string.error_config_get), ownsTraffic);
                initialConfigDelivered();
                Notify.show(msg);
            }
        };
    }

    private void getLive() {
        Live item = getHome();
        mBinding.control.action.home.setText(LiveConfig.isOnly() ? getString(R.string.live_refresh) : item.getName());
        // A JSON config may name a second, independently fetched catalogue.
        // Wait only for a direct remote list that the ViewModel can retry.
        String address = item.getUrl();
        pendingLiveCatalog = null;
        if (item.getApi().isEmpty() && item.getGroups().isEmpty()
                && (address.startsWith("https://") || address.startsWith("http://"))) {
            pendingLiveCatalog = () -> getHome() == item && address.equals(item.getUrl()) && item.getApi().isEmpty();
        }
        mViewModel.parse(item);
        showProgress();
    }

    private void initialCatalogDelivered() {
        if (pendingLiveCatalog == null) return;
        pendingLiveCatalog = null;
        TvNetworkRecovery.ownerReady(this);
    }

    private void setGroup(Live live) {
        mHides.clear();
        List<Group> items = new ArrayList<>();
        for (Group group : live.getGroups()) (group.isHidden() ? mHides : items).add(group);
        mGroupAdapter.addAll(items);
        if (items.size() <= 1) {
            // No initial playback will dismiss the progress / traffic loop.
            // The Keep row may be the sole visible row until a group is unlocked.
            if (mHides.isEmpty()) showError(getString(live == getHome() ? R.string.error_empty : R.string.error_config_get));
            else hideProgress();
            return;
        }
        setPosition(LiveConfig.get().findKeepPosition(items));
    }

    private void setWidth(Live live) {
        int padding = ResUtil.dp2px(52);
        if (live.getWidth() == 0) for (Group item : live.getGroups()) live.setWidth(Math.max(live.getWidth(), ResUtil.getTextWidth(item.getName(), 16)));
        int width = live.getWidth() == 0 ? 0 : Math.min(live.getWidth() + padding, ResUtil.getScreenWidth() / 4);
        setWidth(mBinding.group, width);
    }

    private Group setWidth(Group group) {
        int logo = ResUtil.dp2px(60);
        int padding = ResUtil.dp2px(64);
        if (group.isKeep()) group.setWidth(0);
        if (group.getWidth() == 0) for (Channel item : group.getChannel()) group.setWidth(Math.max(group.getWidth(), (item.getLogo().isEmpty() ? 0 : logo) + ResUtil.getTextWidth(item.getNumber() + item.getName(), 16)));
        int width = group.getWidth() == 0 ? 0 : Math.min(group.getWidth() + padding, ResUtil.getScreenWidth() / 2);
        setWidth(mBinding.channel, width);
        return group;
    }

    private void setWidth(Epg epg) {
        int padding = ResUtil.dp2px(52);
        if (epg.getList().isEmpty()) return;
        int minWidth = ResUtil.getTextWidth(epg.getList().get(0).getTime(), 14);
        if (epg.getWidth() == 0) for (EpgData item : epg.getList()) epg.setWidth(Math.max(epg.getWidth(), ResUtil.getTextWidth(item.getTitle(), 16)));
        int maxWidth = ResUtil.getScreenWidth() / 2;
        int minContentWidth = Math.min(minWidth + padding, maxWidth);
        // The time label still needs space when a provider leaves all titles blank.
        int width = Math.clamp(epg.getWidth() + padding, minContentWidth, maxWidth);
        setWidth(mBinding.epgData, width);
    }

    private void setWidth(View view, int width) {
        view.post(() -> {
            ViewGroup.LayoutParams params = view.getLayoutParams();
            if (params.width == width) return;
            params.width = width;
            view.setLayoutParams(params);
        });
    }

    private void setPosition(int[] position) {
        if (position[0] == -1) return;
        int size = mGroupAdapter.getItemCount();
        if (size == 1 || position[0] >= size) return;
        mGroup = mGroupAdapter.get(position[0]);
        mBinding.group.setSelectedPosition(position[0]);
        mGroup.setPosition(position[1]);
        mLive.selectGroup(mGroup);
        mLive.selectChannel(mGroup.current());
    }

    private void setPosition() {
        if (mChannel == null) return;
        Group playing = mChannel.getGroup();
        int position = mGroupAdapter.indexOf(playing);
        if (position < 0) return;
        // Restore the controller as well as the drawer. Leanback's child callback
        // may arrive after the next channel key, or not at all for a hidden row.
        if (mGroup != playing || mBinding.group.getSelectedPosition() != position) mLive.selectGroup(playing);
        else setChannelPosition(playing.getPosition());
    }

    private void setChannelPosition(int position) {
        int size = mChannelAdapter.getItemCount();
        if (size > 0) mBinding.channel.setSelectedPosition(Math.max(0, Math.min(position, size - 1)));
    }

    private void onChildSelected(@Nullable RecyclerView.ViewHolder child, Group group) {
        if (mOldView != null) mOldView.setSelected(false);
        if ((mOldView = child != null ? child.itemView : null) == null) return;
        mOldView.setSelected(true);
        onItemClick(group);
        resetPass();
    }

    private boolean isPlayingChannelRow(Channel row, Group group) {
        if (row == null || mChannel == null || group == null || mChannel.getGroup() != group) return false;
        // Normal rows are distinct even if they display the same name or number.
        return row == mChannel || (group.isKeep() && row.manualPlaybackScope() == mChannel.manualPlaybackScope());
    }

    private void setSelected() {
        Channel selected = isPlayingChannelRow(mChannel, mGroup) ? mChannel : null;
        if (selected != null && mGroup.isKeep()) {
            for (int i = 0; i < mChannelAdapter.getItemCount(); i++) {
                Channel row = mChannelAdapter.get(i);
                if (isPlayingChannelRow(row, mGroup)) {
                    selected = row;
                    break;
                }
            }
        }
        mChannelAdapter.setSelected(selected);
    }

    private void checkPlay() {
        if (!isBindingOwner()) return;
        if (isWebPlaybackActive() ? isWebPlaybackPlaying() : wantsNativePlayback()) onPaused();
        else onPlay();
    }

    private boolean wantsNativePlayback() {
        var active = controller();
        if (active == null || !isNativePlaybackCurrent()) return false;
        // Current engine state can precede the controller's queued state update.
        int state = player().getPlaybackState();
        // During buffering, isPlaying is false even if the stream is about to start.
        return (state == Player.STATE_BUFFERING || state == Player.STATE_READY) && active.getPlayWhenReady();
    }

    private void onTrack(View view) {
        TrackDialog.create().type(Integer.parseInt(view.getTag().toString())).show(this);
        hideControl();
    }

    private void onHome() {
        if (LiveConfig.isOnly()) setLive(getHome());
        else LiveDialog.create().show(this);
        hideControl();
    }

    private void onLine() {
        nextLine(false);
    }

    private void onScale() {
        setScale((LiveSetting.getScale() + 1) % ResUtil.getStringArray(R.array.select_scale).length);
    }

    private void onSpeed() {
        SpeedSettingDialog.create().show(this);
        hideControl();
    }

    private void onSpeedAdd() {
        if (isNativePlaybackCurrent()) PlaybackAction.adjustSpeed(player(), mBinding.widget.message, true);
    }

    private void onSpeedSub() {
        if (isNativePlaybackCurrent()) PlaybackAction.adjustSpeed(player(), mBinding.widget.message, false);
    }

    private boolean onSpeedLong() {
        if (isNativePlaybackCurrent()) PlaybackAction.toggleSpeed(player(), mBinding.widget.message);
        return true;
    }

    private void onConfig() {
        HistoryDialog.create().live().readOnly().show(this);
        hideControl();
    }

    private void onAction() {
        checkPlay();
    }

    private void onInvert() {
        LiveSetting.putInvert(!LiveSetting.isInvert());
        mBinding.control.action.invert.setSelected(LiveSetting.isInvert());
    }

    private void onAcross() {
        LiveSetting.putAcross(!LiveSetting.isAcross());
        mBinding.control.action.across.setSelected(LiveSetting.isAcross());
    }

    private void onChange() {
        LiveSetting.putChange(!LiveSetting.isChange());
        mBinding.control.action.change.setSelected(LiveSetting.isChange());
    }

    private void onPlayer() {
        PlayerEngineDialog.show(this);
        hideControl();
    }

    private void onDecoder() {
        DecoderSettingDialog.create().show(this);
        hideControl();
    }

    private void hideUI() {
        App.removeCallbacks(mR4);
        if (isGone(mBinding.recycler)) return;
        mBinding.recycler.setVisibility(View.GONE);
        setPosition();
    }

    private void showUI() {
        if (isVisible(mBinding.recycler) || mGroupAdapter.getItemCount() == 0) return;
        cancelLiveInput();
        mBinding.recycler.setVisibility(View.VISIBLE);
        setPosition();
        hideEpg();
    }

    private final PlaybackService.NavigationCallback mNavigationCallback = new PlaybackService.NavigationCallback() {

        @Override
        public boolean canSetSpeed() {
            return false;
        }

        @Override
        public Boolean isKept() {
            Group playing = mChannel == null ? null : mChannel.getGroup();
            return mGroup == null || playing == null || playing.isHidden() ? null : Keep.exist(mChannel.getName());
        }

        @Override
        public boolean onKeep() {
            return mChannel != null && toggleKeep(mChannel, mChannel.getGroup());
        }

        @Override
        public boolean onPush(String url) {
            if (isFinishing() || isDestroyed()) return false;
            mLive.redirectPush(url);
            return true;
        }

        @Override
        public boolean isExternalPlaybackActive() {
            return isWebPlaybackActive();
        }

        @Override
        public void onPlay() {
            LiveActivity.this.onPlay();
        }

        @Override
        public void onPause() {
            LiveActivity.this.onPaused();
        }

        @Override
        public void onNext() {
            mLive.nextChannel();
        }

        @Override
        public void onPrev() {
            mLive.prevChannel();
        }

        @Override
        public void onStop() {
            mLive.reset();
            finish();
        }
    };

    @Override
    protected void onPrepare() {
        setPlaybackMode();
    }

    @Override
    protected void onDecodeChanged() {
        setPlaybackMode();
    }

    @Override
    protected void onTracksChanged() {
        setTrackVisible();
    }

    @Override
    protected boolean acceptsPlayerFailure() {
        return mLive != null && mLive.canResumePosition();
    }

    @Override
    protected void onScopedPlaybackStarting() {
        // After admission, but before start() can report a synchronous player error.
        mLive.deferPlaybackInstall(false);
    }

    @Override
    protected void onError(String msg) {
        mLive.playbackError(msg);
    }

    @Override
    protected boolean onRefresh() {
        mLive.refresh();
        return true;
    }

    @Override
    protected void onReclaim() {
        mLive.refresh();
    }

    @Override
    protected void onStateChanged(int state) {
        switch (state) {
            case Player.STATE_BUFFERING:
                showProgress();
                break;
            case Player.STATE_READY:
                hideProgress();
                player().reset();
                break;
            case Player.STATE_ENDED:
                if (isWebPlaybackActive()) onPlaybackEnded();
                updatePlayControl(false);
                break;
        }
        updateNativePlayControl();
    }

    @Override
    protected void onPlaybackEnded() {
        mLive.playbackEnded();
    }

    @Override
    protected void onPlayingChanged(boolean isPlaying) {
        if (isWebPlaybackActive()) updatePlayControl(isPlaying);
        else updateNativePlayControl();
    }

    @Override
    public void onPlayWhenReadyChanged(boolean playWhenReady, int reason) {
        if (!playWhenReady && isOwner()) mInput.cancelSeek();
        updateNativePlayControl();
    }

    private void updateNativePlayControl() {
        if (controller() != null && isNativePlaybackCurrent()) updatePlayControl(wantsNativePlayback());
    }

    private void updatePlayControl(boolean isPlaying) {
        mBinding.control.action.playPause.setText(isPlaying ? R.string.pause : R.string.play);
    }

    private Epg schedule(Channel channel) {
        synchronized (channel) {
            return channel.getData(mViewModel.getZoneId());
        }
    }

    @Override
    public void showEpg(Channel item) {
        if (currentChannelRow(item) < 0 || !isPlayingChannelRow(item, mGroup)) return;
        Epg epg;
        synchronized (mChannel) {
            // The cached highlight may be from a programme that already ended.
            epg = mChannel.getData(mViewModel.getZoneId()).selected();
        }
        if (epg.getList().isEmpty()) return;
        mEpgDataAdapter.addAll(epg.getList());
        mLive.restoreCatchupSelection(mChannel);
        setWidth(epg);
        mBinding.epgData.setSelectedPosition(Math.max(0, epg.getSelected()));
        mBinding.epgData.setVisibility(View.VISIBLE);
        mBinding.channel.setVisibility(View.GONE);
        mBinding.group.setVisibility(View.GONE);
        mBinding.epgData.requestFocus();
        setUITimer();
    }

    @Override
    public void hideEpg() {
        hideEpg(true);
    }

    private void hideEpg(boolean requestFocus) {
        mBinding.channel.setVisibility(View.VISIBLE);
        mBinding.group.setVisibility(View.VISIBLE);
        mBinding.epgData.setVisibility(View.GONE);
        if (isVisible(mBinding.recycler)) setUITimer();
        if (!requestFocus) return;
        if (mChannelAdapter.getItemCount() > 0) mBinding.channel.requestFocus();
        else if (mGroupAdapter.getItemCount() > 0) mBinding.group.requestFocus();
    }

    @Override
    public void showProgress() {
        hideCenter();
        mBinding.progress.getRoot().setVisibility(View.VISIBLE);
        if (canUpdateTraffic(mBinding.progress.getRoot())) App.post(mR2, 0);
        hideError();
    }

    private void hideProgress() {
        hideProgress(true);
    }

    private void hideProgress(boolean resetTraffic) {
        mBinding.progress.getRoot().setVisibility(View.GONE);
        App.removeCallbacks(mR2);
        if (resetTraffic) Traffic.reset();
    }

    private void showError(String text) {
        showError(text, true);
    }

    private void showError(String text, boolean resetTraffic) {
        PlaybackAction.hideSpeedHint(mBinding.widget.message);
        mBinding.widget.error.setVisibility(View.VISIBLE);
        mBinding.widget.text.setText(text);
        hideProgress(resetTraffic);
    }

    private void hideError() {
        mBinding.widget.error.setVisibility(View.GONE);
        mBinding.widget.text.setText("");
    }

    private void showControl() {
        cancelLiveInput();
        mBinding.control.getRoot().setVisibility(View.VISIBLE);
        mBinding.widget.top.setVisibility(View.VISIBLE);
        App.post(mControlFocus, 25);
        setR1Callback();
        hideInfo();
    }

    private void hideControl() {
        rememberControlFocus();
        cancelControlScrub();
        mBinding.control.getRoot().setVisibility(View.GONE);
        mBinding.widget.top.setVisibility(View.GONE);
        App.removeCallbacks(mR1, mControlFocus);
    }

    private void hideCenter() {
        mBinding.progress.getRoot().setAlpha(1f);
        mBinding.widget.statusIcon.setImageResource(R.drawable.ic_widget_play);
        mBinding.widget.center.setVisibility(View.GONE);
    }

    private void showInfo() {
        mBinding.widget.bottom.setVisibility(View.VISIBLE);
        setR3Callback();
        setInfo();
    }

    private void hideInfo() {
        mBinding.widget.bottom.setVisibility(View.GONE);
        App.removeCallbacks(mR3);
    }

    private void setTraffic() {
        // An initial load can run before the service connects; a retired screen must re-claim it.
        if (trafficRequiresBinding && !isBindingOwner()) return;
        if (!canUpdateTraffic(mBinding.progress.getRoot())) return;
        Traffic.setSpeed(mBinding.progress.traffic);
        App.post(mR2, 1000);
    }

    private void setR1Callback() {
        if (isScrubbing()) return;
        App.post(mR1, Constant.INTERVAL_HIDE);
    }

    @Override
    protected void onScrubbingChanged(boolean scrubbing) {
        if (scrubbing) App.removeCallbacks(mR1);
        else if (isVisible(mBinding.control.getRoot())) setR1Callback();
    }

    private void setR3Callback() {
        App.post(mR3, Constant.INTERVAL_HIDE);
    }

    private void onToggle() {
        if (isVisible(mBinding.control.getRoot())) hideControl();
        else if (isVisible(mBinding.recycler)) hideUI();
        else showUI();
        hideInfo();
    }

    private void resetPass() {
        this.count = 0;
    }

    private void clearArtwork() {
        CustomTarget<Drawable> previous = mArtworkTarget;
        if (previous == null) return;
        mArtworkTarget = null;
        mArtworkLogo = null;
        mBinding.player.setDefaultArtwork(null);
        if (!isDestroyed()) Glide.with(this).clear(previous);
    }

    private void setArtwork() {
        clearArtwork();
        if (isFinishing() || isDestroyed() || !allowLiveArtwork()) return;
        mArtworkLogo = mChannel.getLogo();
        // Request identity also handles returning to the same Channel (A → B → A).
        mArtworkTarget = new CustomTarget<>() {
            private void show(@Nullable Drawable drawable) {
                if (mArtworkTarget == this && !isFinishing() && !isDestroyed()) {
                    mBinding.player.setDefaultArtwork(drawable);
                }
            }

            @Override
            public void onResourceReady(@NonNull Drawable resource, @Nullable Transition<? super Drawable> transition) {
                show(resource);
            }

            @Override
            public void onLoadFailed(@Nullable Drawable errorDrawable) {
                show(errorDrawable);
            }

            @Override
            public void onLoadCleared(@Nullable Drawable placeholder) {
                if (mArtworkTarget == this) mBinding.player.setDefaultArtwork(null);
            }
        };
        ImgUtil.load(this, mArtworkLogo, mArtworkTarget);
    }

    @Override
    public void onItemClick(Group item) {
        if (item == null || isFinishing() || isDestroyed() || mGroupAdapter.indexOf(item) < 0) return;
        mLive.selectGroup(item);
        if (!item.isKeep() || ++count < 5 || mHides.isEmpty()) return;
        PassDialog.create().show(this);
        App.removeCallbacks(mR4);
        resetPass();
    }

    // The adapter captures the item in the row listener. Leanback focus may
    // still point to another row (or NO_POSITION) when the user clicks.
    private int currentChannelRow(Channel item) {
        if (item == null || mGroup == null || isFinishing() || isDestroyed()) return -1;
        List<Channel> rows = mGroup.getChannel();
        int count = Math.min(rows.size(), mChannelAdapter.getItemCount());
        for (int i = 0; i < count; i++) {
            if (rows.get(i) == item && mChannelAdapter.get(i) == item) return i;
        }
        return -1;
    }

    @Override
    public void onItemClick(Channel item) {
        int position = currentChannelRow(item);
        if (position < 0) return;
        if (item.isSelected() && isPlayingChannelRow(item, mGroup) && !schedule(mChannel).getList().isEmpty()) {
            showEpg(item);
        } else {
            mGroup.setPosition(position);
            mLive.selectChannel(item.group(mGroup));
            hideUI();
        }
    }

    @Override
    public boolean onLongClick(Channel item) {
        return currentChannelRow(item) >= 0 && toggleKeep(item, mGroup);
    }

    // A media-session command refers to the playing channel, even if its
    // original favorite row has been rebuilt or the user browsed elsewhere.
    private boolean toggleKeep(Channel item, Group owner) {
        if (isFinishing() || isDestroyed() || mGroup == null || owner == null || owner.isHidden()) return false;
        boolean exist = Keep.exist(item.getName());
        Notify.show(exist ? R.string.keep_del : R.string.keep_add);
        // Keep the old rows until the KEEP event so focus can follow the channel, not its index.
        if (exist) Keep.delete(item.getName());
        else addKeep(item);
        RefreshEvent.keep();
        return true;
    }

    @Override
    public void onItemClick(EpgData item) {
        if (mChannel == null || item == null || isFinishing() || isDestroyed()) return;
        if (isWebPlaybackActive() ? !isBindingOwner() : !isPlaybackCurrent()) return;
        // An old RecyclerView listener may hold a different row with the same labels.
        for (EpgData row : schedule(mChannel).getList()) {
            if (row != item) continue;
            mLive.selectGuideItem(mChannel, item, getPlayerPosition());
            return;
        }
    }

    private void addKeep(Channel item) {
        Keep keep = new Keep();
        keep.setKey(item.getName());
        keep.setType(1);
        keep.save();
    }

    private void setInfo() {
        refreshGuide();
        mBinding.widget.play.setText("");
        mBinding.widget.name.setMaxEms(48);
        if (allowLiveArtwork()) mChannel.loadLogo(mBinding.widget.logo);
        mBinding.widget.line.setText(mChannel.getLine());
        mBinding.widget.name.setText(mChannel.getShow());
        mBinding.widget.number.setText(mChannel.getNumber());
        mBinding.control.action.line.setText(mChannel.getLine());
        mBinding.widget.line.setVisibility(mChannel.getLineVisible());
        mBinding.control.action.line.setVisibility(mChannel.getLineVisible());
    }

    private void onEpgLoaded(Epg epg) {
        if (!ownsGuide() || mChannel == null || !mChannel.getTvgId().equals(epg.getKey())) return;
        // The worker publishes after filling the cache. A queued post for a
        // different channel can share this tvg-id; read only our own rows.
        // The worker may publish several times while the TV follows a replay.
        // Mark the live row on the UI thread, then restore the replay highlight.
        Epg active;
        synchronized (mChannel) {
            active = mChannel.getData(mViewModel.getZoneId()).selected();
        }
        boolean guideVisible = isVisible(mBinding.recycler) && isVisible(mBinding.epgData);
        int position = mBinding.epgData.getSelectedPosition();
        EpgData focused = guideVisible && position >= 0 && position < mEpgDataAdapter.getItemCount()
                ? mEpgDataAdapter.get(position) : null;
        mEpgDataAdapter.addAll(active.getList());
        mLive.restoreCatchupSelection(mChannel);
        if (guideVisible && active.getList().isEmpty()) {
            // Restore the channel picker without requesting focus under another window.
            hideEpg(hasWindowFocus() && !isFinishing() && !isDestroyed());
        } else if (guideVisible) {
            // The prior selection can be NO_POSITION during a grid refresh,
            // or its airing may have moved or disappeared. Follow the live
            // or replay highlight unless the exact prior airing is still shown.
            int selected = Math.max(0, active.getSelected());
            if (focused != null) for (int i = 0; i < active.getList().size(); i++) {
                if (!focused.sameAiring(active.getList().get(i))) continue;
                selected = i;
                break;
            }
            if (selected != position) mBinding.epgData.setSelectedPosition(selected);
        }
        mLive.onEpgChanged(active.getEpgData());
        setWidth(active);
    }

    private void onXmlParsed(boolean success) {
        if (!success || mChannel == null || isFinishing() || isDestroyed() || !ownsGuide()) return;
        mParsedGuide = mRouteCatalog;
        // XML can fill a missing logo after the station was already selected.
        if (allowLiveArtwork() && !mChannel.getLogo().equals(mArtworkLogo)) {
            setArtwork();
            mChannel.loadLogo(mBinding.widget.logo);
        }
        refreshGuide();
    }

    private void stopPlayer() {
        player().clear();
        player().stop();
    }

    @Override
    public int getGroupCount() {
        return mGroupAdapter.getItemCount();
    }

    @Override
    public int getGroupPosition() {
        return mBinding.group.getSelectedPosition();
    }

    @Override
    public Group getGroup(int position) {
        return mGroupAdapter.get(position);
    }

    @Override
    public boolean isPlayerLive() {
        // LivePlaybackController uses this hook for end-of-item routing.
        // A finite catch-up file still belongs to the station's TV guide.
        return mLive.isResolvedCatchup() || player().isLive();
    }

    @Override
    public boolean hasPlaybackSession() {
        return mPlaybackKey != null && mLive.canResumePosition() && hasActivePlaybackSession();
    }

    @Override
    public boolean isPlaybackServiceReady() {
        return isBindingOwner();
    }

    @Override
    public void restorePlaybackKey(@Nullable String key) {
        if (key == null || !player().hasPlaySpec() || !key.equals(player().getKey())) return;
        updateNavigationKey(mPlaybackKey = key);
    }

    @Override
    public long getPlayerPosition() {
        return getActivePlaybackPosition();
    }

    @Override
    public ZoneId getZoneId() {
        return mViewModel.getZoneId();
    }

    @Override
    public void onCatchupRequested() {
        hideUI();
    }

    @Override
    public void preparePlaybackForRefresh() {
        mInput.cancelSeek();
        player().prepareForReplacement();
    }

    @Override
    public void stopPlaybackForRefresh() {
        retireLiveSource();
        mInput.cancelSeek();
        stopWebPlayback();
        stopPlayer();
        fingmiPipe.stop();
    }

    private static String fingmiGroup(Channel channel) {
        Group group=channel==null ? null : channel.getGroup();
        return group==null ? "" : group.getName();
    }

    private Object fingmiIdentity(Channel channel,String group) {
        return channel == null ? null : java.util.List.of(group, channel.manualPlaybackScope());
    }

    private Object fingmiLiveIdentity() { return fingmiIdentity(mChannel,fingmiGroup(mChannel)); }

    private boolean ownsGuide() {
        return mGuideCalls != null && mGuideRequest != null && mGuideRequest.matches(mChannel)
                && liveSources.current() != null && getHome() == mRouteCatalog;
    }

    @Override
    public boolean allowLiveArtwork() {
        return ownsGuide() && !liveSources.current().protectsRemotePointer();
    }

    private void refreshGuide() {
        if (ownsGuide()) mViewModel.getPlaybackEpg(mChannel, liveSources.current(), mGuideCalls);
    }

    private void hideGuide() {
        if (mGuideRequest == null) return;
        mGuideRequest = null;
        mGuideCalls = null;
        mViewModel.cancelPlaybackGuide(liveSources.current());
        if (isDestroyed()) return;
        clearArtwork();
        Glide.with(this).clear(mBinding.widget.logo);
        mBinding.widget.logo.setImageDrawable(null);
        mChannelAdapter.allowLogos(false);
    }

    private LiveSourceAdmission.Ticket admitLiveSource(LivePlayRequest request) {
        LiveSourceAdmission.Ticket ticket = captureLiveSource(request);
        mGuideRequest = request;
        if (!ticket.protectsRemotePointer()) openGuide(ticket, com.github.catvod.net.OkHttp.client());
        return ticket;
    }

    private void openGuide(LiveSourceAdmission.Ticket ticket, okhttp3.Call.Factory calls) {
        if (ticket == null || ticket != liveSources.current() || !ticket.isCurrent() || calls == null
                || mGuideRequest == null || !mGuideRequest.matches(mChannel) || mRouteCatalog == null || mRouteCatalog != getHome()
                || isFinishing() || isDestroyed()) return;
        if (ticket.protectsRemotePointer() && (!isBindingOwner() || !fingmiPipe.canResume(calls))) return;
        mGuideCalls = calls;
        mViewModel.beginPlaybackGuide(ticket);
        if (allowLiveArtwork()) {
            mChannelAdapter.allowLogos(true);
            setArtwork();
            mChannel.loadLogo(mBinding.widget.logo);
        }
        if (mParsedGuide != mRouteCatalog && !mRouteCatalog.getEpgXml().isEmpty()) {
            mViewModel.parsePlaybackXml(mRouteCatalog, ticket, calls);
        }
        refreshGuide();
    }

    private void retireLiveSource() {
        hideGuide();
        liveSources.retire();
        fingmiPipe.discardUncommittedPointer();
    }

    private LiveSourceAdmission.Ticket captureLiveSource(LivePlayRequest request) {
        retireLiveSource();
        Channel channel=request.getChannel();
        String group=request.getGroupName();
        boolean local = !request.isCatchup() && LiveSourceAdmission.knownLocalMedia(request.getSource());
        boolean automatic = fingmiPipe.automaticLive(group,channel.getName(),channel.getShow(),request.isCatchup(),local);
        boolean selected = fingmiPipe.prefers(fingmiIdentity(channel,group),automatic);
        return liveSources.replace(selected, local && !selected ? request.getSource() : null);
    }

    private boolean fingmiLiveAuto() {
        return mChannel != null && fingmiPipe.automaticLive(fingmiGroup(mChannel),
                mChannel.getName(), mChannel.getShow(), mLive.isResolvedCatchup(),
                LiveSourceAdmission.knownLocalMedia(mChannel.getCurrent()));
    }

    @Override
    public void startPlayback(Result result, long position, MediaMetadata metadata) {
        LiveSourceAdmission.Ticket held=result.getHeldRemoteStrm();
        if (held!=null) {
            mLive.deferPlaybackInstall(true);
            if (!held.isCurrent() || !isBindingOwner()) return;
            mInput.cancelSeek();
            startHeldLivePointer(result,position,metadata,held);
            return;
        }
        mInput.cancelSeek();
        LiveSourceAdmission.Ticket lease = liveSources.current();
        boolean automatic = fingmiLiveAuto();
        boolean selected = fingmiPipe.prefers(fingmiLiveIdentity(), automatic);
        if (selected || (lease != null && lease.protectsRemotePointer())) {
            mLive.deferPlaybackInstall(true);
            if (!isBindingOwner()) return;
            stopWebPlayback();
            // A settings change during extraction must not silently downgrade
            // a protected request, or retrofit protection after extraction.
            if (!selected || lease == null || !lease.protectsRemotePointer()
                    || !canAttachScopedHttpPlayback(result, false)
                    || com.fongmi.android.tv.player.extractor.Strm.isRemotePointer(result.getUrl().uri())) {
                fingmiPipe.stop();
                scopedPlaybackBlocked();
                return;
            }
            String key = result.getRealUrl();
            long timeout = getHome().getTimeout();
            var catalog = getHome();
            fingmiPipe.openLive(automatic && catalog == mRouteCatalog ? catalog : null,
                    () -> lease.isCurrent() && isBindingOwner() && catalog == getHome(), calls -> {
                String previousKey = mPlaybackKey;
                mPlaybackKey = key;
                if (!startScopedHttpPlayback(key, result, timeout, position, metadata, calls, lease)) {
                    mPlaybackKey = previousKey;
                    fingmiPipe.discardIfInstalledFactory(calls);
                } else openGuide(lease, calls);
            }, () -> {
                if (lease.isCurrent() && isBindingOwner()) scopedPlaybackBlocked();
            }, () -> {
                if (lease.isCurrent() && isBindingOwner()) resetPlaybackForError("Xray 設定狀態已變更，請重新確認後播放。");
            });
            return;
        }
        if (lease != null && !lease.acceptsSource(result.getRealUrl())) {
            fingmiPipe.stop();
            scopedPlaybackBlocked();
            return;
        }
        mPlaybackKey = result.getRealUrl();
        fingmiPipe.stop();
        if (startWebPlayback(result)) return;
        startPlayer(mPlaybackKey, result, false, getHome().getTimeout(), position, metadata);
    }

    private void startHeldLivePointer(Result result,long position,MediaMetadata metadata,LiveSourceAdmission.Ticket held) {
        stopWebPlayback();
        if (!held.protectsRemotePointer() || !canAttachScopedHttpPlayback(result,false)) {
            fingmiPipe.stop();
            scopedPlaybackBlocked();
            return;
        }
        String pointer=result.getRealUrl();
        long timeout=getHome().getTimeout();
        Runnable rejected=() -> {
            if (held.isCurrent() && isBindingOwner()) {
                fingmiPipe.stop();
                scopedPlaybackBlocked();
            }
        };
        var catalog = getHome();
        fingmiPipe.openLive(fingmiLiveAuto() && catalog == mRouteCatalog ? catalog : null,
                () -> held.isCurrent() && isBindingOwner() && catalog == getHome(), calls -> {
            if (!held.isCurrent() || !isBindingOwner()) {
                fingmiPipe.discardIfInstalledFactory(calls);
                return;
            }
            fingmiPipe.resolveHeldPointer(calls,pointer,result.getHeader(),held::isCurrent,
                    (address,headers,crossed) -> {
                        if (!held.isCurrent() || !isBindingOwner()) return;
                        if (crossed) result.setAuth(com.github.catvod.utils.Auth.Context.NONE);
                        result.replaceHeaders(headers);
                        result.setUrl(address);
                        // Preserve the Live controller's exact request key. The
                        // resolved address is media content, not a new owner.
                        String previousKey=mPlaybackKey;
                        mPlaybackKey=pointer;
                        if (!startScopedLivePointerPlayback(pointer,result,timeout,position,metadata,calls,held)) {
                            mPlaybackKey=previousKey;
                            fingmiPipe.discardIfInstalledFactory(calls);
                        } else openGuide(held, calls);
                    },rejected);
        },rejected,() -> {
            if (held.isCurrent() && isBindingOwner()) resetPlaybackForError("Xray 設定狀態已變更，請重新確認後播放。");
        });
    }

    private boolean startWebPlayback(Result result) {
        if (!startWebPlayback(mBinding.video, result, mInput::onTouchEvent)) return false;
        updateNavigationKey(mPlaybackKey);
        return true;
    }

    @Override
    public void resetPlaybackForError(String msg) {
        hideGuide();
        PlaybackReset.afterError(player());
        fingmiPipe.stop();
        showError(msg);
    }

    @Override
    public void renderGroupSelection(Group group) {
        mGroup = group;
        mBinding.group.setSelectedPosition(mGroupAdapter.indexOf(group));
    }

    @Override
    public void renderGroupChannels(Group group) {
        mChannelAdapter.addAll(setWidth(group).getChannel());
        setSelected();
        setChannelPosition(group.getPosition());
    }

    @Override
    public void renderChannelSelection(Channel channel) {
        if (channel != mChannel && isScrubbing()) {
            rememberControlFocus();
            cancelControlScrub();
        }
        if (mInput != null) {
            boolean changed = channel != mChannel;
            mInput.onChannelSelection(changed);
            if (changed) mBinding.widget.digital.setVisibility(View.GONE);
        }
        App.post(mR0, 100);
        mChannel = channel;
        setArtwork();
        showInfo();
    }

    @Override
    public void renderLineSelection(Channel channel, boolean show) {
        if (channel == null || channel != mChannel || isFinishing() || isDestroyed()) return;
        syncKeepLine(channel);
        if (mGroup == channel.getGroup() && mGroup != null && mGroup.isKeep()) setSelected();
        // A merged favorite can switch providers without changing the Channel object.
        if (!channel.getLogo().equals(mArtworkLogo)) setArtwork();
        if (show) showInfo();
        else setInfo();
    }

    @Override
    public void renderEpgSelection(EpgData data) {
        mEpgDataAdapter.setSelected(data);
    }

    @Override
    public void renderPlaybackMetadata(MediaMetadata metadata) {
        if (service() != null && isOwner()) player().setMetadata(metadata);
        mBinding.widget.name.setMaxEms(TextUtils.isEmpty(metadata.subtitle) ? 48 : 12);
        mBinding.widget.play.setText(metadata.subtitle);
        mBinding.widget.title.setText(metadata.displayTitle);
        mBinding.widget.title.setSelected(true);
        mBinding.widget.subtitle.setText(metadata.subtitle);
        mBinding.widget.subtitle.setVisibility(TextUtils.isEmpty(metadata.subtitle) ? View.GONE : View.VISIBLE);
    }

    private void resetAdapter() {
        App.removeCallbacks(mR0);
        cancelLiveInput();
        clearArtwork();
        mBinding.control.action.line.setVisibility(View.GONE);
        mBinding.widget.title.setText("");
        mBinding.widget.subtitle.setText("");
        mBinding.widget.subtitle.setVisibility(View.GONE);
        mEpgDataAdapter.clear();
        mChannelAdapter.clear();
        mGroupAdapter.clear();
        mHides.clear();
        mChannel = null;
        mGroup = null;
    }

    @Override
    public void setConfig(Config config) {
        Config current = LiveConfig.get().getConfig();
        LiveConfig.load(config, getCallback(current));
    }

    private Callback getCallback(Config config) {
        return new Callback() {
            @Override
            public void start() {
                showProgress();
            }

            @Override
            public void success() {
                setLive(getHome());
            }

            @Override
            public void error(String msg) {
                LiveConfig.load(config, new Callback());
                if (isFinishing() || isDestroyed()) return;
                Notify.show(msg);
                hideProgress();
            }
        };
    }

    @Override
    public void setLive(Live item) {
        if (item == null || isFinishing() || isDestroyed()) return;
        // Live.isSelected() also matches a different provider with the same label.
        if (item == getHome()) item.getGroups().clear();
        LiveConfig.get().setHome(item);
        stopWebPlayback();
        if (isBindingOwner()) {
            player().reset();
            player().clear();
            player().stop();
        }
        fingmiPipe.stop();
        resetAdapter();
        hideControl();
        mLive.reset();
        getLive();
    }

    @Override
    public void setPass(String pass) {
        unlock(pass);
    }

    private void unlock(String pass) {
        boolean first = true;
        int position = mGroupAdapter.getItemCount();
        Iterator<Group> iterator = mHides.iterator();
        while (iterator.hasNext()) {
            Group item = iterator.next();
            if (pass != null && !pass.equals(item.getPass())) continue;
            mGroupAdapter.add(mGroupAdapter.getItemCount(), item);
            if (first) mBinding.group.setSelectedPosition(position);
            if (first) onItemClick(mGroup = item);
            iterator.remove();
            first = false;
        }
    }

    // A KEEP rebuild replaces the rows, not the channel owned by the player.
    // Follow its line without replacing that owner or modifying source channels.
    private static void syncKeepLine(Channel playing) {
        Group group = playing.getGroup();
        if (group == null || !group.isKeep()) return;
        int pos = group.getPosition();
        if (pos < 0 || pos >= group.getChannel().size()) return;
        Channel row = group.getChannel().get(pos);
        if (row == playing || !row.equals(playing)) return;
        int index = playing.getIndex();
        if (index < 0 || index >= playing.getUrls().size()) return;
        String line = playing.getUrls().get(index);
        int target = row.findPlaybackScopeLine(index, line, playing.manualPlaybackScope());
        if (target >= 0) row.setIndex(target);
    }

    private void refreshKeeps() {
        if (mGroupAdapter.getItemCount() == 0 || !getKeep().isKeep()) return;
        Group keep = getKeep();
        List<Channel> rows = keep.getChannel();
        // The channel being watched and the row under the remote can differ.
        boolean playing = mChannel != null && mChannel.getGroup() == keep;
        int saved = keep.getPosition();
        Channel current = saved >= 0 && saved < rows.size() ? rows.get(saved) : null;
        boolean focused = mGroup == keep && mBinding.channel.hasFocus();
        int cursor = mGroup == keep ? mBinding.channel.getSelectedPosition() : -1;
        Channel anchor = cursor >= 0 && cursor < mChannelAdapter.getItemCount() ? mChannelAdapter.get(cursor) : null;

        rows.clear();
        LiveConfig.get().applyKeepsToGroups(mGroupAdapter.unmodifiableList());
        int selected = playing ? rows.indexOf(mChannel) : -1;
        if (selected < 0) selected = rows.indexOf(current);
        int fallback = playing ? Math.max(saved, 0) : saved;
        keep.setPosition(selected >= 0 ? selected : Math.min(fallback, rows.size() - 1));
        if (playing) {
            syncKeepLine(mChannel);
            if (selected >= 0) {
                Channel row = rows.get(selected);
                row.setSelected(isPlayingChannelRow(row, keep));
            }
        }
        if (mGroup != keep) return;
        mChannelAdapter.addAll(rows);
        if (mGroup != keep) return;
        setSelected();
        if (rows.isEmpty()) {
            if (focused) mBinding.group.requestFocus();
            return;
        }
        int target = rows.indexOf(anchor);
        if (target < 0) target = cursor >= 0 ? cursor : keep.getPosition();
        setChannelPosition(target);
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        switch (event.getType()) {
            case LIVE -> setLive(getHome());
            case KEEP -> refreshKeeps();
            case PLAYER -> mLive.refresh();
        }
    }

    @Override
    protected void onWebProgressChanged(boolean visible) {
        if (visible) showProgress();
        else hideProgress();
    }

    @Override
    protected void onWebPlaybackChanged(boolean active) {
        // A delayed seek belongs to the player which handled the key press.
        if (mInput != null) mInput.cancelSeek();
        PlaybackAction.setWebPlaybackMode(active, mBinding.control.action.player, mBinding.control.action.decoder, mBinding.control.action.speed, mBinding.control.action.scale, mBinding.control.action.text, mBinding.control.action.audio, mBinding.control.action.video);
        if (!active && isBindingOwner()) {
            setPlaybackMode();
            setTrackVisible();
        }
    }

    private void setTrackVisible() {
        if (isWebPlaybackActive()) return;
        PlaybackAction.setTracks(player(), mBinding.control.action.text, mBinding.control.action.audio, mBinding.control.action.video, mBinding.control.action.speed);
    }

    private void prevChannel() {
        mLive.prevChannel();
    }

    private void nextChannel() {
        mLive.nextChannel();
    }

    private void prevLine() {
        mLive.prevLine();
    }

    private void nextLine(boolean show) {
        mLive.nextLine(show);
    }

    private void onPaused() {
        mInput.cancelSeek();
        if (!isBindingOwner() || pauseWebPlayback()) return;
        if (isNativePlaybackCurrent() && controller() != null) controller().pause();
    }

    private void onPlay() {
        mInput.cancelSeek();
        if (!isBindingOwner() || resumeWebPlayback()) return;
        if (isNativePlaybackCurrent() && controller() != null) controller().play();
    }

    private boolean isControlFocus(View candidate) {
        View control = mBinding.control.getRoot();
        if (candidate == null || candidate == control || !candidate.isFocusable() || !candidate.isEnabled() || !candidate.isAttachedToWindow()) return false;
        for (View view = candidate; view != control; ) {
            if (!isVisible(view) || !(view.getParent() instanceof View parent)) return false;
            view = parent;
        }
        return true;
    }

    private boolean rememberControlFocus() {
        View control = mBinding.control.getRoot();
        View focused = control.findFocus();
        // The foreground video or channel grid can still have focus before the tray receives it.
        if (!isVisible(control) || !isControlFocus(focused)) return false;
        mFocus2 = focused;
        return true;
    }

    private void restoreControlFocus() {
        if (!hasWindowFocus() || !mBinding.control.getRoot().isShown() || isFinishing() || isDestroyed()) return;
        // Default D-pad navigation may have moved focus after dispatchKeyEvent returned.
        if (rememberControlFocus()) return;
        View fallback = mBinding.control.action.config;
        View target = isControlFocus(mFocus2) ? mFocus2 : fallback;
        if (isControlFocus(target) && !target.requestFocus() && target != fallback && isControlFocus(fallback)) fallback.requestFocus();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_MENU && KeyUtil.isActionDown(event)) mInput.cancelSeek();
        if (isVisible(mBinding.control.getRoot())) {
            setR1Callback();
            if (rememberControlFocus()) App.removeCallbacks(mControlFocus);
        }
        if (isBindingOwner() && mInput.onKeyEvent(event)) return true;
        return super.dispatchKeyEvent(event);
    }

    @Override
    public void setUITimer() {
        // Opening the programme list starts a fresh reading interval. Returning
        // to channels restores their ordinary timeout, even without another key.
        long delay = isVisible(mBinding.epgData) ? 3 * Constant.INTERVAL_HIDE : Constant.INTERVAL_HIDE;
        App.post(mR4, delay);
    }

    @Override
    public boolean canHandleKeyEvent() {
        return isGone(mBinding.recycler) && isGone(mBinding.control.getRoot());
    }

    private boolean canSeekSource() {
        // The native player is cleared when the page takes over.
        return isWebPlaybackActive() ? canTrackActivePlaybackProgress() : player().canSeek();
    }

    @Override
    public boolean canSeek() {
        boolean ready = isWebPlaybackActive() ? isBindingOwner() : isPlaybackCurrent() && controller() != null;
        return ready && canSeekSource();
    }

    @Override
    public void onShow(String number) {
        mBinding.widget.digital.setText(number);
        mBinding.widget.digital.setVisibility(number.isEmpty() ? View.GONE : View.VISIBLE);
    }

    @Override
    public void onFind(String number) {
        mBinding.widget.digital.setVisibility(View.GONE);
        if (isBindingOwner()) setPosition(LiveConfig.get().findByChannelNumber(number, mGroupAdapter.unmodifiableList()));
    }

    @Override
    public void onSeeking(long time) {
        if (!canSeek()) return;
        // Cover the loading indicator without changing the underlying buffering state.
        mBinding.progress.getRoot().setAlpha(0f);
        mBinding.widget.center.setVisibility(View.VISIBLE);
        setSeekPreviewTime(mBinding.widget.duration, mBinding.widget.position, time);
        mBinding.widget.statusIcon.setImageResource(time > 0 ? R.drawable.ic_widget_forward : R.drawable.ic_widget_rewind);
    }

    @Override
    public void onKeyUp() {
        if (LiveSetting.isInvert()) nextChannel();
        else prevChannel();
    }

    @Override
    public void onKeyDown() {
        if (LiveSetting.isInvert()) prevChannel();
        else nextChannel();
    }

    @Override
    public void onSeekEnd(long time) {
        hideCenter();
        seekTo(time);
    }

    @Override
    public void onSeekCancel() {
        hideCenter();
    }

    @Override
    public void onKeyLeft() {
        if (isBindingOwner() && !canSeekSource()) prevLine();
    }

    @Override
    public void onKeyRight() {
        if (isBindingOwner() && !canSeekSource()) nextLine(true);
    }

    @Override
    public void onKeyCenter() {
        hideInfo();
        showUI();
    }

    @Override
    public void onMenu() {
        showControl();
    }

    @Override
    public void onSingleTap() {
        onToggle();
    }

    @Override
    public void onDoubleTap() {
        if (isVisible(mBinding.recycler)) hideUI();
        else if (isVisible(mBinding.control.getRoot())) hideControl();
        else onMenu();
    }

    @Override
    protected boolean supportsTerminalNetworkRecovery() { return true; }

    @Override
    protected boolean canDeferTerminalNetworkError() {
        return mLive != null && mLive.idleWithoutErrorFallback() && TvNetworkRecovery.deferTerminalNetworkError(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (trafficRequiresBinding && isBindingOwner() && canUpdateTraffic(mBinding.progress.getRoot())) App.post(mR2, 0);
        TvNetworkRecovery.resumed(this, WarmResume.Surface.LIVE, this::canRecoverLive,
                () -> {
                    ImgUtil.resetNetworkFailures();
                    com.github.catvod.net.OkHttp.refreshForegroundNetwork(false);
                    if (mChannel == null && retryInitialConfig()) return;
                    if (mLive.idleWithoutErrorFallback() && retrySamePlaybackAfterWake()) return;
                    if (mChannel != null && !hasActivePlaybackSession()) mLive.refresh();
                    else if (mChannel == null && mViewModel.takeCatalogRetry(getHome())
                            && !mLive.hasPlaybackSelection() && !hasActivePlaybackSession()) getLive();
                });
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (mBinding == null) return;
        if (!hasFocus) {
            App.removeCallbacks(mControlFocus);
            cancelLiveInput();
        } else if (isVisible(mBinding.control.getRoot()) && !rememberControlFocus()) {
            App.post(mControlFocus, 25);
        }
    }

    @Override
    protected void onPause() {
        rememberControlFocus();
        App.removeCallbacks(mControlFocus);
        cancelLiveInput();
        if (isFinishing()) TvNetworkRecovery.ordinaryBack(this);
        TvNetworkRecovery.paused(this);
        super.onPause();
    }

    @Override
    protected void onStart() {
        super.onStart();
        fingmiPipe.restoreParked(isBindingOwner());
        mClock.stop().start();
        if (isVisible(mBinding.progress.getRoot())) App.post(mR2, 0);
    }

    @Override
    protected boolean canResumeScopedPlayback(okhttp3.Call.Factory calls) {
        return fingmiPipe.canResume(calls);
    }

    @Override
    protected void onStop() {
        cancelLiveInput();
        super.onStop();
        App.removeCallbacks(mR2);
        if (PlayerSetting.isBackgroundOff()) mClock.stop();
        if (isFinishing()) fingmiPipe.stop();
        else if (PlayerSetting.isBackgroundOff()) parkBackgroundPipe();
    }

    @Override
    protected void onBackgroundPlaybackDisabled() {
        mClock.stop();
        parkBackgroundPipe();
    }

    private void parkBackgroundPipe() {
        if (isChangingConfigurations() || isInPictureInPictureMode()) return;
        if (mGuideCalls != null && fingmiPipe.canResume(mGuideCalls)) {
            mViewModel.cancelPlaybackGuide(liveSources.current());
            mGuideCalls = null;
        }
        fingmiPipe.park(old -> parkScopedPlayback(old, fingmiPipe::discardIfInstalledFactory,
                next -> openGuide(liveSources.current(), next)));
    }

    @Override
    protected void onBackInvoked() {
        boolean editing = isVisible(mBinding.widget.digital) || (mInput != null && mInput.hasPendingSeek());
        // A visible entry or seek preview is dismissed before ordinary Back navigation.
        // Even unseen held keys must not complete after this Back.
        cancelLiveInput();
        if (editing) return;
        if (isVisible(mBinding.control.getRoot())) {
            hideControl();
        } else if (isVisible(mBinding.widget.bottom)) {
            hideInfo();
        } else if (isVisible(mBinding.recycler)) {
            hideUI();
        } else if (handleWebViewNavigation()) {
            return;
        } else {
            if (isTaskRoot()) startActivity(new Intent(this, HomeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
            super.onBackInvoked();
        }
    }

    @Override
    protected void onPlaybackBindingReplaced() {
        trafficRequiresBinding = true;
        App.removeCallbacks(mControlFocus, mR2);
        cancelLiveInput();
        retireLiveSource();
        fingmiPipe.stop();
    }

    @Override
    protected void onDestroy() {
        retireLiveSource();
        fingmiPipe.stop();
        cancelLiveInput();
        mClock.release();
        if (isBindingOwner() && isOwner()) Source.get().exit();
        App.removeCallbacks(mR0, mR1, mR2, mR3, mR4, mControlFocus);
        super.onDestroy();
    }
}
