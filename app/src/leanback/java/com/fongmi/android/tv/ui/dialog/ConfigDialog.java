package com.fongmi.android.tv.ui.dialog;

import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;
import android.view.inputmethod.EditorInfo;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.api.config.WallConfig;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.databinding.DialogConfigBinding;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.impl.ConfigListener;
import com.fongmi.android.tv.ui.custom.CustomTextListener;
import com.fongmi.android.tv.utils.FileChooser;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.UrlUtil;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

public class ConfigDialog extends BaseAlertDialog {

    private static final String ARG_TYPE = "type";
    private static final String ARG_EDIT = "edit";
    private static final String STATE_EDIT_SOURCE = "config_edit_source";
    private static final int NO_TYPE = -1;

    private DialogConfigBinding binding;
    private boolean append = true;
    private boolean edit;
    private boolean restored;
    private byte[] editSource;
    private String url;
    private int type = NO_TYPE;
    private long fileChoiceVersion;

    public static ConfigDialog create() {
        ConfigDialog dialog = new ConfigDialog();
        Bundle args = new Bundle();
        args.putInt(ARG_TYPE, 0);
        dialog.setArguments(args);
        return dialog;
    }

    public ConfigDialog vod() {
        return type(0);
    }

    public ConfigDialog live() {
        return type(1);
    }

    public ConfigDialog wall() {
        return type(2);
    }

    private ConfigDialog type(int type) {
        requireArguments().putInt(ARG_TYPE, type);
        return this;
    }

    public ConfigDialog edit() {
        requireArguments().putBoolean(ARG_EDIT, true);
        return this;
    }

    public void show(FragmentActivity activity) {
        show(activity.getSupportFragmentManager(), null);
    }

    @NonNull
    @Override
    public Dialog onCreateDialog(@Nullable Bundle savedInstanceState) {
        restored = savedInstanceState != null;
        editSource = restored ? savedInstanceState.getByteArray(STATE_EDIT_SOURCE) : null;
        return super.onCreateDialog(savedInstanceState);
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        if (editSource != null) outState.putByteArray(STATE_EDIT_SOURCE, editSource);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogConfigBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        readMode();
        binding.text.setText(url = getUrl());
        if (edit && hasSourceType() && !restored) editSource = sourceFingerprint(url);
        binding.text.setSelection(TextUtils.isEmpty(url) ? 0 : url.length());
        binding.positive.setText(edit ? R.string.dialog_edit : R.string.dialog_positive);
        binding.positive.setEnabled(hasSourceType());
        binding.choose.setEnabled(hasSourceType());
        binding.phone.setEnabled(hasSourceType());
    }

    @SuppressWarnings("deprecation")
    private void readMode() {
        // The framework can recreate this dialog without calling the fluent setup methods.
        Bundle args = getArguments();
        Object selected = args == null ? null : args.get(ARG_TYPE);
        Object editing = args == null ? null : args.get(ARG_EDIT);
        type = selected instanceof Integer value && (editing == null || editing instanceof Boolean) ? value : NO_TYPE;
        edit = Boolean.TRUE.equals(editing);
    }

    private boolean hasSourceType() {
        return type >= 0 && type <= 2;
    }

    private byte[] sourceFingerprint(String source) {
        try {
            // Save ownership across recreation without storing another copy of the source URL.
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update((byte) type);
            return digest.digest((source == null ? "" : source).getBytes(StandardCharsets.UTF_8));
        } catch (NoSuchAlgorithmException ignored) {
            return null;
        }
    }

    private boolean canApply() {
        return canApply(getUrl(), false);
    }

    private boolean canApply(String currentUrl, boolean explain) {
        FragmentActivity activity = getActivity();
        if (!hasSourceType() || !isAdded() || isStateSaved() || !(activity instanceof ConfigListener)
                || activity.isFinishing() || activity.isDestroyed() || getDialog() == null || !getDialog().isShowing()) return false;
        if (!edit) return true;
        byte[] currentSource = sourceFingerprint(currentUrl);
        if (editSource != null && currentSource != null && MessageDigest.isEqual(editSource, currentSource)) return true;
        if (explain) Notify.show(R.string.dialog_source_edit_changed);
        return false;
    }

