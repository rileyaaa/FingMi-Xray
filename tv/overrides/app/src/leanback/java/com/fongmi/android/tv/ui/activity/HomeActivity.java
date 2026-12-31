package com.fongmi.android.tv.ui.activity;

import com.fingmi593.policy.WarmResume;
import com.fingmi593.tv.TvNetworkRecovery;
import com.fingmi593.tv.TvRendererLifecycle;

import android.annotation.SuppressLint;
import android.app.SearchManager;
import android.content.Intent;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.splashscreen.SplashScreen;
import androidx.core.view.OneShotPreDrawListener;
import androidx.leanback.widget.ArrayObjectAdapter;
import androidx.leanback.widget.FocusHighlight;
import androidx.leanback.widget.HorizontalGridView;
import androidx.leanback.widget.ItemBridgeAdapter;
import androidx.leanback.widget.ListRow;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.ViewModelProvider;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.Updater;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.api.config.WallConfig;
import com.fongmi.android.tv.api.node.NodeRuntime;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Func;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Style;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.ActivityHomeBinding;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.event.CastEvent;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.model.SiteViewModel;
import com.fongmi.android.tv.player.extractor.Source;
import com.fongmi.android.tv.playback.ExternalPlayback;
import com.fongmi.android.tv.server.Server;
import com.fongmi.android.tv.service.DLNARendererService;
import com.fongmi.android.tv.service.PlaybackService;
import com.fongmi.android.tv.ui.adapter.BaseDiffCallback;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.custom.CustomRowPresenter;
import com.fongmi.android.tv.ui.custom.CustomSelector;
import com.fongmi.android.tv.ui.custom.CustomTitleView;
import com.fongmi.android.tv.ui.dialog.LocalConnectDialog;
import com.fongmi.android.tv.ui.dialog.SiteDialog;
import com.fongmi.android.tv.ui.presenter.FuncPresenter;
import com.fongmi.android.tv.ui.presenter.HeaderPresenter;
import com.fongmi.android.tv.ui.presenter.HistoryPresenter;
import com.fongmi.android.tv.ui.presenter.ProgressPresenter;
import com.fongmi.android.tv.ui.presenter.VodPresenter;
import com.fongmi.android.tv.utils.Clock;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Task;
import com.google.common.collect.Lists;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.BooleanSupplier;

public class HomeActivity extends BaseActivity implements CustomTitleView.Listener, VodPresenter.OnClickListener, FuncPresenter.OnClickListener, HistoryPresenter.OnClickListener {

    private static final String STATE_ACTION_HANDLED = "action_handled";
    private static final String STATE_EXTERNAL_CHILD_PENDING = "tv_external_child_pending";
    private static final String STATE_EXTERNAL_CHILD_OWNED = "tv_external_child_owned";
    private final TvForwardedPlaybackOwner forwardedPlayback = new TvForwardedPlaybackOwner();
    private static volatile int instanceCount;
    private static boolean homeReleased;

    public static boolean isRunning() {
        return instanceCount > 0;
    }

    private ActivityHomeBinding mBinding;
    private final TvScreenMenuInput menuInput = new TvScreenMenuInput();
    private ArrayObjectAdapter mHistoryAdapter;
    private History.StoreAccess mHistoryStore;
    private int mHistoryCid;
    private boolean mHistoryReadNeedsRetry;
    private boolean mHistoryReadFailed;
    private boolean mHistoryReadErrorPending;
    private ArrayObjectAdapter mFuncAdapter;
    private ArrayObjectAdapter mAdapter;
    private HistoryPresenter mPresenter;
    private final Map<Integer, History> pendingHistoryClears = new HashMap<>();
    private VodPresenter mVodPresenter;
    private SiteViewModel mViewModel;
    private Intent pendingAction;
    private boolean actionReady;
    private boolean backgroundedByBack;
    private BooleanSupplier retryHomeConfig;
    private BooleanSupplier returnedHomeLoad;
    private Result mResult;
    private RecommendationSource mRecommendationSource;
    private Style mRecommendationStyle;
    private int mRecommendationColumns;
    private Clock mClock;
    private TvHomeFocus.Target pendingHomeFocus;
    private long homeFocusGeneration;
    private int homeFocusSteps;
    private boolean homeFocusScheduled;
    private boolean homeResumed;
    private String recommendationFocusSource;
    private boolean recommendationFocusIndex;

    private record RecommendationSource(Config profile, Site site) {}

    private Site getHome() {
        return VodConfig.get().getHome();
    }

    private Config getConfig() {
        return VodConfig.get().getConfig();
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityHomeBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        menuInput.retire();
        forwardedPlayback.retire();
        super.onNewIntent(intent);
        setIntent(intent);
        pendingAction = intent;
        consumeAction();
    }

