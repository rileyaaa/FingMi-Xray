package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.core.view.OneShotPreDrawListener;
import androidx.recyclerview.widget.GridLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.databinding.ActivityKeepBinding;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.ui.adapter.KeepAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.Notify;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;

public class KeepActivity extends BaseActivity implements KeepAdapter.OnClickListener {

    private ActivityKeepBinding mBinding;
    private KeepAdapter mAdapter;
    private History.StoreAccess mFavoriteStore;
    private long mFavoriteRender;
    private long mFavoriteCommittedRender;
    private boolean mFavoriteReadNeedsRetry;
    private boolean mFavoriteReadErrorPending;
    private static final String STATE_FAVORITE_FOCUS = "tv_favorite_focus";
    private FavoriteFocus mPendingFocus;
    private History.StoreAccess mFocusStore;
    private long mFocusGeneration;
    private int mFocusDraws = 8;
    private int mRequestedFocusPosition = -1;
    private boolean mFocusScheduled;
    private boolean mFavoriteResumed;

    private record FavoriteFocus(int catalog, String keyDigest, long created) {
        static FavoriteFocus of(Keep item) {
            if (item == null || item.getType() != 0) return null;
            String hash = TvHomeFocus.catalogSource(item.getKey());
            return hash == null ? null : new FavoriteFocus(item.getCid(), hash, item.getCreateTime());
        }

        boolean matches(Keep item) {
            return item != null && item.getType() == 0 && catalog == item.getCid() && created == item.getCreateTime()
                    && keyDigest.equals(TvHomeFocus.catalogSource(item.getKey()));
        }
    }

    // One shared VOD catalog load, with UI ownership only on the main thread.
    private static PendingFavorite sPendingFavorite;

    private static final class PendingFavorite {
        final int catalogId;
        BooleanSupplier loading = () -> false;
        WeakReference<KeepActivity> owner;
        Keep item;
        History.StoreAccess store;

        PendingFavorite(int catalogId, KeepActivity owner, Keep item) {
            this.catalogId = catalogId;
            choose(owner, item);
        }

        void choose(KeepActivity screen, Keep favorite) {
            owner = new WeakReference<>(screen);
            item = favorite;
            store = screen.mFavoriteStore;
        }

