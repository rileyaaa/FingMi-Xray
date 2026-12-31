package com.fongmi.android.tv.ui.dialog;

import android.app.Dialog;
import android.content.DialogInterface;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;
import android.view.inputmethod.EditorInfo;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogSingleInputBinding;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.impl.UaListener;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.custom.CustomTextListener;
import com.github.catvod.utils.Util;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

public class UaDialog extends BaseAlertDialog {

    private static final String STATE_ALLOW_SHORTCUT = "ua_allow_shortcut";
    private static final String STATE_EDITED = "ua_edited";

    private DialogSingleInputBinding binding;
    private final TvPreferenceDialogOwner owner = new TvPreferenceDialogOwner();
    private boolean allowShortcut = true;
    private boolean edited;
    private boolean trackingEdits;

    public static void show(FragmentActivity activity) {
        new UaDialog().show(activity.getSupportFragmentManager(), null);
    }

    @NonNull
    @Override
    public Dialog onCreateDialog(@Nullable Bundle savedInstanceState) {
        owner.retire();
        trackingEdits = false;
        allowShortcut = savedInstanceState == null || savedInstanceState.getBoolean(STATE_ALLOW_SHORTCUT, true);
        edited = savedInstanceState != null && savedInstanceState.getBoolean(STATE_EDITED);
        return super.onCreateDialog(savedInstanceState);
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putBoolean(STATE_ALLOW_SHORTCUT, allowShortcut);
        outState.putBoolean(STATE_EDITED, edited);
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
        String text = Setting.getUa();
        binding.text.setText(text);
        binding.text.setSelection(TextUtils.isEmpty(text) ? 0 : text.length());
    }

    @Override
    protected void initEvent() {
        DialogSingleInputBinding displayed = binding;
        displayed.phone.setOnClickListener(view -> {
            if (binding == displayed && view == displayed.phone && owner.current(this)) LocalConnectDialog.show(requireActivity(), "settings");
        });
        displayed.positive.setOnClickListener(this::onPositive);
        displayed.negative.setOnClickListener(this::onNegative);
        displayed.text.addTextChangedListener(new CustomTextListener() {
            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                // Restoring the EditText from its view state is not a new edit.
                if (!trackingEdits || binding != displayed || !owner.current(UaDialog.this)) return;
                edited = true;
                if (s.length() == 0) allowShortcut = true;
                else if (s.length() > 1 || count == 0) allowShortcut = false;
            }
        });
        displayed.text.setOnEditorActionListener((textView, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE && binding == displayed && textView == displayed.text && owner.current(this)) displayed.positive.performClick();
            return true;
        });
    }

    private void onPositive(View view) {
        if (!owner.current(this) || binding == null || view != binding.positive || !view.isShown() || !view.isEnabled()
                || !(getActivity() instanceof UaListener listener)) return;
        String text = binding.text.getText().toString();
        String ua = text.trim();
        // A shortcut is not a template until the user finishes the edit.
        if (edited && allowShortcut && text.length() == 1) {
            if ("c".equalsIgnoreCase(text)) ua = Util.CHROME;
            else if ("o".equalsIgnoreCase(text)) ua = Util.OKHTTP;
        }
        owner.retire();
        listener.setUa(ua);
        dismiss();
    }

    private void onNegative(View view) {
        if (!owner.current(this) || binding == null || view != binding.negative) return;
        owner.retire();
        dismiss();
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onServerEvent(ServerEvent event) {
        if (event.type() != ServerEvent.Type.SETTING || !owner.current(this) || binding == null) return;
        binding.text.setText(event.text());
        binding.positive.performClick();
    }

    @Override
    public void onStart() {
        super.onStart();
        owner.begin(this);
        trackingEdits = true;
        setWidth(0.55f);
        EventBus.getDefault().register(this);
    }

    @Override
    public void onStop() {
        owner.retire();
        if (binding != null) TvPreferenceDialogOwner.cancelInput(binding.positive, binding.negative, binding.phone, binding.text);
        trackingEdits = false;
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