    @Override
    public void startActivityForResult(Intent intent, int requestCode) {
        if (requestCode != ExternalPlayback.REQUEST_CODE) {
            super.startActivityForResult(intent, requestCode);
            return;
        }
        Intent source = getIntent();
        if (!ExternalPlayback.ownsRequest(this, source)
                || !source.getBooleanExtra(ExternalPlayback.FORWARD_RESULT, false)
                || !forwardedPlayback.begin(source)) return;
        try {
            super.startActivityForResult(intent, requestCode);
        } catch (RuntimeException failure) {
            forwardedPlayback.clear();
            throw failure;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != ExternalPlayback.REQUEST_CODE) return;
        boolean pending = forwardedPlayback.awaiting();
        boolean owned = forwardedPlayback.consume(getIntent());
        if (isFinishing() || isDestroyed()) return;
        if (!owned) {
            // A newer normal intent may have reached this same singleTop Home.
            // Only release the old fixed request code, never close its newer UI.
            if (pending) consumeAction();
            return;
        }
        setResult(resultCode, data);
        finish();
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        instanceCount++;
        SplashScreen.installSplashScreen(this);
        super.onCreate(savedInstanceState);
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        pendingHomeFocus = TvHomeFocus.restore(savedInstanceState);
        homeFocusSteps = pendingHomeFocus == null ? 0 : 4;
        if (savedInstanceState != null) {
            forwardedPlayback.restore(savedInstanceState.getBoolean(STATE_EXTERNAL_CHILD_PENDING),
                    savedInstanceState.getBoolean(STATE_EXTERNAL_CHILD_OWNED)
                            && getIntent().getBooleanExtra(ExternalPlayback.FORWARD_RESULT, false),
                    getIntent());
        }
        if (savedInstanceState == null || !savedInstanceState.getBoolean(STATE_ACTION_HANDLED)) pendingAction = getIntent();
        mResult = Result.empty();
        mClock = Clock.create(mBinding.clock);
        mBinding.progressLayout.showProgress();
        Updater.get().checkInstalledModules();
        setRecyclerView();
        if (pendingHomeFocus != null) mBinding.recycler.setSaveFromParentEnabled(false);
        setViewModel();
        setAdapter();
        checkPermission();
    }

