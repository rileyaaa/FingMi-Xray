package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.view.View;

import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.viewbinding.ViewBinding;

import com.fingmi593.tv.TvMpvOutputCapability;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ActivitySettingOutputBinding;
import com.fongmi.android.tv.player.mpv.MpvUtil;
import com.fongmi.android.tv.setting.OutputSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.ResUtil;

public class SettingOutputActivity extends BaseActivity {

    private ActivitySettingOutputBinding mBinding;
    private String[] renderModes;
    private boolean resumed;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SettingOutputActivity.class));
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySettingOutputBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        renderModes = ResUtil.getStringArray(R.array.select_render);
        setVisible();
        mBinding.render.requestFocus();
        refresh();
    }

    @Override
    protected void initEvent() {
        mBinding.render.setOnClickListener(this::setRender);
        mBinding.dolbyVisionOutput.setOnClickListener(this::setDolbyVisionOutput);
        mBinding.audioPassThrough.setOnClickListener(this::setAudioPassThrough);
        mBinding.mpvDirectVideoOutput.setOnClickListener(this::setMpvDirectVideoOutput);
        mBinding.tunnel.setOnClickListener(this::setTunnel);
        mBinding.motion.setOnClickListener(this::setMotion);
        mBinding.mpvGpuNext.setOnClickListener(this::setMpvGpuNext);
        mBinding.mpvVulkan.setOnClickListener(this::setMpvVulkan);
        mBinding.aac.setOnClickListener(this::setAAC);
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (mBinding != null) {
            setVisible();
            refresh();
        }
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

    private boolean ownsRow(View event, View row) {
        return resumed && !isFinishing() && !isDestroyed() && hasWindowFocus() && event == row
                && row.isAttachedToWindow() && row.isShown() && row.isEnabled();
    }

    private void retireInput(View row) {
        row.cancelPendingInputEvents();
        row.setPressed(false);
    }

    private void retireRowInput() {
        if (mBinding == null) return;
        for (View row : new View[]{mBinding.render, mBinding.dolbyVisionOutput, mBinding.audioPassThrough,
                mBinding.mpvDirectVideoOutput, mBinding.tunnel, mBinding.motion, mBinding.mpvGpuNext, mBinding.mpvVulkan, mBinding.aac}) retireInput(row);
    }

    private void showRow(View row, boolean visible) {
        int visibility = visible ? View.VISIBLE : View.GONE;
        if (row.getVisibility() != visibility || !visible) retireInput(row);
        row.setVisibility(visibility);
    }

    private boolean motionAvailable() {
        return PlayerSetting.isExo() ? Build.VERSION.SDK_INT >= Build.VERSION_CODES.O : MpvUtil.isVulkanOutputSupported();
    }

    private boolean gpuNextAvailable() {
        return !PlayerSetting.isExo() && !MpvUtil.isMotionEnabled();
    }

    private void setVisible() {
        boolean exo = PlayerSetting.isExo();
        boolean vulkanHardware = !exo && MpvUtil.isVulkanSupported();
        boolean motionSupported = exo ? Build.VERSION.SDK_INT >= Build.VERSION_CODES.O : MpvUtil.isVulkanOutputSupported();
        boolean showMpvOptions = !exo && !MpvUtil.isMotionEnabled();
        showRow(mBinding.mpvDirectVideoOutput, showMpvOptions && TvMpvOutputCapability.supportsDirectVideoOutput());
        showRow(mBinding.tunnel, exo);
        showRow(mBinding.motion, motionSupported);
        showRow(mBinding.mpvGpuNext, showMpvOptions);
        showRow(mBinding.mpvVulkan, showMpvOptions && TvMpvOutputCapability.supportsVulkan(vulkanHardware));
    }

    private void refresh() {
        updateRenderAndTunnel();
        updateMotion();
        updateDolbyVisionOutput(OutputSetting.getDolbyVisionOutputPolicy());
        mBinding.audioPassThroughText.setText(Setting.getSwitch(OutputSetting.isAudioPassThrough()));
        mBinding.mpvDirectVideoOutputText.setText(Setting.getSwitch(OutputSetting.isMpvDirectVideoOutput()));
        mBinding.mpvGpuNextText.setText(Setting.getSwitch(OutputSetting.isMpvGpuNext()));
        mBinding.mpvVulkanText.setText(Setting.getSwitch(OutputSetting.isMpvVulkan()));
        mBinding.aacText.setText(Setting.getSwitch(OutputSetting.isPreferAAC()));
    }

    private void setRender(View view) {
        if (!ownsRow(view, mBinding.render)) return;
        if (PlayerSetting.isMpv()) {
            Notify.show(R.string.tv_mpv_texture_required);
            return; // Preserve the separately selected EXO output preference.
        }
        OutputSetting.putRender((OutputSetting.getRender() + 1) % renderModes.length);
        updateRenderAndTunnel();
    }

    private void setTunnel(View view) {
        if (!ownsRow(view, mBinding.tunnel) || PlayerSetting.isMpv()) return;
        OutputSetting.putTunnel(!OutputSetting.isTunnelingEnabled());
        updateRenderAndTunnel();
    }

    private void updateRenderAndTunnel() {
        mBinding.renderText.setText(PlayerSetting.isMpv() ? "Texture" : renderModes[OutputSetting.getRender()]);
        mBinding.render.setContentDescription(PlayerSetting.isMpv() ? getString(R.string.tv_mpv_texture_required) : null);
        mBinding.tunnelText.setText(Setting.getSwitch(OutputSetting.isTunnelingEnabled()));
    }

    private void setDolbyVisionOutput(View view) {
        if (!ownsRow(view, mBinding.dolbyVisionOutput)) return;
        int mode = (OutputSetting.getDolbyVisionOutputPolicy() + 1) % (DolbyVisionOutputPolicy.ASSUME_UNSUPPORTED + 1);
        OutputSetting.putDolbyVisionOutputPolicy(mode);
        updateDolbyVisionOutput(mode);
    }

    private void updateDolbyVisionOutput(@DolbyVisionOutputPolicy.Mode int mode) {
        mBinding.dolbyVisionOutputText.setText(ResUtil.getStringArray(R.array.select_dolby_vision_output)[mode]);
    }

    private void setAudioPassThrough(View view) {
        if (!ownsRow(view, mBinding.audioPassThrough)) return;
        OutputSetting.putAudioPassThrough(!OutputSetting.isAudioPassThrough());
        mBinding.audioPassThroughText.setText(Setting.getSwitch(OutputSetting.isAudioPassThrough()));
    }

    private void setMpvDirectVideoOutput(View view) {
        if (!ownsRow(view, mBinding.mpvDirectVideoOutput) || !gpuNextAvailable() || !TvMpvOutputCapability.supportsDirectVideoOutput()) return;
        OutputSetting.putMpvDirectVideoOutput(!OutputSetting.isMpvDirectVideoOutput());
        mBinding.mpvDirectVideoOutputText.setText(Setting.getSwitch(OutputSetting.isMpvDirectVideoOutput()));
    }

    private void setMotion(View view) {
        if (!ownsRow(view, mBinding.motion)) return;
        if (!motionAvailable()) {
            setVisible();
            return;
        }
        String[] items = ResUtil.getStringArray(R.array.select_motion);
        int index = (OutputSetting.getMotion() + 1) % items.length;
        OutputSetting.putMotion(index);
        updateMotion();
        setVisible();
        Notify.show(R.string.player_motion_restart);
    }

    private void updateMotion() {
        mBinding.motionText.setText(ResUtil.getStringArray(R.array.select_motion)[OutputSetting.getMotion()]);
    }

    private void setMpvGpuNext(View view) {
        if (!ownsRow(view, mBinding.mpvGpuNext)) return;
        if (!gpuNextAvailable()) {
            setVisible();
            return;
        }
        OutputSetting.putMpvGpuNext(!OutputSetting.isMpvGpuNext());
        mBinding.mpvGpuNextText.setText(Setting.getSwitch(OutputSetting.isMpvGpuNext()));
    }

    private void setMpvVulkan(View view) {
        if (!ownsRow(view, mBinding.mpvVulkan)) return;
        if (!PlayerSetting.isMpv() || MpvUtil.isMotionEnabled() || !TvMpvOutputCapability.supportsVulkan(MpvUtil.isVulkanSupported())) return;
        OutputSetting.putMpvVulkan(!OutputSetting.isMpvVulkan());
        mBinding.mpvVulkanText.setText(Setting.getSwitch(OutputSetting.isMpvVulkan()));
    }

    private void setAAC(View view) {
        if (!ownsRow(view, mBinding.aac)) return;
        OutputSetting.putPreferAAC(!OutputSetting.isPreferAAC());
        mBinding.aacText.setText(Setting.getSwitch(OutputSetting.isPreferAAC()));
    }
}
