package com.fongmi.android.tv.ui.activity;

import android.annotation.SuppressLint;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.IBinder;
import android.view.KeyEvent;
import android.view.View;

import androidx.lifecycle.ViewModel;
import androidx.lifecycle.ViewModelProvider;
import androidx.media3.common.C;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.Player;
import androidx.media3.ui.PlayerSeekView;
import androidx.media3.ui.PlayerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Sub;
import com.fongmi.android.tv.databinding.ActivityCastBinding;
import com.fongmi.android.tv.dlna.CastAction;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.playback.PlaybackAction;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.service.DLNARendererService;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.ui.custom.VodInput;
import com.fongmi.android.tv.ui.dialog.DecoderSettingDialog;
import com.fongmi.android.tv.ui.dialog.PlayerEngineDialog;
import com.fongmi.android.tv.ui.dialog.SpeedSettingDialog;
import com.fongmi.android.tv.ui.dialog.TrackDialog;
import com.fongmi.android.tv.utils.Clock;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Traffic;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;
import org.jupnp.support.contentdirectory.DIDLParser;

public class CastActivity extends PlaybackActivity implements VodInput.Listener {

    public static final class CastState extends ViewModel {
        private static final int MAX_DEFERRED_CASTS = 16;
        private record DeferredCast(Intent intent, CastAction action, String request) {}
        private final java.util.LinkedHashMap<String, DeferredCast> deferred = new java.util.LinkedHashMap<>();
        private CastAction action;
        private String transportRequest;
        private boolean startPending;

        private void replace(CastAction action, String transportRequest) {
            deferred.clear();
            this.action = action;
            this.transportRequest = transportRequest;
            startPending = true;
        }

        private void defer(Intent intent, CastAction action, String request) {
            // UUID arrival order is not authoritative. Retain a bounded set
            // until the real renderer can identify its current valid request.
            if (deferred.containsKey(request)) return;
            if (deferred.size() >= MAX_DEFERRED_CASTS) deferred.remove(deferred.keySet().iterator().next());
            deferred.put(request, new DeferredCast(intent, action, request));
        }

        private boolean hasDeferred() {
            return !deferred.isEmpty();
        }

        private DeferredCast takeDeferred(DLNARendererService renderer) {
            DeferredCast selected = null;
            for (DeferredCast candidate : deferred.values()) {
                if (!renderer.mayStartCast(candidate.request(), candidate.action().getCurrentURI())) continue;
                selected = candidate;
                break;
            }
            deferred.clear();
            return selected;
        }
    }

    private final Object mDlnaOwner = new Object();
    private CastState mCastState;
    private ActivityCastBinding mBinding;
    private DLNARendererService mRenderer;
    private RendererConnection mRendererConnection;
    private VodInput mInput;
    private SpeedPressOwner mSpeedPressOwner;
    private String mPlaybackKey;
    private CastAction mAction;
    private String mAppliedTransportRequest;
    private Object mCastPlaybackEpoch;
    private Runnable mR1;
    private Runnable mR2;
    private Clock mClock;
    private boolean bound;
    private boolean castBindingsStarted;
    private boolean playbackReady;
    private boolean castPending;
    private int scale;

    private record SpeedPressOwner(PlaybackService service, String key) {}

    @Override
    protected boolean customWall() {
        return false;
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityCastBinding.inflate(getLayoutInflater());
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
        playbackReady = true;
        castPending = true;
        applyPendingCast();
        startTrafficUpdates();
    }

    @Override
    protected boolean closeOnPlaybackReplacement() {
        return true;
    }

    @Override
    public void onServiceDisconnected(ComponentName name) {
        mCastPlaybackEpoch = null;
        cancelCastControls();
        playbackReady = false;
        App.removeCallbacks(mR2);
        super.onServiceDisconnected(name);
    }

    @Override
    protected void onPlaybackBindingReplaced() {
        mCastPlaybackEpoch = null;
        cancelCastControls();
        App.removeCallbacks(mR2);
        super.onPlaybackBindingReplaced();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        if (!hasFocus) cancelCastControls();
        super.onWindowFocusChanged(hasFocus);
    }

