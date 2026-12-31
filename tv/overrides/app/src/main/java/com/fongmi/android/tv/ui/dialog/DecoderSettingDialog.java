package com.fongmi.android.tv.ui.dialog;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogDecoderModeBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;

public final class DecoderSettingDialog {

    public static DecoderSettingDialog create() {
        return new DecoderSettingDialog();
    }

    public void show(FragmentActivity activity) {
        TvPlaybackSheetLaunch.enqueue(activity, DecoderSettingDialog.class,
                fragment -> fragment instanceof BottomSheet || fragment instanceof SideSheet,
                () -> Util.isFullscreenLand(activity) || Util.isLeanback() ? new SideSheet() : new BottomSheet(),
                () -> {});
    }

    private static DecoderSettingPanel createPanel(Fragment fragment, DialogDecoderModeBinding binding,
                                                    PlayerManager player, Runnable dismissStale) {
        return new DecoderSettingPanel(binding, player, dismissStale,
                () -> fragment.getView() == binding.getRoot()
                        && PlaybackDialog.isCurrentPlayer(fragment, player)
                        && ((PlaybackActivity) fragment.requireActivity()).ownsNativeTrackSelection(player));
    }

    public static final class BottomSheet extends BaseBottomSheetDialog {

        private DialogDecoderModeBinding binding;
        private DecoderSettingPanel panel;

        @Override
        protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
            return binding = DialogDecoderModeBinding.inflate(inflater, container, false);
        }

        @Override
        protected boolean limitsHeightToHalf() {
            return true;
        }

        @Override
        protected void initView() {
            PlaybackDialog.observe(this, this::bindPlayer);
        }

        private void bindPlayer(PlayerManager player) {
            if (panel != null) panel.release();
            panel = null;
            if (player == null || binding == null) return;
            panel = createPanel(this, binding, player, this::dismissAllowingStateLoss);
            panel.bind(this);
        }

        @Override
        public void onDestroyView() {
            if (panel != null) panel.release();
            panel = null;
            binding = null;
            super.onDestroyView();
        }
    }

    public static final class SideSheet extends BaseSideSheetDialog {

        private DialogDecoderModeBinding binding;
        private DecoderSettingPanel panel;

        @Override
        protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
            return binding = DialogDecoderModeBinding.inflate(inflater, container, false);
        }

        @Override
        protected void initView() {
            PlaybackDialog.observe(this, this::bindPlayer);
        }

        private void bindPlayer(PlayerManager player) {
            if (panel != null) panel.release();
            panel = null;
            if (player == null || binding == null) return;
            panel = createPanel(this, binding, player, this::dismissAllowingStateLoss);
            panel.bind(this);
        }

        @Override
        public void onDestroyView() {
            if (panel != null) panel.release();
            panel = null;
            binding = null;
            super.onDestroyView();
        }
    }
}