    @Override
    protected void initEvent() {
        mBinding.title.setListener(this);
        mBinding.recycler.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                mBinding.toolbar.setVisibility(position == 0 ? View.VISIBLE : View.GONE);
                if (mPresenter.isDelete()) setHistoryDelete(false);
            }
        });
    }

    private void checkAction(Intent intent) {
        if (Intent.ACTION_SEND.equals(intent.getAction()) || Intent.ACTION_VIEW.equals(intent.getAction())) {
            if (intent.getBooleanExtra(ExternalPlayback.FORWARD_RESULT, false) && forwardedPlayback.awaiting()) {
                // Do not reuse REQUEST_CODE for a second child while the first can still return.
                pendingAction = intent;
                return;
            }
            ExternalPlayback.open(this, intent, url -> loadLive(intent, url));
        } else if (Intent.ACTION_SEARCH.equals(intent.getAction())) {
            String keyword = intent.getStringExtra(SearchManager.QUERY);
            if (!TextUtils.isEmpty(keyword)) SearchActivity.start(this, keyword);
        }
    }

    private void consumeAction() {
        if (!actionReady || pendingAction == null) return;
        Intent intent = pendingAction;
        pendingAction = null;
        checkAction(intent);
    }

    @SuppressLint("RestrictedApi")
    private void setRecyclerView() {
        CustomSelector selector = new CustomSelector();
        selector.addPresenter(Integer.class, new HeaderPresenter());
        selector.addPresenter(String.class, new ProgressPresenter());
        selector.addPresenter(Vod.class, new VodPresenter(this, Style.list()));
        selector.addPresenter(ListRow.class, new CustomRowPresenter(16), VodPresenter.class);
        selector.addPresenter(ListRow.class, new CustomRowPresenter(16), FuncPresenter.class);
        selector.addPresenter(ListRow.class, new CustomRowPresenter(16, FocusHighlight.ZOOM_FACTOR_SMALL, HorizontalGridView.FOCUS_SCROLL_ALIGNED), HistoryPresenter.class);
        mBinding.recycler.setAdapter(new ItemBridgeAdapter(mAdapter = new ArrayObjectAdapter(selector)));
        mBinding.recycler.setVerticalSpacing(ResUtil.dp2px(16));
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(SiteViewModel.class);
        mViewModel.getAction().observe(this, result -> WebActivity.handleAction(this, result));
        mViewModel.getResult().observe(this, this::onResult);
    }

    private void onResult(Result result) {
        if (result == null || isFinishing() || isDestroyed() || !mViewModel.hasCurrentHomeResult()) return;
        VodConfig source = VodConfig.get();
        RecommendationSource owner = new RecommendationSource(source.getSelectedConfig(), source.getHome());
        if (updateRecommendations(result, owner)) {
            noteRecommendationFocusSource();
            scheduleHomeFocus();
            return;
        }
        clearRecommendations();
        mRecommendationSource = owner;
        addVideo(mResult = result);
        noteRecommendationFocusSource();
        scheduleHomeFocus();
    }

    private void setAdapter() {
        mHistoryAdapter = new ArrayObjectAdapter(mPresenter = new HistoryPresenter(this));
        mAdapter.add(new ListRow(mFuncAdapter = new ArrayObjectAdapter(new FuncPresenter(this))));
        mAdapter.add(R.string.home_history);
        mAdapter.add(R.string.home_recommend);
    }

    private void checkPermission() {
        PermissionUtil.requestLocalNetwork(this, this::onNetworkPermissionResult);
    }

    private void onNetworkPermissionResult(boolean allGranted) {
        if (isFinishing() || isDestroyed()) return;
        PermissionUtil.requestNotify(this);
        TvRendererLifecycle.permission(this, allGranted, DLNARendererService::start, DLNARendererService::stop);
        initConfig();
        setTitle();
        setLogo();
    }

    private void setTitle() {
        List<String> items = Arrays.asList(getHome().getName(), getConfig().getName(), getString(R.string.app_name));
        Optional<String> optional = items.stream().filter(s -> !TextUtils.isEmpty(s)).findFirst();
        optional.ifPresent(s -> mBinding.title.setText(s));
    }

    private void initConfig() {
        // After a real Back teardown the Spider has already been retired. Start the
        // first request on fresh transports, not on the previous Home's idle sockets.
        boolean returning = homeReleased && instanceCount == 1 && !PlaybackService.isRunning()
                && TvNetworkRecovery.isQuickHomeReturn();
        homeReleased = false;
        returnedHomeLoad = null;
        if (returning) {
            try {
                ImgUtil.resetNetworkFailures();
                OkHttp.refreshForegroundNetwork(true);
            } catch (RuntimeException | LinkageError unavailable) {
                returning = false; // The normal bounded foreground recovery must still run.
            }
        }
        VodConfig vod = VodConfig.get().init();
        Config source = vod.getSelectedConfig();
        vod.load(getCallback());
        if (returning && source != null && source.getUrl() != null) {
            String url = source.getUrl();
            BooleanSupplier current = vod.currentLoad(source);
            returnedHomeLoad = () -> instanceCount == 1 && !PlaybackService.isRunning() && actionReady
                    && current.getAsBoolean() && url.equals(source.getUrl()) && mViewModel.hasCurrentHomeResult()
                    && mResult.getCode() == 0 && !mResult.getList().isEmpty();
        }
        LiveConfig.get().init().load();
        WallConfig.get().init();
    }

    private Callback getCallback() { return getHomeCallback(null); }

    private Callback getHomeCallback(java.util.function.Consumer<Boolean> recoveryDone) {
        Config source = VodConfig.get().getSelectedConfig();
        String url = source == null ? null : source.getUrl();
        retryHomeConfig = null;
        return new Callback() {
            @Override
            public void success() {
                if (isDestroyed() || isFinishing()) { if (recoveryDone != null) recoveryDone.accept(false); return; }
                if (!actionReady) onConfigReady();
                if (recoveryDone != null) {
                    if (VodConfig.get().getSelectedConfig() != source || !java.util.Objects.equals(url, source == null ? null : source.getUrl()) || !homeResumed || getHome().isEmpty()) recoveryDone.accept(false);
                    else mViewModel.refreshHomeContent(getHome(), recoveryDone);
                }
                TvNetworkRecovery.ownerReady(HomeActivity.this);
            }

            @Override
            public void error(String msg) {
                if (recoveryDone != null) recoveryDone.accept(false);
                if (isDestroyed() || isFinishing()) return;
                returnedHomeLoad = null;
                if (url != null && (url.regionMatches(true, 0, "https://", 0, 8) || url.regionMatches(true, 0, "http://", 0, 7))) {
                    BooleanSupplier sameLoad = VodConfig.get().currentLoad(source);
                    retryHomeConfig = () -> sameLoad.getAsBoolean() && url.equals(source.getUrl());
                }
                if (!actionReady) {
                    Notify.show(msg);
                    onConfigReady();
                }
                TvNetworkRecovery.ownerReady(HomeActivity.this);
            }
        };
    }

    private void onConfigReady() {
        actionReady = true;
        showContent();
        consumeAction();
    }

    private void showContent() {
        mBinding.progressLayout.showContent();
        setFocus();
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        outState.putBoolean(STATE_ACTION_HANDLED, pendingAction == null);
        outState.putBoolean(STATE_EXTERNAL_CHILD_PENDING, forwardedPlayback.awaiting());
        outState.putBoolean(STATE_EXTERNAL_CHILD_OWNED, forwardedPlayback.owns(getIntent()));
        TvHomeFocus.Target target = pendingHomeFocus != null ? pendingHomeFocus
                : TvHomeFocus.capture(mBinding.title, mBinding.recycler, mAdapter, VodConfig.getCid(),
                        TvHomeFocus.catalogSource(VodConfig.getUrl()), recommendationFocusSite(), getHome().isIndex());
        TvHomeFocus.save(outState, target);
        super.onSaveInstanceState(outState);
    }

    private void loadLive(Intent source, String url) {
        if (!ExternalPlayback.ownsRequest(this, source)) return;
        LiveConfig.load(Config.find(url, 1), new Callback() {
            @Override
            public void success() {
                if (!ExternalPlayback.ownsRequest(HomeActivity.this, source)) return;
                if (source.getBooleanExtra(ExternalPlayback.FORWARD_RESULT, false)) startActivityForResult(new Intent(HomeActivity.this, LiveActivity.class).putExtra("empty", LiveConfig.isEmpty()), ExternalPlayback.REQUEST_CODE);
                else LiveActivity.start(getActivity());
            }

            @Override
            public void error(String msg) {
                if (!ExternalPlayback.ownsRequest(HomeActivity.this, source)) return;
                Notify.show(msg);
                if (source.getBooleanExtra(ExternalPlayback.FORWARD_RESULT, false)) finish();
            }
        });
    }

    private void setFocus() {
        mBinding.title.setSelected(true);
        App.post(() -> {
            if (isFinishing() || isDestroyed()) return;
            mBinding.title.setFocusable(true);
            scheduleHomeFocus();
        }, 500);
        if (!mBinding.title.hasFocus()) mBinding.recycler.requestFocus();
        scheduleHomeFocus();
    }

    private void noteRecommendationFocusSource() {
        recommendationFocusSource = TvHomeFocus.catalogSource(VodConfig.getUrl());
        recommendationFocusIndex = getHome().isIndex();
    }

    private String recommendationFocusSite() {
        RecommendationSource owner = currentRecommendationSource();
        return owner == null || recommendationFocusSource == null
                || !recommendationFocusSource.equals(TvHomeFocus.catalogSource(VodConfig.getUrl()))
                || recommendationFocusIndex != owner.site().isIndex()
                ? null : owner.site().getKey();
    }

    private boolean homeFocusReady() {
        TvHomeFocus.Target target = pendingHomeFocus;
        if (target == null) return false;
        int catalog = VodConfig.getCid();
        if (!target.sameCatalog(catalog, TvHomeFocus.catalogSource(VodConfig.getUrl()), getHome().getKey())) {
            retireHomeFocus();
            return false;
        }
        return switch (target.kind()) {
            case TITLE -> mBinding.title.isFocusable();
            case FUNCTION -> mFuncAdapter != null && mFuncAdapter.size() > 0;
            case HISTORY -> mHistoryStore != null && mHistoryStore.isCurrent() && mHistoryCid == catalog;
            case RECOMMENDATION -> recommendationFocusSite() != null;
        };
    }

    private void scheduleHomeFocus() {
        if (pendingHomeFocus == null || homeFocusScheduled || !homeResumed || !actionReady
                || isFinishing() || isDestroyed() || !hasWindowFocus() || !mBinding.recycler.isAttachedToWindow()
                || !mBinding.recycler.isShown() || !homeFocusReady()) return;
        long generation = homeFocusGeneration;
        homeFocusScheduled = true;
        OneShotPreDrawListener.add(mBinding.recycler, () -> {
            if (generation != homeFocusGeneration) return;
            homeFocusScheduled = false;
            if (!homeResumed || !hasWindowFocus() || isFinishing() || isDestroyed()
                    || !mBinding.recycler.isAttachedToWindow() || !mBinding.recycler.isShown() || !homeFocusReady()) return;
            if (homeFocusSteps <= 0) {
                retireHomeFocus();
                return;
            }
            homeFocusSteps--;
            TvHomeFocus.Outcome outcome = TvHomeFocus.focus(mBinding.title, mBinding.recycler, mAdapter,
                    pendingHomeFocus, VodConfig.getCid(), TvHomeFocus.catalogSource(VodConfig.getUrl()), recommendationFocusSite(), getHome().isIndex());
            if (outcome == TvHomeFocus.Outcome.RETRY && homeFocusSteps > 0) scheduleHomeFocus();
            else retireHomeFocus();
        });
        mBinding.recycler.postInvalidateOnAnimation();
    }

    private void suspendHomeFocus() {
        homeFocusGeneration++;
        homeFocusScheduled = false;
    }

    private void retireHomeFocus() {
        suspendHomeFocus();
        pendingHomeFocus = null;
    }

    private void getVideo() {
        mRecommendationSource = null;
        mResult = Result.empty();
        if (mAdapter.indexOf("progress") == -1) {
            clearRecommendations();
            mAdapter.add("progress");
        }
        mViewModel.homeContent();
    }

    private void resizeRecommendations() {
        if (currentRecommendationSource() == null || mResult.getCode() != 0 || mResult.getList().isEmpty()) {
            getVideo();
            return;
        }
        // A size change redraws already accepted cards without reloading their source.
        clearRecommendations();
        addVideo(mResult);
    }

    private boolean updateRecommendations(Result result, RecommendationSource owner) {
        if (currentRecommendationSource() == null || mRecommendationStyle == null || mResult.getCode() != 0 || result.getCode() != 0) return false;
        Style style = result.getStyle(owner.site().getStyle());
        int columns = style.isList() ? 0 : Product.getColumn(style);
        if (!mRecommendationStyle.equals(style) || mRecommendationColumns != columns
                || (!style.isList() && (mVodPresenter == null || !mVodPresenter.matches(style)))) return false;
        return TvRecommendationUpdate.replace(mAdapter, getRecommendIndex(), columns, mResult.getList(), result.getList(), () -> {
            mResult = result;
            mRecommendationSource = owner;
            mRecommendationStyle = style;
        });
    }

    private void clearRecommendations() {
        mRecommendationStyle = null;
        mRecommendationColumns = 0;
        int index = getRecommendIndex();
        if (mAdapter.size() > index) mAdapter.removeItems(index, mAdapter.size() - index);
    }

    private void addVideo(Result result) {
        Style style = result.getStyle(getHome().getStyle());
        mRecommendationStyle = style;
        mRecommendationColumns = style.isList() ? 0 : Product.getColumn(style);
        if (style.isList()) mAdapter.addAll(mAdapter.size(), result.getList());
        else addGrid(result.getList(), style, mRecommendationColumns);
    }

    private void addGrid(List<Vod> items, Style style, int columns) {
        List<ListRow> rows = new ArrayList<>();
        if (mVodPresenter == null || !mVodPresenter.matches(style)) mVodPresenter = new VodPresenter(this, style);
        for (List<Vod> part : Lists.partition(items, columns)) rows.add(createVideoRow(part));
        mAdapter.addAll(mAdapter.size(), rows);
    }

    private ListRow createVideoRow(List<Vod> items) {
        ArrayObjectAdapter adapter = new ArrayObjectAdapter(mVodPresenter);
        adapter.addAll(0, items);
        return new ListRow(adapter);
    }

    private void setFunc() {
        List<Func> items = new ArrayList<>();
        items.add(Func.create(R.string.home_vod));
        if (LiveConfig.hasUrl()) items.add(Func.create(R.string.home_live));
        items.add(Func.create(R.string.home_search));
        items.add(Func.create(R.string.home_keep));
        items.add(Func.create(R.string.home_push));
        items.add(Func.create(R.string.home_setting));
        mFuncAdapter.setItems(items, new BaseDiffCallback<Func>());
        scheduleHomeFocus();
    }

    private void getHistory() {
        getHistory(false);
    }

    private void getHistory(boolean renew) {
        int cid = VodConfig.getCid();
        History.StoreAccess owner = History.captureStoreAccess();
        List<History> items = new ArrayList<>();
        // Keep the last visible rows if the store cannot be read. Once the
        // snapshot is incomplete, its cards must not retain browse/delete
        // actions; a normal resume will retry rather than invent an empty row.
        renew |= mHistoryReadNeedsRetry;
        mHistoryReadNeedsRetry = true;
        mHistoryReadFailed = false;
        mHistoryReadErrorPending = false;
        boolean read;
        try {
            read = owner.use(() -> {
                items.addAll(History.get(cid));
                return true;
            });
        } catch (RuntimeException unavailable) {
            read = false;
            mHistoryReadFailed = owner.isCurrent() && VodConfig.getCid() == cid;
        }
        if (!read || !owner.isCurrent() || VodConfig.getCid() != cid) {
            mHistoryStore = null;
            if (mPresenter.isDelete()) setHistoryDelete(false);
            mHistoryReadErrorPending = mHistoryReadFailed;
            showHistoryReadError();
            return;
        }
        // A restore can replace rows without changing their visible values.
        // Retire the old presenter so those cards cannot retain its actions.
        for (int i = 0; i < mHistoryAdapter.size(); i++) {
            History row = (History) mHistoryAdapter.get(i);
            if (!row.ownsHistoryStore() || row.getCid() != cid) {
                renew = true;
                break;
            }
        }
        int historyIndex = getHistoryIndex();
        int recommendIndex = getRecommendIndex();
        boolean exist = recommendIndex - historyIndex == 2;
        if (renew) mHistoryAdapter = new ArrayObjectAdapter(mPresenter = new HistoryPresenter(this));
        if (items.isEmpty() || (mHistoryAdapter.size() > 0 && ((History) mHistoryAdapter.get(0)).getCid() != items.get(0).getCid())) {
            mPresenter.setDelete(false);
        }
        if (exist && (items.isEmpty() || renew)) mAdapter.removeItems(historyIndex, 1);
        if (!items.isEmpty() && (!exist || renew)) mAdapter.add(historyIndex, new ListRow(mHistoryAdapter));
        mHistoryAdapter.setItems(items, new HistoryRowsDiff());
        mHistoryStore = owner;
        mHistoryCid = cid;
        mHistoryReadNeedsRetry = false;
        scheduleHomeFocus();
    }

    private void refreshRestoredHistory() {
        if (mHistoryReadNeedsRetry || (mHistoryStore != null && (!mHistoryStore.isCurrent() || mHistoryCid != VodConfig.getCid()))) getHistory();
    }

    private void showHistoryReadError() {
        if (!mHistoryReadErrorPending || isFinishing() || isDestroyed() || !hasWindowFocus()) return;
        mHistoryReadErrorPending = false;
        Notify.show(R.string.history_change_failed);
    }

    private static final class HistoryRowsDiff extends BaseDiffCallback<History> {
        @Override
        public boolean areItemsTheSame(History oldItem, @NonNull History newItem) {
            return oldItem.getCid() == newItem.getCid() && super.areItemsTheSame(oldItem, newItem);
        }

        @Override
        public boolean areContentsTheSame(History oldItem, @NonNull History newItem) {
            return oldItem.ownsHistoryStore() && newItem.ownsHistoryStore()
                    && oldItem.getCid() == newItem.getCid() && super.areContentsTheSame(oldItem, newItem)
                    && java.util.Objects.equals(oldItem.getVodRemarks(), newItem.getVodRemarks());
        }
    }

    private void setHistoryDelete(boolean delete) {
        mPresenter.setDelete(delete);
        mHistoryAdapter.notifyArrayItemRangeChanged(0, mHistoryAdapter.size());
    }

    private boolean historyClearPending(History item) {
        History pending = pendingHistoryClears.get(item.getCid());
        return pending != null && pending.ownsHistoryStore();
    }

    private void clearHistory(History item) {
        if (!isCurrentHistory(mPresenter, item) || historyClearPending(item)) return;
        int cid = item.getCid();
        pendingHistoryClears.put(cid, item);
        // Return to browse mode now, but keep the actual rows until storage
        // confirms the clear. The serial queue still orders ordinary history writes.
        setHistoryDelete(false);
        try {
            Task.executeSerial(() -> {
                boolean committed;
                try {
                    committed = item.withHistoryStore(() -> {
                        History.delete(cid);
                        return true;
                    });
                } catch (RuntimeException failure) {
                    committed = false;
                }
                boolean success = committed;
                App.post(() -> finishHistoryClear(item, success));
            });
        } catch (RuntimeException unavailable) {
            finishHistoryClear(item, false);
        }
    }

    private void finishHistoryClear(History item, boolean committed) {
        int cid = item.getCid();
        if (pendingHistoryClears.get(cid) != item) return;
        pendingHistoryClears.remove(cid);
        refreshHistoryAfterDelete(item, committed);
    }

    private void refreshHistoryAfterDelete(History item, boolean committed) {
        if (isFinishing() || isDestroyed() || !item.ownsHistoryStore() || item.getCid() != VodConfig.getCid()) return;
        // Read the current catalog again instead of changing displayed rows
        // optimistically. This also keeps any newer, already persisted history.
        try {
            getHistory();
            if (mHistoryReadFailed) committed = false;
        } catch (RuntimeException unavailable) {
            committed = false;
        }
        if (!item.ownsHistoryStore() || item.getCid() != VodConfig.getCid()) return;
        if (!committed) {
            int row = mHistoryAdapter.indexOf(item);
            if (row >= 0) mHistoryAdapter.notifyArrayItemRangeChanged(row, 1);
            if (!mHistoryReadFailed && hasWindowFocus()) Notify.show(R.string.history_change_failed);
        }
    }

    private int getHistoryIndex() {
        return mAdapter.indexOf(R.string.home_history) + 1;
    }

    private int getRecommendIndex() {
        return mAdapter.indexOf(R.string.home_recommend) + 1;
    }

    private void setLogo() {
        ImgUtil.logo(mBinding.logo);
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onConfigEvent(ConfigEvent event) {
        if (isFinishing() || isDestroyed()) return;
        switch (event.type()) {
            case VOD:
                RefreshEvent.history();
                RefreshEvent.home();
                setLogo();
                break;
            case COMMON:
                setFunc();
                break;
            case BOOT:
                // This is a playlist's auto-open request, not a new user command.
                if (!backgroundedByBack) LiveActivity.start(this);
                break;
        }
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        if (isFinishing() || isDestroyed()) return;
        switch (event.getType()) {
            case HOME:
                getVideo();
                setTitle();
                break;
            case HISTORY:
                getHistory();
                break;
            case SIZE:
                resizeRecommendations();
                getHistory(true);
                break;
        }
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onHomeContent(RefreshEvent.HomeContent event) {
        if (isFinishing() || isDestroyed()) return;
        Site site = getHome();
        if (event.matchesSite(site.getKey())) mViewModel.refreshHomeContent(site);
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onServerEvent(ServerEvent event) {
        if (isFinishing() || isDestroyed()) return;
        switch (event.type()) {
            case SEARCH:
                SearchActivity.start(this, event.text());
                break;
            case PUSH:
                VideoActivity.push(this, event.text());
                break;
        }
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onCastEvent(CastEvent event) {
        if (isFinishing() || isDestroyed()) return;
        if (!castIfSelected(event)) VodConfig.load(event.config(), getCallback(event));
    }

    private boolean castIfSelected(CastEvent event) {
        if (!VodConfig.get().getConfig().equals(event.config())) return false;
        VideoActivity.cast(this, event.history());
        return true;
    }

    private Callback getCallback(CastEvent event) {
        return new Callback() {
            @Override
            public void success() {
                if (isFinishing() || isDestroyed()) return;
                // A depot can resolve to another configuration. Never recursively
                // reload its parent or cast this history into the replacement.
                if (!castIfSelected(event)) Notify.show(R.string.error_config_get);
            }

            @Override
            public void error(String msg) {
                if (isFinishing() || isDestroyed()) return;
                Notify.show(msg);
            }
        };
    }

    private boolean isCurrentFunction(Func item) {
        // A bound function card can remain attached while Home is covered or paused.
        if (item == null || !homeResumed || !hasWindowFocus()
                || isFinishing() || isDestroyed() || mFuncAdapter == null) return false;
        // DiffUtil can retain an unchanged function card when setFunc builds
        // fresh objects. The resource is its sole action identity.
        for (int i = 0; i < mFuncAdapter.size(); i++)
            if (mFuncAdapter.get(i) instanceof Func current && current.getResId() == item.getResId()) return true;
        return false;
    }

    @Override
    public void onItemClick(Func item) {
        if (!isCurrentFunction(item)) return;
        if (item.getResId() == R.string.home_vod) {
            if (mViewModel.hasCurrentHomeResult()) VodActivity.start(this, mResult);
        } else if (item.getResId() == R.string.home_live) {
            if (LiveConfig.hasUrl()) LiveActivity.start(this);
        } else if (item.getResId() == R.string.home_keep) KeepActivity.start(this);
        else if (item.getResId() == R.string.home_push) LocalConnectDialog.show(this, "push");
        else if (item.getResId() == R.string.home_search) SearchActivity.start(this);
        else if (item.getResId() == R.string.home_setting) SettingActivity.start(this);
    }

    private RecommendationSource currentRecommendationSource() {
        RecommendationSource displayed = mRecommendationSource;
        VodConfig current = VodConfig.get();
        if (displayed == null || isFinishing() || isDestroyed() || !mViewModel.hasCurrentHomeResult()
                || displayed.profile() != current.getSelectedConfig() || displayed.site() != current.getHome()) return null;
        return displayed;
    }

    private Site recommendationSite(Vod item) {
        RecommendationSource displayed = currentRecommendationSource();
        if (displayed == null || item == null) return null;
        // A removed card can still deliver an input event; a replacement can have the same ID.
        for (Vod candidate : mResult.getList()) if (candidate == item) return displayed.site();
        return null;
    }

    @Override
    public void onItemClick(Vod item) {
        Site site = recommendationSite(item);
        if (site == null) return;
        if (item.isAction()) mViewModel.action(site.getKey(), item.getAction());
        else if (site.isIndex()) CollectActivity.start(this, item.getName());
        // A passive recommendation may remain current underneath a dialog.
        // Accept only an ordinary card's active-window selection here.
        else if (homeResumed && hasWindowFocus()) VideoActivity.start(this, site.getKey(), item, null);
    }

    @Override
    public boolean onLongClick(Vod item) {
        if (recommendationSite(item) == null) return true;
        if (item.isAction()) return false;
        CollectActivity.start(this, item.getName());
        return true;
    }

    @Override
    public boolean isCurrentHistory(HistoryPresenter source, History item) {
        if (mHistoryReadNeedsRetry || source != mPresenter || item == null || isFinishing() || isDestroyed() || mHistoryAdapter == null
                || !item.ownsHistoryStore() || item.getCid() != VodConfig.getCid()) return false;
        int index = mHistoryAdapter.indexOf(item);
        if (index < 0) return false;
        // History.equals matches keys only, even when the original displayed
        // record has since been replaced by a more recent history entry.
        History current = (History) mHistoryAdapter.get(index);
        return current.getCid() == item.getCid() && current.getCreateTime() == item.getCreateTime();
    }

    @Override
    public void onItemClick(History item) {
        VideoActivity.start(this, item.getSiteKey(), item.getVodId(), item.getVodName(), item.getVodPic());
    }

    @Override
    public boolean canAcceptHistoryDeleteGesture() {
        return homeResumed && hasWindowFocus();
    }

    @Override
    public void onItemDelete(History item) {
        if (!homeResumed || !hasWindowFocus() || !isCurrentHistory(mPresenter, item)
                || !mPresenter.isDelete() || historyClearPending(item)) return;
        boolean committed;
        try {
            committed = item.withHistoryStore(() -> {
                com.fongmi.android.tv.playback.vod.VodHistoryPolicy.forgetHistory(item);
                return true;
            });
        } catch (RuntimeException failure) {
            committed = false;
        }
        refreshHistoryAfterDelete(item, committed);
    }

    @Override
    public boolean onLongClick(History item) {
        if (!homeResumed || !hasWindowFocus() || !isCurrentHistory(mPresenter, item)
                || historyClearPending(item)) return true;
        if (mPresenter.isDelete()) clearHistory(item);
        else setHistoryDelete(true);
        return true;
    }

    @Override
    public void showDialog() {
        SiteDialog.create().show(this);
    }

    @Override
    public void onRefresh() {
        getVideo();
    }

    @Override
    public void setSite(Site item) {
        VodConfig.get().setHome(item);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getAction() == KeyEvent.ACTION_DOWN && !event.isCanceled()) retireHomeFocus();
        if (menuInput.handle(event, hasWindowFocus() && !isFinishing() && !isDestroyed(), this::showDialog)) return true;
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK && event.getAction() == KeyEvent.ACTION_DOWN) menuInput.retire();
        if (KeyUtil.isActionDown(event) && KeyUtil.isDownKey(event) && getCurrentFocus() == mBinding.title) {
            View row = mBinding.recycler.getChildAt(0);
            if (row != null && row.requestFocus()) return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN) retireHomeFocus();
        return super.dispatchTouchEvent(event);
    }

    @Override
    protected void onResume() {
        super.onResume();
        homeResumed = true;
        backgroundedByBack = false;
        mClock.start();
        refreshRestoredHistory();
        TvNetworkRecovery.resumedHome(this, this::canRecoverHome, this::recoverHome,
                () -> returnedHomeLoad != null && returnedHomeLoad.getAsBoolean());
        scheduleHomeFocus();
    }

    private boolean canRecoverHome() {
        return mViewModel != null && (!getHome().isEmpty() || (retryHomeConfig != null && retryHomeConfig.getAsBoolean()));
    }

    private void recoverHome(java.util.function.Consumer<Boolean> completion) {
        if (!canRecoverHome()) { completion.accept(false); return; }
        ImgUtil.resetNetworkFailures();
        OkHttp.refreshForegroundNetwork(true);
        com.fongmi.android.tv.api.loader.BaseLoader.get().clear();
        // An initial HTTP failure has no Site to refresh. Only a real foreground ticket retries it.
        Site site = getHome();
        if (!site.isEmpty()) mViewModel.refreshHomeContent(site, completion);
        else if (retryHomeConfig != null && retryHomeConfig.getAsBoolean()) VodConfig.get().load(getHomeCallback(completion));
        else completion.accept(false);
    }

    @Override
    protected void onPause() {
        homeResumed = false;
        suspendHomeFocus();
        menuInput.retire();
        returnedHomeLoad = null;
        TvNetworkRecovery.paused(this);
        super.onPause();
        mClock.stop();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) {
            suspendHomeFocus();
            menuInput.retire();
        } else {
            showHistoryReadError();
            scheduleHomeFocus();
        }
    }

    @Override
    protected void onBackInvoked() {
        retireHomeFocus();
        menuInput.retire();
        if (mBinding.progressLayout.isProgress()) {
            showContent();
        } else if (mPresenter.isDelete()) {
            setHistoryDelete(false);
        } else if (mBinding.recycler.getSelectedPosition() > 0) {
            mBinding.recycler.scrollToPosition(0);
        } else {
            TvNetworkRecovery.ordinaryBack(this);
            if (PlaybackService.isRunning()) {
                backgroundedByBack = true;
                Util.moveToBackground(this);
            } else super.onBackInvoked();
        }
    }

    @Override
    protected void onDestroy() {
        retireHomeFocus();
        pendingHistoryClears.clear();
        menuInput.retire();
        if (--instanceCount == 0 && !isChangingConfigurations()) {
            BackupManager.backup();
            releaseResources();
        }
        super.onDestroy();
    }

    public static void releaseResources() {
        if (isRunning() || PlaybackService.isRunning()) return;
        TvRendererLifecycle.release();
        LiveConfig.get().cancel();
        WallConfig.get().cancel();
        LiveConfig.get().clear();
        VodConfig.get().destroy();
        OkHttp.get().clear();
        Source.get().exit();
        NodeRuntime.get().releaseIfUnused(); // Also cancels the VOD load.
        Server.get().stop();
        homeReleased = true;
    }
}
