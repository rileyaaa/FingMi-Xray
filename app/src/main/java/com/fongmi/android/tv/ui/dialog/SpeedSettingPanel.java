package com.fongmi.android.tv.ui.dialog;

import android.view.View;
import android.widget.TextView;

import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogSpeedSettingBinding;
import com.fongmi.android.tv.databinding.ViewSettingSliderBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.setting.SpeedSetting;
import com.fongmi.android.tv.utils.SliderUtil;
import com.fongmi.android.tv.utils.Util;
import com.google.android.material.slider.Slider;

import java.util.Objects;
import java.util.function.BooleanSupplier;

final class SpeedSettingPanel {

    private final DialogSpeedSettingBinding binding;
    private final PlayerManager player;
    private final Player nativePlayer;
    private final String playbackId;
    private final String mediaId;
    private final long playbackAttempt;
    private final BooleanSupplier ownsView;
    private final Runnable refresh;
    private final Runnable refreshTask = this::refreshPanel;
    private final float[] presets;
    private final TextView[] presetViews;
    private float speed;
    private boolean released;
    private boolean refreshPending;

    SpeedSettingPanel(DialogSpeedSettingBinding binding, PlayerManager player, BooleanSupplier ownsView, Runnable refresh) {
        this.binding = binding;
        this.player = player;
        this.nativePlayer = player.getPlayer();
        this.playbackId = player.getPlaybackId();
        this.mediaId = mediaId(nativePlayer);
        this.playbackAttempt = player.getPlaybackAttempt();
        this.ownsView = ownsView;
        this.refresh = refresh;
        this.presets = SpeedSetting.getPresets();
        this.presetViews = new TextView[]{binding.preset01, binding.preset02, binding.preset03, binding.preset04, binding.preset05, binding.preset06, binding.preset07, binding.preset08};
    }

    void bind() {
        bindSpeed();
        bindLongPressSpeed();
        for (int i = 0; i < presetViews.length; i++) bindPreset(presetViews[i], i);
        binding.reset.setOnClickListener(this::onReset);
        syncControls();
        updateLongPressSpeedNextFocus();
        PlaybackDialogFocus.request(binding.getRoot(), binding.speed.slider);
    }

    void release() {
        released = true;
        binding.getRoot().removeCallbacks(refreshTask);
        refreshPending = false;
        binding.speed.slider.clearOnChangeListeners();
        binding.longPressSpeed.slider.clearOnChangeListeners();
        binding.skipSilenceSwitch.setOnCheckedChangeListener(null);
        binding.reset.setOnClickListener(null);
        for (TextView view : presetViews) view.setOnClickListener(null);
    }

    private boolean canChangePlayback() {
        if (released || refreshPending || player.isReleased() || !ownsView.getAsBoolean()) return false;
        if (!Util.isLeanback()) return true;
        if (player.getPlayer() != nativePlayer || !Objects.equals(playbackId, player.getPlaybackId())
                || playbackAttempt != player.getPlaybackAttempt() || !Objects.equals(mediaId, mediaId(nativePlayer))) {
            // Do not detach and rebind Material slider listeners while they are dispatching this event.
            // The newly bound panel must not replay the old input.
            refreshPending = binding.getRoot().post(refreshTask);
            return false;
        }
        return playbackId != null;
    }

    private void refreshPanel() {
        refreshPending = false;
        if (!released && !player.isReleased() && ownsView.getAsBoolean()) refresh.run();
    }

