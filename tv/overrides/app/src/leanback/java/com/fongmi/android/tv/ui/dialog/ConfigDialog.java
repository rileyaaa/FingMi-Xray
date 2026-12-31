package com.fongmi.android.tv.ui.dialog;

import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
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
    private byte[] pendingFileChoice;
    private static final String STATE_FILE_CHOICE = "config_file_choice";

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
        pendingFileChoice = restored ? savedInstanceState.getByteArray(STATE_FILE_CHOICE) : null;
        return super.onCreateDialog(savedInstanceState);
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        if (editSource != null) outState.putByteArray(STATE_EDIT_SOURCE, editSource);
        if (pendingFileChoice != null) outState.putByteArray(STATE_FILE_CHOICE, pendingFileChoice);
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
            Config active = switch (type) {
                case 0 -> VodConfig.get().getConfig();
                case 1 -> LiveConfig.get().getConfig();
                case 2 -> WallConfig.get().getConfig();
                default -> null;
            };
            if (active == null || !TextUtils.equals(active.getUrl(), source)) return null;
            // A deleted/restored source can have the same URL but belong to
            // a different row. Bind both the live selection and the stored
            // row, even while a permission or document picker is outstanding.
            int storedId = 0;
            if (!TextUtils.isEmpty(source)) for (Config item : Config.getAll(type)) {
                if (!TextUtils.equals(item.getUrl(), source)) continue;
                storedId = item.getId();
                break;
            }
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update((byte) type);
            digest.update(java.nio.ByteBuffer.allocate(8).putInt(active.getId()).putInt(storedId).array());
            return digest.digest((source == null ? "" : source).getBytes(StandardCharsets.UTF_8));
        } catch (NoSuchAlgorithmException | RuntimeException ignored) {
            // A source store being replaced is not an owner match.
            return null;
        }
    }

    private boolean ownsSource(byte[] expected, String source) {
        byte[] actual = sourceFingerprint(source);
        return expected != null && actual != null && MessageDigest.isEqual(expected, actual);
    }

    private boolean canApply() {
        return canApply(getUrl(), false);
    }

    private boolean canApply(String currentUrl, boolean explain) {
        FragmentActivity activity = getActivity();
        if (!hasSourceType() || !isAdded() || isStateSaved() || !(activity instanceof ConfigListener)
                || activity.isFinishing() || activity.isDestroyed() || getDialog() == null || !getDialog().isShowing()) return false;
        if (!edit) return true;
        if (ownsSource(editSource, currentUrl)) return true;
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
        if (pendingFileChoice != null) return;
        pendingFileChoice = choiceFingerprint();
        if (pendingFileChoice == null) return;
        fileChoiceVersion++;
        try {
            FileChooser.from(launcher).show();
        } catch (android.content.ActivityNotFoundException | IllegalStateException e) {
            pendingFileChoice = null;
            Notify.show(R.string.error_file_open);
        }
    }

    private byte[] choiceFingerprint() {
        try {
            byte[] source = sourceFingerprint(getUrl());
            if (source == null) return null;
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            digest.update(source);
            digest.update((byte) (edit ? 1 : 0));
            for (String value : new String[]{binding.name.getText().toString().trim(),
                    binding.text.getText().toString().trim()}) {
                byte[] data = (value == null ? "" : value).getBytes(StandardCharsets.UTF_8);
                digest.update(java.nio.ByteBuffer.allocate(4).putInt(data.length).array());
                digest.update(data);
            }
            return digest.digest();
        } catch (NoSuchAlgorithmException ignored) {
            return null;
        }
    }

    private boolean ownsChoice(byte[] expected) {
        if (expected == null || !canApply()) return false;
        byte[] actual = choiceFingerprint();
        return actual != null && MessageDigest.isEqual(expected, actual);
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
        // Creating or editing a local source can add a history row before
        // the Activity loader. Do not commit any such row without normal permission.
        long revision = ++fileChoiceVersion;
        if (text.startsWith("file")) {
            byte[] source = sourceFingerprint(currentUrl);
            if (source == null) return;
            DialogConfigBinding owner = binding;
            java.util.function.BooleanSupplier current = () -> binding == owner && fileChoiceVersion == revision
                    && canApply() && TextUtils.equals(currentUrl, getUrl()) && ownsSource(source, currentUrl)
                    && TextUtils.equals(name, owner.name.getText().toString().trim())
                    && TextUtils.equals(text, owner.text.getText().toString().trim());
            Runnable failed = () -> {
                if (!current.getAsBoolean()) return;
                fileChoiceVersion++;
                Notify.show(R.string.error_file_open);
            };
            try {
                PermissionUtil.requestFile(requireActivity(), current, granted -> {
                    if (!current.getAsBoolean()) return;
                    fileChoiceVersion++;
                    if (granted) commit(currentUrl, name, text);
                    else Notify.show(R.string.error_file_open);
                }, failed);
            } catch (RuntimeException failure) {
                if (current.getAsBoolean()) failed.run();
                else throw failure;
            }
            return;
        }
        commit(currentUrl, name, text);
    }

    private void commit(String currentUrl, String name, String text) {
        if (type == 2 && text.isEmpty()) {
            // An explicit clear is a normal wallpaper operation. Let its
            // owner retire pending work and select the built-in appearance.
            ((ConfigListener) requireActivity()).setConfig(Config.create(type).url(""));
            dismiss();
            return;
        }
        if (!text.isEmpty() && (type == 1 || type == 2 || edit && type == 0 && !TextUtils.equals(currentUrl, text))) {
            // Any live candidate, changed VOD URL, or custom wallpaper becomes the restart
            // default only after a successful load. Work with detached rows;
            // preserve the edited ID or the exact existing target, never
            // insert or rewrite an unvalidated live/wallpaper history row.
            Config previous = null;
            Config target = null;
            for (Config item : Config.getAll(type)) {
                if (edit && TextUtils.equals(item.getUrl(), currentUrl)) previous = item;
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
        byte[] choice = pendingFileChoice;
        pendingFileChoice = null;
        Intent data = result.getData();
        if (result.getResultCode() != Activity.RESULT_OK || data == null || !ownsChoice(choice)
                || !FileChooser.isFileSource(data.getData())) return;
        long version = ++fileChoiceVersion;
        DialogConfigBinding owner = binding;
        java.util.function.BooleanSupplier current = () -> fileChoiceVersion == version
                && binding == owner && ownsChoice(choice);
        // The Activity would ask for this same ordinary local-file permission
        // after receiving a file:// source. Check it before publishing the selected
        // import or touching any source history; never save a denied selection.
        Runnable failed = () -> {
            if (!current.getAsBoolean()) return;
            fileChoiceVersion++;
            Notify.show(R.string.error_file_open);
        };
        try {
            PermissionUtil.requestFile(requireActivity(), current, granted -> {
                if (!current.getAsBoolean()) return;
                long accepted = ++fileChoiceVersion;
                if (!granted) {
                    Notify.show(R.string.error_file_open);
                    return;
                }
                java.util.function.BooleanSupplier authorized = () -> fileChoiceVersion == accepted
                        && binding == owner && ownsChoice(choice);
                FileChooser.getFileUri(data.getData(), authorized, uri -> {
                    if (!authorized.getAsBoolean()) return;
                    fileChoiceVersion++;
                    String selected = UrlUtil.toLocalUrl(uri);
                    String currentUrl = getUrl();
                    String name = owner.name.getText().toString().trim();
                    if (!selected.isEmpty() && (type == 2 || edit && (type == 0 || type == 1) && !TextUtils.equals(currentUrl, selected))) {
                        // The ordinary edit path keeps a previous source row detached until load succeeds.
                        commit(currentUrl, name, selected);
                    } else {
                        // Selecting an ordinary file confirms the same displayed
                        // name field as the typed-source action. Leave the
                        // existing row/load owner and write timing unchanged.
                        Config input = name.isEmpty() ? Config.find(selected, type) : Config.find(selected, name, type);
                        ((ConfigListener) requireActivity()).setConfig(input);
                        dismiss();
                    }
                }, () -> {});
            }, failed);
        } catch (RuntimeException failure) {
            if (current.getAsBoolean()) failed.run();
            else throw failure;
        }
    });
}
