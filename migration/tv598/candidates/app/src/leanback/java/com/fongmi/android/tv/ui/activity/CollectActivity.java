package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Parcelable;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentManager;
import androidx.fragment.app.FragmentStatePagerAdapter;
import androidx.fragment.app.FragmentTransaction;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.ViewModelProvider;
import androidx.lifecycle.Lifecycle;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;
import androidx.viewpager.widget.ViewPager;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Collect;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.ActivityCollectBinding;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.model.SiteViewModel;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.CollectAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.fragment.CollectFragment;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.TvSearchRecords;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

public class CollectActivity extends BaseActivity {

    private ActivityCollectBinding mBinding;
    private CollectAdapter mAdapter;
    private SiteViewModel mViewModel;
    private List<Site> mSites;
    private Config mSearchProfile;
    private Object mSearchOwner;
    private boolean mRestartSearch;
    private boolean mRecordPendingKeyword;
    private final Runnable mRefreshSearchOwner = () -> {
        if (getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.RESUMED)) restartIfNeeded();
    };
    private PageAdapter mPages;
    private int mDeliveredGroups;
    private View mOldView;

    public static void start(Activity activity, String keyword) {
        Intent intent = new Intent(activity, CollectActivity.class);
        intent.putExtra("keyword", keyword);
        activity.startActivity(intent);
    }

    private String getKeyword() {
        return getIntent().getStringExtra("keyword");
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityCollectBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        getIntent().putExtras(intent);
        // Retire the previous search immediately, even while state is saved.
        mSearchOwner = null;
        mRestartSearch = true;
        mRecordPendingKeyword = true;
        mViewModel.stopSearch();
        App.removeCallbacks(mRunnable);
        restartIfNeeded();
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        setRecyclerView();
        setViewModel();
        saveKeyword();
        setSites();
        setPager();
        search();
    }

    @Override
    protected void initEvent() {
        mBinding.pager.addOnPageChangeListener(new ViewPager.SimpleOnPageChangeListener() {
            @Override
            public void onPageSelected(int position) {
                mBinding.recycler.setSelectedPosition(position);
                mBinding.recycler.requestFocus();
            }
        });
        mBinding.recycler.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                onChildSelected(child);
            }
        });
    }

    private void setRecyclerView() {
        mBinding.recycler.setHorizontalSpacing(ResUtil.dp2px(16));
        mBinding.recycler.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.recycler.setAdapter(mAdapter = new CollectAdapter());
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(SiteViewModel.class);
        mViewModel.getGroupedSearch().observe(this, this::publishGroups);
    }

    private void publishGroups(List<Result> groups) {
        if (!ownsSearch(mSearchOwner) || groups == null || mPages == null || mAdapter.getItemCount() == 0 || mDeliveredGroups >= groups.size()) return;
        while (mDeliveredGroups < groups.size()) {
            Result group = groups.get(mDeliveredGroups++);
            if (group == null || group.getList().isEmpty()) continue;
            List<Vod> items = group.getList();
            Site site = items.get(0).getSite();
            if (!ownsSearchSite(mSearchOwner, site) || items.stream().anyMatch(item -> item.getSite() != site)) continue;
            mPages.appendAll(items);
            mPages.addSite(Collect.create(items), group.getPageCount());
        }
        mPages.notifyDataSetChanged();
    }

    private void saveKeyword() {
        String keyword = getKeyword();
        if (keyword == null || keyword.trim().isEmpty()) return;
        Setting.putKeyword(App.gson().toJson(TvSearchRecords.record(Setting.getKeyword(), keyword)));
    }

    private List<Site> searchableSites() {
        return VodConfig.get().getSites().stream().filter(Site::isSearchable).toList();
    }

    private void setSites() {
        mSearchProfile = VodConfig.get().getSelectedConfig();
        mSites = searchableSites();
        mSearchOwner = new Object();
    }

    private boolean currentCatalog() {
        if (mSearchOwner == null || mSearchProfile != VodConfig.get().getSelectedConfig() || mSites == null) return false;
        List<Site> current = searchableSites();
        if (current.size() != mSites.size()) return false;
        for (int i = 0; i < current.size(); i++) if (current.get(i) != mSites.get(i)) return false;
        return true;
    }

    public boolean ownsSearch(Object owner) {
        return owner != null && owner == mSearchOwner && currentCatalog() && !isFinishing() && !isDestroyed();
    }

    public boolean ownsSearchSite(Object owner, Site site) {
        if (!ownsSearch(owner) || site == null || VodConfig.get().getSite(site.getKey()) != site) return false;
        for (Site item : mSites) if (item == site) return true;
        return false;
    }

    private void restartIfNeeded() {
        if (!mRestartSearch && currentCatalog()) return;
        if (isFinishing() || isDestroyed() || mAdapter == null || getSupportFragmentManager().isStateSaved()) return;
        mRestartSearch = false;
        mViewModel.stopSearch();
        if (mRecordPendingKeyword) saveKeyword();
        mRecordPendingKeyword = false;
        mAdapter.clear();
        setSites();
        setPager();
        search();
    }

    @Override
    protected void onPostResume() {
        super.onPostResume();
        restartIfNeeded();
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onConfigEvent(ConfigEvent event) {
        if (!event.isVod() || isFinishing() || isDestroyed() || mAdapter == null
                || mViewModel == null || currentCatalog()) return;
        // The old cards are no longer choices for the selected catalog.
        mSearchOwner = null;
        mRestartSearch = true;
        mViewModel.stopSearch();
        App.removeCallbacks(mRunnable);
        App.removeCallbacks(mRefreshSearchOwner);
        App.post(mRefreshSearchOwner);
    }

    private void setPager() {
        App.removeCallbacks(mRunnable);
        if (mOldView != null) mOldView.setSelected(false);
        mOldView = null;
        mBinding.pager.setAdapter(null);
        FragmentManager manager = getSupportFragmentManager();
        FragmentTransaction discard = manager.beginTransaction();
        for (Fragment page : manager.getFragments()) {
            if (page instanceof CollectFragment && page.getId() == mBinding.pager.getId()) discard.remove(page);
        }
        if (!discard.isEmpty()) discard.commitNow();
        mBinding.pager.setAdapter(mPages = new PageAdapter(manager));
    }

    private void search() {
        mDeliveredGroups = 0;
        mBinding.result.setText(getString(R.string.collect_result, getKeyword()));
        if (!mSites.isEmpty()) {
            mAdapter.add(Collect.all());
            mPages.notifyDataSetChanged();
        }
        mViewModel.searchGrouped(mSites, getKeyword());
    }

    private void onChildSelected(@Nullable RecyclerView.ViewHolder child) {
        App.removeCallbacks(mRunnable);
        if (!ownsSearch(mSearchOwner)) return;
        if (mOldView != null) mOldView.setSelected(false);
        if ((mOldView = child != null ? child.itemView : null) == null) return;
        mOldView.setSelected(true);
        App.post(mRunnable, 100);
    }

    private final Runnable mRunnable = new Runnable() {
        @Override
        public void run() {
            if (!ownsSearch(mSearchOwner)) return;
            int position = mBinding.recycler.getSelectedPosition();
            if (position >= 0 && position < mAdapter.getItemCount()) mBinding.pager.setCurrentItem(position);
        }
    };

    @Override
    protected void onBackInvoked() {
        mSearchOwner = null;
        mViewModel.stopSearch();
        App.removeCallbacks(mRunnable);
        super.onBackInvoked();
    }

    @Override
    protected void onDestroy() {
        mSearchOwner = null;
        App.removeCallbacks(mRunnable);
        App.removeCallbacks(mRefreshSearchOwner);
        super.onDestroy();
    }

    class PageAdapter extends FragmentStatePagerAdapter {

        private CollectFragment all;
        private final Object owner = mSearchOwner;
        private final Map<Collect, Integer> firstPageCounts = new IdentityHashMap<>();

        public PageAdapter(@NonNull FragmentManager fm) {
            super(fm);
        }

        @NonNull
        @Override
        public Fragment getItem(int position) {
            Collect item = mAdapter.get(position);
            CollectFragment fragment = CollectFragment.newInstance(getKeyword(), item, firstPageCounts.getOrDefault(item, 0), owner);
            if (position == 0) all = fragment;
            return fragment;
        }

        void addSite(Collect item, int pageCount) {
            firstPageCounts.put(item, Math.max(0, pageCount));
            mAdapter.add(item);
        }

        void appendAll(List<Vod> items) {
            // The first page may not have a view yet. Keep its data independently of its rows.
            mAdapter.get(0).getList().addAll(items);
            if (all != null) all.addVideo(items);
        }

        @Override
        public int getCount() {
            return mAdapter.getItemCount();
        }

        @Override
        public void destroyItem(@NonNull ViewGroup container, int position, @NonNull Object object) {
        }

        @Nullable
        @Override
        public Parcelable saveState() {
            return null;
        }

        @Override
        public void restoreState(@Nullable Parcelable state, @Nullable ClassLoader loader) {
        }
    }
}
