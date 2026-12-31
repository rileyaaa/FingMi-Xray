package com.fongmi.android.tv.ui.dialog;

import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.activity.ComponentDialog;
import androidx.activity.OnBackPressedCallback;
import androidx.fragment.app.DialogFragment;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.lifecycle.Observer;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;
import com.google.android.material.color.MaterialColors;

final class PlaybackDialog {

    private PlaybackDialog() {
    }

    static View addActionRow(ViewGroup parent, CharSequence label, View.OnClickListener listener) {
        View row = LayoutInflater.from(parent.getContext()).inflate(R.layout.item_playback_action, parent, false);
        TextView text = row.findViewById(R.id.text);
        text.setText(label);
        row.setOnClickListener(listener);
        if (parent.getChildCount() > 0) {
            ViewGroup.MarginLayoutParams params = (ViewGroup.MarginLayoutParams) row.getLayoutParams();
            params.topMargin = getActionSpacing(parent);
        }
        parent.addView(row);
        return row;
    }

    static int getActionSpacing(View view) {
        return ResUtil.dp2px(view.getResources().getInteger(R.integer.playback_action_spacing));
    }

    static void markActionSelected(View row) {
        row.setSelected(true);
        TextView text = row instanceof TextView button ? button : row.findViewById(R.id.text);
        text.setCompoundDrawablesRelativeWithIntrinsicBounds(0, 0, R.drawable.ic_action_check, 0);
        text.setCompoundDrawableTintList(ColorStateList.valueOf(MaterialColors.getColor(text, androidx.appcompat.R.attr.colorPrimary)));
    }

    static void bindBackCallback(DialogFragment owner, OnBackPressedCallback callback) {
        if (owner.requireDialog() instanceof ComponentDialog dialog) dialog.getOnBackPressedDispatcher().addCallback(owner.getViewLifecycleOwner(), callback);
    }

    static void observe(Fragment fragment, Observer<PlayerManager> observer) {
        PlaybackActivity activity = (PlaybackActivity) fragment.requireActivity();
        View view = fragment.requireView();
        view.setVisibility(View.INVISIBLE);
        activity.getPlaybackPlayerState().observe(fragment.getViewLifecycleOwner(), player -> {
            view.setVisibility(player == null ? View.INVISIBLE : View.VISIBLE);
            observer.onChanged(player);
        });
    }

    static boolean isCurrentPlayer(Fragment fragment, PlayerManager player) {
        return player != null && fragment.isAdded() && ((PlaybackActivity) fragment.requireActivity()).getPlaybackPlayerState().getValue() == player;
    }

    static boolean ownsSearchPlayback(Fragment fragment, PlayerManager player) {
        if (!isCurrentPlayer(fragment, player) || player.isEmpty()) return false;
        // During a TV handoff LiveData can still publish the old player until the next resume.
        return !Util.isLeanback() || (fragment.getView() != null &&
                ((PlaybackActivity) fragment.requireActivity()).ownsNativeTrackSelection(player));
    }

    // A retained manager may already own another episode when the chooser returns.
    // Persist only the PlaySpec's opaque identity, never the media URL or its client.
    static final class DocumentTarget {
        private String expected;

        boolean begin(Fragment fragment, PlayerManager player) {
            if (!isCurrentPlayer(fragment, player)) return false;
            if (!Util.isLeanback()) return true;
            expected = player.getDocumentId();
            return expected != null;
        }

        boolean beginLocalPicker(Fragment fragment, PlayerManager player) {
            return expected == null && begin(fragment, player);
        }

        boolean hasLocalPicker() {
            return expected != null;
        }

        boolean matchesLocalPicker(PlayerManager player) {
            return expected != null && player != null && expected.equals(player.getDocumentId());
        }

        void cancelLocalPicker() {
            expected = null;
        }

        boolean consume(PlayerManager player) {
            String previous = expected;
            expected = null;
            return !Util.isLeanback() || previous != null && previous.equals(player.getDocumentId());
        }

        void restore(@Nullable Bundle state) {
            if (state != null) expected = state.getString("documentTarget");
        }

        void save(Bundle state) {
            if (expected != null) state.putString("documentTarget", expected);
        }
    }

    static TrackSelectionGuard captureTrackSelection(Fragment fragment, PlayerManager player) {
        boolean tv = Util.isLeanback();
        boolean optical = tv && player.isOpticalTrackPlayback();
        return new TrackSelectionGuard(fragment, player, tv, optical, tv && !optical ? player.captureTrackSelectionScope() : null);
    }

    static TrackSelectionGuard captureSubtitleSettings(Fragment fragment, PlayerManager player) {
        boolean tv = Util.isLeanback();
        boolean optical = tv && player.isOpticalTrackPlayback();
        return new TrackSelectionGuard(fragment, player, tv, optical, tv && !optical ? player.captureSubtitleSettingsScope() : null);
    }

    record TrackSelectionGuard(Fragment fragment, PlayerManager player, boolean tv, boolean optical,
                               @Nullable PlayerManager.TrackSelectionScope scope) {
        boolean isCurrent() {
            if (!isCurrentPlayer(fragment, player)) return false;
            if (!tv) return true;
            if (fragment.getView() == null || player.isReleased()) return false;
            if (optical) return player.isOpticalTrackPlayback();
            return ownsNativeSettingsView() && player.isCurrentTrackSelectionScope(scope);
        }

        boolean isSettingsCurrent() {
            if (!tv || optical) return isCurrent();
            return ownsNativeSettingsView() && player.isCurrentSubtitleSettingsScope(scope);
        }

        boolean ownsNativeSettingsView() {
            return isCurrentPlayer(fragment, player) && fragment.getView() != null &&
                    ((PlaybackActivity) fragment.requireActivity()).ownsNativeTrackSelection(player);
        }
    }

    static boolean usesSideSheet(FragmentActivity activity) {
        return Util.isLeanback() || ResUtil.isLand(activity);
    }
}