    private void cancelCastControls() {
        cancelControlScrub();
        if (mInput != null) mInput.cancelControls();
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyPendingCast();
        startTrafficUpdates();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        CastAction action = intent.getParcelableExtra(CastAction.KEY_EXTRA);
        if (action == null || isFinishing() || isDestroyed()) return;
        String request = intent.getStringExtra(CastAction.KEY_TRANSPORT_REQUEST);
        // A delayed internal intent cannot retire an already valid replacement.
        if (request != null) {
            if (mRenderer == null) {
                mCastState.defer(intent, action, request);
                bindCastPlayback(null);
                return;
            }
            if (!mRenderer.mayStartCast(request, action.getCurrentURI())) return;
        }
        cancelCastControls();
        setPlaybackIntent(intent);
        mCastState.replace(action, request);
        castPending = true;
        bindCastPlayback(null);
        applyPendingCast();
    }

    private void applyPendingCast() {
        // A second cast can arrive before the first service bind or while another screen owns playback.
        if (!playbackReady || service() == null || !isBindingOwner()
                || isFinishing() || isDestroyed()) return;
        if (mCastState.hasDeferred()) {
            if (mRenderer == null) return;
            var accepted = mCastState.takeDeferred(mRenderer);
            if (accepted != null) {
                cancelCastControls();
                setPlaybackIntent(accepted.intent());
                mCastState.replace(accepted.action(), accepted.request());
                castPending = true;
            } else if (mCastState.action == null && mAction == null) {
                castPending = false;
                showError(getString(R.string.content_empty));
                return;
            }
        }
        if (!castPending) return;
        CastAction action = mCastState.action;
        String request = mCastState.transportRequest;
        if (action == null) return;
        if (request != null) {
            // Internal renderer launches wait until both ordinary services
            // are bound. Stop/Pause or a newer selection may have cancelled
            // this request while Android was delivering its Activity.
            if (mRenderer == null) return;
            boolean valid = mCastState.startPending
                    ? mRenderer.claimCastStart(mDlnaOwner, request, action.getCurrentURI())
                    : mRenderer.ownsCastRequest(request, action.getCurrentURI());
            if (!valid) {
                castPending = false;
                if (mAction == null) showError(getString(R.string.content_empty));
                return;
            }
        }
        castPending = false;
        applyCastAction();
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mCastState = new ViewModelProvider(this).get(CastState.class);
        if (savedInstanceState == null && mCastState.action == null && !mCastState.hasDeferred()) {
            CastAction action = getIntent().getParcelableExtra(CastAction.KEY_EXTRA);
            if (action != null) mCastState.replace(action, getIntent().getStringExtra(CastAction.KEY_TRANSPORT_REQUEST));
        }
        if (mCastState.action != null || mCastState.hasDeferred()) bindCastPlayback(savedInstanceState);
        mClock = Clock.create(mBinding.widget.clock);
        mInput = VodInput.create(this, this);
        mInput.setFullscreen(true);
        mR1 = this::hideControl;
        mR2 = this::setTraffic;
        setVideoView();
        if (!castBindingsStarted || ((mCastState.transportRequest != null || mCastState.hasDeferred()) && !bound)) {
            // A saved Activity may have lost its in-memory queue. Do not replay its original
            // Intent or claim another screen's player; wait for a fresh cast.
            hideControl();
            showError(getString(R.string.content_empty));
        }
    }

    private void bindCastPlayback(Bundle savedInstanceState) {
        if (!castBindingsStarted) {
            castBindingsStarted = true;
            super.initView(savedInstanceState);
        }
        // A later explicit ordinary cast may recover a terminal renderer
        // binding failure. Never duplicate a still-tracked binding.
        if (bound || mRendererConnection != null) return;
        RendererConnection connection = new RendererConnection();
        mRendererConnection = connection;
        try {
            bound = bindService(new Intent(this, DLNARendererService.class), connection, Context.BIND_AUTO_CREATE);
        } catch (SecurityException | IllegalStateException unavailable) {
            bound = false;
        }
        if (!bound) retireRendererBinding();
    }

    @Override
    @SuppressLint("ClickableViewAccessibility")
    protected void initEvent() {
        mBinding.control.action.text.setOnClickListener(this::onTrack);
        mBinding.control.action.audio.setOnClickListener(this::onTrack);
        mBinding.control.action.video.setOnClickListener(this::onTrack);
        mBinding.control.action.scale.setOnClickListener(view -> onScale());
        mBinding.control.action.speed.setOnClickListener(view -> onSpeed());
        mBinding.control.action.speed.setUpListener(this::onSpeedAdd);
        mBinding.control.action.speed.setDownListener(this::onSpeedSub);
        mBinding.control.action.reset.setOnClickListener(view -> onReset());
        mBinding.control.action.player.setOnClickListener(view -> onPlayer());
        mBinding.control.action.decoder.setOnClickListener(view -> onDecoder());
        mBinding.control.action.speed.setOnLongClickListener(view -> onSpeedLong());
        mBinding.video.setOnTouchListener((view, event) -> castBindingsStarted && mInput.onTouchEvent(event));
    }

