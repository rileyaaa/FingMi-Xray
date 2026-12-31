package com.fongmi.android.tv.ui.custom;

import android.view.View;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Result;

public class CustomScroller extends RecyclerView.OnScrollListener {

    private final Callback callback;
    private boolean loading;
    private boolean awaitingFirstPage;
    private boolean enable;
    private int page;

    public CustomScroller(Callback callback) {
        this.callback = callback;
        this.enable = true;
        this.page = 1;
    }

    @Override
    public void onScrollStateChanged(@NonNull RecyclerView view, int newState) {
        if (newState != RecyclerView.SCROLL_STATE_IDLE || !isBottom(view)) return;
        loadMore();
    }

    private boolean isBottom(RecyclerView view) {
        if (view == null || view.getLayoutManager() == null || view.getLayoutManager().getItemCount() == 0) return false;
        View lastChild = view.getLayoutManager().getChildAt(view.getLayoutManager().getChildCount() - 1);
        return lastChild != null && view.getLayoutManager().getPosition(lastChild) == view.getLayoutManager().getItemCount() - 1;
    }

    public void checkMore() {
        loadMore();
    }

    public void checkMore(RecyclerView view) {
        if (isBottom(view)) loadMore();
    }

    private void loadMore() {
        if (isDisable() || isLoading() || callback == null) return;
        // A category whose provider disappeared can complete inside the callback.
        int previousPage = page;
        page++;
        setLoading(true);
        if (!callback.onLoadMore(String.valueOf(page))) {
            page = previousPage;
            setLoading(false);
        }
    }

    public void reset() {
        awaitingFirstPage = false;
        loading = false;
        enable = true;
        page = 1;
    }

    public void beginFirstPage() {
        reset();
        awaitingFirstPage = true;
        loading = true;
    }

    public boolean first() {
        return page == 1;
    }

    public boolean isLoading() {
        return loading;
    }

    private void setLoading(boolean loading) {
        this.loading = loading;
    }

    public boolean isDisable() {
        return !enable;
    }

    public void setEnable(int pageCount) {
        this.enable = page < pageCount || pageCount == 0;
    }

    public void endLoading(Result result) {
        endLoading(result, false);
    }

    public void endCategoryPage(Result result) {
        endLoading(result, true);
    }

    private void endLoading(Result result, boolean category) {
        if (!isLoading()) return;
        if (awaitingFirstPage) {
            awaitingFirstPage = false;
            if (result.getList().isEmpty()) {
                endLoading(false);
                return;
            }
        }
        int pageCount = result.getPageCount();
        // A negative category page count is not a finite last page.
        if (category && pageCount < 0) pageCount = 0;
        if (result.getList().isEmpty()) {
            // A provider can declare this the last page even when it returns no rows.
            // An unclassified empty response can also be a transport failure, so keep it retryable.
            boolean failed = result.hasMsg();
            if (!failed && pageCount > 0 && page >= pageCount) {
                endLoading(false);
                return;
            }
            page--;
            if (failed) {
                // A failed response cannot shorten the advertised catalog.
                endLoading(true);
                return;
            }
        }
        setEnable(pageCount);
        setLoading(false);
    }

    public void endLoading(boolean hasMore) {
        enable = hasMore;
        setLoading(false);
    }

    public interface Callback {
        boolean onLoadMore(String page);
    }
}
