package com.fongmi.android.tv.ui.fragment;

import android.app.Activity;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.leanback.widget.ArrayObjectAdapter;
import androidx.leanback.widget.ItemBridgeAdapter;
import androidx.leanback.widget.ListRow;
import androidx.lifecycle.ViewModelProvider;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Collect;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.FragmentTypeBinding;
import com.fongmi.android.tv.model.SiteViewModel;
import com.fongmi.android.tv.ui.activity.VideoActivity;
import com.fongmi.android.tv.ui.activity.CollectActivity;
import com.fongmi.android.tv.ui.activity.VodActivity;
import com.fongmi.android.tv.ui.activity.WebActivity;
import com.fongmi.android.tv.ui.base.BaseFragment;
import com.fongmi.android.tv.ui.custom.CustomRowPresenter;
import com.fongmi.android.tv.ui.custom.CustomScroller;
import com.fongmi.android.tv.ui.custom.CustomSelector;
import com.fongmi.android.tv.ui.custom.CustomVerticalGridView;
import com.fongmi.android.tv.ui.presenter.VodPresenter;
import com.fongmi.android.tv.utils.ResUtil;
import com.google.common.collect.Lists;

import java.util.ArrayList;
import java.util.List;

public class CollectFragment extends BaseFragment implements CustomScroller.Callback, VodPresenter.OnClickListener {

    private static final String FIRST_PAGE_COUNT = "first_page_count";

    private FragmentTypeBinding mBinding;
    private ArrayObjectAdapter mAdapter;
    private ArrayObjectAdapter mLast;
    private CustomScroller mScroller;
    private SiteViewModel mViewModel;
    private Collect mCollect;
    private Object mSearchOwner;
    private boolean mAwaitingAction;
    private String mKeyword;
    private int mKnownPageCount;

    public static CollectFragment newInstance(String keyword, Collect collect, int firstPageCount, Object owner) {
        Bundle args = new Bundle();
        args.putString("keyword", keyword);
        args.putInt(FIRST_PAGE_COUNT, firstPageCount);
        CollectFragment fragment = new CollectFragment().setCollect(collect);
        fragment.mSearchOwner = owner;
        fragment.setArguments(args);
        return fragment;
    }

    private String getKeyword() {
        return mKeyword = mKeyword == null ? getArguments().getString("keyword") : mKeyword;
    }

    private CollectFragment setCollect(Collect collect) {
        this.mCollect = collect;
        return this;
    }

    private boolean ownsSearch() {
        return getActivity() instanceof CollectActivity activity && activity.ownsSearch(mSearchOwner);
    }

    private boolean ownsChoice(Vod item) {
        if (item == null || !ownsSearch() || getView() == null || !getUserVisibleHint() || mAdapter == null
                || !(getActivity() instanceof CollectActivity activity) || !activity.hasWindowFocus()
                || !activity.ownsSearchSite(mSearchOwner, item.getSite())) return false;
        for (int i = 0; i < mAdapter.size(); i++) {
            if (!(mAdapter.get(i) instanceof ListRow row)) continue;
            for (int j = 0; j < row.getAdapter().size(); j++) if (row.getAdapter().get(j) == item) return true;
        }
        return false;
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return mBinding = FragmentTypeBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        setRecyclerView();
        setViewModel();
        addVideo(mCollect);
    }

    private void setRecyclerView() {
        mLast = null;
        CustomSelector selector = new CustomSelector();
        selector.addPresenter(ListRow.class, new CustomRowPresenter(16), VodPresenter.class);
        mBinding.recycler.setAdapter(new ItemBridgeAdapter(mAdapter = new ArrayObjectAdapter(selector)));
        mBinding.recycler.addOnScrollListener(mScroller = new CustomScroller(this));
        mBinding.recycler.setHeader(getActivity(), R.id.result, R.id.recycler);
        mBinding.recycler.setVerticalSpacing(ResUtil.dp2px(16));
        Bundle args = getArguments();
        mKnownPageCount = args == null ? 0 : args.getInt(FIRST_PAGE_COUNT);
        mScroller.setEnable(mKnownPageCount);
        CustomVerticalGridView recycler = mBinding.recycler;
        recycler.setOnKeyInterceptListener(event -> {
            checkNextPage(recycler, event);
            return false; // Leave focus navigation to Leanback.
        });
    }

    private void checkNextPage(CustomVerticalGridView recycler, KeyEvent event) {
        if (event.getKeyCode() != KeyEvent.KEYCODE_DPAD_DOWN || event.getAction() != KeyEvent.ACTION_DOWN
                || event.getRepeatCount() != 0 || event.isCanceled() || !event.hasNoModifiers()) return;
        Activity activity = getActivity();
        if (!ownsSearch() || recycler != mBinding.recycler || getView() == null || !getUserVisibleHint()
                || activity == null || activity.isFinishing() || activity.isDestroyed()
                || !recycler.isShown() || !recycler.hasWindowFocus()) return;
        View focused = recycler.findFocus();
        RecyclerView.ViewHolder row = focused == null ? null : recycler.findContainingViewHolder(focused);
        if (row == null) return;
        int position = row.getBindingAdapterPosition();
        // A short last row may never scroll, so the usual idle callback cannot request the next page.
        if (position >= 0 && position == mAdapter.size() - 1
                && recycler.findViewHolderForAdapterPosition(position) == row) mScroller.checkMore();
    }

