package com.fongmi.android.tv.ui.dialog;

import android.app.Dialog;
import android.os.Bundle;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.databinding.DialogHistoryBinding;
import com.fongmi.android.tv.impl.ConfigListener;
import com.fongmi.android.tv.ui.adapter.ConfigAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.Notify;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class HistoryDialog extends BaseAlertDialog implements ConfigAdapter.OnClickListener {

    private static final String ARG_TYPE = "history_type";
    private static final String ARG_READ_ONLY = "history_read_only";

    private DialogHistoryBinding binding;
    private ConfigAdapter adapter;
    private boolean readOnly = true;
    private int type = -1;

    public static HistoryDialog create() {
        HistoryDialog dialog = new HistoryDialog();
        Bundle args = new Bundle();
        args.putInt(ARG_TYPE, 0);
        args.putBoolean(ARG_READ_ONLY, false);
        dialog.setArguments(args);
        return dialog;
    }

    public HistoryDialog vod() {
        return withType(0);
    }

    public HistoryDialog live() {
        return withType(1);
    }

    public HistoryDialog wall() {
        return withType(2);
    }

    private HistoryDialog withType(int type) {
        requireArguments().putInt(ARG_TYPE, type);
        return this;
    }

    public HistoryDialog readOnly() {
        requireArguments().putBoolean(ARG_READ_ONLY, true);
        return this;
    }

    public void show(FragmentActivity activity) {
        show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogHistoryBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        adapter = null;
        Bundle args = getArguments();
        // An older saved dialog has no tab or edit mode. Do not turn it into editable VOD history.
        if (args == null) return;
        type = args.getInt(ARG_TYPE, -1);
        readOnly = args.getBoolean(ARG_READ_ONLY, true);
        if (type < 0 || type > 2) return;
        adapter = new ConfigAdapter(this);
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(false);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        binding.recycler.setAdapter(adapter.readOnly(readOnly).addAll(type));
    }

    private FragmentActivity activeHost() {
        Dialog dialog = getDialog();
        FragmentActivity activity = getActivity();
        if (!isAdded() || isStateSaved() || dialog == null || !dialog.isShowing()
                || activity == null || activity.isFinishing() || activity.isDestroyed()) return null;
        return activity;
    }

    private boolean ownsItem(Config item) {
        return adapter != null && item != null && item.getType() == type && adapter.containsItem(item);
    }

    private boolean closeReadFailure() {
        if (adapter == null || !adapter.hasReadFailure()) return false;
        // The failed snapshot cannot accept any more callbacks. A normal
        // reopen can read fresh rows; do not reinterpret failure as empty.
        adapter = null;
        Notify.show(R.string.error_config_get);
        dismiss();
        return true;
    }

    @Override
    public void onTextClick(Config item) {
        if (!ownsItem(item) || !(activeHost() instanceof ConfigListener listener) || closeReadFailure()) return;
        Config current = adapter.resolveItem(item);
        if (closeReadFailure()) return;
        if (current == null) {
            int count = adapter.refresh(type);
            if (!closeReadFailure() && count == 0) dismiss();
            return;
        }
        listener.setConfig(current);
        dismiss();
    }

    @Override
    public void onDeleteClick(Config item) {
        if (readOnly || !ownsItem(item) || activeHost() == null || closeReadFailure()) return;
        int count = adapter.remove(item);
        if (!closeReadFailure() && count == 0) dismiss();
    }

    @Override
    public void onStart() {
        super.onStart();
        if (closeReadFailure()) return;
        if (adapter == null || adapter.getItemCount() == 0) dismiss();
        else setWidth(0.4f);
    }
}
