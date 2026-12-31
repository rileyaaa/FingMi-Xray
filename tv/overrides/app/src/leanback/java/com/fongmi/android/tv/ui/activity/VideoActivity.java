package com.fongmi.android.tv.ui.activity;

import com.fingmi593.tv.TvNetworkRecovery;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Paint;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.TextUtils;
import android.text.style.ClickableSpan;
import android.util.DisplayMetrics;
import android.util.LruCache;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.RelativeLayout;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.FragmentActivity;
import androidx.leanback.widget.BaseGridView;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.Lifecycle;
import androidx.lifecycle.ViewModelProvider;
import androidx.media3.common.C;
import androidx.media3.common.DiscMenuState;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.Player;
import androidx.media3.exoplayer.source.TvMediaPolicy;
import androidx.media3.ui.PlayerSeekView;
import androidx.media3.ui.PlayerView;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.bumptech.glide.Glide;
import com.bumptech.glide.request.transition.Transition;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.DanmakuApi;
import com.fongmi.android.tv.api.SiteApi;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Danmaku;
import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.bean.Parse;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Sub;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.ActivityVideoBinding;
import com.fongmi.android.tv.databinding.AdapterEpisodeBinding;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.impl.CustomTarget;
import com.fongmi.android.tv.model.VideoViewModel;
import com.fongmi.android.tv.playback.ExternalPlayback;
import com.fongmi.android.tv.playback.PlaybackAction;
import com.fongmi.android.tv.playback.PlaybackIntent;
import com.fongmi.android.tv.playback.PlaybackReset;
import com.fongmi.android.tv.playback.PlaybackResult;
import com.fongmi.android.tv.playback.vod.VodDetailResult;
import com.fongmi.android.tv.playback.vod.VodPlayRequest;
import com.fongmi.android.tv.playback.vod.VodPlaybackController;
import com.fongmi.android.tv.playback.vod.VodPlaybackHost;
import com.fongmi.android.tv.playback.vod.VodPlaybackMedia;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.ui.adapter.ArrayAdapter;
import com.fongmi.android.tv.ui.adapter.EpisodeAdapter;
import com.fongmi.android.tv.ui.adapter.FlagAdapter;
import com.fongmi.android.tv.ui.adapter.PartAdapter;
import com.fongmi.android.tv.ui.adapter.QualityAdapter;
import com.fongmi.android.tv.ui.adapter.QuickAdapter;
import com.fongmi.android.tv.ui.custom.VodInput;
import com.fongmi.android.tv.ui.custom.CustomMovement;
import com.fongmi.android.tv.ui.dialog.ChapterDialog;
import com.fongmi.android.tv.ui.dialog.ContentDialog;
import com.fongmi.android.tv.ui.dialog.DanmakuDialog;
import com.fongmi.android.tv.ui.dialog.DecoderSettingDialog;
import com.fongmi.android.tv.ui.dialog.EditionDialog;
import com.fongmi.android.tv.ui.dialog.ParseDialog;
import com.fongmi.android.tv.ui.dialog.PlayerEngineDialog;
import com.fongmi.android.tv.ui.dialog.SpeedSettingDialog;
import com.fongmi.android.tv.ui.dialog.TrackDialog;
import com.fongmi.android.tv.utils.Clock;
import com.fongmi.android.tv.utils.FileChooser;
import com.fongmi.android.tv.utils.FileUtil;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.PartUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Sniffer;
import com.fongmi.android.tv.utils.Traffic;
import com.fongmi.android.tv.utils.Util;
import com.github.bassaer.library.MDColor;
import com.github.catvod.utils.UriUtil;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.BooleanSupplier;

public class VideoActivity extends PlaybackActivity implements VodPlaybackHost, VodInput.Listener, ParseDialog.Listener, ArrayAdapter.OnClickListener, FlagAdapter.OnClickListener, EpisodeAdapter.OnClickListener, QualityAdapter.OnClickListener, QuickAdapter.OnClickListener, Clock.Callback {

    private static final int EPISODE_GRID_COLUMNS = 2;
    private static final int EPISODE_GRID_MAX_ROWS = 4;
    private static final int EPISODE_LIST_CACHE_LIMIT = 16;
    private static final int EPISODE_RANGE_SIZE = 20;
    private static final int[] FOCUS_ORDER = {
            R.id.flag,
            R.id.quality,
            R.id.episode,
            R.id.array,
            R.id.episodeGrid,
            R.id.part,
            R.id.quick
    };

    private final LruCache<Map<String, Integer>, EpisodeListMetrics> mEpisodeListCache = new LruCache<>(EPISODE_LIST_CACHE_LIMIT);
    private final Runnable mEpisodeRefreshRunnable = this::runPendingEpisodeRefresh;
    private AdapterEpisodeBinding mEpisodeMeasureBinding;
    private EpisodeListMetrics mEpisodeMetrics;
    private Flag mFocusFlag;
    private Episode mFocusEpisode;
    private String mEpisodeMeasureEnvKey;
    private int mEpisodeAvailableWidth;
    private boolean mEpisodePendingConfigRefresh;

    private static String episodeTitle(Episode item) {
        return item.getDesc().concat(item.getName());
    }

    private static final class EpisodeListMetrics {
        final Set<String> titles;
        final int averageWidth;
        int rowHeight;

        EpisodeListMetrics(Set<String> titles, int averageWidth) {
            this.titles = titles;
            this.averageWidth = averageWidth;
        }
    }

    private ActivityVideoBinding mBinding;
    private CustomTarget<Drawable> mArtworkTarget;
    private VideoViewModel mViewModel;
    private java.util.function.BiConsumer<Result, okhttp3.Call.Factory> pendingComments;
    private boolean trafficRequiresBinding;
    private final com.fingmi593.tv.TvPlaybackPipe fingmiPipe = new com.fingmi593.tv.TvPlaybackPipe(this);
    private VodPlaybackController mVod;
    private FlagAdapter mFlagAdapter;
    private EpisodeAdapter mEpisodeAdapter;
    private QualityAdapter mQualityAdapter;
    private ArrayAdapter mArrayAdapter;
    private PartAdapter mPartAdapter;
    private QuickAdapter mQuickAdapter;
    private ViewGroup.LayoutParams mFrameParams;
    private VodInput mInput;
    private SpeedPressOwner mSpeedPressOwner;
    private final Map<MediaSeekKey, MediaSeekPress> mMediaSeekPresses = new HashMap<>();
    private Clock mClock;
    private View mFocus1;
    private Episode mFocus1Episode;
    private View mFocus2;
    private Runnable mR1;
    private Runnable mR3;
    private Runnable mR4;
    private final Runnable mWebControlFocus = this::restoreWebControlFocus;
    private History mHistory;
    private boolean fullscreen;
    private boolean webFullscreen;
    private boolean externalPlaybackCompleted;
    private static final String STATE_EXTERNAL_DOCUMENT = "tv_external_document_owner";
    private static final String STATE_EXTERNAL_PENDING = "tv_external_pending_return";
    private final TvExternalResultOwner externalResult = new TvExternalResultOwner();
    private static final String EXTRA_DETAIL_CATALOG = "tv_detail_catalog_id";
    private static final String STATE_DETAIL_CATALOG_BOUND = "tv_detail_catalog_bound";
    private Integer detailCatalogId;
    private boolean useParse;

    private record SpeedPressOwner(PlayerManager manager, Player engine, String id, long attempt) {}

    private record MediaSeekKey(int device, int code) {}

    private record MediaSeekPress(long downTime, BooleanSupplier webScope, PlayerManager manager, Player engine,
                                  Player controller, String id, long attempt) {}

    public static void push(FragmentActivity activity, String text) {
        if (TextUtils.isEmpty(text)) return;
        Uri uri = UriUtil.uri(text);
        if (FileChooser.isFileSource(uri)) file(activity, uri);
        else start(activity, Sniffer.getUrl(text));
    }

    public static void file(FragmentActivity activity, Uri fileUri) {
        if (fileUri == null || activity.isFinishing() || activity.isDestroyed()) return;
        start(activity, SiteApi.LOCAL, fileUri.toString(), FileUtil.getDisplayName(fileUri));
    }

    public static void cast(Activity activity, History history) {
        history = history.copy();
        history.setVodPic(ImgUtil.cache(history.getVodPic()));
        Intent intent = createIntent(activity, history.getSiteKey(), history.getVodId(), history.getVodName(), history.getVodPic());
        intent.putExtra("history", history.toString());
        intent.putExtra("cast", true);
        activity.startActivity(intent);
    }

    public static void collect(Activity activity, String key, String id, String name, String pic) {
        start(activity, key, id, name, pic, null, true, false);
    }

    public static void collect(Activity activity, String key, Vod item) {
        Intent intent = createIntent(activity, key, item);
        intent.putExtra("collect", true);
        activity.startActivity(intent);
    }

    public static void start(Activity activity, String key, Vod item, String mark) {
        Intent intent = createIntent(activity, key, item);
        intent.putExtra("mark", item.getPlayId().isEmpty() ? mark : null);
        activity.startActivity(intent);
    }

    public static void start(Activity activity, String url) {
        start(activity, SiteApi.PUSH, url, url);
    }

    public static void start(Activity activity, String key, String id, String name) {
        start(activity, key, id, name, null);
    }

    public static void start(Activity activity, String key, String id, String name, String pic) {
        start(activity, key, id, name, pic, null);
    }

    public static void start(Activity activity, String key, String id, String name, String pic, String mark) {
        start(activity, key, id, name, pic, mark, false, false);
    }

    public static void start(Activity activity, String key, String id, String name, String pic, String mark, boolean collect, boolean cast) {
        Intent intent = createIntent(activity, key, id, name, pic);
        intent.putExtra("collect", collect);
        intent.putExtra("cast", cast);
        intent.putExtra("mark", mark);
        activity.startActivity(intent);
    }

    private static Intent createIntent(Activity activity, String key, Vod item) {
        Intent intent = createIntent(activity, key, item.getId(), item.getName(), item.getPic());
        intent.putExtra("playId", item.getPlayId());
        return intent;
    }

    private static Intent createIntent(Activity activity, String key, String id, String name, String pic) {
        Intent intent = new Intent(activity, VideoActivity.class);
        intent.putExtra("name", name);
        intent.putExtra("key", key);
        intent.putExtra("id", id);
        Integer catalog = catalogForIntent(intent);
        if (catalog != null) intent.putExtra(EXTRA_DETAIL_CATALOG, catalog.intValue());
        putPic(intent, pic);
        return intent;
    }

    private static void putPic(Intent intent, String pic) {
        intent.removeExtra("pic");
        pic = ImgUtil.cache(pic);
        if (!TextUtils.isEmpty(pic)) intent.putExtra("pic", pic);
    }

    private boolean isCast() {
        return getIntent().getBooleanExtra("cast", false);
    }

    private String getName() {
        return Objects.toString(getIntent().getStringExtra("name"), "");
    }

    private String getPic() {
        return Objects.toString(getIntent().getStringExtra("pic"), "");
    }

    private String getMark() {
        return Objects.toString(getIntent().getStringExtra("mark"), "");
    }

    private String getKey() {
        return Objects.toString(getIntent().getStringExtra("key"), "");
    }

    private String getId() {
        return Objects.toString(getIntent().getStringExtra("id"), "");
    }

    private static Integer catalogForIntent(Intent intent) {
        String key = intent.getStringExtra("key");
        // Direct local/PUSH playback is not a request for a catalog's site ID.
        if (TextUtils.isEmpty(key) || SiteApi.LOCAL.equals(key) || SiteApi.PUSH.equals(key)) return null;
        return intent.getIntExtra(EXTRA_DETAIL_CATALOG, VodConfig.getCid());
    }

    private void restoreDetailCatalog(Bundle state) {
        if (state != null && state.containsKey(STATE_DETAIL_CATALOG_BOUND)) {
            detailCatalogId = state.getBoolean(STATE_DETAIL_CATALOG_BOUND)
                    ? state.getInt(EXTRA_DETAIL_CATALOG) : null;
        } else detailCatalogId = catalogForIntent(getIntent());
    }

    private void saveDetailCatalog(Bundle state) {
        state.putBoolean(STATE_DETAIL_CATALOG_BOUND, detailCatalogId != null);
        if (detailCatalogId != null) state.putInt(EXTRA_DETAIL_CATALOG, detailCatalogId);
    }

    private boolean ownsDetailCatalog() {
        return detailCatalogId == null || detailCatalogId == VodConfig.getCid();
    }

    private boolean closeIfCatalogRetired() {
        if (ownsDetailCatalog()) return false;
        if (!isFinishing() && !isDestroyed()) {
            // A restored task is not an instruction to change the active profile,
            // or to resolve the old site's ID in another profile.
            Notify.show(R.string.error_config_get);
            finish();
        }
        return true;
    }

    @Override
    protected boolean mayActivatePlayback() {
        return ownsDetailCatalog();
    }

