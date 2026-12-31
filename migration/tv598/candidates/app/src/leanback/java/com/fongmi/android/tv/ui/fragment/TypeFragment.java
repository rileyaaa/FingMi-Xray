package com.fongmi.android.tv.ui.fragment;

import android.annotation.SuppressLint;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.leanback.widget.ArrayObjectAdapter;
import androidx.leanback.widget.FocusHighlight;
import androidx.leanback.widget.HorizontalGridView;
import androidx.leanback.widget.ItemBridgeAdapter;
import androidx.leanback.widget.ListRow;
import androidx.lifecycle.ViewModelProvider;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Filter;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Style;
import com.fongmi.android.tv.bean.Value;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.FragmentTypeBinding;
import com.fongmi.android.tv.model.SiteViewModel;
import com.fongmi.android.tv.ui.activity.CollectActivity;
import com.fongmi.android.tv.ui.activity.VideoActivity;
import com.fongmi.android.tv.ui.base.BaseFragment;
import com.fongmi.android.tv.ui.custom.CustomRowPresenter;
import com.fongmi.android.tv.ui.custom.CustomScroller;
import com.fongmi.android.tv.ui.custom.CustomSelector;
import com.fongmi.android.tv.ui.presenter.FilterPresenter;
import com.fongmi.android.tv.ui.presenter.VodPresenter;
import com.fongmi.android.tv.utils.ResUtil;
import com.google.common.collect.Lists;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;

public class TypeFragment extends BaseFragment implements CustomScroller.Callback, VodPresenter.OnClickListener, SwipeRefreshLayout.OnRefreshListener {

    private HashMap<String, String> mExtends;
    private FragmentTypeBinding mBinding;
    private ArrayObjectAdapter mAdapter;
    private ArrayObjectAdapter mLast;
    private VodPresenter mVodPresenter;
    private CustomScroller mScroller;
    private SiteViewModel mViewModel;
    private List<Filter> mFilters;
    private boolean headerVisible;
    private boolean filterVisible;
    private int filterRevision;

    public static TypeFragment newInstance(String key, String typeId, Style style, HashMap<String, String> extend, boolean folder) {
        Bundle args = new Bundle();
        args.putString("key", key);
        args.putString("typeId", typeId);
        args.putBoolean("folder", folder);
        args.putParcelable("style", style);
        args.putSerializable("extend", extend);
        TypeFragment fragment = new TypeFragment();
        fragment.setArguments(args);
        return fragment;
    }

    private String getKey() {
        return getArguments().getString("key");
    }

    String getTypeId() {
        return getArguments().getString("typeId");
    }

    private boolean isFolder() {
        return getArguments().getBoolean("folder");
    }

    private Style getStyle() {
        return isFolder() ? Style.list() : getSite().getStyle(getArguments().getParcelable("style"));
    }

    private HashMap<String, String> getExtend() {
        return (HashMap<String, String>) getArguments().getSerializable("extend");
    }

    private List<Filter> getFilter() {
        return getParent().getCategoryFilters(getTypeId()).stream().map(Filter::copy).toList();
    }

    private Site getSite() {
        return VodConfig.get().getSite(getKey());
    }

    private FolderFragment getParent() {
        return ((FolderFragment) getParentFragment());
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return mBinding = FragmentTypeBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        mScroller = new CustomScroller(this);
        mExtends = getExtend();
        mFilters = getFilter();
        setRecyclerView();
        setViewModel();
        setFilters();
        filterVisible = false;
        getVideo();
        toggleFilter(getParent().isFilterVisible());
    }

    @Override
    protected void initEvent() {
        mBinding.swipeLayout.setOnRefreshListener(this);
        mBinding.recycler.addOnScrollListener(mScroller);
    }

    @SuppressLint("RestrictedApi")
    private void setRecyclerView() {
        CustomSelector selector = new CustomSelector();
        selector.addPresenter(Vod.class, new VodPresenter(this, Style.list()));
        selector.addPresenter(ListRow.class, new CustomRowPresenter(16), VodPresenter.class);
        selector.addPresenter(ListRow.class, new CustomRowPresenter(8, FocusHighlight.ZOOM_FACTOR_NONE, HorizontalGridView.FOCUS_SCROLL_ALIGNED), FilterPresenter.class);
        mBinding.recycler.setAdapter(new ItemBridgeAdapter(mAdapter = new ArrayObjectAdapter(selector)));
        mBinding.recycler.setHeader(getActivity(), R.id.recycler);
        mBinding.recycler.setCategoryHeaderOwner(this::ownsCategoryItem);
        // The activity closes filters before an explicit Back returns to the category header.
        mBinding.recycler.setMoveTop(false);
        mBinding.recycler.setVerticalSpacing(ResUtil.dp2px(16));
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(SiteViewModel.class);
        mViewModel.clearCategoryContent();
        mViewModel.getResult().observe(getViewLifecycleOwner(), result -> {
            if (result != null) setAdapter(result);
        });
    }

