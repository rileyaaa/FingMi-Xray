package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.util.AttributeSet;
import android.view.KeyEvent;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.FragmentActivity;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.leanback.widget.VerticalGridView;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.utils.KeyUtil;

import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.function.BooleanSupplier;

public class CustomVerticalGridView extends VerticalGridView {

    private List<View> views;
    @Nullable private BooleanSupplier categoryHeaderOwner;
    private boolean pressDown;
    private boolean pressUp;
    private boolean moveTop;

    public CustomVerticalGridView(@NonNull Context context) {
        this(context, null);
    }

    public CustomVerticalGridView(@NonNull Context context, @Nullable AttributeSet attrs) {
        this(context, attrs, 0);
    }

    public CustomVerticalGridView(@NonNull Context context, @Nullable AttributeSet attrs, int defStyle) {
        super(context, attrs, defStyle);
        setMoveTop(true);
    }

    @Override
    protected void initAttributes(@NonNull Context context, @Nullable AttributeSet attrs) {
        super.initAttributes(context, attrs);
        setOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable ViewHolder child, int position, int subposition) {
                if (categoryHeaderOwner != null) {
                    if (parent != CustomVerticalGridView.this || child == null || position != getSelectedPosition()
                            || !ownsCategoryHeaderSelection()) {
                        clearCategoryHeaderDirection();
                        return;
                    }
                    if (pressDown && position == 1) {
                        clearCategoryHeaderDirection();
                        hideHeader();
                    } else if (pressUp && position == 0) {
                        clearCategoryHeaderDirection();
                        showHeader();
                    }
                    return;
                }
                if (pressDown && position == 1) hideHeader();
                if (pressUp && position == 0) showHeader();
            }
        });
    }

    public void setHeader(FragmentActivity activity, int... layoutIds) {
        if (activity != null) views = Arrays.stream(layoutIds).mapToObj(id -> (View) activity.findViewById(id)).filter(Objects::nonNull).toList();
    }

    public void setCategoryHeaderOwner(BooleanSupplier owner) {
        categoryHeaderOwner = owner;
        clearCategoryHeaderDirection();
    }

    private boolean ownsCategoryHeaderSelection() {
        return isAttachedToWindow() && isShown() && hasFocus()
                && categoryHeaderOwner != null && categoryHeaderOwner.getAsBoolean();
    }

    public void clearCategoryHeaderDirection() {
        if (categoryHeaderOwner == null) return;
        pressUp = false;
        pressDown = false;
    }

    public void setMoveTop(boolean moveTop) {
        this.moveTop = moveTop;
    }

    public void hideHeader() {
        if (views != null) for (View view : views) view.setVisibility(View.GONE);
    }

    public void showHeader() {
        if (views != null) for (View view : views) view.setVisibility(View.VISIBLE);
    }

    public boolean isHeaderVisible() {
        View header = categoryHeader();
        return header != null && header.getVisibility() == View.VISIBLE;
    }

    @Nullable
    private View categoryHeader() {
        if (views != null) for (View view : views) if (view.getId() == R.id.recycler) return view;
        return null;
    }

    @Override
    public boolean dispatchKeyEvent(@NonNull KeyEvent event) {
        if (!KeyUtil.isActionDown(event)) return super.dispatchKeyEvent(event);
        if (KeyUtil.isBackKey(event)) return moveTop && moveToTopForBack();
        if (categoryHeaderOwner != null && !ownsCategoryHeaderSelection()) {
            clearCategoryHeaderDirection();
        } else {
            pressUp = KeyUtil.isUpKey(event);
            pressDown = KeyUtil.isDownKey(event);
        }
        return super.dispatchKeyEvent(event);
    }

    public boolean moveToTop() {
        return moveToTop(false);
    }

    public boolean moveToTopForBack() {
        return moveToTop(true);
    }

    private boolean moveToTop(boolean fromBack) {
        clearCategoryHeaderDirection();
        if (views == null || views.isEmpty() || getAdapter() == null || getAdapter().getItemCount() == 0) return false;
        int position = getSelectedPosition();
        View header = categoryHeader();
        // Before Leanback selects a content row, an already-visible header is at the top too.
        boolean atStart = position == 0 || (fromBack && position == RecyclerView.NO_POSITION);
        if (atStart && (!fromBack || header == null || header.getVisibility() == View.VISIBLE)) return false;
        if (fromBack) {
            // A pending selection from the previous direction key no longer owns the header.
            pressUp = false;
            pressDown = false;
        } else if (header != null) {
            // Keep the pager's existing reset behavior; it isn't a user's Back action.
            header.requestFocus();
        }
        if (position != 0) scrollToPosition(0);
        showHeader();
        if (fromBack && header != null) header.requestFocus();
        return true;
    }
}
