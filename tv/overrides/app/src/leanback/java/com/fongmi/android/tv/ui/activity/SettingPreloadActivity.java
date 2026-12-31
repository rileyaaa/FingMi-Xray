package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;

import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ActivitySettingPreloadBinding;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.PreloadSetting;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.dialog.PreloadDialog;
import com.fongmi.android.tv.utils.FileUtil;

public class SettingPreloadActivity extends BaseActivity {

    private ActivitySettingPreloadBinding mBinding;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SettingPreloadActivity.class));
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySettingPreloadBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mBinding.preload.requestFocus();
        refresh();
    }

    @Override
    protected void initEvent() {
        mBinding.preload.setOnClickListener(this::setPreload);
        mBinding.preloadNext.setOnClickListener(this::setPreloadNext);
        mBinding.preloadDecoder.setOnClickListener(this::setPreloadDecoder);
        mBinding.preloadSize.setOnClickListener(view -> openPreload(view, mBinding.preloadSize, PreloadDialog.SIZE));
        mBinding.preloadTime.setOnClickListener(view -> openPreload(view, mBinding.preloadTime, PreloadDialog.TIME));
        mBinding.preloadThread.setOnClickListener(view -> openPreload(view, mBinding.preloadThread, PreloadDialog.THREADS));
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (mBinding != null) refresh();
    }

    private void refresh() {
        mBinding.preloadText.setText(Setting.getSwitch(PreloadSetting.isEnabled()));
        mBinding.preloadNextText.setText(Setting.getSwitch(PreloadSetting.isNextEpisodeEnabled()));
        setPreloadDecoderText();
        setPreloadThreadsText();
        setPreloadSizeText();
        setPreloadTimeText();
        setVisible();
    }

    private void setVisible() {
        boolean preload = PreloadSetting.isEnabled();
        boolean exoPreload = preload && PlayerSetting.isExo();
        mBinding.preloadTime.setVisibility(preload ? View.VISIBLE : View.GONE);
        mBinding.preloadNext.setVisibility(preload ? View.VISIBLE : View.GONE);
        mBinding.preloadDecoder.setVisibility(exoPreload && PreloadSetting.isNextEpisodeEnabled() ? View.VISIBLE : View.GONE);
        mBinding.preloadSize.setVisibility(exoPreload ? View.VISIBLE : View.GONE);
        mBinding.preloadThread.setVisibility(exoPreload ? View.VISIBLE : View.GONE);
    }

    private boolean settingsAvailable() {
        return mBinding != null && !isFinishing() && !isDestroyed() && !getSupportFragmentManager().isStateSaved();
    }

    private boolean currentControl(View view, View expected) {
        return settingsAvailable() && view == expected && view.isAttachedToWindow()
                && view.isShown() && view.isEnabled() && view.hasWindowFocus();
    }

    public boolean supportsOption(int type) {
        if (!settingsAvailable() || !PreloadSetting.isEnabled()) return false;
        return type == PreloadDialog.TIME
                || (type == PreloadDialog.THREADS || type == PreloadDialog.SIZE) && PlayerSetting.isExo();
    }

    private void openPreload(View view, View expected, int type) {
        if (currentControl(view, expected) && supportsOption(type)) PreloadDialog.show(this, type);
    }

    private void setPreload(View view) {
        if (mBinding == null || !currentControl(view, mBinding.preload)) return;
        PreloadSetting.putEnabled(!PreloadSetting.isEnabled());
        mBinding.preloadText.setText(Setting.getSwitch(PreloadSetting.isEnabled()));
        setVisible();
    }

    private void setPreloadNext(View view) {
        if (mBinding == null || !currentControl(view, mBinding.preloadNext)
                || !PreloadSetting.isEnabled() || !PlayerSetting.isExo()) return;
        PreloadSetting.putNextEpisodeEnabled(!PreloadSetting.isNextEpisodeEnabled());
        mBinding.preloadNextText.setText(Setting.getSwitch(PreloadSetting.isNextEpisodeEnabled()));
        setVisible();
    }

    private void setPreloadDecoder(View view) {
        if (mBinding == null || !currentControl(view, mBinding.preloadDecoder)
                || !PreloadSetting.shouldPreloadNextEpisode() || !PlayerSetting.isExo()) return;
        PreloadSetting.putDecoderPrewarmingEnabled(!PreloadSetting.isDecoderPrewarmingEnabled());
        setPreloadDecoderText();
    }

    public void setPreload(int type, int value) {
        // The child dialog owns its window, but the current engine and master
        // controls still determine which preference can be edited.
        if (!supportsOption(type)) return;
        if (type == PreloadDialog.THREADS) {
            PreloadSetting.putThreads(value);
            setPreloadThreadsText();
        } else if (type == PreloadDialog.SIZE) {
            PreloadSetting.putSizeMb(value);
            setPreloadSizeText();
        } else if (type == PreloadDialog.TIME) {
            PreloadSetting.putTimeSeconds(value);
            setPreloadTimeText();
        }
    }

    private void setPreloadDecoderText() {
        mBinding.preloadDecoderText.setText(Setting.getSwitch(PreloadSetting.isDecoderPrewarmingEnabled()));
    }

    private void setPreloadSizeText() {
        mBinding.preloadSizeText.setText(FileUtil.byteCountToDisplaySize(PreloadSetting.getSizeBytes()));
    }

    private void setPreloadTimeText() {
        mBinding.preloadTimeText.setText(getString(R.string.player_preload_time_value, PreloadSetting.getTimeSeconds()));
    }

    private void setPreloadThreadsText() {
        mBinding.preloadThreadText.setText(getString(R.string.player_preload_threads_value, PreloadSetting.getThreads()));
    }
}