    private void setVideoView() {
        setSeekNextFocusDown(R.id.reset);
        setScale(scale = PlayerSetting.getScale());
        setActionFocusBoundary(mBinding.control.action.getRoot());
        PlayerEngineDialog.setText(mBinding.control.action.player);
    }

    private String getName() {
        try {
            return new DIDLParser().parse(mAction.getCurrentURIMetaData()).getItems().get(0).getTitle();
        } catch (Exception e) {
            return mAction.getCurrentURI();
        }
    }

    private void applyCastAction() {
        cancelCastControls();
        mAction = mCastState.action;
        if (mAction == null) return;
        mAppliedTransportRequest = mCastState.transportRequest;
        mBinding.widget.title.setText(getName());
        mBinding.widget.title.setSelected(true);
        boolean restart = mCastState.startPending;
        mCastState.startPending = false;
        if (!restart && mAction.getCurrentURI().equals(player().getKey()) && !player().isEmpty()) restorePlayback();
        else if (restart || mAppliedTransportRequest == null) startMedia();
        else {
            // An already-consumed renderer request is not authorization to
            // restart a stopped/lost item on Activity or service recreation.
            // A fresh ordinary remote Play creates a new owned request.
            showError(getString(R.string.content_empty));
        }
    }

    private void restorePlayback() {
        String key = mAction.getCurrentURI();
        if (mRenderer != null) mRenderer.activateDlna(mDlnaOwner, key, mAppliedTransportRequest);
        if (!registerCastPlayback(key)) return;
        mPlaybackKey = key;
        setPlaybackMode();
        setTrackVisible();
        notifyPrepared();
    }

    private void startMedia() {
        start(C.TIME_UNSET, true);
    }

    private void start(long startPositionMs) {
        start(startPositionMs, false);
    }

    private void start(long startPositionMs, boolean fresh) {
        cancelCastControls();
        String key = mAction.getCurrentURI();
        if (mRenderer != null) mRenderer.activateDlna(mDlnaOwner, key, mAppliedTransportRequest);
        // The remote can select another item after claimCastStart() but
        // before the actual start. Do not prepare or change settings for it.
        if (!registerCastPlayback(key)) return;
        mPlaybackKey = key;
        if (fresh) {
            hideError();
            hideControl();
            player().setSpeed(1.0f);
            player().setRepeatOne(false);
        }
        startPlayer(mPlaybackKey, mAction.result(), false, Constant.TIMEOUT_PLAY, startPositionMs, buildMetadata());
    }

    private boolean registerCastPlayback(String key) {
        Object epoch = new Object();
        if (mAppliedTransportRequest == null) {
            mCastPlaybackEpoch = epoch;
            return true;
        }
        if (mRenderer == null || service() == null || !isBindingOwner() || player().isReleased()) return false;
        // Keep the old transport from retaining an Activity or a service.
        var activity = new java.lang.ref.WeakReference<>(this);
        var service = new java.lang.ref.WeakReference<>(service());
        var manager = new java.lang.ref.WeakReference<>(player());
        boolean registered = mRenderer.registerPlaybackRetirement(mDlnaOwner, key, mAppliedTransportRequest, () -> {
            CastActivity current = activity.get();
            if (current == null || current.mCastPlaybackEpoch != epoch ||
                    service.get() == null || current.service() != service.get() ||
                    manager.get() == null || current.player() != manager.get() ||
                    !java.util.Objects.equals(key, current.mPlaybackKey) ||
                    current.isFinishing() || current.isDestroyed() ||
                    !current.isNativePlaybackCurrent() || current.player().isReleased()) return;
            current.mCastPlaybackEpoch = null;
            current.cancelCastControls();
            current.player().stop();
            current.hideProgress();
        });
        // A failed stale start must leave the previous playback's queued
        // retirement valid. Only a genuinely accepted start replaces it.
        if (registered) mCastPlaybackEpoch = epoch;
        return registered;
    }

    private void setPlaybackMode() {
        PlayerEngineDialog.setText(mBinding.control.action.player, player());
    }

