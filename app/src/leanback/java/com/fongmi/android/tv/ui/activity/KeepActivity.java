package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

import androidx.recyclerview.widget.GridLayoutManager;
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
        if (mFavoriteStore != null && !mFavoriteStore.isCurrent()) {
            discardFavoriteIntent();
            // A restored database is a different set of choices. Never keep
            // the previous screen's enabled deletion action across that change.
            mAdapter.setDelete(false);
        }
        long render = ++mFavoriteRender;
        History.StoreAccess owner = History.captureStoreAccess();
        List<Keep> rows = new ArrayList<>();
        try {
            if (!owner.use(() -> {
                rows.addAll(Keep.getVod());
                return true;
            })) return;
        } catch (RuntimeException unavailable) {
            mFavoriteStore = null;
            mAdapter.setDelete(false);
            if (hasWindowFocus()) Notify.show(R.string.keep_change_failed);
            return;
        }
        mAdapter.setItems(rows, () -> {
            if (render != mFavoriteRender || isFinishing() || isDestroyed() || !owner.isCurrent()) return;
            mFavoriteStore = owner;
            int count = mAdapter.getItemCount();
            if (count == 0 && mAdapter.isDelete()) mAdapter.setDelete(false);
            mBinding.progressLayout.showContent(true, count);
        });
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
    public void onItemDelete(Keep item) {
        if (item == null || isFinishing() || isDestroyed() || mAdapter == null || !mAdapter.isDelete()) return;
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
        if (mAdapter.isDelete()) mAdapter.setDelete(false);
        else super.onBackInvoked();
    }
}
