package com.fongmi.android.tv.ui.dialog;

import android.content.DialogInterface;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogBufferBinding;
import com.fongmi.android.tv.impl.BufferListener;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.SliderUtil;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class BufferDialog extends BaseAlertDialog {

    private DialogBufferBinding binding;
    private final TvPreferenceDialogOwner owner = new TvPreferenceDialogOwner();

    public static void show(FragmentActivity activity) {
        new BufferDialog().show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogBufferBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        SliderUtil.setValue(binding.slider, PlayerSetting.getBuffer());
    }

    @Override
    protected void initEvent() {
        DialogBufferBinding displayed = binding;
        displayed.slider.addOnChangeListener((slider, value, fromUser) -> {
            if (fromUser && binding == displayed && slider == displayed.slider && owner.current(this)
                    && slider.isShown() && slider.isEnabled() && getActivity() instanceof BufferListener listener)
                listener.setBuffer(Math.round(SliderUtil.snap(slider, value)));
        });
        displayed.slider.setOnKeyListener((view, keyCode, event) -> {
            boolean enter = KeyUtil.isEnterKey(event);
            if (enter && binding == displayed && view == displayed.slider && owner.current(this)) {
                owner.retire();
                dismiss();
            }
            return enter;
        });
    }

    @Override
    public void onStart() {
        super.onStart();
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
}