    private void setScale(int scale) {
        mBinding.player.setResizeMode(PlayerSetting.getScaleMode(scale));
        mBinding.control.action.scale.setText(ResUtil.getStringArray(R.array.select_scale)[scale]);
    }

    private void onScale() {
        if (!ownsCastPlayback()) return;
        scale = (scale + 1) % ResUtil.getStringArray(R.array.select_scale).length;
        setScale(scale);
    }

    private void onSpeed() {
        if (!ownsCastPlayback()) return;
        SpeedSettingDialog.create().show(this);
        hideControl();
    }

    private void onSpeedAdd() {
        if (ownsCastPlayback()) PlaybackAction.adjustSpeed(player(), mBinding.widget.message, true);
    }

    private void onSpeedSub() {
        if (ownsCastPlayback()) PlaybackAction.adjustSpeed(player(), mBinding.widget.message, false);
    }

    private boolean onSpeedLong() {
        if (ownsCastPlayback()) PlaybackAction.toggleSpeed(player(), mBinding.widget.message);
        return true;
    }

    private boolean ownsCastPlayback() {
        return playbackReady && mAction != null && mPlaybackKey != null && !castPending
                && !isFinishing() && !isDestroyed() && isNativePlaybackCurrent();
    }

    private void onReset() {
        if (!ownsCastPlayback() || player().isEmpty()) return;
        long position = player().getPosition();
        start(position > 0 ? position : C.TIME_UNSET);
    }

    private void onPlayer() {
        if (!ownsCastPlayback()) return;
        PlayerEngineDialog.show(this);
        hideControl();
    }

    private void onDecoder() {
        if (!ownsCastPlayback()) return;
        DecoderSettingDialog.create().show(this);
        hideControl();
    }

    private void onTrack(View view) {
        if (!ownsCastPlayback()) return;
        TrackDialog.create().type(Integer.parseInt(view.getTag().toString())).show(this);
        hideControl();
    }

    private void onToggle() {
        if (!ownsCastPlayback()) return;
        if (isVisible(mBinding.control.getRoot())) hideControl();
        else showControl();
    }

