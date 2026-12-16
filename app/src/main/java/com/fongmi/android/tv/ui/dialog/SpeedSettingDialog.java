package com.fongmi.android.tv.ui.dialog;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.DialogFragment;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogSpeedSettingBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;

public final class SpeedSettingDialog {

    public static SpeedSettingDialog create() {
        return new SpeedSettingDialog();
    }

    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof BottomSheet || fragment instanceof SideSheet) return;
        DialogFragment dialog = Util.isFullscreenLand(activity) || Util.isLeanback() ? new SideSheet() : new BottomSheet();
        dialog.show(manager, null);
    }

    private static SpeedSettingPanel createPanel(Fragment fragment, DialogSpeedSettingBinding binding, PlayerManager player, Runnable refresh) {
        return new SpeedSettingPanel(binding, player, () -> fragment.getView() == binding.getRoot()
                && PlaybackDialog.isCurrentPlayer(fragment, player)
                && (!Util.isLeanback() || ((PlaybackActivity) fragment.requireActivity()).ownsNativeTrackSelection(player)), refresh);
    }

    public static final class BottomSheet extends BaseBottomSheetDialog {

        private DialogSpeedSettingBinding binding;
        private SpeedSettingPanel panel;

        @Override
        protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
            return binding = DialogSpeedSettingBinding.inflate(inflater, container, false);
        }

        @Override
        protected int getMaxHeight() {
            return ResUtil.getScreenHeight() / 2;
        }

        @Override
        protected void initView() {
            PlaybackDialog.observe(this, this::bindPlayer);
        }

        private void bindPlayer(PlayerManager player) {
            if (panel != null) panel.release();
            panel = null;
            if (player == null || binding == null) return;
            panel = createPanel(this, binding, player, () -> bindPlayer(player));
            panel.bind();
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

        private DialogSpeedSettingBinding binding;
        private SpeedSettingPanel panel;

        @Override
        protected int getWidth() {
            return Math.min(ResUtil.dp2px(440), ResUtil.getScreenWidth() / 3 + ResUtil.dp2px(20));
        }

        @Override
        protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
            return binding = DialogSpeedSettingBinding.inflate(inflater, container, false);
        }

        @Override
        protected void initView() {
            PlaybackDialog.observe(this, this::bindPlayer);
        }

        private void bindPlayer(PlayerManager player) {
            if (panel != null) panel.release();
            panel = null;
            if (player == null || binding == null) return;
            panel = createPanel(this, binding, player, () -> bindPlayer(player));
            panel.bind();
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
