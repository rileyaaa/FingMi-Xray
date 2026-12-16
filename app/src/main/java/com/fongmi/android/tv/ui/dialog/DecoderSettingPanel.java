package com.fongmi.android.tv.ui.dialog;

import android.view.View;

import androidx.media3.common.C;
import androidx.media3.common.DecoderMode;
import androidx.media3.common.Player;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogDecoderModeBinding;
import com.fongmi.android.tv.databinding.ViewDecoderModeRowBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.google.android.material.button.MaterialButton;

import java.util.List;

final class DecoderSettingPanel {

    private final DialogDecoderModeBinding binding;
    private final PlayerManager player;
    private final Player source;
    private final Runnable dismissStale;
    private int trackType = C.TRACK_TYPE_VIDEO;
    private boolean released;
    private Rows rows;

    DecoderSettingPanel(DialogDecoderModeBinding binding, PlayerManager player, Runnable dismissStale) {
        this.binding = binding;
        this.player = player;
        this.source = player.getPlayer();
        this.dismissStale = dismissStale;
    }

    void bind() {
        if (!ownsPlayer()) return;
        binding.auto.title.setText(R.string.decoder_mode_auto);
        binding.auto.summary.setText(R.string.decoder_mode_auto_detail);
        binding.hardware.title.setText(R.string.decoder_mode_hardware);
        binding.hardware.summary.setText(R.string.decoder_mode_hardware_detail);
        binding.software.title.setText(R.string.decoder_mode_software);
        binding.software.summary.setText(R.string.decoder_mode_software_detail);
        binding.ffmpeg.title.setText(R.string.decoder_mode_ffmpeg);
        binding.ffmpeg.summary.setText(R.string.decoder_mode_ffmpeg_detail);
        boolean mpv = player.getEngine() == PlayerSetting.ENGINE_MPV;
        binding.tabGroup.setVisibility(mpv ? View.GONE : View.VISIBLE);
        trackType = C.TRACK_TYPE_VIDEO;
        if (!mpv) {
            SettingPanelViews.bindTabs(binding.tabGroup, getTabs(), index -> {
                trackType = index == 0 ? C.TRACK_TYPE_VIDEO : C.TRACK_TYPE_AUDIO;
                showModes();
            });
            PlaybackDialogFocus.selectFirstTab(binding.getRoot(), binding.tabGroup, binding.tabVideo);
        }
        showModes();
        if (mpv) PlaybackDialogFocus.request(binding.getRoot(), binding.auto.getRoot());
    }

    void release() {
        released = true;
        rows = null;
        binding.tabGroup.clearOnButtonCheckedListeners();
        unbindMode(binding.auto);
        unbindMode(binding.hardware);
        unbindMode(binding.software);
        unbindMode(binding.ffmpeg);
    }

    private void unbindMode(ViewDecoderModeRowBinding row) {
        View view = row.getRoot();
        view.setOnClickListener(null);
        view.cancelPendingInputEvents();
        // A held touch or key may not have posted its click yet.
        view.setPressed(false);
    }

    private boolean ownsPlayer() {
        if (released) return false;
        if (source != null && source == player.getPlayer() && !player.isReleased()) return true;
        dismissStale.run();
        return false;
    }

    private MaterialButton[] getTabs() {
        return new MaterialButton[]{binding.tabVideo, binding.tabAudio};
    }

    private void showModes() {
        if (!ownsPlayer()) return;
        Rows current = new Rows(trackType);
        rows = current;
        List<DecoderMode> modes = player.getSupportedDecoderModes(current.trackType());
        DecoderMode selected = player.getDecoderMode(current.trackType());
        binding.unavailable.setVisibility(modes.isEmpty() ? View.VISIBLE : View.GONE);
        bindMode(binding.auto, DecoderMode.AUTO, modes, selected, current);
        bindMode(binding.hardware, DecoderMode.HARDWARE, modes, selected, current);
        bindMode(binding.software, DecoderMode.SOFTWARE, modes, selected, current);
        bindMode(binding.ffmpeg, DecoderMode.FFMPEG, modes, selected, current);
    }

    private void bindMode(ViewDecoderModeRowBinding row, DecoderMode mode, List<DecoderMode> modes, DecoderMode selected, Rows current) {
        // Rows are reused across tabs; discard a posted View click before assigning its new meaning.
        unbindMode(row);
        boolean shown = modes.contains(mode);
        row.getRoot().setVisibility(shown ? View.VISIBLE : View.GONE);
        row.getRoot().setSelected(mode == selected);
        row.getRoot().setContentDescription(row.title.getText() + ", " + row.summary.getText());
        if (shown) row.getRoot().setOnClickListener(view -> selectMode(current, mode));
    }

    private void selectMode(Rows current, DecoderMode mode) {
        if (rows != current || !ownsPlayer()) return;
        if (mode == player.getDecoderMode(current.trackType())) return;
        player.setDecoderMode(current.trackType(), mode);
        showModes();
    }

    private record Rows(int trackType) {
    }
}