        void clearNavigation() {
            owner.clear();
            item = null;
            store = null;
        }
    }

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, KeepActivity.class));
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityKeepBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mPendingFocus = readFavoriteFocus(savedInstanceState);
        if (mPendingFocus != null) mFocusStore = History.captureStoreAccess();
        setRecyclerView();
        getKeep();
    }

    private void setRecyclerView() {
        mBinding.recycler.setHasFixedSize(true);
        mBinding.recycler.setItemAnimator(null);
        mBinding.recycler.setAdapter(mAdapter = new KeepAdapter(this));
        mBinding.recycler.setLayoutManager(new GridLayoutManager(this, Product.getColumn()));
        mBinding.recycler.addItemDecoration(new SpaceItemDecoration(Product.getColumn(), 16));
    }

    private void getKeep() {
        if (isFinishing() || isDestroyed() || mAdapter == null) return;
        boolean replacing = (mFavoriteStore != null && !mFavoriteStore.isCurrent())
                || (mFavoriteStore == null && mAdapter.getItemCount() > 0);
        if (replacing) {
            // A failed read deliberately clears the action owner even when
            // the database has not been replaced. Keep a pending focus only
            // if that recovery still belongs to its original store. Wait
            // for the new committed snapshot before resolving the target.
            if (mFavoriteReadNeedsRetry && mFavoriteStore == null && mPendingFocus != null
                    && mFocusStore != null && mFocusStore.isCurrent()) suspendFavoriteFocus();
            else retireFavoriteFocus();
            discardFavoriteIntent();
            // Disable both browse and delete actions while the restored list
            // is being read. The old cards may still be visible during the diff.
            mFavoriteStore = null;
            mAdapter.retireStore();
        }
        long render = ++mFavoriteRender;
        // A new actual snapshot supersedes any earlier read error. A normal
        // asynchronous list commit must not cause a duplicate read on Start.
        mFavoriteReadNeedsRetry = false;
        mFavoriteReadErrorPending = false;
        History.StoreAccess owner = History.captureStoreAccess();
        List<Keep> rows = new ArrayList<>();
        try {
            if (!owner.use(() -> {
                rows.addAll(Keep.getVod());
                return true;
            })) {
                mFavoriteReadNeedsRetry = true;
                return;
            }
        } catch (RuntimeException unavailable) {
            mFavoriteReadNeedsRetry = true;
            mFavoriteReadErrorPending = true;
            mFavoriteStore = null;
            mAdapter.setDelete(false);
            showFavoriteReadError();
            return;
        }
        mAdapter.setItems(rows, () -> {
            if (render != mFavoriteRender || isFinishing() || isDestroyed()) return;
            if (!owner.isCurrent()) {
                // A replaced store can invalidate even a first, empty list.
                // Re-read at the next ordinary foreground entry, not as empty.
                mFavoriteReadNeedsRetry = true;
                return;
            }
            // A holder rebound to the old list while the diff was pending
            // must not become actionable just because the new store is ready.
            if (replacing) mAdapter.retireStore();
            mFavoriteStore = owner;
            mFavoriteCommittedRender = render;
            mRequestedFocusPosition = -1;
            int count = mAdapter.getItemCount();
            if (count == 0 && mAdapter.isDelete()) mAdapter.setDelete(false);
            mBinding.progressLayout.showContent(true, count);
            scheduleFavoriteFocus();
        });
    }

    private void showFavoriteReadError() {
        if (!mFavoriteReadErrorPending || !hasWindowFocus() || isFinishing() || isDestroyed()) return;
        mFavoriteReadErrorPending = false;
        Notify.show(R.string.keep_change_failed);
    }

    private static FavoriteFocus readFavoriteFocus(Bundle state) {
        Bundle saved = state == null ? null : state.getBundle(STATE_FAVORITE_FOCUS);
        if (saved == null) return null;
        int catalog = saved.getInt("catalog", -1);
        String hash = saved.getString("key");
        long created = saved.getLong("created", Long.MIN_VALUE);
        return catalog >= 0 && hash != null && hash.matches("[0-9a-f]{64}") && created != Long.MIN_VALUE
                ? new FavoriteFocus(catalog, hash, created) : null;
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        if (mPendingFocus != null && (mFocusStore == null || !mFocusStore.isCurrent())) retireFavoriteFocus();
        FavoriteFocus focus = mPendingFocus;
        if (focus == null && mAdapter != null && !mAdapter.isDelete()
                && mFavoriteCommittedRender == mFavoriteRender && mFavoriteStore != null && mFavoriteStore.isCurrent()) {
            RecyclerView recycler = mBinding.recycler;
            View focused = recycler.findFocus();
            Keep bound = focused == null ? null : mAdapter.boundFavorite(recycler.findContainingViewHolder(focused));
            if (bound != null && ownsFavorite(bound)) focus = FavoriteFocus.of(bound);
        }
        if (focus != null && mAdapter != null && !mAdapter.isDelete()) {
            Bundle saved = new Bundle();
            saved.putInt("catalog", focus.catalog());
            saved.putString("key", focus.keyDigest());
            saved.putLong("created", focus.created());
            outState.putBundle(STATE_FAVORITE_FOCUS, saved);
        }
        super.onSaveInstanceState(outState);
    }

    private boolean readyFavoriteFocus() {
        if (mPendingFocus == null || !mFavoriteResumed || isFinishing() || isDestroyed() || !hasWindowFocus()
                || mBinding == null || mAdapter == null || !mBinding.recycler.isAttachedToWindow()
                || !mBinding.recycler.isShown() || mBinding.recycler.getAdapter() != mAdapter) return false;
        if (mAdapter.isDelete() || mFocusStore == null || !mFocusStore.isCurrent()
                || (mFavoriteStore != null && !mFavoriteStore.isCurrent())) {
            retireFavoriteFocus();
            return false;
        }
        return mFavoriteStore != null && mFavoriteCommittedRender == mFavoriteRender;
    }

    private void scheduleFavoriteFocus() {
        if (mFocusScheduled || !readyFavoriteFocus()) return;
        RecyclerView recycler = mBinding.recycler;
        long generation = mFocusGeneration;
        mFocusScheduled = true;
        OneShotPreDrawListener.add(recycler, () -> {
            if (generation != mFocusGeneration) return;
            mFocusScheduled = false;
            if (!readyFavoriteFocus()) return;
            if (mFocusDraws-- <= 0) {
                retireFavoriteFocus();
                return;
            }
            // Resolve the saved semantic bookmark in the currently committed
            // list. A later insert/reorder must never reuse its old position.
            int position = -1;
            for (int i = 0; i < mAdapter.getItemCount(); i++) {
                if (!mPendingFocus.matches(mAdapter.getItem(i))) continue;
                if (position >= 0) {
                    retireFavoriteFocus();
                    return;
                }
                position = i;
            }
            if (position < 0 || !ownsFavorite(mAdapter.getItem(position))) {
                retireFavoriteFocus();
                return;
            }
            if (!recycler.isComputingLayout()) {
                RecyclerView.ViewHolder holder = recycler.findViewHolderForAdapterPosition(position);
                Keep displayed = mAdapter.boundFavorite(holder);
                if (mPendingFocus.matches(displayed)) {
                    if (holder.itemView.hasFocus() || holder.itemView.requestFocus()) {
                        retireFavoriteFocus();
                        return;
                    }
                } else if (mRequestedFocusPosition != position) {
                    mRequestedFocusPosition = position;
                    recycler.scrollToPosition(position);
                }
            }
            scheduleFavoriteFocus();
        });
        recycler.postInvalidateOnAnimation();
    }

    private void suspendFavoriteFocus() {
        mFocusGeneration++;
        mFocusScheduled = false;
        mRequestedFocusPosition = -1;
    }

    private void retireFavoriteFocus() {
        suspendFavoriteFocus();
        mPendingFocus = null;
        mFocusStore = null;
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event.getAction() == KeyEvent.ACTION_DOWN && !event.isCanceled()) retireFavoriteFocus();
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN) retireFavoriteFocus();
        return super.dispatchTouchEvent(event);
    }

    @Override
    protected void onResume() {
        super.onResume();
        mFavoriteResumed = true;
        scheduleFavoriteFocus();
    }

    @Override
    protected void onPause() {
        mFavoriteResumed = false;
        suspendFavoriteFocus();
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            showFavoriteReadError();
            scheduleFavoriteFocus();
        } else suspendFavoriteFocus();
    }

    @Override
    protected void onDestroy() {
        retireFavoriteFocus();
        super.onDestroy();
    }

    private Keep exactFavorite(Keep displayed) {
        if (displayed == null || displayed.getType() != 0) return null;
        Keep current = Keep.find(displayed.getCid(), displayed.getKey());
        // Match the same stable row identity as the visible card; an update
        // to the same bookmark's title or image is not a different bookmark.
        return current != null && current.getCreateTime() == displayed.getCreateTime() ? current : null;
    }

    private boolean ownsFavorite(Keep item) {
        History.StoreAccess owner = mFavoriteStore;
        try {
            return owner != null && owner.use(() -> exactFavorite(item) != null);
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private static void loadConfig(KeepActivity screen, Config config, Keep item) {
        PendingFavorite pending = new PendingFavorite(config.getId(), screen, item);
        sPendingFavorite = pending;
        pending.loading = VodConfig.loadTracked(config, new Callback() {
            @Override
            public void success() {
                if (sPendingFavorite != pending || !pending.loading.getAsBoolean()) return;
                sPendingFavorite = null;
                KeepActivity owner = pending.owner.get();
                if (owner != null && pending.item != null && pending.store != null && pending.store.isCurrent()) owner.openFavorite(pending.item);
            }

            @Override
            public void error(String msg) {
                if (sPendingFavorite != pending || !pending.loading.getAsBoolean()) return;
                sPendingFavorite = null;
                KeepActivity owner = pending.owner.get();
                if (owner != null && pending.item != null && pending.store != null && pending.store.isCurrent() && !owner.isFinishing() && !owner.isDestroyed()) Notify.show(msg);
                pending.clearNavigation();
            }
        });
        if (!pending.loading.getAsBoolean()) pending.clearNavigation();
    }

    private void openFavorite(Keep item) {
        if (isFinishing() || isDestroyed()) return;
        if (!ownsFavorite(item)) {
            getKeep();
            return;
        }
        VideoActivity.start(this, item.getSiteKey(), item.getVodId(), item.getVodName(), item.getVodPic());
    }

    private void discardFavoriteIntent() {
        // The shared catalog can finish loading. It just no longer owns navigation from this screen.
        PendingFavorite pending = sPendingFavorite;
        if (pending != null && pending.owner.get() == this) pending.clearNavigation();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (mAdapter != null && (mFavoriteReadNeedsRetry || (mFavoriteStore != null && !mFavoriteStore.isCurrent())
                || (mFavoriteStore == null && mAdapter.getItemCount() > 0))) getKeep();
    }

    @Override
    protected void onStop() {
        discardFavoriteIntent();
        super.onStop();
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        if (event.getType() == RefreshEvent.Type.KEEP) getKeep();
    }

    @Override
    public void onItemClick(Keep item) {
        if (isFinishing() || isDestroyed()) return;
        if (!ownsFavorite(item)) {
            getKeep();
            return;
        }
        Config config = Config.find(item.getCid());
        PendingFavorite pending = sPendingFavorite;
        int currentCatalog = VodConfig.getCid();
        boolean loading = pending != null && pending.loading.getAsBoolean();
        if (config == null) {
            if (pending != null) pending.clearNavigation();
            CollectActivity.start(this, item.getVodName());
        } else if (loading && (pending.catalogId == item.getCid() || currentCatalog == item.getCid())) {
            // A second pick can replace the target even after this load selected a child catalog.
            pending.choose(this, item);
        } else if (item.getCid() != currentCatalog || !VodConfig.get().hasCompletedAsyncLoad()) {
            loadConfig(this, config, item);
        } else {
            if (pending != null) pending.clearNavigation();
            sPendingFavorite = null;
            openFavorite(item);
        }
    }

    @Override
    public boolean canAcceptFavoriteDelete(Keep item) {
        return item != null && mFavoriteResumed && hasWindowFocus()
                && !isFinishing() && !isDestroyed() && mAdapter != null && mAdapter.isDelete();
    }

    @Override
    public void onItemDelete(Keep item) {
        if (!canAcceptFavoriteDelete(item)) return;
        if (sPendingFavorite != null && item.equals(sPendingFavorite.item)) discardFavoriteIntent();
        History.StoreAccess owner = mFavoriteStore;
        boolean committed;
        try {
            // Same lock order as ordinary source deletion and restore.
            // The still-visible card may be older than the database row.
            committed = owner != null && owner.use(() -> AppDatabase.get().runInTransaction(() -> {
                Keep current = exactFavorite(item);
                if (current == null) return false;
                current.delete();
                return true;
            }));
        } catch (RuntimeException unavailable) {
            committed = false;
        }
        if (!committed) {
            mAdapter.setDelete(false);
            if (hasWindowFocus()) Notify.show(R.string.keep_change_failed);
        }
        // AsyncListDiffer can discard earlier submitted lists. Always use
        // the persisted snapshot, never remove from its last committed list.
        getKeep();
    }

    @Override
    public boolean onLongClick() {
        if (isFinishing() || isDestroyed() || mAdapter == null) return true;
        if (mFavoriteStore == null || !mFavoriteStore.isCurrent()) {
            getKeep();
            return true;
        }
        discardFavoriteIntent();
        mAdapter.setDelete(true);
        return true;
    }

    @Override
    protected void onBackInvoked() {
        retireFavoriteFocus();
        if (mAdapter.isDelete()) mAdapter.setDelete(false);
        else super.onBackInvoked();
    }
}
