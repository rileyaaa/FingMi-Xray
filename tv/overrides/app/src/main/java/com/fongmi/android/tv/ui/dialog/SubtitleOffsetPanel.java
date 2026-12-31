package com.fongmi.android.tv.ui.dialog;

import android.view.View;

import androidx.appcompat.app.AlertDialog;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.text.SubtitleOffsets;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ViewSettingSliderBinding;
import com.fongmi.android.tv.databinding.ViewSubtitleOffsetBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.player.SubtitleResetScope;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.SliderUtil;
import com.fongmi.android.tv.utils.SubtitleOffsetUtil;
import com.fongmi.android.tv.utils.Util;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import java.util.Locale;
import java.util.Objects;
import java.util.function.BooleanSupplier;

final class SubtitleOffsetPanel {

    private static final float STEP_MS = 100;

    private final ViewSubtitleOffsetBinding binding;
    private final PlayerManager player;
    private final BooleanSupplier canMutateOffsets;
    private final BooleanSupplier showMutableOffsets;
    private final boolean exactTvLabels;
    private AlertDialog resetDialog;
    private Player observedSource;
    private Runnable stopObservingOffsets;
    private boolean released;
    private long sliderBinding;

    SubtitleOffsetPanel(ViewSubtitleOffsetBinding binding, PlayerManager player, BooleanSupplier canMutateOffsets, BooleanSupplier showMutableOffsets, boolean exactTvLabels) {
        this.binding = binding;
        this.player = player;
        this.canMutateOffsets = canMutateOffsets;
        this.showMutableOffsets = showMutableOffsets;
        this.exactTvLabels = exactTvLabels;
    }

    void bind() {
        if (released) return;
        sliderBinding++;
        if (observedSource == null) {
            observedSource = player.getPlayer();
            if (observedSource != null) stopObservingOffsets = observeSubtitleOffsets();
        }
        boolean secondary = showMutableOffsets.getAsBoolean() && hasSecondary();
        boolean restoreFocus = !secondary && (binding.secondaryOffset.getRoot().hasFocus() || binding.linkOffsetsRow.hasFocus());
        binding.secondaryOffset.getRoot().setVisibility(secondary ? View.VISIBLE : View.GONE);
        binding.linkOffsetsRow.setVisibility(secondary ? View.VISIBLE : View.GONE);
        if (!secondary) binding.linkOffsets.setChecked(false);
        bindSlider(binding.timeOffset, secondary ? R.string.subtitle_offset_primary : R.string.subtitle_offset, true);
        bindSlider(binding.secondaryOffset, R.string.subtitle_offset_secondary, false);
        updateValues();
        if (restoreFocus) binding.timeOffset.slider.requestFocus();
    }

    private void bindSlider(ViewSettingSliderBinding item, int title, boolean primary) {
        item.title.setText(title);
        item.slider.setContentDescription(item.title.getText());
        item.slider.clearOnChangeListeners();
        long limit = SubtitleOffsetUtil.MAX_OFFSET_MS;
        item.slider.setValueFrom(-limit);
        item.slider.setValueTo(limit);
        item.slider.setStepSize(STEP_MS);
        item.slider.setLabelFormatter(this::format);
        item.slider.setEnabled(showMutableOffsets.getAsBoolean() && supportsTrackOffsets() && (primary || hasSecondary()));
        long owner = sliderBinding;
        item.slider.addOnChangeListener((slider, value, fromUser) -> {
            // A TV slider callback can arrive after changing tabs or rebinding
            // an otherwise identical subtitle track. Never move a hidden control.
            if (fromUser && !released && owner == sliderBinding && slider == item.slider
                    && slider.isAttachedToWindow() && slider.isShown() && slider.isEnabled())
                setOffset(Math.round(value), primary);
        });
    }

    private void setOffset(long valueMs, boolean primary) {
        if (!canMutateOffsets.getAsBoolean() || !supportsTrackOffsets() || (!primary && !hasSecondary())) return;
        setTrackOffset(valueMs, primary);
        updateValues();
    }

    private void setTrackOffset(long valueMs, boolean primary) {
        SubtitleOffsets previous = player.getSubtitleOffsets();
        boolean linked = hasSecondary() && binding.linkOffsets.isChecked();
        long deltaMs = valueMs - (primary ? previous.primaryMs : previous.secondaryMs);
        SubtitleOffsets next = SubtitleOffsetUtil.shift(previous, deltaMs, primary || linked, !primary || linked);
        if (!canMutateOffsets.getAsBoolean()) return;
        if (next != null) player.setSubtitleOffsets(next);
        else Notify.show(R.string.subtitle_offset_limit);
    }