    private boolean isSameVideo(Intent intent) {
        String key = Objects.toString(intent.getStringExtra("key"), "");
        String id = Objects.toString(intent.getStringExtra("id"), "");
        return Objects.equals(detailCatalogId, catalogForIntent(intent))
                && TextUtils.equals(key, getKey()) && TextUtils.equals(id, getId());
    }

    @Override
    public String getHistoryKey() {
        int catalog = detailCatalogId == null ? VodConfig.getCid() : detailCatalogId;
        return getKey().concat(AppDatabase.SYMBOL).concat(getId()).concat(AppDatabase.SYMBOL) + catalog;
    }

    @Override
    public History takeCastHistory() {
        Intent intent = getIntent();
        History history = History.objectFrom(intent.getStringExtra("history"));
        intent.removeExtra("history");
        return history;
    }

    private Site getSite() {
        return VodConfig.get().getSite(getKey());
    }

    private int getScale() {
        return mHistory != null && mHistory.getScale() != -1 ? Math.clamp(mHistory.getScale(), PlayerSetting.MIN_SCALE, PlayerSetting.MAX_SCALE) : PlayerSetting.getScale();
    }

    private void setScale(int scale) {
        mVod.setScale(scale);
        mBinding.player.setResizeMode(PlayerSetting.getScaleMode(scale));
        mBinding.control.action.scale.setText(ResUtil.getStringArray(R.array.select_scale)[scale]);
    }

    @Override
    public boolean isFromCollect() {
        return getIntent().getBooleanExtra("collect", false);
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityVideoBinding.inflate(getLayoutInflater());
    }

    @Override
    protected PlaybackService.NavigationCallback getNavigationCallback() {
        return mNavigationCallback;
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
        if (closeIfCatalogRetired() || isFinishing()) return;
        mVod.onPlaybackServiceReady();
        TvNetworkRecovery.ownerReady(this);
        applyExternalReturn();
    }

    @Override
    public void onServiceDisconnected(ComponentName name) {
        externalResult.retireDelivery();
        trafficRequiresBinding = true;
        App.removeCallbacks(mR3);
        fingmiPipe.stop();
        super.onServiceDisconnected(name);
        cancelInputForPlaybackChange();
    }

    @Override
    protected void onPlaybackBindingReplaced() {
        externalResult.retireDelivery();
        trafficRequiresBinding = true;
        App.removeCallbacks(mWebControlFocus, mR3);
        cancelInputForPlaybackChange();
        fingmiPipe.stop();
        super.onPlaybackBindingReplaced();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        Integer catalog = catalogForIntent(intent);
        if (catalog != null && catalog != VodConfig.getCid()) return;
        if (TextUtils.isEmpty(intent.getStringExtra("id")) || (isSameVideo(intent) && !intent.hasExtra("history") && TextUtils.isEmpty(intent.getStringExtra("playId")))) return;
        clearFullscreenEpisodeFocus();
        mInput.cancelSeek();
        externalResult.retireDelivery();
        onDetailFallbackCancelled();
        externalPlaybackCompleted = false;
        saveHistory(true);
        retireVodSource();
        mVod.reset();
        // A new title owns its own search terms. Source fallback, in contrast,
        // may still need the current terms while looking for another provider.
        mPartAdapter.clear();
        mBinding.part.setTag(null);
        mBinding.part.setVisibility(View.GONE);
        detailCatalogId = catalog;
        setPlaybackIntent(intent);
        renderFallbackName(getName());
        updateNavigationKey();
        checkId();
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        restoreDetailCatalog(savedInstanceState);
        boolean retired = closeIfCatalogRetired();
        if (savedInstanceState != null && !retired) {
            String document = savedInstanceState.getString(STATE_EXTERNAL_DOCUMENT);
            String pending = savedInstanceState.getString(STATE_EXTERNAL_PENDING);
            if (pending == null) externalResult.restoreDocument(document);
            else if (document == null) externalResult.restorePending(pending);
        }
        super.initView(savedInstanceState);
        mFrameParams = mBinding.video.getLayoutParams();
        mClock = Clock.create(mBinding.widget.clock);
        mInput = VodInput.create(this, this);
        mR1 = this::hideControl;
        mR3 = this::setTraffic;
        mR4 = this::showEmpty;
        setRecyclerView();
        setVideoView();
        setViewModel();
        if (retired) return;
        renderFallbackName(getName());
        checkCast();
        checkId();
    }

