package com.fongmi.android.tv.ui.activity;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.util.Log;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.widget.TextView;

import androidx.activity.result.ActivityResult;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.content.ContextCompat;
import androidx.lifecycle.Lifecycle;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.Observer;
import androidx.lifecycle.ViewModelProvider;
import androidx.media3.common.C;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.DiscMenuState;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackCompletion;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.SeekPosition;
import androidx.media3.common.VideoSize;
import androidx.media3.exoplayer.iso.IsoDiscPreparation;
import androidx.media3.session.MediaController;
import androidx.media3.ui.DefaultTimeBar;
import androidx.media3.ui.PlayerSeekView;
import androidx.media3.ui.DiscMenuKeyDispatcher;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;
import androidx.media3.ui.TimeBar;
import androidx.media3.ui.danmaku.Danmaku;
import androidx.media3.ui.danmaku.DanmakuConfig;
import androidx.media3.ui.danmaku.DanmakuPlayerViewController;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.SiteApi;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.playback.ExternalPlayback;
import com.fongmi.android.tv.playback.PlaybackIntent;
import com.fongmi.android.tv.player.LiveDanmaku;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.player.danmaku.BiliFetcher;
import com.fongmi.android.tv.player.danmaku.IQIYIFetcher;
import com.fongmi.android.tv.player.danmaku.MGTVFetcher;
import com.fongmi.android.tv.player.danmaku.QQFetcher;
import com.fongmi.android.tv.player.danmaku.YoukuFetcher;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.player.subtitle.SubtitleExport;
import com.fongmi.android.tv.player.subtitle.SubtitleTranslation;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.service.PlaybackServiceConnection;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.setting.OutputSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.SubtitleSetting;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.custom.BrowserWebView;
import com.fongmi.android.tv.ui.dialog.CloudflareDialog;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.PlaybackKeyEvents;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.UrlUtil;
import com.fongmi.android.tv.utils.Util;
import com.github.catvod.crawler.SpiderDebug;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Prefers;
import com.github.catvod.utils.Task;
import com.github.catvod.utils.UriUtil;
import com.google.common.util.concurrent.ListenableFuture;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.LongConsumer;

public abstract class PlaybackActivity extends BaseActivity implements MediaController.Listener, DiscMenuController.Listener, ServiceConnection {

    private static final String STATE_SUBTITLE_EXPORT = "subtitleExport";
    private static final String STATE_SUBTITLE_EXPORT_ID = "subtitleExportId";