    private void showProgress() {
        hideCenter();
        mBinding.progress.getRoot().setVisibility(View.VISIBLE);
        startTrafficUpdates();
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

    private void showInfo() {
        if (isVisible(mBinding.progress.getRoot())) return;
        mBinding.widget.top.setVisibility(View.VISIBLE);
        mBinding.widget.center.setVisibility(View.VISIBLE);
        mBinding.widget.duration.setText(player().getDurationTime());
        mBinding.widget.position.setText(player().getPositionTime(0));
    }

    private void hideInfo() {
        mBinding.progress.getRoot().setAlpha(1f);
        mBinding.widget.top.setVisibility(View.GONE);
        mBinding.widget.center.setVisibility(View.GONE);
    }

    private void showControl() {
        if (!ownsCastPlayback()) return;
        cancelCastControls();
        mBinding.control.getRoot().setVisibility(View.VISIBLE);
        mBinding.control.action.reset.requestFocus();
        setR1Callback();
    }

    private void hideControl() {
        cancelControlScrub();
        mBinding.control.getRoot().setVisibility(View.GONE);
        App.removeCallbacks(mR1);
    }

    private void hideCenter() {
        mBinding.widget.statusIcon.setImageResource(R.drawable.ic_widget_play);
        hideInfo();
    }

    private boolean canPollCastTraffic() {
        return ownsCastPlayback() && canUpdateTraffic(mBinding.progress.getRoot());
    }

    private void startTrafficUpdates() {
        if (canPollCastTraffic()) App.post(mR2, 0);
    }

    private void setTraffic() {
        if (!canPollCastTraffic()) return;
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

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        if (!ownsCastPlayback()) return;
        if (event.getType() == RefreshEvent.Type.PLAYER) onReset();
        else if (event.getType() == RefreshEvent.Type.SUBTITLE) player().setSub(Sub.from(event.getPath()));
    }

    private void setTrackVisible() {
        mBinding.control.action.text.setVisibility(player().haveTrack(C.TRACK_TYPE_TEXT) || player().isVod() ? View.VISIBLE : View.GONE);
        mBinding.control.action.audio.setVisibility(player().haveTrack(C.TRACK_TYPE_AUDIO) || player().isAudioSubtitleTranslationEnabled() ? View.VISIBLE : View.GONE);
        mBinding.control.action.video.setVisibility(player().haveTrack(C.TRACK_TYPE_VIDEO) ? View.VISIBLE : View.GONE);
    }

    private MediaMetadata buildMetadata() {
        String title = mBinding.widget.title.getText().toString();
        return MediaItemFactory.buildMetadata(title, "", "");
    }

    private void onPaused() {
        mInput.cancelSeek();
        controller().pause();
    }

    private void onPlay() {
        mInput.cancelSeek();
        if (isEnded()) controller().seekTo(0);
        if (!player().isEmpty() && isIdle()) controller().prepare();
        controller().play();
    }

    private void notifyPrepared() {
        if (isFinishing() || isDestroyed() || service() == null || player().isEmpty() ||
                mRenderer == null || !java.util.Objects.equals(mPlaybackKey, player().getKey())) return;
        mRenderer.onPrepared(mDlnaOwner, mPlaybackKey);
    }

    private final class RendererConnection implements ServiceConnection {
        private boolean current() {
            return bound && mRendererConnection == this && !isFinishing() && !isDestroyed();
        }

        @Override
        public void onServiceConnected(ComponentName name, IBinder binder) {
            if (!current()) return;
            if (!(binder instanceof DLNARendererService.LocalBinder local) || local.getService() == null) {
                rendererUnavailable();
                return;
            }
            mRenderer = local.getService();
            applyPendingCast();
            mRenderer.activateDlna(mDlnaOwner, mPlaybackKey, mAppliedTransportRequest);
            notifyPrepared();
        }

        @Override
        public void onServiceDisconnected(ComponentName name) {
            if (current()) mRenderer = null;
        }

        @Override public void onBindingDied(ComponentName name) {
            if (current()) rendererUnavailable();
        }

        @Override public void onNullBinding(ComponentName name) {
            if (current()) rendererUnavailable();
        }
    }

    private final PlaybackService.NavigationCallback mNavigationCallback = new PlaybackService.NavigationCallback() {
        @Override
        public void onStop() {
            finish();
        }
    };

    @Override
    protected void onPrepare() {
        setPlaybackMode();
        notifyPrepared();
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
        if (mRenderer != null) mRenderer.notifyError(mDlnaOwner, mPlaybackKey);
        player().resetTrack();
        player().reset();
        player().stop();
        showError(msg);
    }

    @Override
    protected boolean onRefresh() {
        onReset();
        return true;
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
                checkEnded();
                break;
        }
    }

    private void checkEnded() {
        // The controller can deliver the old item's end after the replacement begins buffering.
        if (!ownsCastPlayback()) return;
        var current = player();
        if (current.isReleased() || current.getPlaybackState() != Player.STATE_ENDED) return;
        if (isVisible(mBinding.progress.getRoot())) hideProgress();
        CastAction next = mRenderer != null ? mRenderer.consumeNext(mDlnaOwner, mPlaybackKey) : null;
        if (next == null) return;
        mCastState.replace(next, next.getTransportRequest());
        castPending = true;
        applyPendingCast();
    }

    @Override
    protected void onPlayingChanged(boolean isPlaying) {
        if (isPlaying) hideCenter();
        else if (isPaused()) showInfo();
    }