    private Runnable observeSubtitleOffsets() {
        return observedSource instanceof androidx.media3.mpvplayer.MpvPlayer mpv
                ? mpv.observeSubtitleOffsets(this::onSubtitleOffsetsSettled) : null;
    }

    private void onSubtitleOffsetsSettled() {
        if (!released && observedSource == player.getPlayer() && showMutableOffsets.getAsBoolean()) updateValues();
    }

    private void updateValues() {
        SubtitleOffsets offsets = supportsTrackOffsets() ? player.getSubtitleOffsets() : SubtitleOffsets.ZERO;
        updateValue(binding.timeOffset, offsets.primaryMs);
        updateValue(binding.secondaryOffset, offsets.secondaryMs);
    }

    private void updateValue(ViewSettingSliderBinding item, long valueMs) {
        SliderUtil.setValue(item.slider, valueMs);
        String label = format(valueMs);
        item.value.setText(label);
        // The TV slider keeps its 100 ms grid, but reports the actual accepted offset.
        if (exactTvLabels) {
            item.slider.setLabelFormatter(value -> value == item.slider.getValue() ? label : format(value));
            item.slider.postInvalidate();
        }
    }

    private String format(float valueMs) {
        return String.format(Locale.getDefault(), "%+.3fs", valueMs / 1000.0f);
    }

    void reset() {
        boolean tv = Util.isLeanback();
        if ((tv && released) || !canMutateOffsets.getAsBoolean() || !supportsTrackOffsets()) return;
        if (!hasSecondary()) {
            resetTrackOffsets(true, false);
            return;
        }
        if (resetDialog != null) return;
        Player source = player.getPlayer();
        MediaItem media;
        SubtitleResetScope resetScope;
        if (tv) {
            String playbackId = player.getPlaybackId();
            if (source == null || playbackId == null || player.isEmpty() || source.getPlaybackState() == Player.STATE_IDLE
                    || !source.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return;
            media = source.getCurrentMediaItem();
            if (media == null) return;
            resetScope = new SubtitleResetScope(source, media, playbackId,
                    player.getPlaybackAttempt(), player.getSubtitleSelectionRevision());
        } else {
            media = player.getCurrentMediaItem();
            resetScope = null;
        }
        var selection = player.getSubtitleSelectionState();
        String[] choices = {
                binding.getRoot().getContext().getString(R.string.subtitle_offset_primary),
                binding.getRoot().getContext().getString(R.string.subtitle_offset_secondary),
                binding.getRoot().getContext().getString(R.string.subtitle_offset_both)
        };
        resetDialog = new MaterialAlertDialogBuilder(binding.getRoot().getContext()).setTitle(R.string.subtitle_offset_reset).setItems(choices, (dialog, which) -> {
            if (!canMutateOffsets.getAsBoolean() || (resetScope != null && resetDialog != dialog)) return;
            if (resetScope != null && (player.isEmpty() || !resetScope.take(player.getPlayer(), player.getPlaybackId(),
                    player.getPlaybackAttempt(), player.getSubtitleSelectionRevision()))) {
                bind();
                return;
            }
            if (supportsTrackOffsets() && source == player.getPlayer() && Objects.equals(media, player.getCurrentMediaItem()) && selection.equals(player.getSubtitleSelectionState())) resetTrackOffsets(which != 1, which != 0);
            else bind();
        }).setNegativeButton(R.string.dialog_negative, null).create();
        resetDialog.setOnDismissListener(dialog -> {
            if (resetScope != null) resetScope.close();
            if (resetDialog == dialog) resetDialog = null;
        });
        resetDialog.show();
    }

    void resetAll() {
        resetTrackOffsets(true, true);
    }

    private void resetTrackOffsets(boolean primary, boolean secondary) {
        if (!canMutateOffsets.getAsBoolean() || !supportsTrackOffsets()) return;
        SubtitleOffsets previous = player.getSubtitleOffsets();
        if (!canMutateOffsets.getAsBoolean()) return;
        player.setSubtitleOffsets(new SubtitleOffsets(primary ? 0 : previous.primaryMs, secondary ? 0 : previous.secondaryMs));
        updateValues();
    }

    void release() {
        released = true;
        sliderBinding++;
        binding.timeOffset.slider.clearOnChangeListeners();
        binding.secondaryOffset.slider.clearOnChangeListeners();
        if (stopObservingOffsets != null) stopObservingOffsets.run();
        stopObservingOffsets = null;
        AlertDialog retiring = resetDialog;
        resetDialog = null;
        if (retiring != null) retiring.dismiss();
    }

    private boolean hasSecondary() {
        return supportsTrackOffsets() && player.getSubtitleSelectionState().activeSecondarySelection != null;
    }

    private boolean supportsTrackOffsets() {
        return !player.isReleased() && player.supportsSubtitleOffsets();
    }
}
