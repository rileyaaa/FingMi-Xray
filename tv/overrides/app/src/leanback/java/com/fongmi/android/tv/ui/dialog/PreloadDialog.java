package com.fongmi.android.tv.ui.dialog;

import android.os.Bundle;
import android.content.DialogInterface;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogSpeedBinding;
import com.fongmi.android.tv.setting.PreloadSetting;
import com.fongmi.android.tv.ui.activity.SettingPreloadActivity;
import com.fongmi.android.tv.utils.FileUtil;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.SliderUtil;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class PreloadDialog extends BaseAlertDialog {

    public static final int THREADS = 0;
    public static final int SIZE = 1;
    public static final int TIME = 2;

    private DialogSpeedBinding binding;
    private final TvPreferenceDialogOwner owner = new TvPreferenceDialogOwner();
    private int type;

    public static void show(FragmentActivity activity, int type) {
        TvPlaybackSheetLaunch.enqueue(activity, PreloadDialog.class,
                fragment -> fragment instanceof PreloadDialog, () -> {
                    PreloadDialog dialog = new PreloadDialog();
                    Bundle args = new Bundle();
                    args.putInt("type", type);
                    dialog.setArguments(args);
                    return dialog;
                }, () -> {});
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogSpeedBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        type = requireArguments().getInt("type");
        binding.slider.setValueTo(getMax());
        binding.slider.setValueFrom(getMin());
        binding.slider.setStepSize(getStep());
        SliderUtil.setValue(binding.slider, getValue());
        binding.slider.setLabelFormatter(value -> format(Math.round(value)));
    }

    @Override
    protected void initEvent() {
        DialogSpeedBinding displayed = binding;
        int option = type;
        displayed.slider.addOnChangeListener((slider, value, fromUser) -> {
            if (fromUser && binding == displayed && slider == displayed.slider && owner.currentFocused(this)
                    && slider.isAttachedToWindow() && slider.isShown() && slider.isEnabled() && getActivity() instanceof SettingPreloadActivity activity)
                activity.setPreload(option, Math.round(SliderUtil.snap(slider, value)));
        });
        displayed.slider.setOnKeyListener((view, keyCode, event) -> {
            boolean enter = KeyUtil.isEnterKey(event);
            if (enter && binding == displayed && view == displayed.slider && owner.currentFocused(this)
                    && view.isAttachedToWindow() && view.isShown() && view.isEnabled()) {
                owner.retire();
                dismiss();
            }
            return enter;
        });
    }

    @Override
    public void onStart() {
        super.onStart();
        // Eligibility can change between the ordinary request and its queued
        // FragmentTransaction. Never leave a stale modal editing another mode.
        if (!(getActivity() instanceof SettingPreloadActivity activity && activity.supportsOption(type))) {
            owner.retire();
            if (!isStateSaved()) dismiss();
            return;
        }
        owner.begin(this);
        getDialog().getWindow().setBackgroundDrawableResource(android.R.color.transparent);
    }

    @Override
    public void onStop() {
        owner.retire();
        if (binding != null) TvPreferenceDialogOwner.cancelInput(binding.slider);
        super.onStop();
    }

    @Override
    public void onCancel(DialogInterface dialog) {
        owner.retire(dialog);
        super.onCancel(dialog);
    }

    @Override
    public void onDismiss(DialogInterface dialog) {
        owner.retire(dialog);
        super.onDismiss(dialog);
    }

    private int getMin() {
        if (type == THREADS) return PreloadSetting.MIN_THREADS;
        if (type == SIZE) return PreloadSetting.MIN_SIZE_MB;
        return PreloadSetting.MIN_TIME_SECONDS;
    }

    private int getMax() {
        if (type == THREADS) return PreloadSetting.MAX_THREADS;
        if (type == SIZE) return PreloadSetting.MAX_SIZE_MB;
        return PreloadSetting.MAX_TIME_SECONDS;
    }

    private int getStep() {
        if (type == SIZE) return PreloadSetting.STEP_SIZE_MB;
        if (type == TIME) return PreloadSetting.STEP_TIME_SECONDS;
        return 1;
    }

    private int getValue() {
        if (type == THREADS) return PreloadSetting.getThreads();
        if (type == SIZE) return PreloadSetting.getSizeMb();
        return PreloadSetting.getTimeSeconds();
    }

    private String format(int value) {
        if (type == THREADS) return getString(R.string.player_preload_threads_value, value);
        if (type == SIZE) return FileUtil.byteCountToDisplaySize(value * 1024L * 1024L);
        return getString(R.string.player_preload_time_value, value);
    }
}
