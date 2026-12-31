package com.fongmi.android.tv.ui.dialog;

import android.app.Dialog;
import android.content.DialogInterface;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;
import android.view.inputmethod.EditorInfo;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogSingleInputBinding;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.impl.DanmakuListener;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.ui.custom.CustomTextListener;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

public class DanmakuApiDialog extends BaseAlertDialog {

    private static final String STATE_EXPLICIT_VALUE = "danmakuApiExplicitValue";

    private DialogSingleInputBinding binding;
    private boolean explicitValue;
    private final TvPreferenceDialogOwner owner = new TvPreferenceDialogOwner();

    public static void show(FragmentActivity activity) {
        new DanmakuApiDialog().show(activity.getSupportFragmentManager(), null);
    }

    public static void show(Fragment fragment) {
        new DanmakuApiDialog().show(fragment.getChildFragmentManager(), null);
    }

    @NonNull
    @Override
    public Dialog onCreateDialog(@Nullable Bundle state) {
        explicitValue = state != null && state.getBoolean(STATE_EXPLICIT_VALUE);
        return super.onCreateDialog(state);
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle state) {
        super.onSaveInstanceState(state);
        // The standard EditText already restores its own text. Do not store
        // another copy of the provider URL with the dialog's UI state.
        state.putBoolean(STATE_EXPLICIT_VALUE, explicitValue);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogSingleInputBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        String text;
        binding.text.setHint(R.string.danmaku_api);
        binding.text.setText(text = DanmakuSetting.getEffectiveApiUrl());
        binding.text.setSelection(TextUtils.isEmpty(text) ? 0 : text.length());
    }

    @Override
    protected void initEvent() {
        DialogSingleInputBinding displayed = binding;
        displayed.text.addTextChangedListener(new CustomTextListener() {
            private String previous = displayed.text.getText().toString();

            @Override
            public void onTextChanged(CharSequence text, int start, int before, int count) {
                String next = text.toString();
                // Initial binding and standard view-state restoration do not
                // turn the displayed inherited provider into a global choice.
                if (binding == displayed && owner.current(DanmakuApiDialog.this) && !previous.equals(next))
                    explicitValue = true;
                previous = next;
            }
        });
        displayed.phone.setOnClickListener(view -> {
            if (binding == displayed && view == displayed.phone && owner.current(this)) LocalConnectDialog.show(requireActivity(), "settings");
        });
        displayed.positive.setOnClickListener(this::onPositive);
        displayed.negative.setOnClickListener(this::onNegative);
        displayed.text.setOnEditorActionListener((textView, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE && binding == displayed && textView == displayed.text && owner.current(this)) displayed.positive.performClick();
            return true;
        });
    }

    private void onPositive(View view) {
        if (!owner.current(this) || binding == null || view != binding.positive || !view.isShown() || !view.isEnabled()) return;
        DanmakuListener listener = getListener();
        if (listener == null) return;
        // The field displays the effective (possibly inherited) API. Only
        // an actual edit/explicit value should replace the global override.
        String value = explicitValue ? binding.text.getText().toString().trim() : DanmakuSetting.getApiUrl();
        owner.retire();
        listener.setDanmakuApi(value);
        dismiss();
    }

    private DanmakuListener getListener() {
        Fragment parent = getParentFragment();
        if (parent instanceof DanmakuListener listener) return listener;
        return getActivity() instanceof DanmakuListener listener ? listener : null;
    }

    private void onNegative(View view) {
        if (!owner.current(this) || binding == null || view != binding.negative) return;
        owner.retire();
        dismiss();
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onServerEvent(ServerEvent event) {
        if (event.type() != ServerEvent.Type.SETTING || !owner.current(this) || binding == null) return;
        // The current explicit input event still counts as a choice, even when
        // its supplied value matches the displayed inherited one.
        explicitValue = true;
        binding.text.setText(event.text());
        binding.positive.performClick();
    }

    @Override
    public void onStart() {
        super.onStart();
        owner.begin(this);
        setWidth(0.55f);
        EventBus.getDefault().register(this);
    }

    @Override
    public void onStop() {
        owner.retire();
        if (binding != null) TvPreferenceDialogOwner.cancelInput(binding.positive, binding.negative, binding.phone, binding.text);
        super.onStop();
        EventBus.getDefault().unregister(this);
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
