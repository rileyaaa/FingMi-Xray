package com.fongmi.android.tv.ui.dialog;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogRestoreBinding;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.db.TvBackupSelection;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.ui.adapter.RestoreAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.Notify;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class RestoreDialog extends BaseAlertDialog implements RestoreAdapter.OnClickListener {

    private DialogRestoreBinding binding;
    private RestoreAdapter adapter;
    private boolean restoring;
    private boolean deleting;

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
        deleting = false;
        adapter = new RestoreAdapter(this);
        binding.recycler.setAdapter(adapter);
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(false);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
    }

    private Listener activeHost() {
        FragmentActivity activity = getActivity();
        if (restoring || deleting || !(activity instanceof Listener listener) || activity.isFinishing()
                || activity.isDestroyed() || isStateSaved() || getDialog() == null
                || !getDialog().isShowing()) return null;
        return listener;
    }

    @Override
    public void onItemClick(TvBackupSelection item) {
        Listener listener = activeHost();
        if (listener == null || adapter == null || !adapter.containsItem(item)) return;
        restoring = true;
        dismiss();
        listener.restoreBackup(item);
    }

    @Override
    public void onDeleteClick(TvBackupSelection item) {
        RestoreAdapter displayed = adapter;
        if (activeHost() == null || displayed == null || !displayed.containsItem(item)) return;
        deleting = true;
        BackupManager.deleteSelection(item, new Callback() {
            @Override public void success() { onDeleteFinished(displayed, true); }
            @Override public void error() { onDeleteFinished(displayed, false); }
        });
    }

    private void onDeleteFinished(RestoreAdapter displayed, boolean success) {
        if (adapter != displayed) return;
        deleting = false;
        if (activeHost() == null) return;
        if (!success) Notify.show(R.string.backup_delete_failed);
        displayed.reload();
        if (displayed.getItemCount() == 0) dismiss();
    }

    @Override
    public boolean canSelect(RestoreAdapter displayed) {
        return displayed == adapter && !deleting && !restoring;
    }

    public interface Listener {

        void restoreBackup(TvBackupSelection item);
    }

    @Override
    public void onStart() {
        super.onStart();
        if (adapter.getItemCount() == 0) dismiss();
        else setWidth(0.4f);
    }
}