    @Override
    public void onPlayWhenReadyChanged(boolean playWhenReady, int reason) {
        if (!playWhenReady && isOwner()) cancelCastControls();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        KeyEvent playbackEvent = pairPlaybackKeyRelease(event);
        if (!castBindingsStarted) return super.dispatchKeyEvent(event);
        // Cast uses the same ordinary remote press ownership as VOD. A release
        // from before Back, a different remote, a retired cast or a canceled key
        // cannot open the control rail or cancel a new player's seek.
        boolean ownsPlayback = ownsCastPlayback();
        if (event.getKeyCode() == KeyEvent.KEYCODE_MENU) {
            mInput.onMenuKey(event, ownsPlayback, this::onToggle);
            if (ownsPlayback && isVisible(mBinding.control.getRoot())) setR1Callback();
            return true;
        }
        if (!ownsPlayback) {
            cancelCastControls();
            return super.dispatchKeyEvent(event);
        }
        if (isVisible(mBinding.control.getRoot())) setR1Callback();
        if (isGone(mBinding.control.getRoot()) && mInput.onKeyEvent(playbackEvent)) return true;
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean canSeek() {
        return ownsCastPlayback() && controller() != null && !player().isEmpty()
                && controller().isCommandAvailable(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM);
    }

    @Override
    public void onSeeking(long time) {
        if (!canSeek()) return;
        // Cover the loading indicator without changing the underlying buffering state.
        mBinding.progress.getRoot().setAlpha(0f);
        mBinding.widget.center.setVisibility(View.VISIBLE);
        mBinding.widget.duration.setText(player().getDurationTime());
        mBinding.widget.position.setText(player().getPositionTime(time));
        mBinding.widget.statusIcon.setImageResource(time > 0 ? R.drawable.ic_widget_forward : R.drawable.ic_widget_rewind);
    }

    @Override
    public void onSeekEnd(long time) {
        hideCenter();
        if (canSeek()) seekTo(time);
    }

    @Override
    public void onSeekCancel() {
        hideCenter();
    }

    @Override
    public boolean onSpeedPressStart() {
        if (!ownsCastPlayback() || !player().isPlaying()) return false;
        SpeedPressOwner owner = new SpeedPressOwner(service(), mPlaybackKey);
        if (!PlaybackAction.startSpeedPress(player(), mBinding.widget.message)) return false;
        mSpeedPressOwner = owner;
        return true;
    }

    @Override
    public void onSpeedPressEnd() {
        SpeedPressOwner owner = mSpeedPressOwner;
        mSpeedPressOwner = null;
        // The old gesture must not restore a speed on another screen's playback.
        if (owner != null && owner.service() == service() && owner.key().equals(mPlaybackKey) && isNativePlaybackCurrent()) {
            PlaybackAction.endSpeedPress(player(), mBinding.widget.message);
        } else {
            PlaybackAction.hideSpeedHint(mBinding.widget.message);
        }
    }

    @Override
    public void onKeyUp() {
        showControl();
    }

    @Override
    public void onKeyDown() {
        showControl();
    }

    @Override
    public void onKeyCenter() {
        var active = controller();
        if (!ownsCastPlayback() || active == null || player().isEmpty()) return;
        // Current engine state can precede the controller's queued state update.
        int state = player().getPlaybackState();
        if (active.getPlayWhenReady() && (state == Player.STATE_BUFFERING || state == Player.STATE_READY)) onPaused();
        else onPlay();
        hideControl();
    }

    @Override
    public void onSingleTap() {
        onToggle();
    }

    @Override
    public void onDoubleTap() {
        onKeyCenter();
    }

    @Override
    protected void onStart() {
        super.onStart();
        mClock.stop().start();
        // Lifecycle ON_START may be reported after this method returns.
        if (isVisible(mBinding.progress.getRoot())) App.post(mR2, 0);
    }

    @Override
    protected void onPause() {
        cancelCastControls();
        super.onPause();
    }

    @Override
    protected void onStop() {
        cancelCastControls();
        super.onStop();
        App.removeCallbacks(mR2);
        if (PlayerSetting.isBackgroundOff()) mClock.stop();
    }

    @Override
    protected void onBackInvoked() {
        if (mInput != null) mInput.cancelMenuPress();
        if (isVisible(mBinding.control.getRoot())) {
            hideControl();
        } else if (mInput.hasPendingSeek() || isVisible(mBinding.widget.center)) {
            // A buffering event can hide the preview before the seek commits.
            mInput.cancelSeek();
            hideCenter();
        } else {
            super.onBackInvoked();
        }
    }

    private void releaseRenderer() {
        if (mRenderer != null && !isChangingConfigurations()) mRenderer.deactivateDlna(mDlnaOwner, mPlaybackKey);
        if (bound) retireRendererBinding();
        else mRenderer = null;
    }

    private void rendererUnavailable() {
        retireRendererBinding();
        if (((castPending && mCastState.transportRequest != null) || mCastState.hasDeferred())
                && mAction == null && !isFinishing() && !isDestroyed())
            showError(getString(R.string.content_empty));
    }

    private void retireRendererBinding() {
        RendererConnection connection = mRendererConnection;
        mRendererConnection = null;
        bound = false;
        mRenderer = null;
        // Android requires releasing its tracking even after bindService
        // returns false. A later explicit command creates a new connection.
        if (connection != null) {
            try { unbindService(connection); }
            catch (IllegalArgumentException ignored) { }
        }
    }

    @Override
    protected void onDestroy() {
        mCastPlaybackEpoch = null;
        cancelCastControls();
        mClock.release();
        releaseRenderer();
        App.removeCallbacks(mR1, mR2);
        super.onDestroy();
    }
}
