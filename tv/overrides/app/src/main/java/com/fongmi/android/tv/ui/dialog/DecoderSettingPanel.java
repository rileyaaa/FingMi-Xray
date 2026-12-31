package com.fongmi.android.tv.ui.dialog;

import android.content.Context;
import android.view.LayoutInflater;
import android.view.View;

import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.widget.LinearLayoutCompat;
import androidx.fragment.app.DialogFragment;
import androidx.media3.common.C;
import androidx.media3.common.DecoderMode;
import androidx.media3.common.Player;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogDecoderModeBinding;
import com.fongmi.android.tv.databinding.ViewDecoderModeRowBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.utils.ResUtil;
import com.google.android.material.button.MaterialButton;

import java.util.List;

final class DecoderSettingPanel implements Player.Listener {

    private final DialogDecoderModeBinding binding;
    private final PlayerManager player;
    private final Player eventSource;
    private final OnBackPressedCallback backCallback = new OnBackPressedCallback(false) {
        @Override
        public void handleOnBackPressed() {
            closeDecoderNames();
        }
    };
    private final Player source;
    private final Runnable dismissStale;
    private final java.util.function.BooleanSupplier ownsView;
    private final String documentId;
    private final String playbackId;
    private final long playbackAttempt;
    private int trackType = C.TRACK_TYPE_VIDEO;
    private boolean released;
    private Rows rows;

    DecoderSettingPanel(DialogDecoderModeBinding binding, PlayerManager player, Runnable dismissStale,
                        java.util.function.BooleanSupplier ownsView) {
        this.binding = binding;
        this.player = player;
        this.eventSource = player.getVideoSettingEventSource();
        this.source = player.getPlayer();
        this.dismissStale = dismissStale;
        this.ownsView = ownsView;
        this.documentId = player.getDocumentId();
        this.playbackId = player.getPlaybackId();
        this.playbackAttempt = player.getPlaybackAttempt();
    }

    void bind(DialogFragment owner) {
        if (!ownsPlayer()) return;
        binding.auto.title.setText(R.string.decoder_mode_auto);
        binding.auto.summary.setText(R.string.decoder_mode_auto_detail);
        binding.hardware.title.setText(R.string.decoder_mode_hardware);
        binding.hardware.summary.setText(R.string.decoder_mode_hardware_detail);
        binding.software.title.setText(R.string.decoder_mode_software);
        binding.software.summary.setText(R.string.decoder_mode_software_detail);
        binding.ffmpeg.title.setText(R.string.decoder_mode_ffmpeg);
        binding.preferred.title.setText(R.string.decoder_preferred);
        SettingPanelViews.bindTabs(binding.tabGroup, getTabs(), this::showTab);
        PlaybackDialog.bindBackCallback(owner, backCallback);
        PlaybackDialogFocus.selectFirstTab(binding.getRoot(), binding.tabGroup, binding.tabVideo);
        if (eventSource != null) eventSource.addListener(this);
        showModes();
    }

    void release() {
        if (eventSource != null) eventSource.removeListener(this);
        released = true;
        rows = null;
        binding.tabGroup.clearOnButtonCheckedListeners();
        unbindMode(binding.auto);
        unbindMode(binding.hardware);
        unbindMode(binding.software);
        unbindMode(binding.ffmpeg);
        unbindMode(binding.preferred);
        backCallback.remove();
        clearDecoderNames();
    }

    @Override
    public void onEvents(Player source, Player.Events events) {
        if (source != eventSource || !ownsPlayer() || !events.containsAny(Player.EVENT_TRACKS_CHANGED, Player.EVENT_PLAYBACK_STATE_CHANGED, Player.EVENT_PLAYER_ERROR, Player.EVENT_VIDEO_SIZE_CHANGED)) return;
        if (binding.decoderNames.getVisibility() != View.VISIBLE) showModes();
        else if (events.contains(Player.EVENT_TRACKS_CHANGED)) showDecoderNames();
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
        if (source != null && source == player.getPlayer() && !player.isReleased()
                && ownsView.getAsBoolean()
                && java.util.Objects.equals(documentId, player.getDocumentId())
                && java.util.Objects.equals(playbackId, player.getPlaybackId())
                && playbackAttempt == player.getPlaybackAttempt()) return true;
        dismissStale.run();
        return false;
    }