    private static String mediaId(Player player) {
        if (player == null || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return null;
        MediaItem current = player.getCurrentMediaItem();
        return current == null ? null : current.mediaId;
    }

    private void bindSpeed() {
        ViewSettingSliderBinding item = binding.speed;
        Slider slider = item.slider;
        item.title.setText(R.string.speed_setting_current);
        slider.setContentDescription(item.title.getText());
        slider.clearOnChangeListeners();
        SpeedSetting.setup(slider);
        slider.addOnChangeListener((source, value, fromUser) -> {
            if (!fromUser) return;
            setSpeedAndSync(value);
        });
    }

    private void bindLongPressSpeed() {
        ViewSettingSliderBinding item = binding.longPressSpeed;
        Slider slider = item.slider;
        item.title.setText(R.string.speed_setting_long_press);
        slider.setContentDescription(item.title.getText());
        slider.clearOnChangeListeners();
        SpeedSetting.setupLongPress(slider);
        slider.addOnChangeListener((source, value, fromUser) -> {
            if (!fromUser) return;
            setLongPressSpeed(value);
        });
    }

    private void onReset(View view) {
        resetAll();
    }

    private void resetAll() {
        if (!canChangePlayback()) return;
        setLongPressSpeed(SpeedSetting.LONG_PRESS);
        syncLongPressSpeedSlider();
        setSkipSilenceEnabled(false);
        setSpeedAndSync(SpeedSetting.NORMAL);
    }

    private void bindPreset(TextView view, int index) {
        float speed = presets[index];
        view.setText(SpeedSetting.formatValue(speed));
        view.setOnClickListener(v -> setSpeedAndSync(speed));
    }

    private void setSpeedAndSync(float speed) {
        if (setSpeed(speed)) syncSpeedSlider();
    }

    private boolean setSpeed(float speed) {
        if (!canChangePlayback()) return false;
        speed = SpeedSetting.clamp(speed);
        this.speed = player.setSpeed(speed);
        updateSpeedValue();
        updateLongPressSpeedNextFocus();
        return true;
    }

    private void syncControls() {
        speed = getSpeed();
        syncSpeedSlider();
        syncLongPressSpeedSlider();
        updateSkipSilenceSwitch();
    }

    private void syncSpeedSlider() {
        SliderUtil.setValue(binding.speed.slider, speed);
        updateSpeedValue();
    }

    private void syncLongPressSpeedSlider() {
        float speed = SpeedSetting.getLongPress();
        SliderUtil.setValue(binding.longPressSpeed.slider, speed);
        binding.longPressSpeed.value.setText(SpeedSetting.format(speed));
    }

    private void updateSpeedValue() {
        binding.speed.value.setText(SpeedSetting.format(speed));
    }

    private void setLongPressSpeed(float speed) {
        if (!canChangePlayback()) return;
        speed = SpeedSetting.clampLongPress(speed);
        if (Float.compare(speed, SpeedSetting.getLongPress()) != 0) SpeedSetting.putLongPress(speed);
        binding.longPressSpeed.value.setText(SpeedSetting.format(speed));
    }

    private float getSpeed() {
        if (player.isReleased()) return SpeedSetting.NORMAL;
        return SpeedSetting.clamp(player.getSpeed());
    }

    private void updateLongPressSpeedNextFocus() {
        if (!Util.isLeanback()) return;
        int nearest = 0;
        for (int i = 1; i < presets.length; i++) if (Math.abs(presets[i] - speed) < Math.abs(presets[nearest] - speed)) nearest = i;
        binding.longPressSpeed.slider.setNextFocusDownId(presetViews[nearest].getId());
    }

    private void updateSkipSilenceSwitch() {
        boolean supported = !player.isReleased() && player.supportsSkipSilence();
        binding.skipSilenceSwitch.setOnCheckedChangeListener(null);
        binding.skipSilenceSwitch.setChecked(supported && player.isSkipSilence());
        binding.skipSilenceSwitch.setEnabled(supported);
        binding.skipSilenceRow.setEnabled(supported);
        binding.skipSilenceRow.setAlpha(supported ? 1.0f : 0.38f);
        binding.skipSilenceSwitch.setOnCheckedChangeListener((button, checked) -> setSkipSilenceEnabled(checked));
    }

    private void setSkipSilenceEnabled(boolean enabled) {
        if (!canChangePlayback()) return;
        player.setSkipSilenceEnabled(enabled);
        updateSkipSilenceSwitch();
    }

}