    @Override
    @SuppressLint("ClickableViewAccessibility")
    protected void initEvent() {
        mBinding.keep.setOnClickListener(view -> onKeep());
        mBinding.video.setOnClickListener(view -> onVideo());
        mBinding.change.setOnClickListener(view -> onChange());
        mBinding.content.setOnClickListener(view -> onContent());
        mBinding.control.action.text.setOnClickListener(this::onTrack);
        mBinding.control.action.audio.setOnClickListener(this::onTrack);
        mBinding.control.action.video.setOnClickListener(this::onTrack);
        mBinding.control.action.ending.setUpListener(this::onEndingAdd);
        mBinding.control.action.ending.setDownListener(this::onEndingSub);
        mBinding.control.action.opening.setUpListener(this::onOpeningAdd);
        mBinding.control.action.opening.setDownListener(this::onOpeningSub);
        mBinding.control.action.next.setOnClickListener(view -> checkNext());
        mBinding.control.action.prev.setOnClickListener(view -> checkPrev());
        mBinding.control.action.scale.setOnClickListener(view -> onScale());
        mBinding.control.action.speed.setOnClickListener(view -> onSpeed());
        mBinding.control.action.speed.setUpListener(this::onSpeedAdd);
        mBinding.control.action.speed.setDownListener(this::onSpeedSub);
        mBinding.control.action.reset.setOnClickListener(view -> onReset());
        mBinding.control.action.replay.setOnClickListener(view -> onReplay());
        mBinding.control.action.parse.setOnClickListener(view -> onParse());
        mBinding.control.action.player.setOnClickListener(view -> onPlayer());
        mBinding.control.action.fingmiXray.setOnClickListener(view -> {
            Object identity = mVod == null ? null : mVod.resolvedIdentity();
            if(identity==null)return;
            fingmiPipe.toggle(identity,false);
            mVod.refresh();
        });
        mBinding.control.action.decoder.setOnClickListener(view -> onDecoder());
        mBinding.control.action.ending.setOnClickListener(view -> onEnding());
        mBinding.control.action.repeat.setOnClickListener(view -> onRepeat());
        mBinding.control.action.danmaku.setOnClickListener(view -> onDanmaku());
        mBinding.control.action.edition.setOnClickListener(view -> onEdition());
        mBinding.control.action.chapter.setOnClickListener(view -> onChapter());
        mBinding.control.action.discMenu.setOnClickListener(this::onDiscMenu);
        mBinding.control.action.discMenu.setOnLongClickListener(this::onDiscMenuLong);
        mBinding.control.action.opening.setOnClickListener(view -> onOpening());
        mBinding.control.action.speed.setOnLongClickListener(view -> onSpeedLong());
        mBinding.control.action.ending.setOnLongClickListener(view -> onEndingReset());
        mBinding.control.action.opening.setOnLongClickListener(view -> onOpeningReset());
        mBinding.video.setOnTouchListener((view, event) -> mInput.onTouchEvent(event));
        mBinding.flag.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                Flag item = mFlagAdapter.getCurrentItem(child, position);
                if (item != null) onItemClick(item);
            }
        });
        OnChildViewHolderSelectedListener episodeFocusListener = new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                if (parent != getEpisodeView() || mBinding.video == mFocus1) return;
                Episode item = mEpisodeAdapter.getCurrentItem(child, position);
                if (item == null) return;
                mFocus1 = child.itemView;
                mFocus1Episode = item;
            }
        };
        mBinding.episode.addOnChildViewHolderSelectedListener(episodeFocusListener);
        mBinding.episodeGrid.addOnChildViewHolderSelectedListener(episodeFocusListener);
        View.OnLayoutChangeListener widthListener = (v, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (right - left != oldRight - oldLeft) onEpisodeWidthChanged();
        };
        mBinding.scroll.addOnLayoutChangeListener(widthListener);
        mBinding.episodeGrid.addOnLayoutChangeListener(widthListener);
    }

    private void setRecyclerView() {
        mBinding.flag.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.flag.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.flag.setAdapter(mFlagAdapter = new FlagAdapter(this));
        mBinding.episode.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.episode.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.episode.setAdapter(mEpisodeAdapter = new EpisodeAdapter(this));
        mBinding.episodeGrid.setNumColumns(EPISODE_GRID_COLUMNS);
        mBinding.episodeGrid.setColumnWidth(0);
        mBinding.episodeGrid.setWindowAlignmentOffsetPercent(15f);
        mBinding.episode.setOnUnhandledKeyListener(event -> onEpisodeKey(mBinding.episode, event));
        mBinding.episodeGrid.setOnUnhandledKeyListener(event -> onEpisodeKey(mBinding.episodeGrid, event));
        mBinding.quality.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.quality.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.quality.setAdapter(mQualityAdapter = new QualityAdapter(this));
        mBinding.array.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.array.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.array.setAdapter(mArrayAdapter = new ArrayAdapter(this));
        mBinding.part.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.part.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.part.setAdapter(mPartAdapter = new PartAdapter(item -> mVod.search(item)));
        mBinding.quick.setHorizontalSpacing(ResUtil.dp2px(8));
        mBinding.quick.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.quick.setAdapter(mQuickAdapter = new QuickAdapter(this));
    }

    private void setVideoView() {
        setSeekNextFocusDown(R.id.next);
        setActionFocusBoundary(mBinding.control.action.getRoot());
        PlayerEngineDialog.setText(mBinding.control.action.player);
        mBinding.control.action.danmaku.setVisibility(DanmakuSetting.isLoad() ? View.VISIBLE : View.GONE);
    }

    private void setPlaybackMode() {
        if (isWebPlaybackActive()) return;
        PlaybackAction.setPlaybackMode(player(), mBinding.control.action.player);
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(VideoViewModel.class);
        mVod = mViewModel.createPlaybackController(this);
        observeWhenServiceReady(mViewModel.getDetail(), this::onDetailObserved);
        observeWhenServiceReady(mViewModel.getSearch(), this::onSearchObserved);
        observeWhenServiceReady(mViewModel.getPreload(), this::onPreloadObserved);
        observeWhenServiceReady(mViewModel.getPlayback(), this::onPlaybackObserved);
    }

    private void onDetailObserved(VodDetailResult result) {
        if (result == null || closeIfCatalogRetired() || isFinishing()) return;
        if (result.isRetired(getVodKey(), getVodId())) {
            // End this loading screen without searching a different catalog for the old id.
            if (mBinding.progressLayout.isProgress()) renderEmptyDetail();
            return;
        }
        if (!result.matches(getVodKey(), getVodId())) return;
        ExternalPlayback.applyTitle(result.result(), getIntent());
        mVod.onDetailResult(result);
    }

    private void onPlaybackObserved(PlaybackResult<VodPlayRequest> result) {
        if (closeIfCatalogRetired() || isFinishing()) return;
        mVod.onPlaybackResult(result);
    }

    private void onPreloadObserved(PlaybackResult<VodPlayRequest> result) {
        if (closeIfCatalogRetired() || isFinishing()) return;
        mVod.onPreloadResult(result);
    }

    private void onSearchObserved(Result result) {
        if (closeIfCatalogRetired() || isFinishing()) return;
        mVod.onSearchResult(result);
    }

    @Override
    public String getVodKey() {
        return getKey();
    }

    @Override
    public String getVodId() {
        return getId();
    }

    @Override
    public void setVodId(String id) {
        String oldKey = getHistoryKey();
        boolean owned = isPlaybackCurrent();
        getIntent().putExtra("id", id);
        if (owned) player().updateKey(oldKey, getHistoryKey());
    }

    @Override
    public String getVodName() {
        return getName();
    }

    @Override
    public String getVodPic() {
        return getPic();
    }

    @Override
    public String getVodMark() {
        return getMark();
    }

    @Override
    public String getVodPlayId() {
        return Objects.toString(getIntent().getStringExtra("playId"), "");
    }

    @Override
    public void clearVodPlayId() {
        getIntent().removeExtra("playId");
    }

    @Override
    public boolean isSiteChangeable() {
        Site site = getSite();
        // A recognized direct HTTP media URL on the unconfigured built-in
        // PUSH player has no candidate site. The empty Site's default true
        // otherwise suppresses the existing same-source network retry.
        if (SiteApi.PUSH.equals(getKey()) && site.isEmpty()) {
            String link = getId();
            Uri uri = UriUtil.uri(link);
            String scheme = UriUtil.scheme(uri);
            if (("http".equals(scheme) || "https".equals(scheme)) && !uri.isOpaque()
                    && uri.getHost() != null && uri.getUserInfo() == null && Sniffer.isVideoFormat(link)) return false;
        }
        return site.isChangeable();
    }

    @Override
    public boolean isHostFinishing() {
        return isFinishing() || isDestroyed() || !ownsDetailCatalog();
    }

    @Override
    public boolean isPlayerEmpty() {
        return !isWebPlaybackActive() && player().isEmpty();
    }

    @Override
    public boolean hasPlaybackSession() {
        return hasActivePlaybackSession();
    }

    @Override
    public boolean isLivePlayback() {
        return service() != null && isOwner() && player().isLive();
    }

    @Override
    public boolean canTrackPlaybackProgress() {
        return ownsDetailCatalog() && (isWebPlaybackActive() ? canTrackActivePlaybackProgress() : isPlaybackCurrent() && player().isVod() && !isIsoNavigationPlayback());
    }

    @Override
    public boolean isIsoNavigationPlayback() {
        return super.isIsoNavigationPlayback();
    }

    @Override
    public boolean canPreloadNext() {
        return isNativePlaybackCurrent() && !ExternalPlayback.returnsResult(getIntent()) && player().canPreloadNext();
    }

    @Override
    public boolean usesResolvedEpisodeTransition() {
        return player().getEngine() == PlayerSetting.ENGINE_MPV;
    }

    @Override
    public boolean isPlayerPlaying() {
        return isPlaybackCurrent() && !isWebPlaybackActive() && player().isPlaying();
    }

    @Override
    public long getPlayerPosition() {
        return getActivePlaybackPosition();
    }

    @Override
    public long getPlayerDuration() {
        return getActivePlaybackDuration();
    }

    @Override
    public void usePushId(String id) {
        getIntent().putExtra("key", SiteApi.PUSH).putExtra("id", id);
    }

    @Override
    public void onPlaybackRequested() {
        cancelInputForPlaybackChange();
        showProgress();
    }

    // Capture history first and retire before changing the Intent: the old
    // history key identifies our player while the next detail is unresolved.
    private void retireVodSource() {
        cancelInputForPlaybackChange();
        mClock.setCallback(null);
        if (!stopWebPlayback() && isPlaybackCurrent()) {
            player().reset();
            player().stop();
            player().clear();
        }
        fingmiPipe.stop();
        clearDetailPresentation();
    }

    // A replacement may be slow, fail outright, or omit fields. Only partial
    // updates from the same owner can reuse the current clickable labels.
    private void clearDetailPresentation() {
        // A new source owns its own episodes, qualities and ordering controls.
        mArrayAdapter.clear();
        mEpisodeAdapter.clear();
        mFlagAdapter.clear();
        mQualityAdapter.addAll(Result.empty());
        mBinding.array.setVisibility(View.GONE);
        mBinding.episode.setVisibility(View.GONE);
        mBinding.flag.setVisibility(View.GONE);
        mBinding.quality.setVisibility(View.GONE);
        mFocus1 = null;
        mFocus1Episode = null;
        CustomTarget<Drawable> previous = mArtworkTarget;
        mArtworkTarget = null;
        mBinding.player.setDefaultArtwork(null);
        if (previous != null && !isDestroyed()) Glide.with(this).clear(previous);
        mBinding.content.setTag(null);
        mBinding.control.action.opening.setText(openingText(History.AUTO_SKIP));
        mBinding.control.action.ending.setText(endingText(History.AUTO_SKIP));
        mBinding.widget.title.setText("");
        mBinding.widget.subtitle.setText("");
        mBinding.widget.subtitle.setVisibility(View.GONE);
        for (TextView field : new TextView[]{mBinding.site, mBinding.year, mBinding.area,
                mBinding.type, mBinding.director, mBinding.actor, mBinding.remark}) {
            field.setText("");
            field.setVisibility(View.GONE);
        }
    }

    @Override
    public void prepareSource(Vod item) {
        clearFullscreenEpisodeFocus();
        mInput.cancelSeek();
        onDetailFallbackCancelled();
        retireVodSource();
        ExternalPlayback.clearOptions(getIntent());
        getIntent().putExtra("key", item.getSiteKey());
        if (detailCatalogId == null) detailCatalogId = catalogForIntent(getIntent());
        getIntent().putExtra("id", item.getId());
        getIntent().putExtra("playId", item.getPlayId());
        if (!item.getPlayId().isEmpty()) getIntent().removeExtra("mark");
        putPic(getIntent(), item.getPic());
        mBinding.scroll.scrollTo(0, 0);
        updateNavigationKey();
    }

    @Override
    public void stopPlaybackForRefresh() {
        stopVideoPlayback(false);
    }

    @Override
    public void stopPlaybackForEpisodeTransition() {
        stopVideoPlayback(true);
    }

    private void stopVideoPlayback(boolean episodeTransition) {
        cancelInputForPlaybackChange();
        if (!isBindingOwner()) return;
        stopPlaybackForRefresh(episodeTransition);
        fingmiPipe.stop();
        mClock.setCallback(null);
    }

    @Override
    public void resetPlaybackForError(String msg, boolean resetTracks) {
        mClock.setCallback(null);
        PlaybackReset.afterError(player(), resetTracks);
        fingmiPipe.stop();
        showError(msg);
    }

    public void resetPlaybackForError(String msg) {
        resetPlaybackForError(msg, true);
    }

    @Override
    public void replay(long position) {
        if (replayWebPlayback(position)) return;
        player().replay(position);
    }

    @Override
    public void seekPlayback(long position) {
        mInput.cancelSeek();
        long current = getPlayerPosition();
        if (current >= 0) seekTo(position - current);
    }

    @Override
    protected long endingDurationMs() {
        return mHistory == null ? 0 : mHistory.getEnding();
    }

    @Override
    protected Float initialPlaybackSpeed() {
        return mHistory == null ? null : mHistory.getSpeed();
    }

    @Override
    public void setPlaybackEnding(long endingMs) {
        if (!isWebPlaybackActive() && isPlaybackCurrent()) player().setEnding(endingMs);
    }

    @Override
    public boolean isPlaybackEndingManaged() {
        return !isWebPlaybackActive() && isPlaybackCurrent() && player().isEndingManaged();
    }

    @Override
    public boolean isRepeatingEpisode() {
        return isNativePlaybackCurrent() && player().isRepeatOne();
    }

    @Override
    public boolean seekWithinRepeatingEpisode(long position) {
        var controller = controller();
        if (!isRepeatingEpisode() || controller == null || !controller.isCommandAvailable(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM)) return false;
        mInput.cancelSeek();
        // This automatic seek must not undo a pause received just before the time callback.
        controller.seekTo(position);
        return true;
    }

    @Override
    public void startPlayback(Result result, boolean useParse, long startPositionMs, MediaMetadata metadata) {
        var comments = pendingComments;
        pendingComments = null;
        mInput.cancelSeek();
        ExternalPlayback.apply(result, getIntent());
        startPositionMs = ExternalPlayback.takePosition(getIntent(), startPositionMs);
        if(fingmiPipe.prefers(mVod.resolvedIdentity(),false)) {
            var lease = mVod.captureResolvedSource(result);
            if (lease == null || !isBindingOwner()) return;
            stopWebPlayback();
            // Apply the same narrow type-1 inference while retaining the scoped lease.
            selectDirectRtspForTypeOne(result, useParse);
            if(!canAttachScopedHttpPlayback(result,useParse)) {fingmiPipe.stop();scopedPlaybackBlocked();return;}
            long position=startPositionMs, timeout=getSite().getTimeout();
            String key=getHistoryKey();
            fingmiPipe.open(calls -> {
                if (!startScopedVodPlayback(key, result, timeout, position, metadata, calls, lease)) {
                    fingmiPipe.discardIfInstalledFactory(calls);
                } else if (comments != null) comments.accept(result, calls);
            }, () -> {
                if (isBindingOwner() && lease.owns(result)) scopedPlaybackBlocked();
            }, () -> {
                if (isBindingOwner() && lease.owns(result)) resetPlaybackForError("Xray 設定狀態已變更，請重新確認後播放。");
            });
            return;
        }
        fingmiPipe.stop();
        if (startWebPlayback(mBinding.video, result, metadata)) return;
        selectDirectRtspForTypeOne(result, useParse);
        startPlayer(getHistoryKey(), result, useParse, getSite().getTimeout(), startPositionMs, metadata);
    }

    private void selectDirectRtspForTypeOne(Result result, boolean useParse) {
        // The type-1 TV catalog only inferred this parse flag from a web URL
        // sniffer. An explicitly selected parser or non-direct route still wins.
        if (useParse || getSite().getType() != 1 || result.getParse() != 1 || result.getJx() != 0
                || !result.getPlayUrl().isEmpty() || result.getDrm() != null) return;
        Uri uri = result.getUrl().uri();
        if (TvMediaPolicy.rtsp(uri.getScheme()) && !TextUtils.isEmpty(uri.getHost())) result.setParse(0);
    }

    @Override
    public boolean preloadPlayback(Result result, long startPositionMs, MediaMetadata metadata, VodPlayRequest request) {
        if (fingmiPipe.prefers(mVod.resolvedIdentity(), false)) return false;
        return !isWebPlayback(result) && player().preload(PlaySpec.from(result, getHistoryKey(), metadata).setEnding(endingDurationMs()), startPositionMs, request);
    }

    @Override
    public boolean updatePreloadedStartPosition(VodPlayRequest request, long positionMs) {
        return isBindingOwner() && player().updatePreloadedStartPosition(request, positionMs);
    }

    @Override
    public boolean seekToPreloaded(VodPlayRequest request) {
        return isBindingOwner() && player().seekToPreloaded(request);
    }

    @Override
    public boolean hasUncommittedCataloguePreload() {
        return service() != null && isOwner() && isBindingOwner() && player().hasUncommittedCataloguePreload();
    }

    @Override
    public void clearPreload() {
        if (service() != null && isOwner() && isBindingOwner()) player().clearPreload();
    }

    @Override
    public void loadDanmaku(Result result, History history, Episode episode) {
        pendingComments = null;
        if (!isBindingOwner()) return;
        DanmakuApi.cancelAutomaticSearch();
        if (!fingmiPipe.prefers(mVod.resolvedIdentity(), false)) {
            VodPlaybackMedia.searchDanmaku(result, history, episode,
                    () -> isNativePlaybackCurrent() && mVod.isCurrentResult(result) && player().getScopedPlaybackCalls() == null,
                    player()::setDanmaku, player()::addDanmaku);
            return;
        }
        // The controller renders episode metadata before starting the player.
        // Wait for this exact request's installed media client, not the previous one.
        var lease = mVod.captureResolvedSource(result);
        if (lease == null) return;
        pendingComments = (candidate, calls) -> {
            if (calls == null || !lease.owns(candidate) || !isNativePlaybackCurrent()
                    || player().getScopedPlaybackCalls() != calls) return;
            VodPlaybackMedia.searchDanmaku(result, history, episode,
                    () -> isNativePlaybackCurrent() && lease.owns(result) && player().getScopedPlaybackCalls() == calls,
                    player()::setDanmaku, player()::addDanmaku, calls);
        };
    }

    @Override
    public void renderDetail(Vod item, History history) {
        mHistory = history;
        mBinding.progressLayout.showContent();
        renderFallbackName(item.getName());
        mBinding.video.requestFocus();
        App.removeCallbacks(mR4);
        renderArtwork(item.getPic());
        checkKeepImg();
        mBinding.content.setTag(item.getContent());
        setText(item);
        updateKeep();
    }

    @Override
    public void renderVodUpdate(Vod item) {
        if (!item.getId().isEmpty()) updateNavigationKey();
        renderVodMetadata(item.getName(), item.getPic());
        String content = item.getContent();
        if (!content.isEmpty()) mBinding.content.setTag(content);
        setText(item);
    }

    private void renderVodMetadata(String name, String pic) {
        if (name.isEmpty() && pic.isEmpty()) return;
        if (!name.isEmpty()) renderFallbackName(name);
        if (!name.isEmpty()) setPartAdapter();
        if (!pic.isEmpty()) renderArtwork(pic);
        updateKeep();
    }

    @Override
    public void renderEmptyDetail() {
        showEmpty();
    }

    @Override
    public void renderFallbackName(String name) {
        getIntent().putExtra("name", name);
        mBinding.name.setText(name);
    }

    @Override
    public void renderFlags(List<Flag> items) {
        mBinding.flag.setVisibility(items.isEmpty() ? View.GONE : View.VISIBLE);
        mFlagAdapter.addAll(items);
        updateFocus();
    }

    @Override
    public void renderEpisodes(List<Episode> items) {
        setEpisodeAdapter(items, true);
    }

    @Override
    public void renderFlagSelection(Flag item) {
        mBinding.flag.setSelectedPosition(mFlagAdapter.indexOf(item));
        notifyItemChanged(mBinding.flag, mFlagAdapter);
    }

    @Override
    public void renderEpisodeSelection(Episode item) {
        if (isFullscreen() && mFocusEpisode != null && item != null) {
            mFocusFlag = getCurrentFlag();
            mFocusEpisode = item;
        }
        BaseGridView view = getEpisodeView();
        notifyItemChanged(view, mEpisodeAdapter);
        view.setSelectedPosition(mEpisodeAdapter.getPosition());
    }

    @Override
    public void renderReverseEpisodes(List<Episode> items, boolean scroll) {
        setEpisodeAdapter(items, scroll);
    }

    @Override
    public void renderQuality(Result result, boolean visible) {
        mQualityAdapter.addAll(result);
        setQualityVisible(visible);
        setTrackVisible();
    }

    @Nullable
    public VodPlaybackController getVodPlaybackController() {
        return mVod;
    }

    @Override
    public void renderQualityVisible(boolean visible) {
        setQualityVisible(visible);
    }

    @Override
    public void renderSources(List<Vod> items) {
        mQuickAdapter.replaceSources(items);
        mBinding.quick.setVisibility(mQuickAdapter.isEmpty() ? View.GONE : View.VISIBLE);
        updateFocus();
    }

    @Override
    public void renderHistory(History history) {
        mHistory = history;
        mBinding.control.action.opening.setText(openingText(history.getOpening()));
        mBinding.control.action.ending.setText(endingText(history.getEnding()));
        setScale(getScale());
        setPartAdapter();
    }

    @Override
    public void renderUseParse(boolean useParse) {
        setUseParse(useParse);
        mBinding.control.action.parse.setVisibility(isUseParse() ? View.VISIBLE : View.GONE);
    }

    @Override
    public void renderArtwork(String url) {
        if (isFinishing() || isDestroyed()) return;
        if (mArtworkTarget == null) mArtworkTarget = new CustomTarget<>() {
            private void show(@Nullable Drawable value) {
                if (mArtworkTarget == this && !isFinishing() && !isDestroyed()) {
                    mBinding.player.setDefaultArtwork(value);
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
        ImgUtil.load(this, url, mArtworkTarget);
    }

    @Override
    public void renderDescription(String desc) {
        mBinding.content.setTag(desc);
    }

    @Override
    public void renderPlaybackMetadata(MediaMetadata metadata) {
        if (isPlaybackCurrent()) player().setMetadata(metadata);
        mBinding.widget.title.setText(MediaItemFactory.getDisplayTitle(metadata));
        mBinding.widget.title.setSelected(true);
        mBinding.widget.subtitle.setText(metadata.subtitle);
        mBinding.widget.subtitle.setVisibility(TextUtils.isEmpty(metadata.subtitle) ? View.GONE : View.VISIBLE);
    }

    @Override
    public void onDetailFallbackScheduled() {
        App.post(mR4, 10000);
    }

    @Override
    public void onDetailFallbackCancelled() {
        App.removeCallbacks(mR4);
    }

    @Override
    public void onSearchStarted(String keyword) {
        mBinding.part.setTag(keyword);
        mQuickAdapter.clear();
    }

    @Override
    public void onSearchResult() {
        App.removeCallbacks(mR4);
    }

    @Override
    public void showDetailMessage(String msg) {
        Notify.show(msg);
    }

    @Override
    public void showSwitchLine(Flag flag) {
        Notify.show(getString(R.string.play_switch_flag, flag.getFlag()));
    }

    @Override
    public void showSwitchSource(Vod item) {
        Notify.show(getString(R.string.play_switch_site, item.getSiteName()));
    }

    @Override
    public void showNoNext(boolean reversed) {
        Notify.show(reversed ? R.string.error_play_prev : R.string.error_play_next);
    }

    @Override
    public void showNoPrev(boolean reversed) {
        Notify.show(reversed ? R.string.error_play_next : R.string.error_play_prev);
    }

    @Override
    public void finishVod() {
        finish();
    }

    private void checkCast() {
        if (isCast() && !isFullscreen()) enterFullscreen();
        else mBinding.progressLayout.showProgress();
    }

    private void checkId() {
        mVod.checkId();
    }

    private void showEmpty() {
        mBinding.progressLayout.showEmpty();
    }

    private void setText(Vod item) {
        setText(mBinding.year, R.string.detail_year, item.getYear());
        setText(mBinding.area, R.string.detail_area, item.getArea());
        setText(mBinding.type, R.string.detail_type, item.getTypeName());
        setText(mBinding.site, R.string.detail_site, getSite().getName());
        setText(mBinding.director, R.string.detail_director, item.getDirector());
        setText(mBinding.actor, R.string.detail_actor, item.getActor());
        setText(mBinding.remark, 0, item.getRemarks());
    }

    private void setText(TextView view, int resId, String text) {
        if (TextUtils.isEmpty(text) && !TextUtils.isEmpty(view.getText())) return;
        view.setText(Sniffer.buildClickable(resId > 0 ? getString(resId, text) : text, this::clickableSpan), TextView.BufferType.SPANNABLE);
        view.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        view.setLinkTextColor(MDColor.YELLOW_500);
        CustomMovement.bind(view);
    }

    private ClickableSpan clickableSpan(Result result) {
        return new ClickableSpan() {
            @Override
            public void onClick(@NonNull View view) {
                VodActivity.start(getActivity(), getKey(), result);
                setRedirect(true);
            }
        };
    }

    @Override
    public void onItemClick(Flag item) {
        mVod.selectFlag(item);
    }

    private BaseGridView getEpisodeView() {
        return isVisible(mBinding.episodeGrid) ? mBinding.episodeGrid : mBinding.episode;
    }

    private int getFocusedEpisodePosition(BaseGridView view) {
        View focused = view.findFocus();
        View item = focused != null && focused != view ? view.findContainingItemView(focused) : null;
        return item == null ? RecyclerView.NO_POSITION : view.getChildAdapterPosition(item);
    }

    private int getFocusedOrSelectedPosition(BaseGridView view) {
        int position = getFocusedEpisodePosition(view);
        return position == RecyclerView.NO_POSITION ? view.getSelectedPosition() : position;
    }

    private void setEpisodeAdapter(List<Episode> items, boolean restoreSelection) {
        BaseGridView previous = getEpisodeView();
        setArrayAdapter(items.size());
        mEpisodeMetrics = getEpisodeListMetrics(items);
        BaseGridView active = updateEpisodeLayout(items.size());
        mEpisodeAdapter.addAll(items);
        if (restoreSelection || active != previous) {
            int position = restoreSelection && !items.isEmpty() ? mEpisodeAdapter.getPosition() : mEpisodeAdapter.findSelectedPosition();
            if (position >= 0) active.setSelectedPosition(position);
        }
        updateFocus();
    }

    private void onEpisodeWidthChanged() {
        boolean envChanged = mEpisodeMeasureEnvKey != null && !getEpisodeMeasureEnvKey().equals(mEpisodeMeasureEnvKey);
        int available = getEpisodeAvailableWidth();
        if (!envChanged && (available <= 0 || available == mEpisodeAvailableWidth)) return;
        mEpisodeAvailableWidth = available;
        if (mEpisodeAdapter == null || mEpisodeAdapter.getItemCount() == 0) return;
        scheduleEpisodeRefresh(envChanged);
    }

    private void scheduleEpisodeRefresh(boolean envChanged) {
        if (envChanged) mEpisodePendingConfigRefresh = true;
        mBinding.scroll.removeCallbacks(mEpisodeRefreshRunnable);
        mBinding.scroll.post(mEpisodeRefreshRunnable);
    }

    private void runPendingEpisodeRefresh() {
        boolean rebind = mEpisodePendingConfigRefresh;
        mEpisodePendingConfigRefresh = false;
        refreshEpisodeLayout(rebind);
    }

    private void refreshEpisodeLayout(boolean rebind) {
        if (isFinishing() || isDestroyed() || mEpisodeAdapter == null || mEpisodeAdapter.getItemCount() == 0) return;
        BaseGridView previous = getEpisodeView();
        boolean hadFocus = previous.hasFocus();
        int position = getFocusedOrSelectedPosition(previous);
        if (rebind) {
            mEpisodeMeasureBinding = null;
            mEpisodeMetrics = getEpisodeListMetrics(mEpisodeAdapter.getItems());
            clearEpisodeViews();
        }
        BaseGridView active = updateEpisodeLayout(mEpisodeAdapter.getItemCount());
        forEachChild(active, mEpisodeAdapter::applyLayout);
        active.requestLayout();
        if (position < 0 || position >= mEpisodeAdapter.getItemCount()) position = mEpisodeAdapter.findSelectedPosition();
        if (position >= 0) {
            active.setSelectedPosition(position);
            if (hadFocus) active.requestFocus();
        }
        updateFocus();
    }

    private void clearEpisodeViews() {
        mBinding.episode.setAdapter(null);
        mBinding.episodeGrid.setAdapter(null);
        mBinding.episode.getRecycledViewPool().clear();
        mBinding.episodeGrid.getRecycledViewPool().clear();
    }

    private BaseGridView updateEpisodeLayout(int count) {
        mEpisodeAvailableWidth = getEpisodeAvailableWidth();
        boolean useGrid = count >= 2 && mEpisodeMetrics.averageWidth > mEpisodeAvailableWidth / 4;
        if (useGrid) {
            resizeEpisodeGrid(count);
            mEpisodeAdapter.setLayout(EPISODE_GRID_COLUMNS, mEpisodeMetrics.rowHeight, mEpisodeAvailableWidth);
        } else {
            mEpisodeAdapter.setLayout(1, ViewGroup.LayoutParams.WRAP_CONTENT, mEpisodeAvailableWidth);
        }
        mBinding.episode.setVisibility(count > 0 && !useGrid ? View.VISIBLE : View.GONE);
        mBinding.episodeGrid.setVisibility(useGrid ? View.VISIBLE : View.GONE);
        BaseGridView active = useGrid ? mBinding.episodeGrid : mBinding.episode;
        BaseGridView inactive = useGrid ? mBinding.episode : mBinding.episodeGrid;
        if (active.getAdapter() != mEpisodeAdapter) {
            inactive.setAdapter(null);
            active.setAdapter(mEpisodeAdapter);
        }
        return active;
    }

    private void resizeEpisodeGrid(int count) {
        if (mEpisodeMetrics.rowHeight <= 0) mEpisodeMetrics.rowHeight = measureEpisodeRowHeight(mEpisodeMetrics.titles);
        int spacing = ResUtil.dp2px(this, 16);
        mBinding.episodeGrid.setHorizontalSpacing(ResUtil.dp2px(this, 8));
        mBinding.episodeGrid.setVerticalSpacing(spacing);
        int rows = (count + EPISODE_GRID_COLUMNS - 1) / EPISODE_GRID_COLUMNS;
        int visibleRows = Math.min(rows, EPISODE_GRID_MAX_ROWS);
        int height = visibleRows * mEpisodeMetrics.rowHeight + (visibleRows - 1) * spacing;
        ViewGroup.LayoutParams params = mBinding.episodeGrid.getLayoutParams();
        if (params.height != height) {
            params.height = height;
            mBinding.episodeGrid.setLayoutParams(params);
        }
    }

    private boolean onEpisodeKey(BaseGridView view, KeyEvent event) {
        if (isFullscreen() || !KeyUtil.isActionDown(event)) return false;
        int position = view.getSelectedPosition();
        if (position < 0 || position >= mEpisodeAdapter.getItemCount()) return false;
        if (view == mBinding.episode && getFocusedEpisodePosition(view) == position) return false;
        int keyCode = event.getKeyCode();
        if (KeyUtil.isLeftKey(event) || KeyUtil.isRightKey(event)) {
            boolean forward = KeyUtil.isRightKey(event) != (view.getLayoutDirection() == View.LAYOUT_DIRECTION_RTL);
            int next = mEpisodeAdapter.getHorizontalPosition(position, forward);
            if (next != RecyclerView.NO_POSITION) view.setSelectedPosition(next);
        } else if (keyCode == KeyEvent.KEYCODE_DPAD_UP || keyCode == KeyEvent.KEYCODE_DPAD_DOWN) {
            boolean down = keyCode == KeyEvent.KEYCODE_DPAD_DOWN;
            int next = mEpisodeAdapter.getVerticalPosition(position, down);
            if (next != RecyclerView.NO_POSITION) view.setSelectedPosition(next);
            else focusAdjacentEpisodeSection(view, down);
        } else {
            return false;
        }
        return true;
    }

    private void focusAdjacentEpisodeSection(BaseGridView view, boolean down) {
        int id = findAdjacentFocus(view.getId(), down ? 1 : -1);
        View target = findViewById(id);
        if (target != null) target.requestFocus(down ? View.FOCUS_DOWN : View.FOCUS_UP);
    }

    private int getEpisodeAvailableWidth() {
        BaseGridView view = getEpisodeView();
        int width = isVisible(view) ? view.getWidth() : 0;
        if (width <= 0) {
            view = mBinding.episodeGrid;
            width = mBinding.scroll.getWidth();
        }
        if (width <= 0) width = ResUtil.getScreenWidth(this);
        return Math.max(0, width - view.getPaddingStart() - view.getPaddingEnd());
    }

    private String getEpisodeMeasureEnvKey() {
        Configuration config = getResources().getConfiguration();
        DisplayMetrics dm = getResources().getDisplayMetrics();
        int fontWeight = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ? config.fontWeightAdjustment : 0;
        return dm.densityDpi + "|" + dm.density + "|" + config.fontScale + "|" + fontWeight + "|" + config.getLocales().toLanguageTags();
    }

    private AdapterEpisodeBinding getEpisodeMeasureBinding() {
        String envKey = getEpisodeMeasureEnvKey();
        if (mEpisodeMeasureBinding == null || !envKey.equals(mEpisodeMeasureEnvKey)) {
            mEpisodeMeasureEnvKey = envKey;
            mEpisodeListCache.evictAll();
            mEpisodeMeasureBinding = AdapterEpisodeBinding.inflate(getLayoutInflater(), mBinding.episodeGrid, false);
            mEpisodeMeasureBinding.text.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        }
        return mEpisodeMeasureBinding;
    }

    private EpisodeListMetrics getEpisodeListMetrics(List<Episode> items) {
        int count = items.size();
        if (count < 2) return new EpisodeListMetrics(Collections.emptySet(), 0);
        Paint paint = getEpisodeMeasureBinding().text.getPaint();
        Map<String, Integer> titles = new HashMap<>();
        for (Episode item : items) {
            String title = episodeTitle(item);
            titles.put(title, titles.getOrDefault(title, 0) + 1);
        }
        EpisodeListMetrics cached = mEpisodeListCache.get(titles);
        if (cached != null) return cached;
        long width = 0;
        for (Map.Entry<String, Integer> entry : titles.entrySet()) width += (long) ((int) paint.measureText(entry.getKey())) * entry.getValue();
        EpisodeListMetrics metrics = new EpisodeListMetrics(titles.keySet(), (int) (width / count) + ResUtil.dp2px(this, 24));
        mEpisodeListCache.put(titles, metrics);
        return metrics;
    }

    private int measureEpisodeRowHeight(Set<String> uniqueTitles) {
        AdapterEpisodeBinding sample = getEpisodeMeasureBinding();
        int spec = View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED);
        int maxHeight = 0;
        for (String title : uniqueTitles) {
            sample.text.setText(title);
            sample.text.measure(spec, spec);
            maxHeight = Math.max(maxHeight, sample.text.getMeasuredHeight());
        }
        return maxHeight;
    }

    @Override
    public void onArrayFocus(int position) {
        int count = mEpisodeAdapter.getItemCount();
        if (count > EPISODE_RANGE_SIZE && position >= 2 && position - 2 <= (count - 1) / EPISODE_RANGE_SIZE)
            getEpisodeView().setSelectedPosition((position - 2) * EPISODE_RANGE_SIZE);
    }

    @Override
    public void onItemClick(Episode item) {
        if (shouldEnterFullscreen(item)) return;
        mVod.selectEpisode(item);
    }

    private void setQualityVisible(boolean visible) {
        mBinding.quality.setVisibility(visible ? View.VISIBLE : View.GONE);
        updateFocus();
    }

    @Override
    public boolean canSelectQuality(Result result) {
        return mVod != null && mVod.isCurrentResult(result);
    }

    @Override
    public boolean canReloadSelectedQuality() {
        // Preserve manual retry unless the current native rendition is actually playing.
        return !hasNativeController() || !player().isPlaying();
    }

    @Override
    public void onItemClick(Result result) {
        mVod.selectQuality(result);
    }

    private void setArrayAdapter(int size) {
        List<String> items = new ArrayList<>();
        items.add(getString(R.string.play_reverse));
        items.add(getString(mHistory.getRevPlayText()));
        mBinding.array.setVisibility(size > 1 ? View.VISIBLE : View.GONE);
        if (mHistory.isRevSort()) for (int i = size; i > 0; i -= EPISODE_RANGE_SIZE) items.add(i + "-" + Math.max(i - EPISODE_RANGE_SIZE + 1, 1));
        else for (int i = 0; i < size; i += EPISODE_RANGE_SIZE) items.add((i + 1) + "-" + Math.min(i + EPISODE_RANGE_SIZE, size));
        mArrayAdapter.addAll(items);
    }

    private int indexOfFocusOrder(int viewId) {
        for (int i = 0; i < FOCUS_ORDER.length; i++) if (FOCUS_ORDER[i] == viewId) return i;
        return -1;
    }

    private int findFocusDown(int viewId) {
        return findAdjacentFocus(viewId, 1);
    }

    private int findFocusUp(int viewId) {
        return findAdjacentFocus(viewId, -1);
    }

    private int findAdjacentFocus(int viewId, int step) {
        int index = indexOfFocusOrder(viewId);
        if (index < 0) return 0;
        for (int i = index + step; i >= 0 && i < FOCUS_ORDER.length; i += step) if (isVisible(findViewById(FOCUS_ORDER[i]))) return FOCUS_ORDER[i];
        return 0;
    }

    private void updateFocus() {
        int episodeId = isVisible(mBinding.episodeGrid) ? R.id.episodeGrid : R.id.episode;
        int flagDown = findFocusDown(R.id.flag);
        int qualityDown = findFocusDown(R.id.quality);
        int arrayUp = findFocusUp(R.id.array);
        int arrayDown = findFocusDown(R.id.array);
        int episodeUp = findFocusUp(episodeId);
        int episodeDown = findFocusDown(episodeId);
        int partUp = findFocusUp(R.id.part);
        mPartAdapter.setNextFocusUp(partUp);
        mEpisodeAdapter.setNextFocusUp(episodeUp);
        mEpisodeAdapter.setNextFocusDown(episodeDown);
        mArrayAdapter.setNextFocusUp(arrayUp);
        mArrayAdapter.setNextFocusDown(arrayDown);
        mQualityAdapter.setNextFocusDown(qualityDown);
        mFlagAdapter.setNextFocusDown(flagDown);
        forEachChild(mBinding.flag, mFlagAdapter::applyFocus);
        forEachChild(mBinding.quality, mQualityAdapter::applyFocus);
        forEachChild(mBinding.array, mArrayAdapter::applyFocus);
        forEachChild(mBinding.part, mPartAdapter::applyFocus);
        syncEpisodeFocus();
    }

    private void forEachChild(RecyclerView view, Consumer<View> action) {
        for (int i = 0; i < view.getChildCount(); i++) action.accept(view.getChildAt(i));
    }

    private void syncEpisodeFocus() {
        BaseGridView view = getEpisodeView();
        for (int i = 0; i < view.getChildCount(); i++) {
            View child = view.getChildAt(i);
            int position = view.getChildAdapterPosition(child);
            if (position != RecyclerView.NO_POSITION) mEpisodeAdapter.applyFocus(child, position);
        }
    }

    @Override
    public void onRevSort() {
        mVod.setRevSort(!mHistory.isRevSort());
        mVod.reverseEpisode(false);
    }

    @Override
    public String onRevPlay() {
        mVod.setRevPlay(!mHistory.isRevPlay());
        Notify.show(mHistory.getRevPlayHint());
        return getString(mHistory.getRevPlayText());
    }

    private boolean shouldEnterFullscreen(Episode item) {
        // On a failed episode the same row is an explicit retry, not a full-screen shortcut.
        boolean retry = isBindingOwner() && isVisible(mBinding.widget.error);
        boolean enter = !isFullscreen() && item.isSelected() && !retry;
        if (enter) enterFullscreen();
        return enter;
    }

    private Flag getCurrentFlag() {
        if (mFlagAdapter == null || mFlagAdapter.getItemCount() == 0) return null;
        int position = mFlagAdapter.getPosition();
        return position >= 0 && position < mFlagAdapter.getItemCount() ? mFlagAdapter.get(position) : null;
    }

    private void clearFullscreenEpisodeFocus() {
        mFocusFlag = null;
        mFocusEpisode = null;
    }

    private void captureFullscreenFocus() {
        mFocus1 = getCurrentFocus();
        RecyclerView.ViewHolder row = mFocus1 == null ? null : getEpisodeView().findContainingViewHolder(mFocus1);
        mFocus1Episode = row == null ? null : mEpisodeAdapter.getCurrentItem(row, row.getBindingAdapterPosition());
        if (row != null && mFocus1Episode == null) mFocus1 = mBinding.video;
        clearFullscreenEpisodeFocus();
        BaseGridView view = getEpisodeView();
        if (!view.hasFocus()) return;
        int position = getFocusedOrSelectedPosition(view);
        List<Episode> items = mEpisodeAdapter.getItems();
        if (position < 0 || position >= items.size()) return;
        mFocusFlag = getCurrentFlag();
        mFocusEpisode = items.get(position);
    }

    private int findFocusEpisodePosition(List<Episode> items, Episode target) {
        for (int i = 0; i < items.size(); i++) if (items.get(i) == target) return i;
        for (int i = 0; i < items.size(); i++) if (Objects.equals(items.get(i), target)) return i;
        return -1;
    }

    private boolean restoreFullscreenEpisodeFocus() {
        if (mFocusEpisode == null) return false;
        if (!Objects.equals(getCurrentFlag(), mFocusFlag)) return false;
        BaseGridView view = getEpisodeView();
        if (!isVisible(view) || view.getAdapter() != mEpisodeAdapter) return false;
        List<Episode> items = mEpisodeAdapter.getItems();
        int position = findFocusEpisodePosition(items, mFocusEpisode);
        if (position < 0) return false;
        view.setSelectedPosition(position);
        return view.requestFocus();
    }

    private void enterFullscreen() {
        captureFullscreenFocus();
        mBinding.video.requestFocus();
        mBinding.video.setForeground(null);
        mBinding.video.setLayoutParams(new RelativeLayout.LayoutParams(RelativeLayout.LayoutParams.MATCH_PARENT, RelativeLayout.LayoutParams.MATCH_PARENT));
        mBinding.flag.setSelectedPosition(mFlagAdapter.getPosition());
        mInput.setFullscreen(true);
        setFullscreen(true);
        mFocus2 = null;
    }

    private void exitFullscreen() {
        mBinding.video.setForeground(ResUtil.getDrawable(R.drawable.selector_video));
        mBinding.video.setLayoutParams(mFrameParams);
        mInput.setFullscreen(false);
        setFullscreen(false);
        mFocus2 = null;
        hideInfo();
        boolean restored = restoreFullscreenEpisodeFocus();
        clearFullscreenEpisodeFocus();
        if (!restored) getFocus1().requestFocus();
    }

    private void onContent() {
        if (mBinding.content.getTag() == null) return;
        ContentDialog.create().content(mBinding.content.getTag().toString()).show(this);
    }

    private boolean canKeep() {
        return ownsDetailCatalog() && mVod != null && mVod.ownsHistory(mHistory);
    }

    private boolean onKeep() {
        if (!canKeep()) return false;
        Keep keep = Keep.find(getHistoryKey());
        Notify.show(keep != null ? R.string.keep_del : R.string.keep_add);
        if (keep != null) keep.delete();
        else createKeep();
        checkKeepImg();
        RefreshEvent.keep();
        return true;
    }

    private void onVideo() {
        if (!isFullscreen()) enterFullscreen();
    }

    private void onChange() {
        mVod.manualSwitchSource();
    }

    private void onRepeat() {
        if (!isNativePlaybackCurrent()) return;
        player().setRepeatOne(!player().isRepeatOne());
        mBinding.control.action.repeat.setSelected(player().isRepeatOne());
    }

    @Override
    public void onRepeatModeChanged(int repeatMode) {
        if (!isNativePlaybackCurrent()) return;
        mBinding.control.action.repeat.setSelected(player().isRepeatOne());
    }

    private void checkNext() {
        checkNext(true);
    }

    private void checkNext(boolean notify) {
        mVod.nextEpisode(notify);
    }

    private void checkPrev() {
        mVod.prevEpisode(true);
    }

    private void onNext(boolean notify) {
        Episode item = mEpisodeAdapter.getNext();
        if (!item.isSelected()) onItemClick(item);
        else if (notify) Notify.show(mHistory.isRevPlay() ? R.string.error_play_prev : R.string.error_play_next);
    }

    private void onPrev(boolean notify) {
        Episode item = mEpisodeAdapter.getPrev();
        if (!item.isSelected()) onItemClick(item);
        else if (notify) Notify.show(mHistory.isRevPlay() ? R.string.error_play_next : R.string.error_play_prev);
    }

    private void onScale() {
        setScale((getScale() + 1) % ResUtil.getStringArray(R.array.select_scale).length);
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

    private void onReset() {
        onRefresh();
    }

    private void onParse() {
        if (!canChooseParse()) return;
        ParseDialog.create().show(this);
        hideControl();
    }

    private boolean canChooseParse() {
        return mVod != null && !isFinishing() && !isDestroyed() && isBindingOwner()
                && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED);
    }

    private void onReplay() {
        if (!isBindingOwner()) return;
        // Empty players must still reach the controller's retry path after a failed load.
        if (!isWebPlaybackActive() && !isPlaybackCurrent() && player().hasPlaySpec()) return;
        mVod.replay();
    }

    @Override
    protected boolean onRefresh() {
        mVod.refresh();
        return true;
    }

    private static boolean isOpEdPosition(long position, long duration) {
        // The final episode can still own playback after the timeline has ended.
        return position > 0 && position < duration;
    }

    private boolean canEditSkipBounds() {
        return mVod != null && !isFinishing() && !isDestroyed() && isBindingOwner()
                && !isWebPlaybackActive() && mVod.ownsHistory(mHistory);
    }

    private void onOpening() {
        if (!isNativePlaybackCurrent()) return;
        var current = player();
        long position = current.getPosition();
        long duration = current.getDuration();
        if (isOpEdPosition(position, duration) && current.canSetOpening(position, duration)) setOpening(position);
    }

    private void onOpeningAdd() {
        adjustSkipBound(true, true);
    }

    private void onOpeningSub() {
        adjustSkipBound(true, false);
    }

    private boolean onOpeningReset() {
        setOpening(History.AUTO_SKIP);
        return true;
    }

    private void setOpening(long opening) {
        if (!canEditSkipBounds()) return;
        mVod.setOpening(opening);
        mBinding.control.action.opening.setText(openingText(opening));
    }

    private String openingText(long opening) {
        return skipText(R.string.play_op, opening);
    }

    private void onEnding() {
        if (!isNativePlaybackCurrent()) return;
        var current = player();
        long position = current.getPosition();
        long duration = current.getDuration();
        if (isOpEdPosition(position, duration) && current.canSetEnding(position, duration)) setEnding(duration - position);
    }

    private void onEndingAdd() {
        adjustSkipBound(false, true);
    }

    private void onEndingSub() {
        adjustSkipBound(false, false);
    }

    private void adjustSkipBound(boolean opening, boolean increase) {
        if (!canEditSkipBounds()) return;
        // A normal +/- edit must use the same limit as a direct time mark.
        // Before playback knows the timeline, keep the existing absolute
        // upper range without reading a replaced player's duration.
        long limit = Constant.getOpEdLimit(Long.MAX_VALUE);
        if (isNativePlaybackCurrent()) {
            long duration = player().getDuration();
            if (duration > 0) limit = Math.min(Constant.getOpEdLimit(duration), duration - 1);
        }
        long previous = opening ? mHistory.getOpening() : mHistory.getEnding();
        long value = Math.max(0, previous);
        long next;
        if (increase) {
            // Do not overflow an imported excessively large value or silently
            // reduce it in response to the + control.
            if (value >= limit) return;
            next = value + Math.min(1000, limit - value);
        } else {
            next = Math.min(limit, Math.max(0, value - 1000));
        }
        if (next == previous) return;
        if (opening) setOpening(next);
        else setEnding(next);
    }

    private boolean onEndingReset() {
        setEnding(History.AUTO_SKIP);
        return true;
    }

    private void setEnding(long ending) {
        if (!canEditSkipBounds()) return;
        mVod.setEnding(ending);
        mBinding.control.action.ending.setText(endingText(ending));
    }

    private String endingText(long ending) {
        return skipText(R.string.play_ed, ending);
    }

    private String skipText(int kind, long value) {
        if (value > 0) return Util.timeMs(value);
        int mode = History.isAutoSkip(value) ? R.string.setting_auto : R.string.setting_off;
        return getString(kind) + " · " + getString(mode);
    }

    private void onPlayer() {
        PlayerEngineDialog.show(this);
        hideControl();
    }

    private void onDecoder() {
        DecoderSettingDialog.create().show(this);
        hideControl();
    }

    private void onTrack(View view) {
        TrackDialog.create().type(Integer.parseInt(view.getTag().toString())).show(this);
        hideControl();
    }

    private void onEdition() {
        EditionDialog.create().show(this);
        hideControl();
    }

    private void onChapter() {
        ChapterDialog.create().retainOnRejectedSelection().show(this);
        hideControl();
    }

    private boolean ownsDiscInput() {
        // A replacement Activity can play the same history key. Only the
        // foreground binding may control the current engine's title picker.
        return hasWindowFocus() && !isFinishing() && !isDestroyed()
                && ownsDetailCatalog() && isNativePlaybackCurrent();
    }

    private void onDiscMenu(View view) {
        if (!ownsDiscInput()) return;
        openDiscMenu();
        hideControl();
    }

    private boolean onDiscMenuLong(View view) {
        if (ownsDiscInput() && openDiscPopupMenu()) hideControl();
        return true;
    }

    private void onDanmaku() {
        DanmakuDialog.create().show(this);
        hideControl();
    }

    private void onToggle() {
        if (isVisible(mBinding.control.getRoot())) hideControl();
        else showControl(getFocus2());
    }

    private void showProgress() {
        hideCenter();
        mBinding.progress.getRoot().setVisibility(View.VISIBLE);
        if (canUpdateTraffic(mBinding.progress.getRoot())) App.post(mR3, 0);
        hideError();
    }

    private void hideProgress() {
        mBinding.progress.getRoot().setVisibility(View.GONE);
        App.removeCallbacks(mR3);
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
        setSeekPreviewTime(mBinding.widget.duration, mBinding.widget.position, 0);
    }

    private void hideInfo() {
        mBinding.progress.getRoot().setAlpha(1f);
        mBinding.widget.top.setVisibility(View.GONE);
        mBinding.widget.center.setVisibility(View.GONE);
    }

    private void showControl(View view) {
        mInput.cancelControls();
        updateDiscMenuVisibility();
        mBinding.control.getRoot().setVisibility(View.VISIBLE);
        focusControl(view);
        setR1Callback();
    }

    private void hideControl() {
        rememberControlFocus();
        cancelControlScrub();
        mBinding.control.getRoot().setVisibility(View.GONE);
        App.removeCallbacks(mR1, mWebControlFocus);
    }

    private void hideCenter() {
        mBinding.widget.statusIcon.setImageResource(R.drawable.ic_widget_play);
        hideInfo();
    }

    private void setTraffic() {
        // An initial load can run before the service connects; a retired screen must re-claim it.
        if (trafficRequiresBinding && !isBindingOwner()) return;
        if (!canUpdateTraffic(mBinding.progress.getRoot())) return;
        Traffic.setSpeed(mBinding.progress.traffic);
        App.post(mR3, 1000);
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

    private void setPartAdapter() {
        mPartAdapter.addAll(PartUtil.split(mHistory.getVodName()));
        mBinding.part.setVisibility(mPartAdapter.getItemCount() == 0 ? View.GONE : View.VISIBLE);
        updateFocus();
    }

    private void saveHistory(boolean exit) {
        if (!ownsDetailCatalog() || (!isWebPlaybackActive() && !isPlaybackCurrent())) return;
        long position = getActivePlaybackPosition();
        long duration = getActivePlaybackDuration();
        if (mVod != null) mVod.saveHistory(exit, System.currentTimeMillis(), position, duration);
    }

    private void checkKeepImg() {
        boolean saved = Keep.find(getHistoryKey()) != null;
        mBinding.keep.setCompoundDrawablesWithIntrinsicBounds(saved ? R.drawable.ic_detail_keep_on
                : R.drawable.ic_detail_keep_off, 0, 0, 0);
        mBinding.keep.setContentDescription(getString(saved ? R.string.tv_keep_state_saved : R.string.tv_keep_state_not_saved));
    }

    private void createKeep() {
        Keep keep = new Keep();
        keep.setKey(getHistoryKey());
        keep.setCid(VodConfig.getCid());
        keep.setVodPic(mHistory.getVodPic());
        keep.setVodName(mHistory.getVodName());
        keep.setSiteName(getSite().getName());
        keep.setCreateTime(System.currentTimeMillis());
        keep.save();
    }

    private void updateKeep() {
        if (!canKeep()) return;
        Keep keep = Keep.find(getHistoryKey());
        if (keep != null) {
            keep.setVodName(mHistory.getVodName());
            keep.setVodPic(mHistory.getVodPic());
            keep.save();
        }
    }

    private final PlaybackService.NavigationCallback mNavigationCallback = new PlaybackService.NavigationCallback() {

        @Override
        public Boolean isKept() {
            return canKeep() ? Keep.find(getHistoryKey()) != null : null;
        }

        @Override
        public boolean onKeep() {
            return VideoActivity.this.onKeep();
        }

        @Override
        public void onSaveProgress() {
            saveHistory(true);
        }

        @Override
        public void onSpeedChanged(float speed) {
            if (isNativePlaybackCurrent()) mVod.setSpeed(speed);
        }

        @Override
        public boolean onPush(String url) {
            if (isFinishing() || isDestroyed()) return false;
            mVod.redirectPush(url);
            return true;
        }

        @Override
        public void onPlay() {
            VideoActivity.this.onPlay();
        }

        @Override
        public void onPause() {
            VideoActivity.this.onPaused();
        }

        @Override
        public void onNext() {
            checkNext();
        }

        @Override
        public void onPrev() {
            checkPrev();
        }

        @Override
        public void onStop() {
            finish();
        }

        @Override
        public void onReplay() {
            VideoActivity.this.onReplay();
        }
    };

    @Override
    protected String getPlaybackKey() {
        return getHistoryKey();
    }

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
    protected void onMediaOptionsChanged() {
        setMediaOptionVisible();
    }

    @Override
    protected void onError(String msg) {
        mVod.playbackError(msg);
    }

    @Override
    protected void onReclaim() {
        mVod.refresh();
    }

    @Override
    public void onDiscMenuStateChanged(@NonNull DiscMenuState state) {
        if (!isNativePlaybackCurrent()) return;
        super.onDiscMenuStateChanged(state);
        updateDiscMenuVisibility();
        if (isDiscMenuTransition()) hideProgress();
    }

    private void updateDiscMenuVisibility() {
        View button = mBinding.control.action.discMenu;
        boolean focused = button.hasFocus();
        boolean available = hasDiscMenu();
        button.setVisibility(available ? View.VISIBLE : View.GONE);
        if (!available && focused && isVisible(mBinding.control.getRoot())) focusControl(mBinding.control.action.opening);
    }

    @Override
    protected void onStateChanged(int state) {
        switch (state) {
            case Player.STATE_BUFFERING:
                if (isDiscMenuTransition()) hideProgress();
                else showProgress();
                mClock.setCallback(null);
                break;
            case Player.STATE_READY:
                hideProgress();
                player().reset();
                mVod.bindNativeSkip();
                mClock.setCallback(this);
                break;
            case Player.STATE_ENDED:
                hideProgress();
                if (isDiscMenuActive()) hideInfo();
                mClock.setCallback(null);
                if (isWebPlaybackActive()) onPlaybackEnded();
                break;
        }
    }

    @Override
    protected void onPreloadError(Object tag) {
        if (tag instanceof VodPlayRequest request) mVod.onPreloadError(request);
    }

    @Override
    protected void onPreloadTransition(Object tag, long oldPositionMs, long oldDurationMs) {
        cancelInputForPlaybackChange();
        if (tag instanceof VodPlayRequest request) mVod.onPreloadTransition(request, oldPositionMs, oldDurationMs);
    }

    @Override
    protected void onPlaybackEnded() {
        if (ExternalPlayback.returnsResult(getIntent())) {
            externalPlaybackCompleted = true;
            finish();
            return;
        }
        mVod.playbackEnded();
    }

    @Override
    public void finish() {
        if (!isFinishing() && ExternalPlayback.returnsResult(getIntent())) {
            boolean catalogCurrent = ownsDetailCatalog();
            boolean completed = catalogCurrent && externalPlaybackCompleted;
            long position = !catalogCurrent ? C.TIME_UNSET : completed ? getActivePlaybackDuration() : getActivePlaybackPosition();
            Integer value = TvExternalResultOwner.positionForCaller(position);
            Intent result = new Intent().putExtra("end_by", completed ? "playback_completion" : "user");
            if (value != null) result.putExtra("position", value.intValue());
            setResult(RESULT_OK, result);
        }
        super.finish();
    }

    @Override
    protected void onPlayingChanged(boolean isPlaying) {
        mVod.onPlayingChanged(isPlaying && isPlayerPlaying());
        if (isDiscMenuActive()) {
            hideInfo();
        } else if (isPlaying) {
            hideCenter();
        } else if (isPaused() || isWebPlaybackActive()) {
            if (isFullscreen()) showInfo();
            else hideInfo();
        }
    }

    @Override
    public void onPlayWhenReadyChanged(boolean playWhenReady, int reason) {
        if (!playWhenReady && mInput != null && isOwner()) {
            mInput.cancelSeek();
            mInput.cancelSpeedPress();
        }
    }

    @Override
    public void onPositionDiscontinuity(Player.PositionInfo oldPosition, Player.PositionInfo newPosition, int reason) {
        if (isPlaybackCurrent()) mVod.onPositionDiscontinuity(oldPosition, newPosition, reason);
    }

    @Override
    public void onTimeChanged(long time) {
        if (!canTrackPlaybackProgress()) return;
        long position = getPlayerPosition();
        long duration = getPlayerDuration();
        if (position < 0) return;
        mVod.onTimeChanged(time, position, duration);
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        if (closeIfCatalogRetired() || isFinishing() || isRedirect()) return;
        if (event.getType() == RefreshEvent.Type.DETAIL) mVod.requestDetail();
        else if (event.getType() == RefreshEvent.Type.PLAYER) mVod.refresh();
        else if (event.getType() == RefreshEvent.Type.KEEP) checkKeepImg();
        else if (event.getType() == RefreshEvent.Type.SUBTITLE && isNativePlaybackCurrent()) player().setSub(Sub.from(event.getPath()));
        else if (event.getType() == RefreshEvent.Type.DANMAKU && isNativePlaybackCurrent()) player().setDanmaku(Danmaku.from(event.getPath()));
    }

    @Override
    protected long startPositionMs() {
        return mVod == null ? C.TIME_UNSET : mVod.startPositionMs();
    }

    @Override
    protected boolean supportsWebSeek() {
        return true;
    }

    @Override
    protected void onWebProgressChanged(boolean visible) {
        if (visible) showProgress();
        else hideProgress();
    }

    @Override
    protected void onWebPlaybackChanged(boolean active) {
        App.removeCallbacks(mWebControlFocus);
        cancelInputForPlaybackChange();
        PlaybackAction.setWebPlaybackMode(active, mBinding.control.action.player, mBinding.control.action.decoder, mBinding.control.action.reset, mBinding.control.action.replay, mBinding.control.action.repeat, mBinding.control.action.speed, mBinding.control.action.scale, mBinding.control.action.text, mBinding.control.action.audio, mBinding.control.action.video, mBinding.control.action.danmaku, mBinding.control.action.edition, mBinding.control.action.chapter, mBinding.control.action.opening, mBinding.control.action.ending);
        if (active) {
            if (isVisible(mBinding.control.getRoot())) {
                // PlaybackActivity focuses the web page after this callback returns.
                rememberControlFocus();
                App.post(mWebControlFocus, 0);
            }
            return;
        }
        mBinding.control.action.danmaku.setVisibility(DanmakuSetting.isLoad() ? View.VISIBLE : View.GONE);
        // Teardown can release a page after its native service was lost or replaced.
        if (!isBindingOwner()) return;
        setPlaybackMode();
        setTrackVisible();
        setMediaOptionVisible();
    }

    private void restoreWebControlFocus() {
        if (isWebPlaybackActive() && hasWindowFocus() && !isFinishing() && !isDestroyed()
                && mBinding.control.getRoot().isShown() && !rememberControlFocus()) focusControl(getFocus2());
    }

    @Override
    protected void onWebFullscreenChanged(boolean fullscreen) {
        if (fullscreen) {
            webFullscreen = !isFullscreen();
            if (webFullscreen) enterFullscreen();
        } else if (webFullscreen) {
            webFullscreen = false;
            if (isFullscreen()) exitFullscreen();
        }
    }

    private void setTrackVisible() {
        if (isWebPlaybackActive()) return;
        boolean hasVideoQualities = mVod != null && mVod.getYouTubeVideoQualities() != null;
        PlaybackAction.setTracks(getPlaybackPlayer(), mBinding.control.action.text, mBinding.control.action.audio, mBinding.control.action.video, hasVideoQualities);
    }

    private void setMediaOptionVisible() {
        if (isWebPlaybackActive()) return;
        PlaybackAction.setMediaOptions(player(), mBinding.control.action.edition, mBinding.control.action.chapter);
    }

    @Override
    public void onItemClick(Vod item) {
        mVod.selectQuickSource(item);
    }

    @Override
    public void onParse(Parse item) {
        if (item == null || !canChooseParse()) return;
        // A refreshed catalog can reuse a label for a different parser.
        for (Parse current : VodConfig.get().getParses()) {
            if (current != item) continue;
            mVod.selectParse(item);
            return;
        }
    }

    private boolean hasNativeController() {
        return controller() != null && isNativePlaybackCurrent();
    }

    private void onPaused() {
        mInput.cancelSeek();
        if (!isBindingOwner() || pauseWebPlayback() || !hasNativeController()) return;
        controller().pause();
    }

    private void onPlay() {
        mInput.cancelSeek();
        if (!isBindingOwner() || resumeWebPlayback() || !hasNativeController()) return;
        if (mHistory != null && isEnded() && !isDiscMenuActive() && !isIsoPlaybackOngoing()) controller().seekTo(mVod.openingPositionMs());
        if (!player().isEmpty() && isIdle()) controller().prepare();
        if (isEnded() && isIsoPlaybackOngoing()) controller().setPlayWhenReady(true);
        else controller().play();
    }

    private boolean isPlayingForControls() {
        if (isWebPlaybackActive()) return isWebPlaybackPlaying();
        var active = controller();
        if (active == null || !isNativePlaybackCurrent() || !active.getPlayWhenReady()) return false;
        // Current engine state can precede the controller's queued state update.
        int state = player().getPlaybackState();
        // A play request remains active while the episode is buffering or temporarily suppressed.
        return state == Player.STATE_BUFFERING || state == Player.STATE_READY
                || isDiscMenuActive() || (isEnded() && isIsoPlaybackOngoing());
    }

    private void cancelInputForPlaybackChange() {
        // The visible time bar owns a separate, delayed gesture.
        if (isScrubbing()) rememberControlFocus();
        cancelControlScrub();
        mMediaSeekPresses.clear();
        if (mInput != null) mInput.cancelControls();
    }

    private boolean handleMediaSeekKey(KeyEvent event) {
        int code = event.getKeyCode();
        if (code != KeyEvent.KEYCODE_MEDIA_FAST_FORWARD && code != KeyEvent.KEYCODE_MEDIA_REWIND) return false;
        MediaSeekKey key = new MediaSeekKey(event.getDeviceId(), code);
        if (KeyUtil.isActionDown(event)) {
            if (event.getRepeatCount() == 0) {
                mMediaSeekPresses.remove(key);
                if (!event.isCanceled() && canUseMediaSeekKey()) {
                    if (isWebPlaybackActive()) {
                        mMediaSeekPresses.put(key, new MediaSeekPress(event.getDownTime(), captureWebMediaSeekScope(), null, null, null, null, 0));
                    } else if (hasNativeController()) {
                        PlayerManager manager = player();
                        String id = manager.getPlaybackId();
                        Player engine = manager.getPlayer();
                        if (id != null && engine != null) {
                            mMediaSeekPresses.put(key, new MediaSeekPress(event.getDownTime(), null, manager,
                                    engine, controller(), id, manager.getPlaybackAttempt()));
                        }
                    }
                }
            }
            // Keep an owned seek release-only; do not also send DOWN to the session.
            MediaSeekPress press = mMediaSeekPresses.get(key);
            return press != null && press.downTime() == event.getDownTime();
        }
        if (!KeyUtil.isActionUp(event)) return false;
        MediaSeekPress press = mMediaSeekPresses.get(key);
        if (press != null && press.downTime() == event.getDownTime()) {
            mMediaSeekPresses.remove(key);
            if (!event.isCanceled() && ownsMediaSeekPress(press)) onMediaSeek(code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD);
        }
        // An unmatched release must not seek or cancel another pending seek.
        return true;
    }

    private boolean canUseMediaSeekKey() {
        return hasWindowFocus() && !isFinishing() && !isDestroyed() && isBindingOwner();
    }

    private boolean ownsMediaSeekPress(MediaSeekPress press) {
        if (!canUseMediaSeekKey()) return false;
        if (press.webScope() != null) return press.webScope().getAsBoolean();
        return hasNativeController() && press.manager() == player() && press.engine() == player().getPlayer()
                && press.controller() == controller() && press.id().equals(player().getPlaybackId())
                && press.attempt() == player().getPlaybackAttempt();
    }

    private void onMediaSeek(boolean forward) {
        mInput.cancelSeek();
        if (isWebPlaybackActive()) {
            // Match the TV's relative step, but keep the page playing or paused
            // as it was before the dedicated media key.
            if (!isFinishing() && !isDestroyed() && isBindingOwner()) {
                seekWebPlaybackBy(forward ? Constant.INTERVAL_SEEK : -Constant.INTERVAL_SEEK);
            }
        } else if (hasNativeController()) {
            if (forward) controller().seekForward();
            else controller().seekBack();
        }
    }

    private boolean isFullscreen() {
        return fullscreen;
    }

    private void setFullscreen(boolean fullscreen) {
        this.fullscreen = fullscreen;
    }

    public boolean isUseParse() {
        return useParse;
    }

    public void setUseParse(boolean useParse) {
        this.useParse = useParse;
    }

    private View getFocus1() {
        if (mFocus1 != null && mFocus1.isAttachedToWindow() && mFocus1.isShown()
                && mFocus1.isEnabled() && mFocus1.isFocusable()) {
            if (mFocus1Episode == null) return mFocus1;
            RecyclerView.ViewHolder row = getEpisodeView().findContainingViewHolder(mFocus1);
            if (row != null && mEpisodeAdapter.getCurrentItem(row, row.getBindingAdapterPosition()) == mFocus1Episode)
                return mFocus1;
        }
        // The old row may have been recycled for another episode while the
        // player was full screen. Return to the actually selected current
        // episode only if that row is still present and focusable.
        if (mFocus1Episode != null && mEpisodeAdapter.getItemCount() > 0) {
            int selected = mEpisodeAdapter.getPosition();
            RecyclerView.ViewHolder row = getEpisodeView().findViewHolderForAdapterPosition(selected);
            Episode item = mEpisodeAdapter.getCurrentItem(row, selected);
            if (item != null && item.isSelected() && row.itemView.isFocusable()) return row.itemView;
        }
        return mBinding.video;
    }

    private boolean isControlFocus(View candidate) {
        View control = mBinding.control.getRoot();
        if (candidate == null || candidate == control || !candidate.isAttachedToWindow() || !candidate.isEnabled() || !candidate.isFocusable()) return false;
        for (View view = candidate; view != control; ) {
            if (!isVisible(view) || !(view.getParent() instanceof View parent)) return false;
            view = parent;
        }
        return true;
    }

    private boolean rememberControlFocus() {
        View control = mBinding.control.getRoot();
        View focused = control.findFocus();
        if (!isVisible(control) || !isControlFocus(focused)) return false;
        mFocus2 = focused;
        return true;
    }

    private View getFocus2() {
        if (mFocus2 != mBinding.control.action.opening && mFocus2 != mBinding.control.action.ending && isControlFocus(mFocus2)) return mFocus2;
        return mBinding.control.action.next;
    }

    private void focusControl(View preferred) {
        if (isControlFocus(preferred) && preferred.requestFocus()) return;
        View remembered = getFocus2();
        if (remembered != preferred && isControlFocus(remembered) && remembered.requestFocus()) return;
        View next = mBinding.control.action.next;
        if (next != preferred && next != remembered && isControlFocus(next) && next.requestFocus()) return;
        View prev = mBinding.control.action.prev;
        if (prev != preferred && prev != remembered && isControlFocus(prev)) prev.requestFocus();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        KeyEvent playbackEvent = pairPlaybackKeyRelease(event);
        int keyCode = event.getKeyCode();
        if (keyCode == KeyEvent.KEYCODE_MENU && KeyUtil.isActionDown(event)) mInput.cancelSeek();
        boolean discMenuShortcut = keyCode == KeyEvent.KEYCODE_MEDIA_TOP_MENU || keyCode == KeyEvent.KEYCODE_TV_CONTENTS_MENU;
        boolean discMenuNavigation = keyCode != KeyEvent.KEYCODE_MENU && isFullscreen() && isGone(mBinding.control.getRoot());
        // Do not turn an expired title selection into a normal seek or play key.
        boolean titleNavigation = discMenuNavigation && switch (keyCode) {
            case KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_DPAD_LEFT,
                    KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER -> true;
            default -> false;
        };
        if ((discMenuShortcut || (titleNavigation && isDiscMenuActive())) && !ownsDiscInput()) return true;
        boolean watchDiscKeys = discMenuShortcut || discMenuNavigation;
        if (dispatchDiscMenuKey(event, watchDiscKeys)) {
            if (watchDiscKeys) {
                mInput.cancelControls();
                hideControl();
            }
            return true;
        }
        if (isFullscreen() && keyCode == KeyEvent.KEYCODE_MENU) {
            mInput.onMenuKey(event, isBindingOwner() && !isFinishing() && !isDestroyed(), this::onToggle);
            if (isVisible(mBinding.control.getRoot())) {
                setR1Callback();
                rememberControlFocus();
            }
            return true;
        }
        if (isVisible(mBinding.control.getRoot())) {
            setR1Callback();
            rememberControlFocus();
        }
        if (isFullscreen() && isGone(mBinding.control.getRoot()) && isBindingOwner() && mInput.onKeyEvent(playbackEvent)) return true;
        if (handleMediaSeekKey(event)) return true;
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean canSeek() {
        if (isWebPlaybackActive()) return isBindingOwner() && canTrackActivePlaybackProgress();
        return isPlaybackCurrent() && controller() != null && controller().isCommandAvailable(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM);
    }

    @Override
    public void onSeeking(long time) {
        // Cover the loading indicator without changing the underlying buffering state.
        mBinding.progress.getRoot().setAlpha(0f);
        mBinding.widget.center.setVisibility(View.VISIBLE);
        setSeekPreviewTime(mBinding.widget.duration, mBinding.widget.position, time);
        mBinding.widget.statusIcon.setImageResource(time > 0 ? R.drawable.ic_widget_forward : R.drawable.ic_widget_rewind);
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
    public boolean onSpeedPressStart() {
        if (!hasWindowFocus() || !isNativePlaybackCurrent()) return false;
        PlayerManager owner = player();
        if (!owner.isPlaying()) return false;
        Player engine = owner.getPlayer();
        String id = owner.getPlaybackId();
        if (engine == null || id == null) return false;
        SpeedPressOwner press = new SpeedPressOwner(owner, engine, id, owner.getPlaybackAttempt());
        if (!PlaybackAction.startSpeedPress(owner, mBinding.widget.message)) return false;
        mSpeedPressOwner = press;
        return true;
    }

    @Override
    public void onSpeedPressEnd() {
        SpeedPressOwner press = mSpeedPressOwner;
        mSpeedPressOwner = null;
        // A replaced episode can reuse the same service, history key and engine.
        if (press != null && isNativePlaybackCurrent() && player() == press.manager()
                && player().getPlayer() == press.engine() && press.id().equals(player().getPlaybackId())
                && press.attempt() == player().getPlaybackAttempt()) {
            PlaybackAction.endSpeedPress(press.manager(), mBinding.widget.message);
        } else {
            PlaybackAction.hideSpeedHint(mBinding.widget.message);
        }
    }

    @Override
    public void onKeyUp() {
        View focus = getFocus2();
        if (isNativePlaybackCurrent()) {
            var current = player();
            long position = current.getPosition();
            long duration = current.getDuration();
            if (isOpEdPosition(position, duration)) {
                boolean opening = current.canSetOpening(position, duration);
                boolean ending = current.canSetEnding(position, duration);
                // Short videos can be in both ranges. Prefer the closer boundary.
                if (opening && (!ending || position <= duration - position)) focus = mBinding.control.action.opening;
                else if (ending) focus = mBinding.control.action.ending;
            }
        }
        showControl(focus);
    }

    @Override
    public void onKeyDown() {
        showControl(getFocus2());
    }

    @Override
    public void onKeyCenter() {
        if (!isBindingOwner()) return;
        if (isPlayingForControls()) onPaused();
        else if (!isWebPlaybackActive() && player().isEmpty()) onRefresh();
        else onPlay();
        hideControl();
    }

    @Override
    public void onSingleTap() {
        if (isFullscreen()) onToggle();
    }

    @Override
    public void onDoubleTap() {
        if (isFullscreen()) onKeyCenter();
    }

    @Override
    public void onChoose() {
        // A single request code must never admit concurrent chooser transactions.
        if (!ownsDetailCatalog() || externalResult.awaiting() || isFinishing() || isDestroyed() || !isNativePlaybackCurrent() || !hasPlaybackSource()) return;
        String documentId = player().getDocumentId();
        if (!TvExternalResultOwner.validDocument(documentId)) return;
        externalResult.retireDelivery();
        if (launchExternalPlayer()) externalResult.start(documentId);
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle state) {
        super.onSaveInstanceState(state);
        saveDetailCatalog(state);
        // An outstanding chooser and a validated return are mutually exclusive.
        if (!ownsDetailCatalog() || isFinishing() || isDestroyed()) return;
        String documentId = externalResult.saveDocument();
        if (documentId != null) state.putString(STATE_EXTERNAL_DOCUMENT, documentId);
        String pending = externalResult.savePending(isBindingOwner(), this::ownsExternalResult);
        if (pending != null) state.putString(STATE_EXTERNAL_PENDING, pending);
    }

    private boolean ownsExternalResult(String documentId) {
        return ownsDetailCatalog() && documentId != null && !isFinishing() && !isDestroyed() && isNativePlaybackCurrent()
                && documentId.equals(player().getDocumentId());
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        // A duplicate reply must not retire the first accepted return awaiting binding or dispatch.
        if (requestCode != 1001 || !externalResult.awaiting()) return;
        TvExternalResultOwner.Request request = externalResult.consume(resultCode == RESULT_OK);
        if (request == null || !ownsDetailCatalog() || isFinishing() || isDestroyed()
                || (!ownsExternalResult(request.documentId()) && !(request.restored() && !isBindingOwner()))) {
            externalResult.retireDelivery();
            return;
        }
        // The shared parser posts completion to the main queue. A second
        // recreation may save state first, even with the service bound.
        if (data != null) {
            boolean completed;
            try {
                Bundle extras = data.getExtras();
                completed = extras != null && "playback_completion".equals(extras.getString("end_by", ""));
            } catch (RuntimeException malformed) {
                externalResult.retireDelivery();
                return;
            }
            if (completed) {
                if (request.restored() && !isBindingOwner()) {
                    queueExternalReturn(request, true, -1);
                    return;
                }
                externalResult.markPostedCompletion(request);
            }
        }
        // Retain only the already supported typed result, not the incoming Intent.
        PlaybackIntent.onExternalResult(data, () -> queueExternalReturn(request, true, -1),
                position -> queueExternalReturn(request, false, position));
    }

    private void queueExternalReturn(TvExternalResultOwner.Request request, boolean next, long position) {
        if (!ownsDetailCatalog() || isFinishing() || isDestroyed()) {
            externalResult.retireDelivery();
            return;
        }
        if (externalResult.queue(request, next, position)) applyExternalReturn();
    }

    private void applyExternalReturn() {
        boolean catalogCurrent = ownsDetailCatalog();
        boolean current = catalogCurrent && !isFinishing() && !isDestroyed() && isNativePlaybackCurrent();
        TvExternalResultOwner.Return result = externalResult.take(current,
                catalogCurrent && !isFinishing() && !isDestroyed() && !isBindingOwner(),
                current ? player().getDocumentId() : null);
        if (result == null || !ownsExternalResult(result.request().documentId())) return;
        if (result.next()) service().dispatchNext();
        else if (player().canSeek()) player().seekTo(result.position());
    }

    @Override
    protected boolean supportsTerminalNetworkRecovery() { return true; }

    private TvNetworkRecovery.ForegroundPermit pendingForegroundNetwork;

    @Override
    protected boolean canDeferTerminalNetworkError() {
        if (mVod == null || !mVod.idleWithoutErrorFallback()) return false;
        TvNetworkRecovery.ForegroundPermit permit = TvNetworkRecovery.deferForegroundNetworkError(this);
        if (permit != null) {
            pendingForegroundNetwork = permit;
            return true;
        }
        if (!TvNetworkRecovery.deferTerminalNetworkError(this)) return false;
        pendingForegroundNetwork = null; // Existing screen/warm recovery has its own unchanged authority.
        return true;
    }

    private boolean retryOwnedVideoNetwork() {
        TvNetworkRecovery.ForegroundPermit permit = pendingForegroundNetwork;
        if (permit != null) {
            if (!TvNetworkRecovery.canRetryForegroundNetwork(this, permit)) return false;
            pendingForegroundNetwork = null; // Spend before invoking the player.
        }
        return retrySamePlaybackAfterWake();
    }

    private TvNetworkRecovery.MediaAttempt currentForegroundMedia() {
        if (mVod == null || !mVod.idleWithoutErrorFallback() || !isNativePlaybackCurrent()) return null;
        PlayerManager manager = player();
        if (manager.getScopedPlaybackCalls() != null) return null;
        return new TvNetworkRecovery.MediaAttempt(manager.getPlayer(), manager.getCurrentMediaItem(),
                manager.getPlaybackId(), manager.getPlaybackAttempt());
    }

    @Override
    protected void onResume() {
        closeIfCatalogRetired();
        super.onResume();
        if (isFinishing()) return;
        if (trafficRequiresBinding && isBindingOwner() && canUpdateTraffic(mBinding.progress.getRoot())) App.post(mR3, 0);
        TvNetworkRecovery.resumedVideo(this, () -> mVod != null && isBindingOwner(),
                () -> {
                    ImgUtil.resetNetworkFailures();
                    com.github.catvod.net.OkHttp.refreshForegroundNetwork(false);
                    if (mVod.idleWithoutErrorFallback() && retryOwnedVideoNetwork()) return;
                    if (!hasActivePlaybackSession()) mVod.refresh();
                }, this::currentForegroundMedia);
        externalResult.resumeDelivery();
        applyExternalReturn();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) {
            TvNetworkRecovery.lostVideoFocus(this);
            App.removeCallbacks(mWebControlFocus);
            // A held OK, MENU or queued seek still belongs to the window that lost focus.
            cancelInputForPlaybackChange();
        } else if (mBinding != null && isWebPlaybackActive() && mBinding.control.getRoot().isShown() && !rememberControlFocus()) {
            App.post(mWebControlFocus, 0);
        }
    }

    @Override
    protected void onPause() {
        App.removeCallbacks(mWebControlFocus);
        cancelInputForPlaybackChange();
        if (isFinishing()) TvNetworkRecovery.ordinaryBack(this);
        TvNetworkRecovery.paused(this);
        super.onPause();
    }

    @Override
    protected void onStart() {
        closeIfCatalogRetired();
        super.onStart();
        if (isFinishing()) return;
        fingmiPipe.restoreParked(isBindingOwner());
        mClock.stop().start();
        if (isVisible(mBinding.progress.getRoot())) App.post(mR3, 0);
    }

    @Override
    protected boolean canResumeScopedPlayback(okhttp3.Call.Factory calls) {
        return fingmiPipe.canResume(calls);
    }

    @Override
    protected void onStop() {
        mInput.cancelSeek();
        super.onStop();
        App.removeCallbacks(mR3);
        saveHistory(false);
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
        fingmiPipe.park(old -> parkScopedPlayback(old, fingmiPipe::discardIfInstalledFactory, null));
    }

    @Override
    protected void onBackInvoked() {
        if (mInput != null) mInput.cancelMenuPress();
        // The TV controls and seek preview are layered over the web fullscreen view.
        if (isVisible(mBinding.control.getRoot())) {
            hideControl();
        } else if (isWebPlaybackActive() && mInput.hasPendingSeek()) {
            mInput.cancelSeek();
        } else if (handleWebViewNavigation()) {
            return;
        } else if (ownsDiscInput() && handleDiscMenuBack()) {
            mInput.cancelSeek();
        } else if (mInput.hasPendingSeek() || isVisible(mBinding.widget.center)) {
            // A buffering event can hide the preview before the seek commits.
            mInput.cancelSeek();
            hideCenter();
        } else if (isFullscreen()) {
            exitFullscreen();
        } else {
            mViewModel.stopSearch();
            if (isTaskRoot()) startActivity(new Intent(this, HomeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
            super.onBackInvoked();
        }
    }

    @Override
    public void onConfigurationChanged(@NonNull Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (!getEpisodeMeasureEnvKey().equals(mEpisodeMeasureEnvKey)) scheduleEpisodeRefresh(true);
        else onEpisodeWidthChanged();
    }

    @Override
    protected void onDestroy() {
        clearFullscreenEpisodeFocus();
        mBinding.scroll.removeCallbacks(mEpisodeRefreshRunnable);
        mEpisodeMeasureBinding = null;
        mEpisodeMetrics = null;
        mEpisodeListCache.evictAll();
        externalResult.retireDelivery();
        fingmiPipe.stop();
        mInput.cancelSeek();
        if (mVod != null) mVod.releaseNativeSkip();
        mClock.release();
        saveHistory(true);
        if (isBindingOwner()) DanmakuApi.cancelAutomaticSearch();
        RefreshEvent.keep();
        App.removeCallbacks(mR1, mR3, mR4, mWebControlFocus);
        super.onDestroy();
    }
}
