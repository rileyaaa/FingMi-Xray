package com.fongmi.android.tv.ui.dialog;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogRestoreBinding;
import com.fongmi.android.tv.ui.adapter.RestoreAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.Notify;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import java.io.File;
import java.io.IOException;

public class RestoreDialog extends BaseAlertDialog implements RestoreAdapter.OnClickListener {

    private DialogRestoreBinding binding;
    private RestoreAdapter adapter;
    private boolean restoring;

    public static RestoreDialog create() {
        return new RestoreDialog();
    }

    public void show(FragmentActivity activity) {
        show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogRestoreBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        adapter = new RestoreAdapter(this);
        binding.recycler.setAdapter(adapter);
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(false);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
    }

    private Listener activeHost() {
        FragmentActivity activity = getActivity();
        if (restoring || !(activity instanceof Listener listener) || activity.isFinishing()
                || activity.isDestroyed() || isStateSaved() || getDialog() == null
                || !getDialog().isShowing()) return null;
        return listener;
    }

    @Override
    public void onItemClick(File item) {
        Listener listener = activeHost();
        if (listener == null) return;
        restoring = true;
        dismiss();
        listener.restoreBackup(item);
    }

    @Override
    public void onDeleteClick(File item) {
        if (activeHost() == null) return;
        try {
            if (adapter.remove(item) == 0) dismiss();
        } catch (IOException | SecurityException e) {
            Notify.show(R.string.backup_delete_failed);
        }
    }

    @Override
    public boolean canSelect(RestoreAdapter displayed) {
        return displayed == adapter;
    }

    public interface Listener {

        void restoreBackup(File item);
    }

    @Override
    public void onStart() {
        super.onStart();
        if (adapter.getItemCount() == 0) dismiss();
        else setWidth(0.4f);
    }
}
