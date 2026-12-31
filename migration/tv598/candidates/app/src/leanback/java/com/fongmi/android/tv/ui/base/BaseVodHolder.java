package com.fongmi.android.tv.ui.base;

import android.view.View;

import androidx.leanback.widget.Presenter;

import com.fongmi.android.tv.bean.Vod;

public abstract class BaseVodHolder extends Presenter.ViewHolder {

    private Vod boundItem;

    public BaseVodHolder(View view) {
        super(view);
    }

    public final void bindItem(Vod item) {
        if (boundItem != item) {
            // A confirmation belongs to the item visible when the button was pressed.
            clearPendingInput();
            boundItem = item;
        }
        initView(item);
    }

    public final void recycleItem() {
        boundItem = null;
        clearPendingInput();
        view.setOnClickListener(null);
        view.setOnLongClickListener(null);
        unbind();
    }

    private void clearPendingInput() {
        view.cancelPendingInputEvents();
        view.setPressed(false);
    }

    public abstract void initView(Vod item);

    public abstract void unbind();
}
