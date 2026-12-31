package com.fongmi.android.tv.ui.dialog;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.databinding.DialogDohBinding;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.DohAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.github.catvod.bean.Doh;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class DohDialog extends BaseAlertDialog implements DohAdapter.OnClickListener {

    private DialogDohBinding binding;
    private DohAdapter adapter;
    private boolean selecting;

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
        selecting = false;
        DohAdapter displayed = adapter = new DohAdapter(this);
        displayed.setSelect(Doh.objectFrom(Setting.getDoh()));
        var recycler = binding.recycler;
        recycler.setAdapter(displayed);
        recycler.setHasFixedSize(true);
        recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        int selected = displayed.getSelect();
        if (selected >= 0) recycler.post(() -> {
            if (binding.recycler == recycler && recycler.getAdapter() == displayed) recycler.scrollToPosition(selected);
        });
    }

    @Override
    public boolean canSelect(DohAdapter displayed) {
        FragmentActivity activity = getActivity();
        return !selecting && displayed != null && displayed == adapter && binding != null
                && binding.recycler.getAdapter() == displayed && activity instanceof Listener
                && !activity.isFinishing() && !activity.isDestroyed() && !isStateSaved()
                && getDialog() != null && getDialog().isShowing();
    }

    @Override
    public void onItemClick(Doh item) {
        FragmentActivity activity = getActivity();
        if (!canSelect(adapter) || !(activity instanceof Listener listener) || item == null) return;
        // Built-ins are recreated for each list. Match the entire displayed
        // option, not URL-only equality, against the current offered choices.
        Doh current = null;
        for (Doh candidate : VodConfig.get().getDoh()) {
            if (candidate != null && item.getUrl().equals(candidate.getUrl())
                    && item.getName().equals(candidate.getName()) && item.getIps().equals(candidate.getIps())) {
                current = candidate;
                break;
            }
        }
        if (current == null) {
            dismiss();
            return;
        }
        selecting = true;
        listener.setDoh(current);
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