    private void setFilters() {
        // The request map has one value per key, even if a provider supplies
        // more than one display row for that key. Restore its first matching option.
        var restored = new HashSet<String>();
        for (Filter filter : mFilters) {
            String key = filter.getKey();
            Value wanted = mExtends.containsKey(key) ? Value.create(mExtends.get(key)) : null;
            for (Value value : filter.getValue()) {
                boolean selected = wanted != null && !restored.contains(key) && value.equals(wanted);
                value.setSelected(selected);
                if (selected) restored.add(key);
            }
        }
    }

    private void setClick(ArrayObjectAdapter adapter, String key, Value item) {
        List<ArrayObjectAdapter> affected = new ArrayList<>();
        boolean current = false;
        // showFilter inserts these rows in mFilters order before all media cards.
        for (int i = 0; i < mFilters.size() && i < mAdapter.size(); i++) {
            if (!Objects.equals(key, mFilters.get(i).getKey()) || !(mAdapter.get(i) instanceof ListRow row)
                    || !(row.getAdapter() instanceof ArrayObjectAdapter child)) continue;
            affected.add(child);
            if (child == adapter) current = true;
        }
        if (!current) return;
        boolean present = false;
        for (int i = 0; i < adapter.size(); i++) {
            if (adapter.get(i) == item) {
                present = true;
                break;
            }
        }
        if (!present) return;
        // Same-value aliases and multiple rows of the same query key are
        // one choice. Keep exactly the actual clicked option, or clear the key.
        boolean selected = !item.isSelected();
        for (Filter filter : mFilters) {
            if (!Objects.equals(key, filter.getKey())) continue;
            for (Value value : filter.getValue()) value.setSelected(selected && value == item);
        }
        if (selected) mExtends.put(key, item.getV());
        else mExtends.remove(key);
        for (ArrayObjectAdapter child : affected) child.notifyArrayItemRangeChanged(0, child.size());
        onRefresh();
    }

    private void getVideo() {
        mScroller.beginFirstPage();
        mLast = null;
        checkFilter();
        getVideo(getTypeId(), "1");
    }

    private void getVideo(String typeId, String page) {
        if (getParent().hasCurrentCategoryProfile()) mViewModel.categoryContent(getKey(), typeId, page, true, mExtends);
        else setAdapter(Result.empty());
    }

    private void setAdapter(Result result) {
        boolean first = mScroller.first();
        boolean flag = mExtends.isEmpty();
        int size = result.getList().size();
        mBinding.progressLayout.showContent(first && flag && !filterVisible, size);
        mBinding.swipeLayout.setRefreshing(false);
        mScroller.endCategoryPage(result);
        if (size > 0) addVideo(result);
    }

    private void addVideo(Result result) {
        Style style = result.getStyle(getStyle());
        if (style.isList()) {
            // A list page breaks the run of grid rows: later pages must append after it.
            mLast = null;
            mAdapter.addAll(mAdapter.size(), result.getList());
        } else addGrid(result.getList(), style);
        checkMore();
    }

    private void checkMore() {
        if (mScroller.isDisable() || mAdapter.size() >= 5) return;
        mScroller.checkMore();
    }

    private boolean checkLastSize(List<Vod> items, Style style) {
        if (mLast == null || items.isEmpty()) return false;
        int size = Product.getColumn(style) - mLast.size();
        if (size == 0) return false;
        size = Math.min(size, items.size());
        mLast.addAll(mLast.size(), items.subList(0, size));
        addGrid(items.subList(size, items.size()), style);
        return true;
    }

    private void addGrid(List<Vod> items, Style style) {
        if (mVodPresenter == null || !mVodPresenter.matches(style)) {
            mVodPresenter = new VodPresenter(this, style);
            mLast = null;
        }
        if (checkLastSize(items, style)) return;
        List<ListRow> rows = new ArrayList<>();
        for (List<Vod> part : Lists.partition(items, Product.getColumn(style))) rows.add(createVideoRow(part));
        mAdapter.addAll(mAdapter.size(), rows);
    }

    private ListRow createVideoRow(List<Vod> items) {
        mLast = new ArrayObjectAdapter(mVodPresenter);
        mLast.addAll(0, items);
        return new ListRow(mLast);
    }