    private final ActivityResultLauncher<Intent> subtitleExport = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), this::onSubtitleExportResult);
    @Nullable private PendingSubtitleExport pendingSubtitleExport;
    @Nullable private PendingSubtitleExport tvSubtitlePermission;
    @Nullable private okhttp3.Call.Factory danmakuScope;
    private final DanmakuPlayerViewController danmakuController = new DanmakuPlayerViewController(List.of(BiliFetcher.INSTANCE, IQIYIFetcher.INSTANCE, MGTVFetcher.INSTANCE, QQFetcher.INSTANCE, YoukuFetcher.INSTANCE));
    private final LiveDanmaku liveDanmaku = new LiveDanmaku(danmakuController::post, this::clearDanmaku, this::onDanmakuState);
    private final List<ServiceReadyObserver<?>> serviceReadyObservers = new ArrayList<>();
    private final MutableLiveData<PlayerManager> playbackPlayerState = new MutableLiveData<>(null);
    private final List<Runnable> foreverObserverRemovers = new ArrayList<>();
    private final DiscMenuKeyDispatcher discMenuKeys = new DiscMenuKeyDispatcher();
    private final PlaybackKeyEvents playbackKeys = new PlaybackKeyEvents();
    private final PlaybackCompletion playbackCompletion = new PlaybackCompletion();
    @Nullable private SharedPreferences backgroundPrefs;
    private final Runnable applyBackgroundSetting = this::applyBackgroundPlaybackOff;
    private final SharedPreferences.OnSharedPreferenceChangeListener backgroundSetting = this::onBackgroundPreferenceChanged;
    private ListenableFuture<MediaController> mControllerFuture;
    private MediaController mController;
    private PlaybackService mService;
    private PlaybackServiceConnection serviceConnection;
    private PlaybackResume pendingResume;
    private boolean playbackReplaced;
    @Nullable private BrowserWebView webView;
    @Nullable private CloudflareDialog webChallengeDialog;
    @Nullable private ViewGroup webChallengeParent;
    @Nullable private ViewGroup.LayoutParams webChallengeParams;
    private int webChallengeIndex;
    private boolean resumeWebPlaybackOnResume;
    private MediaItem webMediaItem;
    private int webPlaybackState;
    private boolean initialized;
    private boolean audioOnly;
    private boolean scrubbing;
    @Nullable private LongConsumer scrubCommit;
    private boolean redirect;
    private boolean stop;
    private boolean lock;

    @Override
    protected void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        watchBackgroundPlayback();
        if (savedInstanceState == null) return;
        String name = savedInstanceState.getString(STATE_SUBTITLE_EXPORT);
        String id = savedInstanceState.getString(STATE_SUBTITLE_EXPORT_ID);
        if (name != null && id != null) {
            File file = new File(getCacheDir(), name);
            pendingSubtitleExport = new PendingSubtitleExport(id, file, SubtitleTranslation.retainExport(id, file));
        }
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        if (pendingSubtitleExport != null) {
            outState.putString(STATE_SUBTITLE_EXPORT, pendingSubtitleExport.file().getName());
            outState.putString(STATE_SUBTITLE_EXPORT_ID, pendingSubtitleExport.id());
        }
    }

    public void exportTranslatedSubtitle(MediaItem.SubtitleConfiguration subtitle) {
        if (isFinishing() || isDestroyed() || pendingSubtitleExport != null || tvSubtitlePermission != null || !SubtitleTranslation.isTranslated(subtitle.id) || !"file".equals(subtitle.uri.getScheme())) return;
        String path = subtitle.uri.getPath();
        if (path == null) return;
        File file = new File(path);
        if (!getCacheDir().equals(file.getParentFile()) || !file.isFile()) {
            Notify.show(R.string.error_file_save);
            return;
        }
        String filename = getSubtitleExportFilename(subtitle);
        String id = UUID.randomUUID().toString();
        if (!SubtitleTranslation.retainExport(id, file)) {
            Notify.show(R.string.error_file_save);
            return;
        }
        PendingSubtitleExport export = new PendingSubtitleExport(id, file, true);
        pendingSubtitleExport = export;
        try {
            subtitleExport.launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE, filename));
        } catch (ActivityNotFoundException e) {
            if (pendingSubtitleExport != export) return;
            pendingSubtitleExport = null;
            exportSubtitleToDownloads(export, filename);
        } catch (RuntimeException e) {
            if (pendingSubtitleExport != export) return;
            pendingSubtitleExport = null;
            failSubtitleExport(export);
        }
    }

    private String getSubtitleExportFilename(MediaItem.SubtitleConfiguration subtitle) {
        String label = subtitle.label == null ? "" : subtitle.label.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").strip();
        if (label.isEmpty()) label = getString(R.string.content_translation_export);
        int length = Math.min(label.codePointCount(0, label.length()), 80);
        return label.substring(0, label.offsetByCodePoints(0, length)) + (MimeTypes.TEXT_SSA.equals(subtitle.mimeType) ? ".ass" : ".vtt");
    }

    private void exportSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            saveSubtitleToDownloads(export, filename);
            return;
        }
        tvSubtitlePermission = export;
        try {
            PermissionUtil.requestFile(this, () -> tvOwnsSubtitlePermission(export),
                    granted -> onSubtitleExportPermission(export, filename, granted),
                    () -> tvFailSubtitlePermission(export));
        } catch (RuntimeException e) {
            tvFailSubtitlePermission(export);
        }
    }

    private void tvFailSubtitlePermission(PendingSubtitleExport export) {
        if (tvSubtitlePermission != export) return;
        if (!tvOwnsSubtitlePermission(export)) {
            tvReleaseSubtitlePermission();
            return;
        }
        tvSubtitlePermission = null;
        failSubtitleExport(export);
    }

    private boolean tvOwnsSubtitlePermission(PendingSubtitleExport export) {
        return tvSubtitlePermission == export && !isFinishing() && !isDestroyed();
    }

    private void tvReleaseSubtitlePermission() {
        PendingSubtitleExport export = tvSubtitlePermission;
        tvSubtitlePermission = null;
        if (export != null) SubtitleTranslation.releaseExport(export.id());
    }

    private void onSubtitleExportPermission(PendingSubtitleExport export, String filename, boolean granted) {
        if (tvSubtitlePermission != export) return;
        if (!tvOwnsSubtitlePermission(export)) {
            tvReleaseSubtitlePermission();
            return;
        }
        tvSubtitlePermission = null;
        if (granted) {
            saveSubtitleToDownloads(export, filename);
        } else {
            SubtitleTranslation.releaseExport(export.id());
            Notify.show(R.string.error_file_save);
        }
    }

    private void failSubtitleExport(PendingSubtitleExport export) {
        SubtitleTranslation.releaseExport(export.id());
        Notify.show(R.string.error_file_save);
    }

    private void submitSubtitleExport(PendingSubtitleExport export, Runnable work) {
        try {
            Task.execute(work);
        } catch (RuntimeException e) {
            failSubtitleExport(export);
        }
    }

    private void saveSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        submitSubtitleExport(export, () -> writeSubtitleToDownloads(export, filename));
    }

    private void writeSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        try {
            SubtitleExport.toDownloads(getContentResolver(), export.file(), filename);
            App.post(() -> Notify.show(R.string.content_translation_export_downloads));
        } catch (IOException | RuntimeException e) {
            App.post(() -> Notify.show(Notify.getError(R.string.error_file_save, e)));
        } finally {
            SubtitleTranslation.releaseExport(export.id());
        }
    }

    private void onSubtitleExportResult(ActivityResult result) {
        PendingSubtitleExport export = pendingSubtitleExport;
        pendingSubtitleExport = null;
        if (export == null) return;
        if (!export.retained()) {
            if (result.getResultCode() == Activity.RESULT_OK) Notify.show(R.string.error_file_save);
            return;
        }
        if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null) {
            SubtitleTranslation.releaseExport(export.id());
            return;
        }
        Uri destination = result.getData().getData();
        if (destination != null && ContentResolver.SCHEME_CONTENT.equals(destination.getScheme())) {
            submitSubtitleExport(export, () -> writeSubtitleExport(export, destination));
        } else {
            SubtitleTranslation.releaseExport(export.id());
            Notify.show(R.string.error_file_save);
        }
    }

    private void writeSubtitleExport(PendingSubtitleExport export, Uri destination) {
        try {
            SubtitleExport.copy(getContentResolver(), export.file(), destination);
        } catch (IOException | RuntimeException e) {
            App.post(() -> Notify.show(Notify.getError(R.string.error_file_save, e)));
            return;
        } finally {
            SubtitleTranslation.releaseExport(export.id());
        }
        App.post(() -> Notify.show(R.string.file_export_success));
    }

    private record PendingSubtitleExport(String id, File file, boolean retained) {}

    protected MediaController controller() {
        return mController;
    }

    public void openPush(String target) {
        if (isFinishing() || isDestroyed()) return;
        VideoActivity.start(this, SiteApi.PUSH, "push://" + target, target);
    }

    protected PlaybackService service() {
        return mService;
    }

    protected PlayerManager player() {
        return mService.player();
    }

    @Nullable
    private DiscMenuController discMenu() {
        if (mService == null || !isOwner() || isWebPlaybackActive()) return null;
        return player().getDiscMenuController();
    }

    private DiscMenuState discMenuState() {
        return discMenu() != null ? discMenu().state() : DiscMenuState.EMPTY;
    }

    protected boolean hasDiscMenu() {
        return discMenuState().availability == DiscMenuState.AVAILABILITY_AVAILABLE;
    }

    protected boolean isIsoNavigationPlayback() {
        DiscMenuController menu = discMenu();
        return menu != null && menu.isNavigationPlayback();
    }

    protected boolean isIsoPlaybackOngoing() {
        return discMenuState().navigationPlaybackOngoing;
    }

    protected boolean isDiscMenuActive() {
        return discMenuState().phase == DiscMenuState.PHASE_ACTIVE;
    }

    protected boolean isDiscMenuTransition() {
        return discMenuState().phase != DiscMenuState.PHASE_IDLE;
    }

    protected KeyEvent pairPlaybackKeyRelease(KeyEvent event) {
        return playbackKeys.pairRelease(event);
    }

    protected boolean dispatchDiscMenuKey(KeyEvent event, boolean canDispatch) {
        DiscMenuController menu = canDispatch && !isLock() ? discMenu() : null;
        return discMenuKeys.dispatch(event, menu, action -> requestDiscMenuOpen(menu, action));
    }

    protected void openDiscMenu() {
        openDiscMenu("menu");
    }

    protected boolean openDiscPopupMenu() {
        return openDiscMenu("popup");
    }

    private boolean openDiscMenu(String action) {
        DiscMenuController menu = discMenu();
        return menu != null && hasDiscMenu() && requestDiscMenuOpen(menu, action);
    }

    private boolean requestDiscMenuOpen(DiscMenuController menu, String action) {
        if (menu.open(action, result -> onDiscMenuOpened(menu, result))) return true;
        Notify.show(R.string.play_disc_menu_unavailable);
        return false;
    }

    private void onDiscMenuOpened(DiscMenuController menu, DiscMenuController.OpenResult result) {
        if (discMenu() != menu || !getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED)) return;
        if (result == DiscMenuController.OpenResult.RUNTIME_MISSING) Notify.show(ResUtil.getString(R.string.error_module_missing, ResUtil.getString(R.string.module_bdj)));
        else if (result == DiscMenuController.OpenResult.UNAVAILABLE || result == DiscMenuController.OpenResult.TIMED_OUT) Notify.show(result == DiscMenuController.OpenResult.TIMED_OUT ? R.string.play_disc_menu_timeout : R.string.play_disc_menu_unavailable);
    }

    protected boolean handleDiscMenuBack() {
        DiscMenuController menu = discMenu();
        return !isLock() && menu != null && menu.isActive() && menu.sendAction("prev");
    }

    protected boolean dispatchDiscMenuTouch(MotionEvent event) {
        DiscMenuController menu = discMenu();
        if (isLock() || menu == null || !menu.isActive() || !menu.supportsPointer()) return false;
        if (event.getActionMasked() == MotionEvent.ACTION_CANCEL || event.getPointerCount() != 1) return true;
        View surface = androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).surface();
        if (surface == null || surface.getWidth() <= 0 || surface.getHeight() <= 0) return true;
        if (event.getActionMasked() == MotionEvent.ACTION_UP && event.getEventTime() - event.getDownTime() >= ViewConfiguration.getLongPressTimeout()) onDiscMenuLongPress();
        else if (event.getActionMasked() == MotionEvent.ACTION_DOWN || event.getActionMasked() == MotionEvent.ACTION_MOVE || event.getActionMasked() == MotionEvent.ACTION_UP) androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).discTouch(event);
        return true;
    }

    protected void onDiscMenuLongPress() {
    }

    public List<Danmaku> getDanmakuItems() {
        return danmakuController.getItems();
    }

    public PlayerManager getPlaybackPlayer() {
        return mService == null ? null : player();
    }

    public LiveData<PlayerManager> getPlaybackPlayerState() {
        return playbackPlayerState;
    }

    public PlayerView getPlaybackPlayerView() {
        return getPlayerView();
    }

    public boolean ownsNativeTrackSelection(PlayerManager manager) {
        return initialized && mService != null && !isDestroyed() && !isFinishing() && player() == manager &&
                !manager.isReleased() && isNativePlaybackCurrent();
    }

    public SubtitleView getPlaybackSubtitleView() {
        return getPlayerView().getSubtitleView();
    }

    private void updatePlaybackPlayerState() {
        PlayerManager current = initialized && isPlaybackCurrent() && !player().isReleased() ? player() : null;
        if (playbackPlayerState.getValue() != current) playbackPlayerState.setValue(current);
        syncSeekPlayer();
    }

    protected boolean isRedirect() {
        return redirect;
    }

    protected void setRedirect(boolean redirect) {
        this.redirect = redirect;
        if (isBindingOwner()) mService.setNavigationCallback(redirect ? null : getNavigationCallback(), getPlaybackKey());
    }

    protected void updateNavigationKey() {
        updateNavigationKey(getPlaybackKey());
    }

    protected void updateNavigationKey(String key) {
        if (isBindingOwner()) mService.setNavigationCallback(getNavigationCallback(), key);
    }

    protected boolean isAudioOnly() {
        return audioOnly;
    }

    protected void setAudioOnly(boolean audioOnly) {
        this.audioOnly = audioOnly;
    }

    protected boolean isStop() {
        return stop;
    }

    protected void setStop(boolean stop) {
        this.stop = stop;
    }

    protected boolean isLock() {
        return lock;
    }

    protected void setLock(boolean lock) {
        this.lock = lock;
    }

    protected abstract PlaybackService.NavigationCallback getNavigationCallback();

    protected abstract PlayerSeekView getSeekView();

    protected abstract PlayerView getPlayerView();

    protected abstract String getPlaybackKey();

    protected boolean isOwner() {
        String key = getPlaybackKey();
        return key == null || (mService != null && key.equals(player().getKey()));
    }

    protected boolean isBindingOwner() {
        return mService != null && mService.ownsBinding(getNavigationCallback());
    }

    protected void stopPlaybackForRefresh(boolean episodeTransition) {
        stopWebPlayback();
        if (episodeTransition) {
            mService.stopPlaybackForEpisodeTransition(getNavigationCallback());
        } else {
            mService.stopPlayback(getNavigationCallback());
            player().clear();
        }
    }

    protected boolean isPlaybackCurrent() {
        return !playbackReplaced && isBindingOwner() && isOwner();
    }

    protected boolean isNativePlaybackCurrent() {
        return isPlaybackCurrent() && !isWebPlaybackActive();
    }

    @Nullable
    public PlaybackException getNativePlaybackError() {
        Player current = isNativePlaybackOwner() ? player().getPlayer() : null;
        return current == null ? null : current.getPlayerError();
    }

    @Nullable
    public Player getNativeSkipPlayer() {
        return mController != null && isNativePlaybackCurrent() && player().isVod() && !isIsoNavigationPlayback() && !ExternalPlayback.returnsResult(getIntent()) ? player().getPlayer() : null;
    }

    private boolean isNativePlaybackOwner() {
        return isOwner() && isBindingOwner() && !isWebPlaybackActive();
    }

    /** Only player callbacks are filtered here. Direct admission failures still reach onError. */
    protected boolean acceptsPlayerFailure() { return true; }

    protected void onScopedPlaybackStarting() {
    }

    protected boolean supportsTerminalNetworkRecovery() { return false; }

    protected boolean canDeferTerminalNetworkError() { return false; }

    protected boolean retrySamePlaybackAfterWake() {
        return isNativePlaybackCurrent() && !isFinishing() && !isDestroyed() && player().retryNetworkWake(mPlayerCallback);
    }

    protected boolean hasPlaybackSource() {
        return mService != null && isOwner() && !player().isEmpty();
    }

    protected <T> void observeForever(LiveData<T> liveData, Observer<T> observer) {
        liveData.observeForever(observer);
        foreverObserverRemovers.add(() -> liveData.removeObserver(observer));
    }

    protected <T> void observeWhenServiceReady(LiveData<T> liveData, Observer<T> observer) {
        ServiceReadyObserver<T> serviceObserver = new ServiceReadyObserver<>(observer);
        serviceReadyObservers.add(serviceObserver);
        observeForever(liveData, serviceObserver);
    }

    public void toggleDebugView() {
        androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).toggleDebug();
        PlayerSetting.putDebug(androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).debugVisible());
    }

    public void onChoose() {
        launchExternalPlayer();
    }

    protected boolean launchExternalPlayer() {
        if (!hasPlaybackSource()) return false;
        PlayerManager player = player();
        if (!PlaybackIntent.choose(this, player.getUrl(), player.getHeaders(), player.isVod(), player.getPosition(), player.getMediaTitle())) return false;
        setRedirect(true);
        return true;
    }

    public void onShare(CharSequence title, String url, Map<String, String> headers) {
        PlaybackIntent.share(this, url, headers, title);
        setRedirect(true);
    }

    protected void setSeekNextFocusDown(int id) {
        View timeBar = getSeekView().findViewById(androidx.media3.ui.R.id.exo_progress);
        if (timeBar != null) timeBar.setNextFocusDownId(id);
    }

    protected void setActionFocusBoundary(View view) {
        if (view == null) return;
        if (view.isFocusable() && view.getId() != View.NO_ID) view.setNextFocusDownId(view.getId());
        if (view instanceof ViewGroup group) for (int i = 0; i < group.getChildCount(); i++) setActionFocusBoundary(group.getChildAt(i));
    }

    protected boolean isIdle() {
        return isPlaybackState(Player.STATE_IDLE);
    }

    protected boolean isEnded() {
        return isPlaybackState(Player.STATE_ENDED);
    }

    protected boolean isBuffering() {
        return isPlaybackState(Player.STATE_BUFFERING);
    }

    protected boolean isPaused() {
        return mController != null && !isBuffering() && !isIdle();
    }

    private boolean isPlaybackState(int state) {
        return mController != null && player().getPlayer().getPlaybackState() == state;
    }

    protected void onServiceConnected() {
    }

    protected void onPrepare() {
    }

    protected void onTracksChanged() {
    }

    protected void onDecodeChanged() {
    }

    protected void onMediaOptionsChanged() {
    }

    protected void onError(String msg) {
    }

    protected boolean onRefresh() {
        return false;
    }

    protected void onPlayingChanged(boolean isPlaying) {
    }

    protected void onStateChanged(int state) {
    }

    protected void onPlaybackEnded() {
    }

    protected void onPreloadError(Object tag) {
    }

    protected void onPreloadTransition(Object tag, long oldPositionMs, long oldDurationMs) {
    }

    @Override
    public void onDiscMenuStateChanged(@NonNull DiscMenuState state) {
        if (!isNativePlaybackCurrent()) return;
        updateKeepScreenOn(player().getPlayer().isPlaying());
        if (isBuffering()) onStateChanged(Player.STATE_BUFFERING);
    }

    protected void onWebPlaybackChanged(boolean active) {
    }

    protected void onWebProgressChanged(boolean visible) {
    }

    protected void onWebFullscreenChanged(boolean fullscreen) {
    }

    protected boolean supportsWebSeek() {
        return false;
    }

    protected void onSizeChanged(VideoSize size) {
    }

    protected void onReclaim() {
    }

    protected long startPositionMs() {
        return C.TIME_UNSET;
    }

    protected void setSeekPreviewTime(TextView durationView, TextView positionView, long deltaMs) {
        durationView.setText(Util.timeMs(Math.max(0, getActivePlaybackDuration())));
        setSeekPreviewTime(positionView, deltaMs);
    }

    protected void setSeekPreviewTime(TextView positionView, long deltaMs) {
        long previewMs = SeekPosition.offsetMs(getActivePlaybackPosition(), getSeekPreviewDuration(), deltaMs);
        positionView.setText(Util.timeMs(Math.max(0, previewMs)));
    }

    private long getSeekPreviewDuration() {
        if (isWebPlaybackActive()) return Math.max(0, getActivePlaybackDuration());
        return isPlaybackCurrent() ? player().getSeekDuration() : C.TIME_UNSET;
    }

    protected final BooleanSupplier captureWebMediaSeekScope() {
        BrowserWebView view = webView;
        if (view == null || !isBindingOwner()) return () -> false;
        BooleanSupplier page = view.captureRelativeSeekScope();
        return () -> webView == view && isBindingOwner() && page.getAsBoolean();
    }

    protected void seekWebPlaybackBy(long deltaMs) {
        if (isWebPlaybackActive()) webView.seekVideoBy(deltaMs);
    }

    protected void seekTo(long deltaMs) {
        if (isWebPlaybackActive()) {
            long positionMs = getActivePlaybackPosition();
            long durationMs = getActivePlaybackDuration();
            if (positionMs < 0 || durationMs <= 0) return;
            long targetMs = SeekPosition.offsetMs(positionMs, durationMs, deltaMs);
            boolean seekToEnd = targetMs >= durationMs;
            webView.seekVideo(targetMs);
            if (!seekToEnd) webView.resumeVideo();
            return;
        }
        PlayerManager player = player();
        long durationMs = player.getSeekDuration();
        long targetMs = SeekPosition.offsetMs(player.getPosition(), durationMs, deltaMs);
        if (targetMs == C.TIME_UNSET) return;
        boolean seekToEnd = durationMs > 0 && targetMs >= durationMs;
        mController.seekTo(targetMs);
        if (!seekToEnd) mController.play();
    }

    protected void startPlayer(String key, Result result, boolean useParse, long timeout, MediaMetadata metadata) {
        startPlayer(key, result, useParse, timeout, startPositionMs(), metadata);
    }

    protected void startPlayer(String key, Result result, boolean useParse, long timeout, long startPositionMs, MediaMetadata metadata) {
        String error = getPlaybackError(result);
        if (error != null) onError(error);
        else startPlayerInternal(key, result, useParse, timeout, startPositionMs, metadata);
    }

    protected boolean startWebPlayback(ViewGroup parent, Result result, MediaMetadata metadata) {
        return startWebPlayback(parent, result, metadata, null);
    }

    protected boolean startWebPlayback(ViewGroup parent, Result result, MediaMetadata metadata, @Nullable Consumer<MotionEvent> touchObserver) {
        String value = result.getRealUrl();
        if (!UrlUtil.isWebView(value) || result.hasMsg()) {
            releaseWebView();
            return false;
        }
        String url = UrlUtil.unwrapWebView(value);
        String scheme = UriUtil.scheme(url);
        if (!"http".equals(scheme) && !"https".equals(scheme)) {
            releaseWebView();
            onError(ResUtil.getString(R.string.error_play_url));
            return true;
        }
        prepareWebPlayback(parent, touchObserver);
        String key = getPlaybackKey();
        webMediaItem = new MediaItem.Builder().setMediaId(key == null ? url : key).setMediaMetadata(metadata).build();
        webView.loadPlayback(url, result.getHeader(), result.getClick());
        publishWebPlayback();
        onWebPlaybackChanged(true);
        onStateChanged(Player.STATE_BUFFERING);
        webView.requestFocus();
        return true;
    }

    @SuppressLint("ClickableViewAccessibility")
    private void prepareWebPlayback(ViewGroup parent, @Nullable Consumer<MotionEvent> touchObserver) {
        stopNativePlaybackForWeb();
        if (webView == null) {
            webView = BrowserWebView.createPlayback(this, webViewListener);
            addWebView(parent);
        } else if (webView.getParent() != parent) {
            if (webView.getParent() instanceof ViewGroup oldParent) oldParent.removeView(webView);
            addWebView(parent);
        }
        webView.setOnTouchListener(touchObserver == null ? null : (view, event) -> {
            touchObserver.accept(event);
            return false;
        });
        resumeWebPlaybackOnResume = false;
        webPlaybackState = Player.STATE_BUFFERING;
        getSeekView().setPlayer(null);
        getSeekView().setVisibility(View.GONE);
    }

    private void stopNativePlaybackForWeb() {
        getSeekView().cancelScrubbing();
        discMenuKeys.reset();
        PlayerManager player = player();
        player.reset();
        player.stop();
        player.clearMediaItems();
        player.clear();
        hidePlayerViewForWebPlayback();
    }

    private void publishWebPlayback() {
        if (isBindingOwner()) mService.setWebPlayback(getNavigationCallback(), getWebPlayback());
    }

    @Nullable
    private PlaybackService.WebPlayback getWebPlayback() {
        if (!isWebPlaybackActive() || webMediaItem == null) return null;
        long duration = getActivePlaybackDuration();
        long position = Math.max(0, getActivePlaybackPosition());
        return new PlaybackService.WebPlayback(webMediaItem, webPlaybackState, webView.isVideoPlayWhenReady(), position, duration, supportsWebSeek() && duration > 0, webView::seekVideo);
    }

    private void addWebView(ViewGroup parent) {
        int playerIndex = parent.indexOfChild(getPlayerView());
        parent.addView(webView, playerIndex < 0 ? 0 : playerIndex + 1, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    protected boolean isWebPlayback(Result result) {
        return UrlUtil.isWebView(result.getRealUrl());
    }

    protected boolean isWebPlaybackActive() {
        return webView != null && webView.isPlaybackActive();
    }

    protected boolean isWebPlaybackPlaying() {
        return webView != null && webView.isVideoPlaying();
    }

    protected boolean hasActivePlaybackSession() {
        return isWebPlaybackActive() || (isPlaybackCurrent() && player().hasPlaySpec());
    }

    protected long getActivePlaybackPosition() {
        if (!isWebPlaybackActive()) return isPlaybackCurrent() ? player().getPosition() : C.TIME_UNSET;
        long position = webView.getVideoPosition();
        return position < 0 ? C.TIME_UNSET : position;
    }

    protected long getActivePlaybackDuration() {
        if (!isWebPlaybackActive()) return isPlaybackCurrent() ? player().getDuration() : C.TIME_UNSET;
        long duration = webView.getVideoDuration();
        return duration <= 0 ? C.TIME_UNSET : duration;
    }

    protected boolean canTrackActivePlaybackProgress() {
        return getActivePlaybackPosition() >= 0 && getActivePlaybackDuration() > 0;
    }

    protected boolean replayWebPlayback(long position) {
        if (!isWebPlaybackActive()) return false;
        webView.seekVideo(Math.max(0, position));
        webView.resumeVideo();
        return true;
    }

    protected boolean pauseWebPlayback() {
        if (!isWebPlaybackActive()) return false;
        resumeWebPlaybackOnResume = false;
        pauseWebVideo();
        return true;
    }

    protected boolean stopWebPlayback() {
        if (!isWebPlaybackActive()) return false;
        getSeekView().cancelScrubbing();
        webView.stopPlayback();
        webMediaItem = null;
        publishWebPlayback();
        resumeWebPlaybackOnResume = false;
        webPlaybackState = Player.STATE_IDLE;
        syncSeekPlayer();
        getSeekView().setVisibility(View.VISIBLE);
        onWebPlaybackChanged(false);
        return true;
    }

    protected boolean resumeWebPlayback() {
        if (!isWebPlaybackActive()) return false;
        webView.resumeVideo();
        return true;
    }

    protected int getWebVideoWidth() {
        return webView == null ? 0 : webView.getVideoWidth();
    }

    protected int getWebVideoHeight() {
        return webView == null ? 0 : webView.getVideoHeight();
    }

    protected boolean hasWebMediaTarget() {
        return webView != null && webView.hasMediaTarget();
    }

    protected boolean handleWebViewNavigation() {
        return webView != null && webView.handleBackNavigation();
    }

    protected boolean canAttachScopedHttpPlayback(Result result, boolean parsing) {
        if (parsing || result.needParse() || getPlaybackError(result) != null || result.getDrm() != null) return false;
        String url = result.getRealUrl();
        if (UrlUtil.isWebView(url)) return false;
        String scheme = UriUtil.scheme(url);
        return "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)
                || com.fingmi593.tv.TvPlaybackProxy.accepts(url);
    }

    protected boolean startScopedHttpPlayback(String key, Result result, long timeout, long position, MediaMetadata meta,
            okhttp3.Call.Factory calls, com.fongmi.android.tv.playback.live.LiveSourceAdmission.Ticket lease) {
        // The previous player has no key on first start and an old key on a
        // switch. Only the current TV request may install its pending media.
        if (lease == null || !lease.isCurrent() || !lease.protectsRemotePointer()
                || result.getHeldRemoteStrm() != null || !key.equals(result.getRealUrl())) return false;
        return commitScopedHttpPlayback(key,result,timeout,position,meta,calls,true);
    }

    protected boolean startScopedVodPlayback(String key, Result result, long timeout, long position,
            MediaMetadata meta, okhttp3.Call.Factory calls,
            com.fongmi.android.tv.playback.vod.VodPlaybackController.ResolvedSource lease) {
        if (lease == null || !lease.owns(result)) return false;
        return commitScopedHttpPlayback(key, result, timeout, position, meta, calls, true);
    }

    protected boolean startScopedLivePointerPlayback(String key, Result result,long timeout,long position,MediaMetadata meta,
            okhttp3.Call.Factory calls,com.fongmi.android.tv.playback.live.LiveSourceAdmission.Ticket lease) {
        // A pending Live request replaces the old item only after resolution. Its
        // identity is the playback binding and request lease, not the old key.
        if (lease==null || result.getHeldRemoteStrm()!=lease || !lease.isCurrent() || !lease.protectsRemotePointer()) return false;
        return commitScopedHttpPlayback(key,result,timeout,position,meta,calls,true);
    }

    private boolean commitScopedHttpPlayback(String key,Result result,long timeout,long position,MediaMetadata meta,
                                             okhttp3.Call.Factory calls,boolean allowedOwner) {
        if (calls == null || !isBindingOwner() || !allowedOwner) return false;
        if (getPlaybackError(result) == null) {
            // Check again after any protected pointer resolves. Do not send this policy
            // refusal through the fallback/retry UI for an ordinary playback error.
            MediaItem pick = new MediaItem.Builder().setUri(UriUtil.uri(result.getRealUrl()))
                    .setMimeType(result.getFormat()).build();
            if (OpticalPlaybackAdmission.optical(pick, IsoDiscPreparation.isIso(pick))) {
                Notify.show(OpticalPlaybackAdmission.BLOCKED_MESSAGE);
                return false;
            }
        }
        if (!canAttachScopedHttpPlayback(result, false)) {
            onError("目前來源尚無法套用 Xray，未改用直連。");
            return false;
        }
        discMenuKeys.reset();
        updateNavigationKey(key);
        PlaySpec spec = PlaySpec.from(result,key,meta).setEnding(endingDurationMs())
                .setInitialSpeed(initialPlaybackSpeed()).scopedCalls(calls);
        player().clearPreload();
        onScopedPlaybackStarting();
        player().start(spec,timeout,position);
        return true;
    }

    protected void scopedPlaybackBlocked() {
        onError("Xray 設定或播放方式暫不可用；未改用直連。");
    }

    @Nullable
    private String getPlaybackError(Result result) {
        if (result.hasMsg()) return result.getMsg();
        if (result.getRealUrl().isEmpty()) return ResUtil.getString(R.string.error_play_url);
        return null;
    }

    private void startPlayerInternal(String key, Result result, boolean useParse, long timeout, long startPositionMs, MediaMetadata metadata) {
        discMenuKeys.reset();
        updateNavigationKey(key);
        boolean parse = result.needParse() || useParse;
        PlaySpec spec = parse ? PlaySpec.fromParse(result, key, metadata) : PlaySpec.from(result, key, metadata);
        spec.setEnding(endingDurationMs()).setInitialSpeed(initialPlaybackSpeed());
        if (parse) player().parse(spec, result, useParse, startPositionMs);
        else player().start(spec, timeout, startPositionMs);
    }

    protected long endingDurationMs() {
        return 0;
    }

    @Nullable
    protected Float initialPlaybackSpeed() {
        return null;
    }

    private void bindPlaybackService() {
        serviceConnection = new ViewModelProvider(this).get(PlaybackServiceConnection.class);
        serviceConnection.attach(this);
    }

    private void buildControllerAsync() {
        ListenableFuture<MediaController> future = new MediaController.Builder(this, mService.getSessionToken()).setListener(this).buildAsync();
        mControllerFuture = future;
        future.addListener(() -> onControllerConnected(future), ContextCompat.getMainExecutor(this));
    }

    private void onControllerConnected(ListenableFuture<MediaController> future) {
        if (mControllerFuture != future) return;
        try {
            mController = future.get();
        } catch (Exception e) {
            Log.e("PlaybackActivity", "Failed to connect media controller", e);
            return;
        }
        syncSeekPlayer();
        mController.addListener(this);
        syncPlaybackState();
        updateKeyIncrement();
    }

    private void syncPlaybackState() {
        if (mController == null || !isNativePlaybackCurrent()) return;
        Player current = player().getPlayer();
        onPlaybackStateChanged(current.getPlaybackState());
        onIsPlayingChanged(current.isPlaying());
        onVideoSizeChanged(current.getVideoSize());
        onTracksChanged();
        onDecodeChanged();
        onMediaOptionsChanged();
        onDiscMenuStateChanged(discMenuState());
    }

    private void addSeekListener() {
        TimeBar timeBar = getSeekView().getTimeBar();
        timeBar.addListener(new TimeBar.OnScrubListener() {
            @Override
            public void onScrubStart(@NonNull TimeBar timeBar, long position) {
                PlaybackActivity.this.beginScrub();
            }

            @Override
            public void onScrubMove(@NonNull TimeBar timeBar, long position) {
                // Do not rebind the gesture when the selected media changes.
            }

            @Override
            public void onScrubStop(@NonNull TimeBar bar, long position, boolean canceled) {
                PlaybackActivity.this.onScrubStop(position, canceled);
            }
        });
    }

    protected boolean isScrubbing() {
        return scrubbing;
    }

    private BooleanSupplier captureNativeScrub() {
        MediaController controller = mController;
        if (controller == null || !hasWindowFocus() || !isNativePlaybackCurrent()) return () -> false;
        PlayerManager owner = player();
        Player engine = owner.getPlayer();
        String id = owner.getPlaybackId();
        long attempt = owner.getPlaybackAttempt();
        return () -> hasWindowFocus() && id != null && engine != null && mController == controller && isNativePlaybackCurrent()
                && player() == owner && owner.getPlayer() == engine && id.equals(owner.getPlaybackId())
                && owner.getPlaybackAttempt() == attempt;
    }

    private void resumeNativeScrub(Player controller) {
        if (controller == mController && controller.isCommandAvailable(Player.COMMAND_PLAY_PAUSE)) {
            controller.setPlayWhenReady(true);
        }
    }

    private void beginScrub() {
        scrubCommit = null;
        if (isWebPlaybackActive()) {
            BrowserWebView view = webView;
            LongConsumer seek = view.captureSeekTarget();
            if (seek != null && hasWindowFocus() && !playbackReplaced && isBindingOwner()) scrubCommit = position -> {
                if (hasWindowFocus() && webView == view && !playbackReplaced && isBindingOwner()) seek.accept(position);
            };
        }
        setScrubbing(true);
    }

    protected void onScrubStop(long position, boolean canceled) {
        LongConsumer commit = scrubCommit;
        scrubCommit = null;
        try {
            if (!canceled && commit != null) commit.accept(position);
        } finally {
            setScrubbing(false);
        }
    }

    private void clearScrub() {
        scrubCommit = null;
        setScrubbing(false);
    }

    /** Explicit dismissal of the Leanback controls must not commit a pending seek. */
    protected final void cancelControlScrub() {
        if (!isScrubbing()) return;
        // Clear the web target before disabling the bar can synchronously drop focus.
        clearScrub();
        getSeekView().cancelScrubbing();
    }

    private void syncSeekPlayer() {
        getSeekView().setPlayer(!isWebPlaybackActive() && isPlaybackCurrent() ? mController : null);
    }

    private void setScrubbing(boolean value) {
        if (scrubbing == value) return;
        scrubbing = value;
        onScrubbingChanged(value);
    }

    protected void onScrubbingChanged(boolean scrubbing) {
    }

    private void updateKeyIncrement() {
        long durationMs = getActivePlaybackDuration();
        long incrementMs = getKeyTimeIncrementMs(durationMs);
        TimeBar timeBar = getSeekView().getTimeBar();
        timeBar.setKeyTimeIncrement(incrementMs);
    }

    private long getKeyTimeIncrementMs(long durationMs) {
        if (Util.isLeanback()) return Constant.INTERVAL_SEEK;
        if (durationMs > TimeUnit.HOURS.toMillis(3)) return TimeUnit.MINUTES.toMillis(5);
        else if (durationMs > TimeUnit.MINUTES.toMillis(30)) return TimeUnit.MINUTES.toMillis(1);
        else if (durationMs > TimeUnit.MINUTES.toMillis(15)) return TimeUnit.SECONDS.toMillis(30);
        else if (durationMs > TimeUnit.MINUTES.toMillis(10)) return TimeUnit.SECONDS.toMillis(15);
        else return TimeUnit.SECONDS.toMillis(10);
    }

    private PendingIntent buildSessionIntent() {
        Intent intent = new Intent(this, getClass()).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
        return PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private boolean shouldReclaim() {
        return mService != null && (playbackReplaced || !isOwner());
    }

    protected boolean canResumeScopedPlayback(okhttp3.Call.Factory calls) {
        return true;
    }

    protected java.util.function.Consumer<okhttp3.Call.Factory> parkScopedPlayback(okhttp3.Call.Factory old,
            java.util.function.Consumer<okhttp3.Call.Factory> discard,
            java.util.function.Consumer<okhttp3.Call.Factory> restored) {
        if (!isNativePlaybackCurrent()) return null;
        var owner = player();
        PlaybackResume resume = takePendingPlaybackResume();
        var source = owner.getPlayer();
        if (source == null || !canResume(source) || source.getCurrentMediaItem() == null) return null;
        boolean automatic = resume != null && resume.calls() == old && resume.matches(source);
        var rebind = owner.parkScopedMedia(old, automatic);
        if (rebind == null) return null;
        return next -> {
            if (!isNativePlaybackCurrent() || player() != owner || !canResumeScopedPlayback(next)
                    || !rebind.test(next)) discard.accept(next);
            else if (restored != null) restored.accept(next);
        };
    }

    private void resumePlayback() {
        PlaybackResume resume = takePendingPlaybackResume();
        if (shouldReclaim()) {
            reclaimPlayback();
        } else {
            attachPlayerView();
            if (resume == null || mService == null || isFinishing() || isInPictureInPictureMode() || !isOwner() || !isBindingOwner()) return;
            Player current = player().getPlayer();
            if (!resume.matches(current) || current.getPlayWhenReady() || !canResume(current)) return;
            if (resume.calls() == null && (resume.pauseRevision() != mService.directSessionPauseRevision()
                    || !Objects.equals(resume.directPlaybackId(), player().getPlaybackId()))) return;
            // A service or profile change can retire the route while the same media is still attached.
            if (resume.calls() != player().getScopedPlaybackCalls()
                    || (resume.calls() != null && !canResumeScopedPlayback(resume.calls()))) return;
            if (current.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing()) current.setPlayWhenReady(true);
            else {
                var owner = mService;
                player().play();
                if (resume.calls() == null && mService == owner && isBindingOwner() && isOwner()
                        && resume.matches(current) && resume.pauseRevision() == owner.directSessionPauseRevision()) {
                    owner.observeDirectResume(current, resume.directPlaybackId());
                }
            }
        }
    }

    private void restoreWebPlayback() {
        takePendingPlaybackResume();
        if (!isBindingOwner()) return;
        if (playbackReplaced) {
            stopNativePlaybackForWeb();
            playbackReplaced = false;
        }
        if (resumeWebPlaybackOnResume) webView.resumeVideoAfterPause();
        resumeWebPlaybackOnResume = false;
        publishWebPlayback();
    }

    private void reclaimPlayback() {
        detachPlayerView();
        onReclaim();
    }

    @Nullable
    public String getPlaybackControlId() {
        return mService == null ? null : mService.getControlId(getNavigationCallback());
    }

    protected void completeCast() {
        if (mService != null) mService.completeCast(getNavigationCallback());
    }

    protected void setPlaybackIntent(Intent intent) {
        setIntent(intent);
        playbackReplaced = false;
        if (mService != null) mService.renewPlaybackControls(getNavigationCallback());
    }

    private boolean claimBinding() {
        if (mService == null) return true;
        if (playbackReplaced && mService.hasBrowseSelection()) {
            finish();
            return false;
        }
        mService.claimBinding(getNavigationCallback(), this::onPlaybackReplaced);
        mService.setSessionActivity(buildSessionIntent());
        return true;
    }

    protected void onPlaybackBindingReplaced() {}

    private void onPlaybackReplaced(boolean closePage) {
        if (!isFinishing() && (closePage || closeOnPlaybackReplacement())) finish();
        clearScrub();
        onPlaybackBindingReplaced();
        playbackReplaced = true;
        PlayerSeekView seekView = getSeekView();
        seekView.cancelScrubbing();
        playbackPlayerState.setValue(null);
        takePendingPlaybackResume();
        if (isWebPlaybackActive()) pauseWebPlaybackForResume();
        detachPlayerView();
        seekView.setPlayer(null);
    }

    protected boolean closeOnPlaybackReplacement() {
        return isAudioOnly() || isInPictureInPictureMode();
    }

    protected boolean mayActivatePlayback() {
        return true;
    }

    private boolean canActivate() {
        return mService != null && !isFinishing() && mayActivatePlayback() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED);
    }

    private boolean canDispatch() {
        return !isFinishing() && !isRedirect() && isBindingOwner() && (getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED) || isInPictureInPictureMode() || PlayerSetting.isBackgroundOn());
    }

    private void activateService() {
        if (!canActivate() || !claimBinding()) return;
        if (!isRedirect()) updateNavigationKey();
        dispatchPendingObservers();
        initService();
        updatePlaybackPlayerState();
        if (isWebPlaybackActive() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restoreWebPlayback();
        syncPlaybackState();
    }

    private void initService() {
        if (initialized) return;
        onServiceConnected();
        initialized = true;
    }

    private void attachPlayerView() {
        getPlayerView().setVisibility(View.VISIBLE);
        if (mService != null) syncPlayerView(player().getPlayer());
    }

    private void detachPlayerView() {
        clearDanmakuSource();
        PlayerView playerView = getPlayerView();
        if (mService != null) player().unbindPlayerView(playerView);
        androidx.media3.ui.TvPlayerOutput.of(playerView).unbind();
    }

    private void hidePlayerViewForWebPlayback() {
        PlayerView playerView = getPlayerView();
        androidx.media3.ui.TvPlayerOutput.of(playerView).discMenu(null, this);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        View shutter = playerView.findViewById(androidx.media3.ui.R.id.exo_shutter);
        if (shutter != null) shutter.setVisibility(View.VISIBLE);
        detachPlayerView();
        playerView.setVisibility(View.INVISIBLE);
    }

    private void syncPlayerView(Player player) {
        PlayerView playerView = getPlayerView();
        bindPlayerOutput(playerView, player, OutputSetting.getRender(), player instanceof androidx.media3.mpvplayer.MpvPlayer, this instanceof VideoActivity);
        player().bindPlayerView(playerView);
        danmakuController.bind(playerView);
        danmakuController.setConfig(player().getDanmakuConfig());
        androidx.media3.ui.TvPlayerOutput.of(playerView).discMenu(discMenu(), this);
        syncDanmakuSource();
        restoreDebugView();
    }

    private static void bindPlayerOutput(PlayerView playerView, Player player, int render, boolean mpvTextureOwner, boolean renewVodItem) {
        androidx.media3.ui.TvPlayerOutput.of(playerView).bind(player, render == OutputSetting.RENDER_TEXTURE, mpvTextureOwner, renewVodItem);
    }

    private void restoreDebugView() {
        if (PlayerSetting.isDebug() && !androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).debugVisible()) androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).toggleDebug();
    }

    private void configurePlayerView() {
        PlayerView playerView = getPlayerView();
        danmakuController.setHttpClient(OkHttp.player());
        danmakuController.setSourceFactory(new androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(OkHttp.player()));
        danmakuController.setEnabled(DanmakuSetting.isShow());
        liveDanmaku.setEnabled(DanmakuSetting.isShow());
        danmakuController.setConfig(DanmakuSetting.getConfig());
        SubtitleSetting.applyStyle(playerView.getSubtitleView());
    }

    private void syncDanmakuSource() {
        if (mService == null || !isOwner()) return;
        setDanmakuSource(player().getSelectedDanmakuUri());
    }

    private void clearDanmakuSource() {
        liveDanmaku.setDataSource(null);
        if (danmakuScope != null) {
            danmakuController.setDataSource(null);
            danmakuController.setHttpClient(OkHttp.player());
        danmakuController.setSourceFactory(new androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(OkHttp.player()));
            danmakuScope = null;
        }
    }

    private void setDanmakuSource(@Nullable Uri uri) {
        okhttp3.Call.Factory scope = player().getScopedPlaybackCalls();
        if (danmakuScope != scope) {
            // The new route can reuse the previous URI. Retire it before changing clients.
            liveDanmaku.setDataSource(null);
            danmakuController.setDataSource(null);
            if (scope instanceof okhttp3.OkHttpClient owned) {
                danmakuController.setHttpClient(owned);
                danmakuController.setSourceFactory(new androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(owned));
            } else if (scope == null) {
                danmakuController.setHttpClient(OkHttp.player());
                danmakuController.setSourceFactory(new androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(OkHttp.player()));
            } else danmakuController.setHttpClient(null);
            danmakuScope = scope;
        }
        if (scope != null && uri != null) {
            // Spider subscriptions cannot accept the player client; never send them directly.
            String scheme = uri.getScheme();
            if (!(scope instanceof okhttp3.OkHttpClient) || getPlayerView().getPlayer() == null ||
                    !("https".equalsIgnoreCase(scheme) || "http".equalsIgnoreCase(scheme) || player().isPickedDanmaku(uri))) uri = null;
        }
        boolean live = LiveDanmaku.isLive(uri);
        boolean shouldSubscribe = live && getPlayerView().getPlayer() != null;
        liveDanmaku.setDataSource(shouldSubscribe ? uri : null);
        if (!shouldSubscribe) danmakuController.setDataSource(live ? null : UrlUtil.resolveProxy(uri));
    }

    private void clearDanmaku() {
        danmakuController.setDataSource(null);
    }

    private void onDanmakuState(String state, String msg) {
        if (!state.isEmpty()) SpiderDebug.log("danmaku", "state=%s,msg=%s", state, msg);
    }

    private void releasePlaybackService() {
        playbackPlayerState.setValue(null);
        if (mService != null) releaseService(isOwner());
        releaseController();
        releaseBinding();
    }

    private void releaseService(boolean playbackOwner) {
        mService.removePlayerCallback(mPlayerCallback);
        if (!mService.releaseBinding(getNavigationCallback())) return;
        if (isChangingConfigurations()) mService.resetSessionActivity();
        else if (shouldKeepServiceAlive()) keepServiceAlive(playbackOwner);
        else mService.shutdown();
    }

    private boolean shouldKeepServiceAlive() {
        return mService.hasMediaClient() || mService.hasPlayerCallback();
    }

    private void keepServiceAlive(boolean playbackOwner) {
        if (playbackOwner) mService.suspend();
        mService.resetSessionActivity();
    }

    private void watchBackgroundPlayback() {
        if (!Util.isLeanback()) return;
        backgroundPrefs = Prefers.getPrefers();
        backgroundPrefs.registerOnSharedPreferenceChangeListener(backgroundSetting);
    }

    private void unwatchBackgroundPlayback() {
        SharedPreferences prefs = backgroundPrefs;
        backgroundPrefs = null;
        if (prefs != null) prefs.unregisterOnSharedPreferenceChangeListener(backgroundSetting);
        App.removeCallbacks(applyBackgroundSetting);
    }

    private void onBackgroundPreferenceChanged(SharedPreferences prefs, String key) {
        if (prefs != backgroundPrefs || !PlayerSetting.KEY_BACKGROUND.equals(key)) return;
        App.removeCallbacks(applyBackgroundSetting);
        App.post(applyBackgroundSetting);
    }

    private boolean shouldApplyBackgroundPlaybackOff() {
        return backgroundPrefs != null && PlayerSetting.isBackgroundOff() && !isFinishing()
                && !isDestroyed() && !isChangingConfigurations() && !isInPictureInPictureMode()
                && !getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED)
                && isBindingOwner();
    }

    private void applyBackgroundPlaybackOff() {
        // A screen that already stopped will not get another onStop when Settings changes.
        if (!shouldApplyBackgroundPlaybackOff()) return;
        if (isWebPlaybackActive() || isOwner()) pausePlayback();
        // A request owned by this Activity may not have installed its new player key yet.
        if (shouldApplyBackgroundPlaybackOff()) onBackgroundPlaybackDisabled();
    }

    protected void onBackgroundPlaybackDisabled() {
    }

    private boolean shouldPausePlayback() {
        return !isBindingOwner() || isFinishing() || isRedirect() || (!getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED) && !isInPictureInPictureMode() && PlayerSetting.isBackgroundOff());
    }

    private void pauseWebPlaybackForResume() {
        resumeWebPlaybackOnResume = !isFinishing() && (resumeWebPlaybackOnResume || !webView.isPlaybackPaused());
        boolean wasPlaying = webView.isVideoPlaying();
        if (resumeWebPlaybackOnResume) webView.pauseVideoForResume();
        else webView.pauseVideo();
        if (!wasPlaying) publishWebPlayback();
    }

    private void pauseWebVideo() {
        boolean wasPlaying = webView.isVideoPlaying();
        webView.pauseVideo();
        if (!wasPlaying) publishWebPlayback();
    }

    private void pausePlayback() {
        if (isChangingConfigurations()) return;
        if (isWebPlaybackActive()) {
            pauseWebPlaybackForResume();
            return;
        }
        if (mService == null || !isOwner() || !isBindingOwner() || (isInPictureInPictureMode() && !isFinishing())) {
            takePendingPlaybackResume();
            return;
        }
        Player current = player().getPlayer();
        if (isFinishing() || (pendingResume != null && !pendingResume.matches(current))) takePendingPlaybackResume();
        PlaybackResume captured = null;
        if (!isFinishing() && current != null && current.getPlayWhenReady() && canResume(current) && current.getCurrentMediaItem() != null) {
            takePendingPlaybackResume();
            var calls = player().getScopedPlaybackCalls();
            captured = new PlaybackResume(current, current.getCurrentMediaItem(), calls,
                    mService.directSessionPauseRevision(), calls == null ? player().getPlaybackId() : null,
                    this::onBackgroundPlaybackRestarted);
            pendingResume = captured;
        }
        player().pause();
        // Observe only new actions on this exact player, after our own pause.
        if (captured != null && captured.calls() == null && pendingResume == captured) current.addListener(captured);
    }

    private boolean canResume(Player player) {
        return player.getPlaybackState() == Player.STATE_READY || player.getPlaybackState() == Player.STATE_BUFFERING || (player.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing());
    }

    private PlaybackResume takePendingPlaybackResume() {
        PlaybackResume resume = pendingResume;
        pendingResume = null;
        if (resume != null && resume.calls() == null) resume.player().removeListener(resume);
        return resume;
    }

    private void onBackgroundPlaybackRestarted(PlaybackResume resume) {
        // A system MediaSession Play can be followed by Pause before the TV
        // returns. This Activity must not override that last explicit intent.
        if (pendingResume == resume && isNativePlaybackCurrent() && resume.matches(player().getPlayer())) takePendingPlaybackResume();
    }

    private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls,
                                  long pauseRevision, String directPlaybackId, java.util.function.Consumer<PlaybackResume> restarted) implements Player.Listener {
        @Override public void onPlayWhenReadyChanged(boolean playing, int reason) {
            if (playing && reason == Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST) restarted.accept(this);
        }

        boolean matches(Player current) {
            if (player != current) return false;
            MediaItem mediaItem = current.getCurrentMediaItem();
            return mediaItem != null && item.mediaId.equals(mediaItem.mediaId) && Objects.equals(item.localConfiguration, mediaItem.localConfiguration);
        }
    }

    private void releaseController() {
        ListenableFuture<MediaController> future = mControllerFuture;
        mControllerFuture = null;
        if (future != null) MediaController.releaseFuture(future);
        if (mController != null) mController.removeListener(this);
        if (mController != null) getSeekView().setPlayer(null);
        mController = null;
    }

    private void releaseBinding() {
        playbackPlayerState.setValue(null);
        if (mService != null) mService.removePlayerCallback(mPlayerCallback);
        if (serviceConnection != null) serviceConnection.detach(this);
        serviceConnection = null;
        mService = null;
    }

    private void clearObservers() {
        foreverObserverRemovers.forEach(Runnable::run);
        foreverObserverRemovers.clear();
        serviceReadyObservers.clear();
    }

    private void dispatchPendingObservers() {
        if (!canDispatch()) return;
        serviceReadyObservers.forEach(ServiceReadyObserver::dispatch);
    }

    private final PlaybackService.PlayerCallback mPlayerCallback = new PlaybackService.PlayerCallback() {

        @Override
        public void onPreloadError(Object tag) {
            if (isNativePlaybackCurrent()) PlaybackActivity.this.onPreloadError(tag);
        }

        @Override
        public void onPreloadTransition(Object tag, long oldPositionMs, long oldDurationMs) {
            if (!isNativePlaybackCurrent()) return;
            getSeekView().cancelScrubbing();
            playbackCompletion.reset();
            PlaybackActivity.this.onPreloadTransition(tag, oldPositionMs, oldDurationMs);
        }

        @Override
        public void onPrepare() {
            if (isNativePlaybackOwner()) {
                playbackReplaced = false;
                playbackCompletion.reset();
                discMenuKeys.reset();
                attachPlayerView();
                onVideoSizeChanged(player().getPlayer().getVideoSize());
                PlaybackActivity.this.onPrepare();
                if (shouldPausePlayback()) pausePlayback();
            }
            updatePlaybackPlayerState();
        }

        @Override
        public void onTracksChanged() {
            if (!isNativePlaybackOwner()) return;
            PlaybackActivity.this.onTracksChanged();
            restoreDebugView();
        }

        @Override
        public void onDecodeChanged() {
            if (isNativePlaybackOwner()) PlaybackActivity.this.onDecodeChanged();
        }

        @Override
        public void onMediaOptionsChanged() {
            if (isNativePlaybackOwner()) PlaybackActivity.this.onMediaOptionsChanged();
        }

        @Override
        public void onError(String msg) {
            if (isNativePlaybackOwner() && acceptsPlayerFailure()) PlaybackActivity.this.onError(msg);
        }

        @Override
        public boolean supportsNetworkWakeRetry() {
            return supportsTerminalNetworkRecovery() && isNativePlaybackCurrent() && acceptsPlayerFailure() && !isFinishing() && !isDestroyed();
        }

        @Override
        public boolean admitNetworkWakeRetry() {
            return supportsNetworkWakeRetry() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED) &&
                    canDeferTerminalNetworkError();
        }

        @Override
        public void onNetworkWakeRetryExpired(String msg) {
            if (supportsNetworkWakeRetry() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED))
                PlaybackActivity.this.onError(msg);
        }

        @Override
        public boolean onRefresh() {
            if (!isNativePlaybackOwner()) return false;
            if (!acceptsPlayerFailure()) {
                // handleRefreshError set a retry flag on the outgoing player.
                // Clear it before it can rewrite the next item's cache headers.
                player().reset();
                return true;
            }
            boolean handled = PlaybackActivity.this.onRefresh();
            updatePlaybackPlayerState();
            return handled;
        }

        @Override
        public void onPlayerRebuild(Player player) {
            if (!isNativePlaybackOwner()) return;
            getSeekView().cancelScrubbing();
            discMenuKeys.reset();
            syncPlayerView(player);
            if (initialized && isBindingOwner() && playbackPlayerState.getValue() != null) playbackPlayerState.setValue(player());
        }

        @Override
        public void onDanmakuSourceChanged(@Nullable Uri uri) {
            if (isNativePlaybackOwner()) setDanmakuSource(uri);
        }

        @Override
        public void onDanmakuConfigChanged(DanmakuConfig config) {
            if (isNativePlaybackOwner()) danmakuController.setConfig(config);
        }

        @Override
        public void onDanmakuEnabledChanged(boolean enabled) {
            if (!isNativePlaybackOwner()) return;
            liveDanmaku.setEnabled(enabled);
            danmakuController.setEnabled(enabled);
        }

        @Override
        public void onDanmakuSent(String text) {
            if (isNativePlaybackOwner()) danmakuController.sendNow(text);
        }
    };

    @Override
    protected void initView(Bundle savedInstanceState) {
        super.initView(savedInstanceState);
        configurePlayerView();
        getSeekView().setDisplayedDurationSupplier(this::getActivePlaybackDuration);
        getSeekView().setNativeScrubPolicy(this::captureNativeScrub, this::resumeNativeScrub);
        if (!isFinishing() && mayActivatePlayback()) bindPlaybackService();
        addSeekListener();
    }

    @Override
    public void onEvents(@NonNull Player player, @NonNull Player.Events events) {
        if (events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION) && pendingResume != null && (mService == null || !pendingResume.matches(player().getPlayer()))) takePendingPlaybackResume();
        if (events.containsAny(Player.EVENT_TIMELINE_CHANGED, Player.EVENT_POSITION_DISCONTINUITY, Player.EVENT_MEDIA_ITEM_TRANSITION, Player.EVENT_PLAYBACK_STATE_CHANGED, Player.EVENT_AVAILABLE_COMMANDS_CHANGED)) updateKeyIncrement();
        if (events.containsAny(Player.EVENT_PLAYBACK_STATE_CHANGED, Player.EVENT_PLAY_WHEN_READY_CHANGED) && isNativePlaybackCurrent()) updateKeepScreenOn(player().getPlayer().isPlaying());
        if (isNativePlaybackCurrent() && playbackCompletion.update(player().getPlayer(), events)) onPlaybackEnded();
    }

    @Override
    public void onIsPlayingChanged(boolean isPlaying) {
        if (!isNativePlaybackCurrent()) return;
        updateKeepScreenOn(isPlaying);
        onPlayingChanged(isPlaying);
    }

    private void updateKeepScreenOn(boolean isPlaying) {
        int flag = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;
        boolean screenOn = (getWindow().getAttributes().flags & flag) != 0;
        boolean keepScreenOn = isPlaying || isDiscMenuActive();
        if (keepScreenOn && !screenOn) getWindow().addFlags(flag);
        else if (!keepScreenOn && screenOn) {
            // Preserve an already-lit screen only while buffering is still meant to play.
            if (!isBuffering() || !player().getPlayer().getPlayWhenReady()) getWindow().clearFlags(flag);
        }
    }

    @Override
    public void onPlaybackStateChanged(int state) {
        if (!isNativePlaybackCurrent()) return;
        onStateChanged(state);
        androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).discMenu(discMenu(), this);
    }

    @Override
    public void onVideoSizeChanged(@NonNull VideoSize size) {
        if (isNativePlaybackCurrent()) onSizeChanged(size);
    }

    @Override
    public void onServiceConnected(ComponentName name, IBinder binder) {
        mService = ((PlaybackService.LocalBinder) binder).getService();
        mService.addPlayerCallback(mPlayerCallback);
        buildControllerAsync();
        activateService();
    }

    @Override
    public void onServiceDisconnected(ComponentName name) {
        clearScrub();
        clearDanmakuSource();
        releaseController();
        playbackPlayerState.setValue(null);
        takePendingPlaybackResume();
        initialized = false;
        mService = null;
    }

    @Override
    protected void onStart() {
        super.onStart();
        activateService();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (isFinishing() || !mayActivatePlayback() || !claimBinding()) return;
        setRedirect(false);
        if (!initialized) activateService();
        dispatchPendingObservers();
        updatePlaybackPlayerState();
        androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).discMenu(discMenu(), this);
        if (webView != null) webView.onResume();
        if (!isWebPlaybackActive()) {
            resumePlayback();
        } else {
            restoreWebPlayback();
        }
    }

    @Override
    protected void onPause() {
        if (webView != null && !isInPictureInPictureMode()) webView.onPause();
        super.onPause();
        if (isRedirect()) pausePlayback();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) playbackKeys.reset();
    }

    @Override
    protected void onStop() {
        super.onStop();
        discMenuKeys.reset();
        androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).discMenu(null, this);
        if ((isWebPlaybackActive() || isOwner()) && shouldPausePlayback()) pausePlayback();
        if (!isInPictureInPictureMode()) detachPlayerView();
    }

    @Override
    protected void onDestroy() {
        unwatchBackgroundPlayback();
        tvReleaseSubtitlePermission();
        if (isFinishing() && pendingSubtitleExport != null && pendingSubtitleExport.retained()) SubtitleTranslation.releaseExport(pendingSubtitleExport.id());
        discMenuKeys.reset();
        androidx.media3.ui.TvPlayerOutput.of(getPlayerView()).discMenu(null, this);
        takePendingPlaybackResume();
        releaseWebView();
        clearObservers();
        detachPlayerView();
        liveDanmaku.close();
        danmakuController.close();
        super.onDestroy();
        releasePlaybackService();
    }

    private void releaseWebView() {
        releaseWebView(true);
    }

    private void releaseWebView(boolean destroy) {
        if (webView == null) return;
        getSeekView().cancelScrubbing();
        BrowserWebView current = webView;
        current.pauseVideo();
        current.hideCustomView();
        hideWebChallenge(current);
        webView = null;
        webMediaItem = null;
        publishWebPlayback();
        resumeWebPlaybackOnResume = false;
        webPlaybackState = Player.STATE_IDLE;
        if (current.getParent() instanceof ViewGroup parent) parent.removeView(current);
        if (destroy) current.release();
        syncSeekPlayer();
        getSeekView().setVisibility(View.VISIBLE);
        onWebPlaybackChanged(false);
    }

    private final BrowserWebView.PlaybackListener webViewListener = new BrowserWebView.PlaybackListener() {
        @Override
        public void onPlayingChanged(@NonNull BrowserWebView view, boolean isPlaying) {
            if (webView != view) return;
            if (isPlaying && shouldPausePlayback()) {
                pauseWebPlaybackForResume();
                return;
            }
            if (!isBindingOwner()) return;
            if (isPlaying) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            publishWebPlayback();
            PlaybackActivity.this.onPlayingChanged(isPlaying);
        }

        @Override
        public void onStateChanged(@NonNull BrowserWebView view, @NonNull BrowserWebView.PlaybackState state) {
            if (webView != view || !isBindingOwner()) return;
            updateWebSeek(state);
            int playerState = state.ended() ? Player.STATE_ENDED : state.buffering() ? Player.STATE_BUFFERING : Player.STATE_READY;
            if (webPlaybackState != playerState) {
                webPlaybackState = playerState;
                PlaybackActivity.this.onStateChanged(playerState);
            }
            publishWebPlayback();
            View progress = findViewById(R.id.progress);
            boolean visible = state.started() && state.buffering() && state.mediaError() == 0;
            if (progress != null && (progress.getVisibility() == View.VISIBLE) != visible) onWebProgressChanged(visible);
        }

        @Override
        public void onFailure(@NonNull BrowserWebView view, boolean rendererGone) {
            if (webView != view) return;
            releaseWebView(!rendererGone);
            if (isBindingOwner()) onError(ResUtil.getString(R.string.error_play_url));
        }

        @Override
        public void onFullscreenChanged(@NonNull BrowserWebView view, boolean fullscreen) {
            if (webView == view && (!fullscreen || isBindingOwner())) onWebFullscreenChanged(fullscreen);
        }

        @Override
        public void onChallengeChanged(@NonNull BrowserWebView view, boolean visible) {
            if (webView != view) return;
            if (!visible) hideWebChallenge(view);
            else if (isBindingOwner()) showWebChallenge(view);
        }
    };

    private void showWebChallenge(@NonNull BrowserWebView view) {
        if (webChallengeDialog != null) return;
        view.hideCustomView();
        if (!(view.getParent() instanceof ViewGroup parent)) return;
        webChallengeParent = parent;
        webChallengeIndex = parent.indexOfChild(view);
        webChallengeParams = view.getLayoutParams();
        parent.removeView(view);
        webChallengeDialog = CloudflareDialog.create(this, view, ignored -> onWebChallengeDismissed(view)).show();
    }

    private void hideWebChallenge(@NonNull BrowserWebView view) {
        CloudflareDialog dialog = webChallengeDialog;
        webChallengeDialog = null;
        if (dialog != null) dialog.dismiss();
        restoreWebChallenge(view);
    }

    private void onWebChallengeDismissed(@NonNull BrowserWebView view) {
        webChallengeDialog = null;
        restoreWebChallenge(view);
    }

    private void restoreWebChallenge(@NonNull BrowserWebView view) {
        ViewGroup parent = webChallengeParent;
        ViewGroup.LayoutParams params = webChallengeParams;
        webChallengeParent = null;
        webChallengeParams = null;
        if (webView != view || parent == null || view.getParent() != null) return;
        if (params == null) params = new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        parent.addView(view, Math.min(Math.max(0, webChallengeIndex), parent.getChildCount()), params);
        view.requestFocus();
    }

    private void updateWebSeek(@NonNull BrowserWebView.PlaybackState state) {
        if (!supportsWebSeek()) return;
        PlayerSeekView seekView = getSeekView();
        seekView.setVisibility(state.isSeekable() ? View.VISIBLE : View.GONE);
        if (!state.isSeekable()) return;
        seekView.getTimeBar().setKeyTimeIncrement(getKeyTimeIncrementMs(state.durationMs()));
        seekView.setExternalProgress(state.positionMs(), state.positionMs(), state.durationMs());
    }

    private final class ServiceReadyObserver<T> implements Observer<T> {

        private final Observer<T> observer;
        private T pendingValue;
        private boolean pending;

        private ServiceReadyObserver(Observer<T> observer) {
            this.observer = observer;
        }

        @Override
        public void onChanged(T value) {
            if (!canDispatch()) {
                pendingValue = value;
                pending = true;
            } else {
                deliver(value);
            }
        }

        private void deliver(T value) {
            pendingValue = null;
            pending = false;
            observer.onChanged(value);
        }

        private void dispatch() {
            if (pending && canDispatch()) deliver(pendingValue);
        }
    }
}