    @Override
    protected void initEvent() {
        binding.phone.setOnClickListener(view -> {
            if (canApply(getUrl(), true)) LocalConnectDialog.show(requireActivity(), "settings");
        });
        binding.choose.setOnClickListener(this::onChoose);
        binding.positive.setOnClickListener(this::onPositive);
        binding.negative.setOnClickListener(this::onNegative);
        binding.text.addTextChangedListener(new CustomTextListener() {
            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                detect(s.toString());
            }
        });
        binding.text.setOnEditorActionListener((textView, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE) binding.positive.performClick();
            return true;
        });
    }

    private String getUrl() {
        return switch (type) {
            case 0 -> VodConfig.getUrl();
            case 1 -> LiveConfig.getUrl();
            case 2 -> WallConfig.getUrl();
            default -> "";
        };
    }

    private void onChoose(View view) {
        if (!canApply(getUrl(), true)) return;
        fileChoiceVersion++;
        FileChooser.from(launcher).show();
    }

    private void detect(String s) {
        if (append && "h".equalsIgnoreCase(s)) {
            append = false;
            binding.text.append("ttp://");
        } else if (append && "f".equalsIgnoreCase(s)) {
            append = false;
            binding.text.append("ile://");
        } else if (append && "a".equalsIgnoreCase(s)) {
            append = false;
            binding.text.append("ssets://");
        } else if (s.length() > 1) {
            append = false;
        } else if (s.isEmpty()) {
            append = true;
        }
    }

    private void onPositive(View view) {
        String currentUrl = getUrl();
        if (!canApply(currentUrl, true)) return;
        String name = binding.name.getText().toString().trim();
        String text = binding.text.getText().toString().trim();
        // Editing an existing row has a persistent side effect before the
        // SettingActivity loader runs. Obtain permission before that side effect.
        long revision = ++fileChoiceVersion;
        if (edit && text.startsWith("file")) {
            DialogConfigBinding owner = binding;
            java.util.function.BooleanSupplier current = () -> binding == owner && fileChoiceVersion == revision
                    && canApply() && TextUtils.equals(currentUrl, getUrl())
                    && TextUtils.equals(name, owner.name.getText().toString().trim())
                    && TextUtils.equals(text, owner.text.getText().toString().trim());
            PermissionUtil.requestFile(requireActivity(), current, granted -> {
                if (!current.getAsBoolean()) return;
                fileChoiceVersion++;
                if (granted) commit(currentUrl, name, text);
                else Notify.show(R.string.error_file_open);
            });
            return;
        }
        commit(currentUrl, name, text);
    }

    private void commit(String currentUrl, String name, String text) {
        if (edit && (type == 0 || type == 1) && !text.isEmpty() && !TextUtils.equals(currentUrl, text)) {
            // A changed VOD/live URL becomes the restart default only after a
            // successful load. Edit a detached row, preserving its ID for a
            // new URL without overwriting any existing target row.
            Config previous = null;
            Config target = null;
            for (Config item : Config.getAll(type)) {
                if (TextUtils.equals(item.getUrl(), currentUrl)) previous = item;
                if (TextUtils.equals(item.getUrl(), text)) target = item;
            }
            Config input = target != null ? target : previous;
            // A first VOD set needs the normal registered ID for history/keep.
            if (input == null) input = type == 0 ? Config.find(text, type) : Config.create(type);
            input.url(text);
            if (!name.isEmpty()) input.name(name);
            ((ConfigListener) requireActivity()).setConfig(input);
            dismiss();
            return;
        }
        if (edit) Config.find(currentUrl, type).url(text).update();
        if (text.isEmpty()) Config.delete(edit ? currentUrl : url, type);
        if (name.isEmpty()) ((ConfigListener) requireActivity()).setConfig(Config.find(text, type));
        else ((ConfigListener) requireActivity()).setConfig(Config.find(text, name, type));
        dismiss();
    }

    private void onNegative(View view) {
        dismiss();
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onServerEvent(ServerEvent event) {
        if (event.type() != ServerEvent.Type.SETTING || !canApply()) return;
        binding.name.setText(event.name());
        binding.text.setText(event.text());
        binding.text.setSelection(binding.text.getText().length());
    }

    @Override
    public void onStart() {
        super.onStart();
        setWidth(0.55f);
        EventBus.getDefault().register(this);
    }

    @Override
    public void onStop() {
        super.onStop();
        EventBus.getDefault().unregister(this);
    }

    private final ActivityResultLauncher<Intent> launcher = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), result -> {
        Intent data = result.getData();
        if (result.getResultCode() != Activity.RESULT_OK || data == null || !canApply()) return;
        long version = fileChoiceVersion;
        DialogConfigBinding owner = binding;
        FileChooser.getFileUri(data.getData(), () -> fileChoiceVersion == version && binding == owner && canApply(),
                this::setConfig, () -> {});
    });

    private void setConfig(Uri uri) {
        if (!canApply()) return;
        ((ConfigListener) requireActivity()).setConfig(Config.find(UrlUtil.toLocalUrl(uri), type));
        dismiss();
    }
}