    private ListRow getRow(Filter filter, FragmentTypeBinding binding, int revision) {
        FilterPresenter presenter = new FilterPresenter(filter.getKey());
        ArrayObjectAdapter adapter = new ArrayObjectAdapter(presenter);
        presenter.setOnClickListener((key, item) -> {
            // Leanback may still dispatch a click from a removed filter row.
            if (isCurrentFilterView(binding, revision)) setClick(adapter, key, item);
        });
        adapter.setItems(filter.getValue(), null);
        return new ListRow(adapter);
    }

    private void showFilter() {
        FragmentTypeBinding binding = mBinding;
        int revision = filterRevision;
        List<ListRow> rows = new ArrayList<>();
        for (Filter filter : mFilters) rows.add(getRow(filter, binding, revision));
        binding.recycler.postDelayed(() -> {
            if (isCurrentFilterView(binding, revision)) binding.recycler.scrollToPosition(0);
        }, 48);
        mAdapter.addAll(0, rows);
        // An empty category can still provide selectable filters.
        if (binding.progressLayout.isEmpty()) binding.progressLayout.showContent();
    }

    private boolean isCurrentFilterView(FragmentTypeBinding binding, int revision) {
        return revision == filterRevision && filterVisible && getView() == binding.getRoot()
                && !isHidden() && getUserVisibleHint();
    }

    private void hideFilter() {
        boolean hadFocus = mBinding.recycler.hasFocus();
        mAdapter.removeItems(0, mFilters.size());
        if (mAdapter.size() != 0) return;
        if (hadFocus && getView() == mBinding.getRoot() && !isHidden() && getUserVisibleHint()) {
            // Closing the last rows must not leave focus in a now-empty grid.
            mBinding.recycler.showHeader();
            var activity = getActivity();
            View header = activity == null ? null : activity.findViewById(R.id.recycler);
            if (header != null) header.requestFocus();
        }
        if (mExtends.isEmpty() && !mScroller.isLoading()) mBinding.progressLayout.showEmpty();
    }

    private boolean hasCategoryView() {
        return getView() != null && mBinding.recycler.getAdapter() != null;
    }

    public void toggleFilter(boolean visible) {
        if (!hasCategoryView() || mFilters.isEmpty() || filterVisible == visible) return;
        this.filterVisible = visible;
        filterRevision++;
        if (visible) showFilter();
        else hideFilter();
    }

    private void checkFilter() {
        int adapterSize = mAdapter.size();
        int filterSize = filterVisible ? mFilters.size() : 0;
        if (adapterSize > filterSize) mAdapter.removeItems(filterSize, mAdapter.size() - filterSize);
        if (adapterSize == 0) mBinding.progressLayout.showProgress();
        else mBinding.swipeLayout.setRefreshing(true);
    }

    public void onRefresh() {
        if (hasCategoryView()) getVideo();
    }

    public boolean moveToTop() {
        return mBinding != null && mBinding.recycler.moveToTopForBack();
    }

    private boolean ownsCategoryItem() {
        FolderFragment parent = getParent();
        return parent != null && mBinding != null && hasCategoryView() && parent.ownsCategoryItem(this);
    }

    @Override
    public void onItemClick(Vod item) {
        if (!ownsCategoryItem()) return;
        if (item.isAction()) {
            new ViewModelProvider(requireActivity()).get(SiteViewModel.class).action(getKey(), item.getAction());
        } else if (item.isFolder()) {
            FolderFragment parent = getParent();
            if (parent != null && mBinding != null && hasCategoryView() && parent.openFolder(this, item.getId(), mExtends))
                headerVisible = mBinding != null && mBinding.recycler.isHeaderVisible();
        } else {
            if (getSite().isIndex()) CollectActivity.start(requireActivity(), item.getName());
            else VideoActivity.start(requireActivity(), getKey(), item, isFolder() ? item.getName() : null);
        }
    }

    @Override
    public boolean onLongClick(Vod item) {
        if (!ownsCategoryItem() || item.isAction() || item.isFolder()) return false;
        CollectActivity.start(requireActivity(), item.getName());
        return true;
    }

    @Override
    public boolean onLoadMore(String page) {
        getVideo(getTypeId(), page);
        return true;
    }

    @Override
    public void onHiddenChanged(boolean hidden) {
        super.onHiddenChanged(hidden);
        if (getView() == null) return;
        mBinding.recycler.clearCategoryHeaderDirection();
        if (hidden) {
            mBinding.recycler.showHeader();
        } else {
            toggleFilter(getParent().isFilterVisible());
            if (headerVisible) mBinding.recycler.showHeader();
            else mBinding.recycler.hideHeader();
            mBinding.recycler.requestFocus();
        }
    }

    @Override
    public void setUserVisibleHint(boolean isVisibleToUser) {
        super.setUserVisibleHint(isVisibleToUser);
        if (mBinding != null) mBinding.recycler.moveToTop();
    }
}
