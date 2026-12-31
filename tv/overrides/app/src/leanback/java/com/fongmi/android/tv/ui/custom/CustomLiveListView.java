package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.util.AttributeSet;
import android.view.KeyEvent;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.leanback.widget.VerticalGridView;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.utils.KeyUtil;

public class CustomLiveListView extends VerticalGridView {

    private Callback listener;

    public CustomLiveListView(@NonNull Context context) {
        super(context);
    }

    public CustomLiveListView(@NonNull Context context, @Nullable AttributeSet attrs) {
        super(context, attrs);
    }

    public CustomLiveListView(@NonNull Context context, @Nullable AttributeSet attrs, int defStyle) {
        super(context, attrs, defStyle);
    }

    public void setListener(Callback listener) {
        this.listener = listener;
    }

    private boolean moveSelection(KeyEvent event) {
        int step = KeyUtil.isDownKey(event) ? 1 : KeyUtil.isUpKey(event) ? -1 : 0;
        RecyclerView.Adapter<?> adapter = getAdapter();
        if (step == 0 || adapter == null) return false;
        int count = adapter.getItemCount();
        int position = getSelectedPosition();
        if (position < 0 || position >= count) return false;
        int next = position + step;
        if (next < 0) next = count - 1;
        else if (next >= count) next = 0;
        // Android handles a normal D-pad step, but does not map channel/page/media keys to focus moves.
        else if (event.getKeyCode() == KeyEvent.KEYCODE_DPAD_UP || event.getKeyCode() == KeyEvent.KEYCODE_DPAD_DOWN) return false;
        setSelectedPosition(next);
        return true;
    }

    @Override
    public boolean dispatchKeyEvent(@NonNull KeyEvent event) {
        if (!isShown() || !KeyUtil.isActionDown(event)) return super.dispatchKeyEvent(event);
        if (listener != null) listener.setUITimer();
        if (hasFocus() && event.hasNoModifiers() && !event.isCanceled() && moveSelection(event)) return true;
        return super.dispatchKeyEvent(event);
    }

    public interface Callback {

        void setUITimer();
    }
}
