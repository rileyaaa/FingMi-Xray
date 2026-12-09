package com.fongmi.android.tv.ui.activity;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.ViewModelProvider;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.Player;
import androidx.media3.common.VideoSize;
import androidx.media3.ui.PlayerSeekView;
import androidx.media3.ui.PlayerView;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.bumptech.glide.request.transition.Transition;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.LiveApi;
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
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.setting.LiveSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.ui.adapter.ChannelAdapter;
import com.fongmi.android.tv.ui.adapter.EpgDataAdapter;
import com.fongmi.android.tv.ui.adapter.GroupAdapter;
import com.fongmi.android.tv.ui.custom.CustomKeyDownLive;
import com.fongmi.android.tv.ui.custom.CustomLiveListView;
import com.fongmi.android.tv.ui.dialog.HistoryDialog;
import com.fongmi.android.tv.ui.dialog.LiveDialog;
import com.fongmi.android.tv.ui.dialog.PassDialog;
import com.fongmi.android.tv.ui.dialog.PlayerEngineDialog;
import com.fongmi.android.tv.ui.dialog.SpeedSettingDialog;
import com.fongmi.android.tv.ui.dialog.TrackDialog;
import com.fongmi.android.tv.utils.Clock;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Traffic;
import com.github.catvod.net.OkHttp;
import com.fingmi.xray.config.XrayLiveAutoRules;
import com.fingmi.xray.config.XrayPreferences;
import com.fingmi.xray.network.XrayHttpClient;
import com.fingmi.xray.session.XrayLiveAutoPlayback;
import com.fingmi.xray.session.XrayPlaybackSession;
import com.fingmi.xray.session.XraySessionListener;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

import okhttp3.OkHttpClient;

public class LiveActivity extends PlaybackActivity implements GroupAdapter.OnClickListener, ChannelAdapter.OnClickListener, EpgDataAdapter.OnClickListener, CustomKeyDownLive.Listener, CustomLiveListView.Callback, PassListener, ConfigListener, LiveListener, LivePlaybackHost {