    private MaterialButton[] getTabs() {
        return new MaterialButton[]{binding.tabVideo, binding.tabAudio};
    }

    private void showTab(int index) {
        if (!ownsPlayer()) return;
        trackType = index == 0 ? C.TRACK_TYPE_VIDEO : C.TRACK_TYPE_AUDIO;
        showModes();
    }

    private void showModes() {
        if (!ownsPlayer()) return;
        Rows current = new Rows(trackType);
        rows = current;
        setDecoderNamesVisible(false);
        clearDecoderNames();
        List<DecoderMode> modes = player.getAvailableDecoderModes(trackType);
        String preferred = player.getPreferredDecoderName(trackType);
        DecoderMode selected = preferred.isEmpty() ? player.getDecoderMode(trackType) : null;
        binding.unavailable.setText(R.string.decoder_mode_unavailable);
        binding.unavailable.setVisibility(modes.isEmpty() ? View.VISIBLE : View.GONE);
        bindMode(binding.auto, DecoderMode.AUTO, modes, selected, current);
        bindMode(binding.hardware, DecoderMode.HARDWARE, modes, selected, current);
        bindMode(binding.software, DecoderMode.SOFTWARE, modes, selected, current);
        bindFfmpegMode(modes, selected, current);
        bindPreferredMode(preferred, !modes.isEmpty(), current);
    }

    private void bindFfmpegMode(List<DecoderMode> modes, DecoderMode selected, Rows current) {
        boolean mpvAudio = player.getEngine() == PlayerSetting.ENGINE_MPV && trackType == C.TRACK_TYPE_AUDIO;
        boolean needsMpvUpdate = mpvAudio && !player.supportsMpvAudioDecoderModes();
        int ffmpegDetail = mpvAudio ? R.string.decoder_mode_ffmpeg_audio_detail : R.string.decoder_mode_ffmpeg_detail;
        binding.ffmpeg.summary.setText(needsMpvUpdate ? R.string.decoder_mode_ffmpeg_audio_update : ffmpegDetail);
        bindMode(binding.ffmpeg, DecoderMode.FFMPEG, modes, selected, current);
        if (needsMpvUpdate) binding.ffmpeg.getRoot().setVisibility(View.VISIBLE);
        binding.ffmpeg.getRoot().setEnabled(!needsMpvUpdate);
    }

    private void bindPreferredMode(String preferred, boolean supported, Rows current) {
        unbindMode(binding.preferred);
        binding.preferred.getRoot().setEnabled(supported);
        binding.preferred.getRoot().setVisibility(supported ? View.VISIBLE : View.GONE);
        binding.preferred.getRoot().setSelected(!preferred.isEmpty());
        binding.preferred.summary.setText(getPreferredDecoderSummary(preferred));
        binding.preferred.getRoot().setContentDescription(binding.preferred.title.getText() + ", " + binding.preferred.summary.getText());
        binding.preferred.getRoot().setOnClickListener(view -> {
            if (rows == current && ownsPlayer() && view.isAttachedToWindow() && view.isShown() && view.isEnabled()) showDecoderNames();
        });
    }

    private String getPreferredDecoderSummary(String preferred) {
        Context context = binding.getRoot().getContext();
        if (preferred.isEmpty()) return context.getString(R.string.decoder_preferred_detail);
        if (player.getDecoderNames(trackType).contains(preferred)) return preferred;
        return context.getString(R.string.decoder_preferred_name_unavailable, preferred);
    }

    private void bindMode(ViewDecoderModeRowBinding row, DecoderMode mode, List<DecoderMode> modes, DecoderMode selected, Rows current) {
        // Rows are reused across tabs; discard a posted View click before assigning its new meaning.
        unbindMode(row);
        boolean shown = modes.contains(mode);
        row.getRoot().setVisibility(shown ? View.VISIBLE : View.GONE);
        row.getRoot().setSelected(mode == selected);
        row.getRoot().setContentDescription(row.title.getText() + ", " + row.summary.getText());
        if (shown) row.getRoot().setOnClickListener(view -> selectMode(current, row, view, mode));
    }

