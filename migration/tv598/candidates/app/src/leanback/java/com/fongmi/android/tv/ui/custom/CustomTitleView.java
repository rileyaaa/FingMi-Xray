package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.graphics.Rect;
import android.util.AttributeSet;
import android.view.KeyEvent;
import android.view.animation.Animation;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.impl.SiteListener;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.google.android.material.textview.MaterialTextView;

import java.util.List;
import java.util.function.BooleanSupplier;

public class CustomTitleView extends MaterialTextView {

    private Listener listener;
    private Animation flicker;
    private boolean coolDown;

    private Site getHome() {
        return VodConfig.get().getHome();
    }

    public CustomTitleView(@NonNull Context context) {
        super(context);
    }

    public CustomTitleView(@NonNull Context context, @Nullable AttributeSet attrs) {
        super(context, attrs);
        flicker = ResUtil.getAnim(R.anim.flicker);
    }

    public void setListener(Listener listener) {
        this.listener = listener;
        setOnClickListener(v -> listener.showDialog());
    }

    private boolean hasEvent(KeyEvent event) {
        return !getHome().isEmpty() && (KeyUtil.isLeftKey(event) || KeyUtil.isRightKey(event) || isRefreshPress(event));
    }

    private boolean isRefreshPress(KeyEvent event) {
        // A held Up can keep repeating after the cooldown, but is still one press.
        return !coolDown && KeyUtil.isUpKey(event) && KeyUtil.isActionDown(event)
                && event.getRepeatCount() == 0 && !event.isCanceled() && event.hasNoModifiers();
    }

    @Override
    protected void onFocusChanged(boolean focused, int direction, Rect previouslyFocusedRect) {
        super.onFocusChanged(focused, direction, previouslyFocusedRect);
        if (focused) startAnimation(flicker);
        else clearAnimation();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (!hasEvent(event)) return super.dispatchKeyEvent(event);
        onKeyDown(event);
        return true;
    }

    private void onKeyDown(KeyEvent event) {
        if (KeyUtil.isActionDown(event) && KeyUtil.isUpKey(event)) refresh();
        else if (KeyUtil.isActionDown(event) && KeyUtil.isLeftKey(event)) changeSite(-1);
        else if (KeyUtil.isActionDown(event) && KeyUtil.isRightKey(event)) changeSite(1);
    }

    private void refresh() {
        App.post(() -> coolDown = false, 3000);
        listener.onRefresh();
        coolDown = true;
    }

    private void changeSite(int direction) {
        VodConfig source = VodConfig.get();
        BooleanSupplier load = source.currentLoad(source.getSelectedConfig());
        if (!source.hasCompletedAsyncLoad()) return;
        Site home = source.getHome();
        if (home.isEmpty()) return;
        List<Site> sites = source.getSites();
        int position = sites.indexOf(home);
        if (position < 0 && direction < 0) position = 0;
        // Keep the current position even if the configured home is hidden.
        for (int remaining = sites.size(); remaining > 0; remaining--) {
            position = Math.floorMod(position + direction, sites.size());
            Site next = sites.get(position);
            if (next.isHide() || next.isEmpty() || next.equals(home)) continue;
            if (load.getAsBoolean() && source.hasCompletedAsyncLoad()
                    && source.getSites() == sites && source.getHome() == home) listener.setSite(next);
            return;
        }
    }

    public interface Listener extends SiteListener {

        void showDialog();

        void onRefresh();
    }
}