    private ActivityLiveBinding mBinding;
    private LiveViewModel mViewModel;
    private LivePlaybackController mLive;
    private XrayPlaybackSession mXray;
    private final XrayLiveAutoPlayback mLiveAuto = new XrayLiveAutoPlayback();
    private CustomTarget<Drawable> mArtworkTarget;
    private boolean mXrayPendingChannelResume;
    private boolean mXrayStartedFromExistingPlayback;
    private boolean mXrayRefreshMetadataOnDetach;
    private boolean mXrayAutoReclaimPending;
    private long mPlaybackEpoch;
    private GroupAdapter mGroupAdapter;
    private ChannelAdapter mChannelAdapter;
    private EpgDataAdapter mEpgDataAdapter;
    private CustomKeyDownLive mKeyDown;
    private Clock mClock;
    private View mOldView;
    private View mFocus2;
    private Runnable mR0;
    private Runnable mR1;
    private Runnable mR2;
    private Runnable mR3;
    private Runnable mR4;
    private List<Group> mHides;
    private Group mGroup;
    private Channel mChannel;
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
        if (isBindingOwner()) mLiveAuto.resume(mXray);
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        super.initView(savedInstanceState);
        mXray = new XrayPlaybackSession(this, OkHttp.player(), new XrayPlaybackSession.Listener() {
            @Override public void onProxyChanged(XrayHttpClient resources, boolean preserve) {
                boolean refreshMetadata = resources != null || mXrayRefreshMetadataOnDetach;
                mXrayRefreshMetadataOnDetach = false;
                cancelXrayMetadataRequests();
                // Pending channel resolution clears the old playback key.
                // The actual binding owner still owns the pending proxy.
                if (service() != null && isBindingOwner()) {
                    getPlayerView().setDanmakuSource(null);
                    player().setPlaybackProxy(resources, preserve);
                    updatePlaybackDanmakuClient();
                }
                if (isFinishing() || isDestroyed()) return;
                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(resources != null || isAutoXrayWaiting());
                setWidgetLogoSuppressed(resources != null || isAutoXrayWaiting());
                if (mChannel != null) {
                    setArtwork();
                    if (refreshMetadata) refreshXrayAwareMetadata();
                }
            }

            @Override public void onProxyError() {
                mXrayRefreshMetadataOnDetach = false;
                cancelXrayMetadataRequests();
                if (service() != null && isBindingOwner()) {
                    getPlayerView().setDanmakuSource(null);
                    player().clearPlaybackProxyPreservingState();
                    updatePlaybackDanmakuClient();
                }
                if (isFinishing() || isDestroyed()) return;
                if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(isAutoXrayWaiting());
                setWidgetLogoSuppressed(isAutoXrayWaiting());
                if (mChannel != null) {
                    setArtwork();
                    refreshXrayAwareMetadata();
                }
            }

            @Override public void onStateChanged(int state, String message) {
                if (isFinishing() || isDestroyed()) return;
                mBinding.control.action.xray.setSelected(state == XraySessionListener.RUNNING);
                mBinding.control.action.xray.setText(state == XraySessionListener.RUNNING
                        ? R.string.xray_on : state == XraySessionListener.STARTING
                        ? R.string.xray_starting : state == XraySessionListener.ERROR
                        ? R.string.xray_error : R.string.xray_off);
                if (state == XraySessionListener.RUNNING) {
                    mXrayStartedFromExistingPlayback = false;
                    if (mXrayPendingChannelResume) {
                        mXrayPendingChannelResume = false;
                        mLive.resumeChannelAfterXrayStart();
                    }
                    mLiveAuto.proxyReady();
                } else if (state == XraySessionListener.ERROR) {
                    mLiveAuto.proxyFailed();
                    boolean startedFromExisting = mXrayStartedFromExistingPlayback;
                    mXrayPendingChannelResume = false;
                    mXrayStartedFromExistingPlayback = false;
                    if (!startedFromExisting && !message.isEmpty()) showError(message);
                    if (!message.isEmpty()) Notify.show(message);
                } else if (state == XraySessionListener.IDLE) {
                    mXrayPendingChannelResume = false;
                    mXrayStartedFromExistingPlayback = false;
                    if (!message.isEmpty()) Notify.show(message);
                }
            }
        });
        mXray.begin("live:" + ++mPlaybackEpoch);
        mClock = Clock.create(mBinding.widget.clock);
        mKeyDown = CustomKeyDownLive.create(this);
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
        mBinding.control.action.config.setOnClickListener(view -> onConfig());
        mBinding.control.action.action.setOnClickListener(view -> onAction());
        mBinding.control.action.invert.setOnClickListener(view -> onInvert());
        mBinding.control.action.across.setOnClickListener(view -> onAcross());
        mBinding.control.action.change.setOnClickListener(view -> onChange());
        mBinding.control.action.player.setOnClickListener(view -> onPlayer());
        mBinding.control.action.xray.setOnClickListener(view -> onXray());
        mBinding.control.action.decode.setOnClickListener(view -> onDecode());
        mBinding.control.action.speed.setOnLongClickListener(view -> onSpeedLong());
        mBinding.video.setOnTouchListener((view, event) -> mKeyDown.onTouchEvent(event));
        mBinding.group.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                if (mGroupAdapter.getItemCount() > 0) onChildSelected(child, mGroup = mGroupAdapter.get(position));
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
        PlaybackAction.setPlaybackMode(player(), mBinding.control.action.player, mBinding.control.action.decode);
    }

    private void setScale(int scale) {
        LiveSetting.putScale(scale);
        mBinding.player.setResizeMode(scale);
        mBinding.control.action.scale.setText(ResUtil.getStringArray(R.array.select_scale)[scale]);
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(LiveViewModel.class);
        mLive = mViewModel.createPlaybackController(this);
        observeWhenServiceReady(mViewModel.playback(), this::onPlaybackObserved);
        observeWhenServiceReady(mViewModel.error(), this::onLoadErrorObserved);
        observeForever(mViewModel.epg(), this::onEpgLoaded);
        mViewModel.live().observe(this, this::onLiveParsed);
        mViewModel.xml().observe(this, this::onXmlParsed);
    }

    private void onLiveParsed(Live live) {
        mViewModel.parseXml(live, xrayMetadataClient());
        setGroup(live);
        setWidth(live);
    }

    private void onPlaybackObserved(PlaybackResult<LivePlayRequest> result) {
        mLive.onPlaybackResult(result);
    }

    private void onLoadErrorObserved(String msg) {
        if (msg == null || msg.isEmpty()) return;
        resetPlaybackForError(msg);
    }

    private void checkLive() {
        if (isEmpty()) {
            LiveConfig.get().init().load(getCallback());
        } else {
            getLive();
        }
    }

    private Callback getCallback() {
        return new Callback() {
            @Override
            public void success() {
                getLive();
            }

            @Override
            public void error(String msg) {
                Notify.show(msg);
            }
        };
    }

    private void getLive() {
        mBinding.control.action.home.setText(LiveConfig.isOnly() ? getString(R.string.live_refresh) : getHome().getName());
        mViewModel.parse(getHome());
        showProgress();
    }

    private void setGroup(Live live) {
        List<Group> items = new ArrayList<>();
        for (Group group : live.getGroups()) (group.isHidden() ? mHides : items).add(group);
        mGroupAdapter.addAll(items);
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
        int width = epg.getWidth() == 0 ? 0 : Math.clamp(epg.getWidth() + padding, minContentWidth, maxWidth);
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
        mGroup = mChannel.getGroup();
        int position = mGroupAdapter.indexOf(mGroup);
        boolean change = mBinding.group.getSelectedPosition() != position;
        if (change) mBinding.group.setSelectedPosition(position);
        if (change) mChannelAdapter.addAll(mGroup.getChannel());
        mBinding.channel.setSelectedPosition(mGroup.getPosition());
    }

    private void onChildSelected(@Nullable RecyclerView.ViewHolder child, Group group) {
        if (mOldView != null) mOldView.setSelected(false);
        if ((mOldView = child != null ? child.itemView : null) == null) return;
        mOldView.setSelected(true);
        onItemClick(group);
        resetPass();
    }

    private void setSelected() {
        mChannelAdapter.setSelected(mChannel);
        notifyItemChanged(mBinding.channel, mChannelAdapter);
    }

    private void setSelected(EpgData item) {
        mEpgDataAdapter.setSelected(item);
        notifyItemChanged(mBinding.epgData, mEpgDataAdapter);
    }

    private void checkPlay() {
        if (player().isPlaying()) onPaused();
        else onPlay();
    }

    private void onTrack(View view) {
        TrackDialog.create().type(Integer.parseInt(view.getTag().toString())).player(player()).view(mBinding.player.getSubtitleView()).show(this);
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
        int index = LiveSetting.getScale();
        String[] array = ResUtil.getStringArray(R.array.select_scale);
        setScale(index == array.length - 1 ? 0 : ++index);
    }

    private void onSpeed() {
        SpeedSettingDialog.create().player(player()).show(this);
        hideControl();
    }

    private boolean onSpeedLong() {
        PlaybackAction.toggleSpeed(player(), mBinding.widget.message);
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

    @Override
    protected void onPlaybackUrlChanged(String url) {
        if (mXray != null) mXray.mediaUrlChanged(url);
    }

    private void onXray() {
        if (service() == null || !isBindingOwner()) return;
        if (mXray.state() == XraySessionListener.RUNNING || mXray.state() == XraySessionListener.STARTING) {
            boolean waiting = isAutoXrayWaiting();
            Runnable pending = mLiveAuto.disableManually(
                    mChannel == null ? "" : liveGroupName(mChannel),
                    mChannel == null ? "" : mChannel.getName());
            mXrayPendingChannelResume = false;
            mXrayStartedFromExistingPlayback = false;
            mXrayRefreshMetadataOnDetach = mXray.state() == XraySessionListener.RUNNING;
            mXray.stop(true);
            if (waiting) restoreAutoXrayMetadata();
            if (pending != null) pending.run();
            return;
        }
        if (mLiveAuto.retry(mXray)) return;
        // An automatic request is already waiting for URL validation. Do not
        // demote it to the manual pending path, which can resolve before START.
        if (mLiveAuto.isAutomatic() && !mLiveAuto.hasResolvedRoute()) return;
        if (mChannel == null) { Notify.show(R.string.xray_live_required); return; }
        boolean existing = hasPlaybackSession();
        boolean supported = existing
                ? XrayPlaybackSession.supports(player().getUrl())
                : XrayPlaybackSession.supportsDirectLiveSource(mChannel.getCurrent());
        if (!supported) { Notify.show(R.string.xray_public_http_required); return; }
        mLiveAuto.enableManually();
        player().clearPreload();
        mXrayPendingChannelResume = !existing;
        mXrayStartedFromExistingPlayback = existing;

        boolean enabled;
        if (existing) {
            mXray.mediaUrlChanged(player().getUrl());
            enabled = mXray.enable();
        } else {
            enabled = mXray.enableForPending(mChannel.getCurrent());
        }
        if (!enabled) {
            mXrayPendingChannelResume = false;
            mXrayStartedFromExistingPlayback = false;
            Notify.show(R.string.xray_public_http_required);
        }
    }

    private void onPlayer() {
        PlayerEngineDialog.show(
                this,
                mBinding.control.action.player,
                player(),
                this::resetXrayForEngineChange);
        hideControl();
    }

    private void resetXrayForEngineChange() {
        boolean awaiting = mLiveAuto.isAwaitingPlayback();
        boolean resolved = mLiveAuto.hasResolvedRoute();
        resetXrayForPlaybackChange();
        if (!awaiting) return;
        restoreAutoXrayMetadata();
        // An unresolved URL can still complete normally. A resolved result
        // held for START was just retired, so submit a fresh resolver request
        // without auto-enabling Xray. Delivery is posted to main, after the
        // dialog has applied the newly selected ordinary engine.
        if (resolved) mLive.resumeChannelAfterXrayStart();
    }

    @Override
    protected void onXrayBindingReplaced() {
        if (mLiveAuto.isAwaitingPlayback()) {
            // A queued resolver result must not start directly after the next
            // owner claim has reset this automatic policy. Re-evaluate it on
            // return instead, using the currently saved rules.
            mXrayAutoReclaimPending = true;
            mLive.retirePendingPlayback();
            mViewModel.cancelPlaybackUrl();
        }
        resetXrayForPlaybackChange();
    }

    private void resumeRetiredAutoRequest() {
        if (!mXrayAutoReclaimPending || !isBindingOwner()) return;
        // Keep the retired-auto marker visible to prepare until it decides
        // whether to restore direct metadata or suppress it for a new match.
        mLive.refresh();
        mXrayAutoReclaimPending = false;
    }

    @Override
    public void resetXrayForPlaybackChange() {
        mLiveAuto.reset();
        mXrayPendingChannelResume = false;
        mXrayStartedFromExistingPlayback = false;
        mXrayRefreshMetadataOnDetach = false;
        if (mXray != null) mXray.begin("live:" + ++mPlaybackEpoch);
    }

    private String liveGroupName(Channel channel) {
        return channel.getGroup() == null ? "" : channel.getGroup().getName();
    }

    private boolean matchesAutoXray(Channel channel) {
        if (channel == null) return false;
        XrayPreferences preferences = new XrayPreferences(this);
        if (!preferences.isConfigured()) return false;
        XrayLiveAutoRules rules = new XrayLiveAutoRules(
                preferences.getLiveAutoGroups(), preferences.getLiveAutoChannels(), preferences.isLiveAutoBuiltinEnabled());
        return rules.matches(liveGroupName(channel), channel.getName(), channel.getShow());
    }

    private boolean isAutoXrayWaiting() {
        return mLiveAuto.isAutomatic()
                && (!mLiveAuto.hasResolvedRoute() || mXray == null || mXray.resources() == null);
    }

    private boolean shouldDeferNewLiveMetadata(Channel channel) {
        return mLiveAuto.isAutomatic() || mLiveAuto.wants(
                liveGroupName(channel), channel.getName(), matchesAutoXray(channel));
    }

    @Override
    public void prepareXrayForPlaybackChange(LivePlayRequest request) {
        boolean previousAuto = mLiveAuto.isAutomatic() || mXrayAutoReclaimPending;
        mXrayAutoReclaimPending = false;
        Channel channel = request.getChannel();
        boolean retain = mLiveAuto.prepare(liveGroupName(channel), channel.getName(),
                !request.isCatchup() && matchesAutoXray(channel));
        mXrayPendingChannelResume = false;
        mXrayStartedFromExistingPlayback = false;
        mXrayRefreshMetadataOnDetach = false;
        // Retiring a playback identity is not the same as retiring its transport.
        // Do this before the new request resolves, even when the same Core is kept.
        if (previousAuto || mLiveAuto.isAutomatic()) {
            // The retired player's timeout must not fail the new station while
            // it is resolving or waiting for Core START.
            player().reset();
            cancelXrayMetadataRequests();
            clearPlaybackDanmakuSource();
            if (retain && mXray.resources() != null && isBindingOwner()) {
                service().onXrayTransitionStarted();
            }
        }
        mXray.beginLiveAuto("live:" + ++mPlaybackEpoch, retain);
        if (mLiveAuto.isAutomatic()) {
            suppressAutoXrayArtwork();
        } else if (previousAuto) {
            restoreAutoXrayMetadata();
        }
    }

    private void suppressAutoXrayArtwork() {
        clearArtworkTarget();
        mBinding.player.setDefaultArtwork(null);
        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(true);
        setWidgetLogoSuppressed(true);
    }

    private void restoreAutoXrayMetadata() {
        if (isFinishing() || isDestroyed() || !isBindingOwner() || mChannel == null) return;
        if (mChannelAdapter != null) mChannelAdapter.setXrayLogoSuppressed(false);
        setWidgetLogoSuppressed(false);
        setArtwork();
        refreshXrayAwareMetadata();
    }

    private OkHttpClient xrayMetadataClient() {
        if (service() == null || !isBindingOwner() || mXray == null) return OkHttp.client();
        return mXray.client(OkHttp.client());
    }

    private void refreshXrayAwareMetadata() {
        if (mChannel == null || mViewModel == null || service() == null || !isBindingOwner()
                || isAutoXrayWaiting()) return;

        OkHttpClient client = xrayMetadataClient();
        if (!getHome().getEpgXml().isEmpty() && mChannel.getDataList().isEmpty()) {
            mViewModel.parseXml(getHome(), client);
        }
        mViewModel.getEpg(mChannel, client);
    }

    private void cancelXrayMetadataRequests() {
        if (mViewModel != null) mViewModel.cancelPlaybackMetadata();

        OkHttpClient normal = OkHttp.client();
        OkHttp.cancel(normal, LiveApi.METADATA_TAG);

        if (service() == null || !isBindingOwner()) return;
        OkHttpClient current = player().getPlaybackHttpClient(normal);
        if (current != null && current != normal) {
            OkHttp.cancel(current, LiveApi.METADATA_TAG);
        }
    }

    private void onDecode() {
        player().toggleDecode();
    }

    private void hideUI() {
        App.removeCallbacks(mR4);
        if (isGone(mBinding.recycler)) return;
        mBinding.recycler.setVisibility(View.GONE);
        setPosition();
    }

    private void showUI() {
        if (isVisible(mBinding.recycler) || mGroupAdapter.getItemCount() == 0) return;
        mBinding.recycler.setVisibility(View.VISIBLE);
        setPosition();
        setUITimer();
        hideEpg();
    }

    private final PlaybackService.NavigationCallback mNavigationCallback = new PlaybackService.NavigationCallback() {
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
    protected void onError(String msg) {
        mLive.playbackError(msg);
    }

    @Override
    protected void onReclaim() {
        // The old playback key is intentionally stale while auto resolution or
        // Core START is pending. Foreground return must not replace that request.
        // A real binding handoff resets the policy, so it still reclaims normally.
        if (isBindingOwner() && mLiveAuto.isAwaitingPlayback()) return;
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
                mLive.playbackEnded();
                updatePlayControl(false);
                break;
        }
    }

    @Override
    protected void onPlayingChanged(boolean isPlaying) {
        if (isPlaying || isPaused()) updatePlayControl(isPlaying);
    }

    private void updatePlayControl(boolean isPlaying) {
        mBinding.control.action.action.setText(isPlaying ? R.string.pause : R.string.play);
    }

    @Override
    protected void onSizeChanged(VideoSize size) {
        mBinding.widget.size.setText(player().getSizeText());
    }

    @Override
    public void showEpg(Channel item) {
        if (mChannel == null || mChannel.getData(mViewModel.getZoneId()).getList().isEmpty() || mEpgDataAdapter.getItemCount() == 0 || !mChannel.equals(item) || !mChannel.getGroup().equals(mGroup)) return;
        mBinding.epgData.setSelectedPosition(mChannel.getData(mViewModel.getZoneId()).getSelected());
        mBinding.epgData.setVisibility(View.VISIBLE);
        mBinding.channel.setVisibility(View.GONE);
        mBinding.group.setVisibility(View.GONE);
        mBinding.epgData.requestFocus();
    }

    @Override
    public void hideEpg() {
        mBinding.channel.setVisibility(View.VISIBLE);
        mBinding.group.setVisibility(View.VISIBLE);
        mBinding.epgData.setVisibility(View.GONE);
        mBinding.channel.requestFocus();
    }

    @Override
    public void showProgress() {
        mBinding.progress.getRoot().setVisibility(View.VISIBLE);
        App.post(mR2, 0);
        hideCenter();
        hideError();
    }

    private void hideProgress() {
        mBinding.progress.getRoot().setVisibility(View.GONE);
        App.removeCallbacks(mR2);
        Traffic.reset();
    }

    private void showError(String text) {
        PlaybackAction.hideSpeedHint(mBinding.widget.message);
        mBinding.widget.error.setVisibility(View.VISIBLE);
        mBinding.widget.text.setText(text);
        hideProgress();
    }

    private void hideError() {
        mBinding.widget.error.setVisibility(View.GONE);
        mBinding.widget.text.setText("");
    }

    private void showControl(View view) {
        mBinding.control.getRoot().setVisibility(View.VISIBLE);
        mBinding.widget.top.setVisibility(View.VISIBLE);
        App.post(view::requestFocus, 25);
        setR1Callback();
        hideInfo();
    }

    private void hideControl() {
        mBinding.control.getRoot().setVisibility(View.GONE);
        mBinding.widget.top.setVisibility(View.GONE);
        App.removeCallbacks(mR1);
    }

    private void hideCenter() {
        mBinding.widget.action.setImageResource(R.drawable.ic_widget_play);
        mBinding.widget.center.setVisibility(View.GONE);
    }

    private void showInfo() {
        showInfo(isAutoXrayWaiting());
    }

    private void showInfo(boolean deferMetadata) {
        mBinding.widget.bottom.setVisibility(View.VISIBLE);
        setR3Callback();
        setInfo(deferMetadata);
    }

    private void hideInfo() {
        mBinding.widget.bottom.setVisibility(View.GONE);
        App.removeCallbacks(mR3);
    }

    private void setTraffic() {
        Traffic.setSpeed(mBinding.progress.traffic);
        App.post(mR2, 1000);
    }

    private void setR1Callback() {
        App.post(mR1, Constant.INTERVAL_HIDE);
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

    private void setArtwork() {
        clearArtworkTarget();
        if (isFinishing() || isDestroyed()) return;
        if (mXray != null && (mXray.isActive() || isAutoXrayWaiting())) {
            mBinding.player.setDefaultArtwork(null);
            return;
        }
        mArtworkTarget = new CustomTarget<>() {
            @Override
            public void onResourceReady(@NonNull Drawable resource, @Nullable Transition<? super Drawable> transition) {
                mBinding.player.setDefaultArtwork(resource);
            }

            @Override
            public void onLoadFailed(@Nullable Drawable errorDrawable) {
                mBinding.player.setDefaultArtwork(errorDrawable);
            }
        };
        ImgUtil.load(this, mChannel.getLogo(), mArtworkTarget);
    }

    private void clearArtworkTarget() {
        if (mArtworkTarget == null) return;
        // Clearing through the application manager delegates to the target owner without
        // asking Glide to obtain a manager for an already-destroyed Activity.
        com.bumptech.glide.Glide.with(App.get()).clear(mArtworkTarget);
        mArtworkTarget = null;
    }

    private void setWidgetLogoSuppressed(boolean suppressed) {
        com.bumptech.glide.Glide.with(mBinding.widget.logo).clear(mBinding.widget.logo);
        if (suppressed || mChannel == null) {
            mBinding.widget.logo.setImageDrawable(null);
            return;
        }
        mChannel.loadLogo(mBinding.widget.logo);
    }

    @Override
    public void onItemClick(Group item) {
        mLive.selectGroup(item);
        if (!item.isKeep() || ++count < 5 || mHides.isEmpty()) return;
        PassDialog.create().show(this);
        App.removeCallbacks(mR4);
        resetPass();
    }

    @Override
    public void onItemClick(Channel item) {
        if (!item.getData(mViewModel.getZoneId()).getList().isEmpty() && item.isSelected() && mChannel != null && mChannel.equals(item) && mChannel.getGroup().equals(mGroup)) {
            showEpg(item);
        } else if (mGroup != null) {
            mGroup.setPosition(mBinding.channel.getSelectedPosition());
            mLive.selectChannel(item.group(mGroup));
            hideUI();
        }
    }

    @Override
    public boolean onLongClick(Channel item) {
        if (mGroup.isHidden()) return false;
        boolean exist = Keep.exist(item.getName());
        Notify.show(exist ? R.string.keep_del : R.string.keep_add);
        if (exist) delKeep(item);
        else addKeep(item);
        return true;
    }

    @Override
    public void onItemClick(EpgData item) {
        mLive.selectEpg(item, player().getPosition());
    }

    private void addKeep(Channel item) {
        getKeep().add(item);
        Keep keep = new Keep();
        keep.setKey(item.getName());
        keep.setType(1);
        keep.save();
    }

    private void delKeep(Channel item) {
        if (mGroup.isKeep()) mChannelAdapter.remove(item);
        if (mChannelAdapter.getItemCount() == 0) mBinding.group.requestFocus();
        getKeep().getChannel().remove(item);
        Keep.delete(item.getName());
    }

    private void setInfo() {
        setInfo(isAutoXrayWaiting());
    }

    private void setInfo(boolean deferMetadata) {
        if (!deferMetadata) mViewModel.getEpg(mChannel, xrayMetadataClient());
        mBinding.widget.play.setText("");
        mBinding.widget.name.setMaxEms(48);
        setWidgetLogoSuppressed(deferMetadata || (mXray != null && mXray.isActive()));
        mBinding.widget.line.setText(mChannel.getLine());
        mBinding.widget.name.setText(mChannel.getShow());
        mBinding.widget.number.setText(mChannel.getNumber());
        mBinding.control.action.line.setText(mChannel.getLine());
        mBinding.widget.line.setVisibility(mChannel.getLineVisible());
        mBinding.control.action.line.setVisibility(mChannel.getLineVisible());
    }

    private void onEpgLoaded(Epg epg) {
        if (mChannel == null || !mChannel.getTvgId().equals(epg.getKey())) return;
        EpgData data = epg.getEpgData();
        boolean hasTitle = !data.getTitle().isEmpty();
        mEpgDataAdapter.addAll(epg.getList());
        mBinding.widget.name.setMaxEms(hasTitle ? 12 : 48);
        mBinding.widget.play.setText(data.format());
        mLive.onEpgChanged(data);
        setWidth(epg);
    }

    private void onXmlParsed(boolean success) {
        if (mChannel != null && success && !isAutoXrayWaiting()) mViewModel.getEpg(mChannel, xrayMetadataClient());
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
        return player().isLive();
    }

    @Override
    public boolean hasPlaybackSession() {
        return mPlaybackKey != null && service() != null && isOwner() && player().hasPlaySpec();
    }

    @Override
    public boolean usesXrayLiveDeliveryGuard() { return true; }

    @Override
    public boolean isPlaybackStartPending() {
        return isBindingOwner() && mLiveAuto.isAwaitingPlayback();
    }

    @Override
    public boolean isPlaybackServiceReady() {
        return service() != null;
    }

    @Override
    public void restorePlaybackKey(@Nullable String key) {
        if (key == null || !player().hasPlaySpec() || !key.equals(player().getKey())) return;
        updateNavigationKey(mPlaybackKey = key);
    }

    @Override
    public long getPlayerPosition() {
        return player().getPosition();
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
    public void stopPlaybackForRefresh() {
        stopPlayer();
    }

    @Override
    public void startPlayback(Result result, long position, MediaMetadata metadata) {
        String url = result.getRealUrl();
        mXray.mediaUrlChanged(url);
        boolean automatic = mLiveAuto.isAutomatic();
        if (mLiveAuto.deferResolved(mXray, url, () -> {
            if (isFinishing() || isDestroyed() || !isBindingOwner()) return;
            startPlayer(mPlaybackKey = result.getRealUrl(), result, false, getHome().getTimeout(), position, metadata);
        })) return;
        // A retained transport is only ready for the new station after its own
        // URL passed the guard. First START refreshes metadata in onProxyChanged.
        if (mLiveAuto.isAutomatic()) refreshXrayAwareMetadata();
        startPlayer(mPlaybackKey = result.getRealUrl(), result, false, getHome().getTimeout(), position, metadata);
        if (automatic && !mLiveAuto.isAutomatic()) restoreAutoXrayMetadata();
    }

    @Override
    public void resetPlaybackForError(String msg) {
        boolean waiting = isAutoXrayWaiting();
        mLiveAuto.cancelRequest();
        mXrayPendingChannelResume = false;
        mXrayStartedFromExistingPlayback = false;
        mXrayRefreshMetadataOnDetach = false;
        if (mXray != null) mXray.stop(false);
        PlaybackReset.afterError(player());
        if (waiting) restoreAutoXrayMetadata();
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
        mBinding.channel.setSelectedPosition(Math.max(group.getPosition(), 0));
    }

    @Override
    public void renderChannelSelection(Channel channel) {
        renderChannelSelection(channel, false);
    }

    @Override
    public void renderChannelSelection(Channel channel, boolean newPlayback) {
        App.post(mR0, 100);
        mChannel = channel;
        // Selection precedes the request hook. Neither a new automatic
        // candidate nor a station leaving automatic routing may use the old route.
        if (newPlayback && shouldDeferNewLiveMetadata(channel)) {
            suppressAutoXrayArtwork();
            showInfo(true);
        } else {
            setArtwork();
            showInfo();
        }
    }

    @Override
    public void renderLineSelection(Channel channel, boolean show) {
        if (shouldDeferNewLiveMetadata(channel)) {
            suppressAutoXrayArtwork();
            if (show) showInfo(true);
            else setInfo(true);
        } else if (show) showInfo();
        else setInfo();
    }

    @Override
    public void renderEpgSelection(EpgData data) {
        setSelected(data);
    }

    @Override
    public void renderPlaybackMetadata(MediaMetadata metadata) {
        if (service() != null && isOwner()) player().setMetadata(metadata);
        mBinding.widget.title.setText(metadata.displayTitle);
        mBinding.widget.title.setSelected(true);
    }

    @Override
    public void showCatchupReady(EpgData data) {
        Notify.show(getString(R.string.play_ready, data.getTitle()));
    }

    private void resetAdapter() {
        mBinding.control.action.line.setVisibility(View.GONE);
        mBinding.widget.title.setText("");
        mEpgDataAdapter.clear();
        mChannelAdapter.clear();
        // No proxy-detach callback is guaranteed while automatic START is pending.
        mChannelAdapter.setXrayLogoSuppressed(false);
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
                Notify.show(msg);
                hideProgress();
            }
        };
    }

    @Override
    public void setLive(Live item) {
        boolean retiringAuto = mLiveAuto.isAutomatic() || mXrayAutoReclaimPending;
        mXrayAutoReclaimPending = false;
        if (retiringAuto) {
            mViewModel.cancelPlaybackUrl();
            cancelXrayMetadataRequests();
            clearArtworkTarget();
            mBinding.player.setDefaultArtwork(null);
            // Do not let a detach callback reload the retiring source's logo.
            mChannel = null;
            setWidgetLogoSuppressed(false);
        }
        resetXrayForPlaybackChange();
        if (item.isSelected()) item.getGroups().clear();
        LiveConfig.get().setHome(item);
        player().reset();
        player().clear();
        player().stop();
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

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        switch (event.getType()) {
            case LIVE -> setLive(getHome());
            case PLAYER -> mLive.refresh();
        }
    }

    private void setTrackVisible() {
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

    private void seek(long time) {
        mKeyDown.reset();
        seekTo(time);
    }

    private void onPaused() {
        controller().pause();
    }

    private void onPlay() {
        controller().play();
    }

    private View getFocus2() {
        return mFocus2 == null || mFocus2.getVisibility() != View.VISIBLE ? mBinding.control.action.config : mFocus2;
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (isVisible(mBinding.control.getRoot())) setR1Callback();
        if (isVisible(mBinding.control.getRoot())) mFocus2 = getCurrentFocus();
        if (mKeyDown.hasEvent(event) && service() != null) mKeyDown.onKeyDown(event);
        return super.dispatchKeyEvent(event);
    }

    @Override
    public void setUITimer() {
        App.post(mR4, Constant.INTERVAL_HIDE);
    }

    @Override
    public boolean dispatch(boolean check) {
        return !check || isGone(mBinding.recycler) && isGone(mBinding.control.getRoot());
    }

    @Override
    public void onShow(String number) {
        mBinding.widget.digital.setText(number);
        mBinding.widget.digital.setVisibility(View.VISIBLE);
    }

    @Override
    public void onFind(String number) {
        mBinding.widget.digital.setVisibility(View.GONE);
        setPosition(LiveConfig.get().findByChannelNumber(number, mGroupAdapter.unmodifiableList()));
    }

    @Override
    public void onSeeking(long time) {
        if (player().isLive()) return;
        mBinding.widget.center.setVisibility(View.VISIBLE);
        mBinding.widget.duration.setText(player().getDurationTime());
        mBinding.widget.position.setText(player().getPositionTime(time));
        mBinding.widget.action.setImageResource(time > 0 ? R.drawable.ic_widget_forward : R.drawable.ic_widget_rewind);
        hideProgress();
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
    public void onKeyLeft(long time) {
        if (player().isLive()) prevLine();
        else App.post(() -> seek(time), 250);
    }

    @Override
    public void onKeyRight(long time) {
        if (player().isLive()) nextLine(true);
        else App.post(() -> seek(time), 250);
    }

    @Override
    public void onKeyCenter() {
        hideInfo();
        showUI();
    }

    @Override
    public void onMenu() {
        showControl(getFocus2());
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
    protected void onStart() {
        super.onStart();
        if (isBindingOwner()) mLiveAuto.resume(mXray);
        mClock.stop().start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // If the old playback key was null, upstream may not invoke onReclaim.
        // A normal reclaim/selection already consumes the flag in prepare.
        resumeRetiredAutoRequest();
        // onStart may run before the binding is reclaimed. Un-suspend only
        // after super.onResume() has had a chance to claim the player.
        if (isBindingOwner()) mLiveAuto.resume(mXray);
    }

    @Override
    protected void onStop() {
        boolean preservePlayback = !isFinishing()
                && !PlayerSetting.isBackgroundOff()
                && service() != null
                && isOwner()
                && player().hasPlaySpec();
        mLiveAuto.suspend(!isFinishing() && isBindingOwner() && !hasPlaybackSession());
        mXrayPendingChannelResume = false;
        mXrayStartedFromExistingPlayback = false;
        mXrayRefreshMetadataOnDetach = false;
        if (mXray != null) mXray.stop(preservePlayback);
        super.onStop();
        if (PlayerSetting.isBackgroundOff()) mClock.stop();
    }

    @Override
    protected void onBackInvoked() {
        if (isVisible(mBinding.control.getRoot())) {
            hideControl();
        } else if (isVisible(mBinding.widget.bottom)) {
            hideInfo();
        } else if (isVisible(mBinding.recycler)) {
            hideUI();
        } else {
            if (isTaskRoot()) startActivity(new Intent(this, HomeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
            super.onBackInvoked();
        }
    }

    @Override
    protected void onDestroy() {
        clearArtworkTarget();
        mLiveAuto.reset();
        if (mXray != null) mXray.close();
        mClock.release();
        Source.get().exit();
        App.removeCallbacks(mR0, mR1, mR2, mR3, mR4);
        super.onDestroy();
    }
}