    private void selectMode(Rows current, ViewDecoderModeRowBinding row, View view, DecoderMode mode) {
        if (rows != current || !ownsPlayer() || view != row.getRoot() || !view.isAttachedToWindow()
                || !view.isShown() || !view.isEnabled()) return;
        if (mode == player.getDecoderMode(current.trackType()) && player.getPreferredDecoderName(current.trackType()).isEmpty()
                || !player.getAvailableDecoderModes(current.trackType()).contains(mode)) return;
        player.setDecoderMode(current.trackType(), mode);
        showModes();
    }

    private void showDecoderNames() {
        if (!ownsPlayer()) return;
        rows = new Rows(trackType);
        View focused = binding.decoderNames.findFocus();
        Object focusedName = focused == null ? null : focused.getTag();
        for (ViewDecoderModeRowBinding row : List.of(binding.auto, binding.hardware, binding.software, binding.ffmpeg, binding.preferred)) { unbindMode(row); row.getRoot().setVisibility(View.GONE); }
        clearDecoderNames();
        setDecoderNamesVisible(true);
        List<String> names = player.getDecoderNames(trackType);
        binding.unavailable.setText(R.string.decoder_preferred_unavailable);
        binding.unavailable.setVisibility(names.isEmpty() ? View.VISIBLE : View.GONE);
        View focus = bindDecoderNames(names, player.getPreferredDecoderName(trackType), focusedName);
        MaterialButton tab = trackType == C.TRACK_TYPE_AUDIO ? binding.tabAudio : binding.tabVideo;
        PlaybackDialogFocus.request(binding.getRoot(), focus == null ? tab : focus);
    }

    private View bindDecoderNames(List<String> names, String selected, Object focusedName) {
        View focus = null;
        View retainedFocus = null;
        for (String name : names) {
            boolean chosen = name.equals(selected);
            View row = addDecoderRow(name, chosen);
            if (name.equals(focusedName)) retainedFocus = row;
            if (focus == null || chosen) focus = row;
        }
        return retainedFocus == null ? focus : retainedFocus;
    }

    private View addDecoderRow(String name, boolean selected) {
        ViewDecoderModeRowBinding row = ViewDecoderModeRowBinding.inflate(LayoutInflater.from(binding.getRoot().getContext()), binding.decoderNames, false);
        View item = row.getRoot();
        LinearLayoutCompat.LayoutParams params = (LinearLayoutCompat.LayoutParams) item.getLayoutParams();
        if (binding.decoderNames.getChildCount() > 0) params.topMargin = ResUtil.dp2px(item.getContext(), 16);
        row.title.setText(name);
        row.summary.setVisibility(View.GONE);
        item.setTag(name);
        item.setSelected(selected);
        item.setContentDescription(name);
        Rows current = rows;
        item.setOnClickListener(view -> selectDecoderName(current, item, name));
        binding.decoderNames.addView(item);
        return item;
    }

    private void selectDecoderName(Rows current, View view, String name) {
        if (rows != current || !ownsPlayer() || !view.isAttachedToWindow() || !view.isShown() || !view.isEnabled()
                || !player.getDecoderNames(current.trackType()).contains(name)) return;
        player.setPreferredDecoderName(current.trackType(), name);
        closeDecoderNames();
    }

    private void clearDecoderNames() {
        for (int i = 0; i < binding.decoderNames.getChildCount(); i++) {
            View view = binding.decoderNames.getChildAt(i);
            view.cancelPendingInputEvents();
            view.setPressed(false);
            view.setEnabled(false);
            view.setOnClickListener(null);
        }
        binding.decoderNames.removeAllViews();
    }

    private void setDecoderNamesVisible(boolean visible) {
        binding.decoderNames.setVisibility(visible ? View.VISIBLE : View.GONE);
        backCallback.setEnabled(visible);
    }

    private void closeDecoderNames() {
        if (!ownsPlayer()) return;
        showModes();
        PlaybackDialogFocus.request(binding.getRoot(), binding.preferred.getRoot());
    }

    private record Rows(int trackType) {
    }
}
