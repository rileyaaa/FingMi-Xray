package com.fongmi.android.tv.ui.dialog;

import android.content.DialogInterface;
import android.text.TextUtils;
import android.view.View;
import android.view.inputmethod.EditorInfo;

import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogSingleInputBinding;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.impl.DanmakuListener;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

public class DanmakuApiDialog extends BaseAlertDialog {

    private DialogSingleInputBinding binding;
    private final TvPreferenceDialogOwner owner = new TvPreferenceDialogOwner();

    public static void show(FragmentActivity activity) {
        new DanmakuApiDialog().show(activity.getSupportFragmentManager(), null);
    }

    public static void show(Fragment fragment) {
        new DanmakuApiDialog().show(fragment.getChildFragmentManager(), null);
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
        String value = binding.text.getText().toString().trim();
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