    private void setViewModel() {
        mViewModel = new ViewModelProvider(this).get(SiteViewModel.class);
        mViewModel.clearCategoryContent();
        mAwaitingAction = false;
        mViewModel.getAction().observe(getViewLifecycleOwner(), result -> {
            if (!mAwaitingAction || result == null) return;
            mAwaitingAction = false;
            if (ownsSearch() && getView() != null && getUserVisibleHint() && requireActivity().hasWindowFocus())
                WebActivity.handleAction(requireActivity(), result);
        });
        mViewModel.getResult().observe(getViewLifecycleOwner(), result -> {
            if (result == null || !ownsSearch() || getView() == null
                    || !(getActivity() instanceof CollectActivity activity) || mCollect == null
                    || !activity.ownsSearchSite(mSearchOwner, mCollect.getSite())
                    || result.getList().stream().anyMatch(item -> item.getSite() != mCollect.getSite())) return;
            if (!mScroller.isLoading()) return;
            // Search providers use the same unknown page-count convention
            // as categories. A negative count must not disable manual retry.
            mScroller.endCategoryPage(result);
            if (!result.hasMsg() && !result.getList().isEmpty()) {
                int declared = result.getPageCount();
                if (declared > 0) mKnownPageCount = declared;
                // Providers may only include the count on the first page.
                else mScroller.setEnable(mKnownPageCount);
            }
            addVideo(result.getList());
        });
    }

    private boolean checkLastSize(List<Vod> items) {
        if (mLast == null || items.isEmpty()) return false;
        int size = Product.getColumn() - mLast.size();
        if (size == 0) return false;
        size = Math.min(size, items.size());
        mLast.addAll(mLast.size(), items.subList(0, size));
        addVideo(items.subList(size, items.size()));
        return true;
    }

    private void addVideo(Collect collect) {
        if (collect != null) addVideo(collect.getList());
    }

    public void addVideo(List<Vod> items) {
        if (!ownsSearch() || getView() == null || mAdapter == null || getActivity() == null || getActivity().isFinishing() || checkLastSize(items)) return;
        List<ListRow> rows = new ArrayList<>();
        VodPresenter presenter = new VodPresenter(this);
        for (List<Vod> part : Lists.partition(items, Product.getColumn())) rows.add(createVideoRow(part, presenter));
        mAdapter.addAll(mAdapter.size(), rows);
    }

    private ListRow createVideoRow(List<Vod> items, VodPresenter presenter) {
        mLast = new ArrayObjectAdapter(presenter);
        mLast.addAll(0, items);
        return new ListRow(mLast);
    }

    @Override
    public void onItemClick(Vod item) {
        if (!ownsChoice(item)) return;
        mAwaitingAction = item.isAction();
        if (mAwaitingAction) {
            mViewModel.action(item.getSiteKey(), item.getAction());
            return;
        }
        requireActivity().setResult(Activity.RESULT_OK);
        if (item.isFolder()) VodActivity.start(requireActivity(), item.getSiteKey(), Result.folder(item));
        else VideoActivity.collect(requireActivity(), item.getSiteKey(), item);
    }

    @Override
    public boolean onLongClick(Vod item) {
        return false;
    }

    @Override
    public boolean onLoadMore(String page) {
        // Collect.all() has a synthetic Site. Only the exact configured Site may page,
        // including a provider whose own key happens to be "all".
        if (!ownsSearch() || getView() == null || !getUserVisibleHint() || mCollect == null
                || !(getActivity() instanceof CollectActivity activity)
                || !activity.ownsSearchSite(mSearchOwner, mCollect.getSite())) return false;
        mViewModel.searchContent(mCollect.getSite(), getKeyword(), false, page);
        return true;
    }

    @Override
    public void onPause() {
        // A retained LiveData reply must not open a page after leaving search.
        mAwaitingAction = false;
        super.onPause();
    }

    @Override
    public void onDestroyView() {
        mAwaitingAction = false;
        if (mViewModel != null) mViewModel.clearCategoryContent();
        super.onDestroyView();
    }

    @Override
    public void setUserVisibleHint(boolean isVisibleToUser) {
        if (!isVisibleToUser) mAwaitingAction = false;
        super.setUserVisibleHint(isVisibleToUser);
        if (mBinding != null && !isVisibleToUser) mBinding.recycler.moveToTop();
    }
}
