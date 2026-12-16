package com.fongmi.android.tv.ui.dialog;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogDohBinding;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.DohAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.github.catvod.bean.Doh;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class DohDialog extends BaseAlertDialog implements DohAdapter.OnClickListener {

    private DialogDohBinding binding;
    public static void show(FragmentActivity activity) {
        new DohDialog().show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogDohBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        DohAdapter adapter = new DohAdapter(this);
        adapter.setSelect(Doh.objectFrom(Setting.getDoh()));
        var recycler = binding.recycler;
        recycler.setAdapter(adapter);
        recycler.setHasFixedSize(true);
        recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        int selected = adapter.getSelect();
        if (selected >= 0) recycler.post(() -> {
            if (binding.recycler == recycler && recycler.getAdapter() == adapter) recycler.scrollToPosition(selected);
        });
    }

    @Override
    public void onItemClick(Doh item) {
        ((Listener) requireActivity()).setDoh(item);
        dismiss();
    }

    @Override
    public void onStart() {
        super.onStart();
        setWidth(0.4f);
    }

    public interface Listener {

        void setDoh(Doh doh);
    }
}