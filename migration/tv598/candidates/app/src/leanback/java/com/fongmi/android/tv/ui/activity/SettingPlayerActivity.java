package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ActivitySettingPlayerBinding;
import com.fongmi.android.tv.impl.BufferListener;
import com.fongmi.android.tv.impl.UaListener;
import com.fongmi.android.tv.player.mpv.MpvUtil;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.dialog.BufferDialog;
import com.fongmi.android.tv.ui.dialog.MpvConfDialog;
import com.fongmi.android.tv.ui.dialog.UaDialog;
import com.fongmi.android.tv.utils.ResUtil;

public class SettingPlayerActivity extends BaseActivity implements UaListener, BufferListener {

    private static final String STATE_BACKGROUND_COLUMN = "playerOptionsBackgroundColumn";

    private ActivitySettingPlayerBinding mBinding;
    private String[] engine;
    private boolean returnToBackground;
    private boolean engineRowResumed;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SettingPlayerActivity.class));
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySettingPlayerBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        returnToBackground = savedInstanceState != null && savedInstanceState.getBoolean(STATE_BACKGROUND_COLUMN);
        setVisible();
        refresh();
        mBinding.engine.requestFocus();
    }

    @Override
    protected void initEvent() {
        mBinding.engine.setOnClickListener(this::setEngine);
        mBinding.output.setOnClickListener(this::onOutputSetting);
        mBinding.adblock.setOnClickListener(this::setAdblock);
        mBinding.mpvConf.setOnClickListener(this::onMpvConf);
        mBinding.background.setOnClickListener(this::onBackground);
        mBinding.adblock.setOnFocusChangeListener(this::rememberOptionColumn);
        mBinding.background.setOnFocusChangeListener(this::rememberOptionColumn);
        mBinding.buffer.setOnClickListener(this::onBuffer);
        mBinding.preload.setOnClickListener(this::onPreloadSetting);
        mBinding.danmaku.setOnClickListener(this::onDanmaku);
        mBinding.subtitleServices.setOnClickListener(this::onSubtitleServices);
        mBinding.translationService.setOnClickListener(this::onTranslationService);
        mBinding.ua.setOnClickListener(this::onUa);
    }

    private void refresh() {
        updateEngine();
        mBinding.adblockText.setText(Setting.getSwitch(Setting.isAdblock()));
        mBinding.bufferText.setText(String.valueOf(PlayerSetting.getBuffer()));
        mBinding.backgroundText.setText(Setting.getSwitch(PlayerSetting.isBackgroundOn()));
    }

    private void setVisible() {
        boolean exo = PlayerSetting.isExo();
        if (PlayerSetting.isBackgroundPiP()) PlayerSetting.putBackground(1);
        mBinding.buffer.setVisibility(exo ? View.VISIBLE : View.GONE);
        mBinding.mpvConf.setVisibility(exo ? View.GONE : View.VISIBLE);
        mBinding.engine.setNextFocusDownId(exo ? R.id.output : R.id.mpvConf);
        int nextFocusUpId = exo ? R.id.engine : R.id.mpvConf;
        mBinding.output.setNextFocusUpId(nextFocusUpId);
        mBinding.preload.setNextFocusUpId(nextFocusUpId);
        mBinding.danmaku.setNextFocusUpId(nextFocusUpId);
        int nextFocusDownId = exo ? R.id.buffer : R.id.ua;
        mBinding.adblock.setNextFocusDownId(nextFocusDownId);
        mBinding.background.setNextFocusDownId(nextFocusDownId);
        updateOptionColumn(exo);
    }

    private void rememberOptionColumn(View option, boolean hasFocus) {
        if (!hasFocus) return;
        returnToBackground = option == mBinding.background;
        updateOptionColumn(PlayerSetting.isExo());
    }

    private void updateOptionColumn(boolean exo) {
        // The full-width row below these two options should return to the column we came from.
        int previousId = returnToBackground ? R.id.background : R.id.adblock;
        mBinding.buffer.setNextFocusUpId(previousId);
        mBinding.ua.setNextFocusUpId(exo ? R.id.buffer : previousId);
    }

    private void setEngine(View view) {
        if (!engineRowResumed || mBinding == null || view != mBinding.engine || isFinishing() || isDestroyed()
                || !hasWindowFocus() || !view.hasWindowFocus() || !view.isAttachedToWindow()
                || !view.isShown() || !view.isEnabled()) return;
        int index = (PlayerSetting.getEngine() + 1) % PlayerSetting.getEngineCount();
        if (index == PlayerSetting.ENGINE_MPV && !MpvUtil.checkInstalled()) return;
        PlayerSetting.putEngine(index);
        updateEngine();
        setVisible();
    }

    private void onMpvConf(View view) {
        MpvConfDialog.show(this);
    }

    private void updateEngine() {
        engine = ResUtil.getStringArray(R.array.select_engine);
        mBinding.engineText.setText(engine[PlayerSetting.getEngine()]);
    }

    private boolean canEditBuffer() {
        return mBinding != null && !isFinishing() && !isDestroyed()
                && !getSupportFragmentManager().isStateSaved() && PlayerSetting.isExo();
    }

    private void onBuffer(View view) {
        if (canEditBuffer() && view == mBinding.buffer && view.isAttachedToWindow()
                && view.isShown() && view.isEnabled() && view.hasWindowFocus()) BufferDialog.show(this);
    }

    @Override
    public void setBuffer(int times) {
        if (!canEditBuffer()) return;
        mBinding.bufferText.setText(String.valueOf(times));
        PlayerSetting.putBuffer(times);
    }

    private void onBackground(View view) {
        PlayerSetting.putBackground(PlayerSetting.isBackgroundOn() ? 0 : 1);
        mBinding.backgroundText.setText(Setting.getSwitch(PlayerSetting.isBackgroundOn()));
    }

    private void setAdblock(View view) {
        Setting.putAdblock(!Setting.isAdblock());
        mBinding.adblockText.setText(Setting.getSwitch(Setting.isAdblock()));
    }

    private void onPreloadSetting(View view) {
        SettingPreloadActivity.start(this);
    }

    private void onDanmaku(View view) {
        SettingDanmakuActivity.start(this);
    }

    private void onOutputSetting(View view) {
        SettingOutputActivity.start(this);
    }

    private void onSubtitleServices(View view) {
        SubtitleServicesActivity.start(this);
    }

    private void onTranslationService(View view) {
        TranslationServicesActivity.start(this);
    }

    private void onUa(View view) {
        UaDialog.show(this);
    }

    @Override
    public void setUa(String ua) {
        Setting.putUa(ua);
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putBoolean(STATE_BACKGROUND_COLUMN, returnToBackground);
    }

    private void retireEngineInput() {
        if (mBinding == null) return;
        mBinding.engine.cancelPendingInputEvents();
        mBinding.engine.setPressed(false);
    }

    @Override
    protected void onPause() {
        engineRowResumed = false;
        retireEngineInput();
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) retireEngineInput();
    }

    @Override
    protected void onResume() {
        super.onResume();
        engineRowResumed = true;
        if (mBinding != null) {
            setVisible();
            refresh();
        }
    }
}
