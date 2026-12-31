package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;

import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ActivitySettingDanmakuBinding;
import com.fongmi.android.tv.impl.DanmakuListener;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.dialog.DanmakuApiDialog;

public class SettingDanmakuActivity extends BaseActivity implements DanmakuListener {

    private ActivitySettingDanmakuBinding mBinding;
    private boolean resumed;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SettingDanmakuActivity.class));
    }

    private String getApiStatus() {
        return getString(TextUtils.isEmpty(DanmakuSetting.getEffectiveApiUrl()) ? R.string.none : R.string.yes);
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySettingDanmakuBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mBinding.danmakuLoad.requestFocus();
        refresh();
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (mBinding != null) refresh();
    }

    @Override
    protected void onPause() {
        resumed = false;
        retireRowInput();
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) retireRowInput();
    }

    private boolean liveSettings() {
        return mBinding != null && resumed && !isFinishing() && !isDestroyed();
    }

    private boolean ownsRow(View event, View row) {
        return liveSettings() && hasWindowFocus() && event == row && row.isAttachedToWindow()
                && row.isShown() && row.isEnabled();
    }

    private void retireInput(View row) {
        row.cancelPendingInputEvents();
        row.setPressed(false);
    }

    private void retireRowInput() {
        if (mBinding == null) return;
        retireInput(mBinding.danmakuLoad);
        retireInput(mBinding.danmakuApi);
        retireInput(mBinding.danmakuAuto);
        retireInput(mBinding.danmakuSpider);
    }

    private void showRow(View row, boolean visible) {
        int visibility = visible ? View.VISIBLE : View.GONE;
        // A normal queued confirmation must not survive the row disappearing
        // and reappearing after a different provider or master switch state.
        if (row.getVisibility() != visibility || !visible) retireInput(row);
        row.setVisibility(visibility);
    }

    private void refresh() {
        mBinding.danmakuApiText.setText(getApiStatus());
        mBinding.danmakuAutoText.setText(Setting.getSwitch(DanmakuSetting.isAuto()));
        mBinding.danmakuLoadText.setText(Setting.getSwitch(DanmakuSetting.isLoad()));
        mBinding.danmakuSpiderText.setText(Setting.getSwitch(DanmakuSetting.isSpiderFirst()));
        updateApiVisibility();
    }

    @Override
    protected void initEvent() {
        mBinding.danmakuApi.setOnClickListener(this::onDanmakuApi);
        mBinding.danmakuAuto.setOnClickListener(this::setDanmakuAuto);
        mBinding.danmakuLoad.setOnClickListener(this::setDanmakuLoad);
        mBinding.danmakuSpider.setOnClickListener(this::setDanmakuSpider);
    }

    private void setDanmakuLoad(View view) {
        if (!ownsRow(view, mBinding.danmakuLoad)) return;
        DanmakuSetting.putLoad(!DanmakuSetting.isLoad());
        mBinding.danmakuLoadText.setText(Setting.getSwitch(DanmakuSetting.isLoad()));
        updateApiVisibility();
    }

    private void updateApiVisibility() {
        boolean load = DanmakuSetting.isLoad();
        showRow(mBinding.danmakuApi, load);
        updateAutoVisibility();
    }

    private boolean autoAvailable() {
        return DanmakuSetting.isLoad() && !TextUtils.isEmpty(DanmakuSetting.getEffectiveApiUrl());
    }

    private boolean spiderAvailable() {
        return autoAvailable() && DanmakuSetting.isAuto();
    }

    private void updateAutoVisibility() {
        showRow(mBinding.danmakuAuto, autoAvailable());
        updateSpiderVisibility();
    }

    private void updateSpiderVisibility() {
        showRow(mBinding.danmakuSpider, spiderAvailable());
    }

    private void onDanmakuApi(View view) {
        if (!ownsRow(view, mBinding.danmakuApi) || !DanmakuSetting.isLoad()) return;
        DanmakuApiDialog.show(this);
    }

    @Override
    public void setDanmakuApi(String url) {
        // The ordinary owned dialog has its own window focus. A legitimate
        // confirmation is allowed while the still-live settings page is behind it.
        if (!liveSettings() || !DanmakuSetting.isLoad()) return;
        DanmakuSetting.putApiUrl(url);
        mBinding.danmakuApiText.setText(getApiStatus());
        updateAutoVisibility();
    }

    private void setDanmakuAuto(View view) {
        if (!ownsRow(view, mBinding.danmakuAuto)) return;
        if (!autoAvailable()) {
            refresh();
            return;
        }
        DanmakuSetting.putAuto(!DanmakuSetting.isAuto());
        mBinding.danmakuAutoText.setText(Setting.getSwitch(DanmakuSetting.isAuto()));
        updateSpiderVisibility();
    }

    private void setDanmakuSpider(View view) {
        if (!ownsRow(view, mBinding.danmakuSpider)) return;
        if (!spiderAvailable()) {
            refresh();
            return;
        }
        DanmakuSetting.putSpiderFirst(!DanmakuSetting.isSpiderFirst());
        mBinding.danmakuSpiderText.setText(Setting.getSwitch(DanmakuSetting.isSpiderFirst()));
    }
}
