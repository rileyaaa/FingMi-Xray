package com.fongmi.android.tv.ui.dialog;

import android.os.Bundle;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.databinding.DialogLiveBinding;
import com.fongmi.android.tv.impl.LiveListener;
import com.fongmi.android.tv.ui.adapter.LiveAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import java.util.List;
import java.util.function.BooleanSupplier;

public class LiveDialog extends BaseAlertDialog implements LiveAdapter.OnClickListener {

    private static final String ARG_ACTIONS = "live_source_actions";

    private DialogLiveBinding binding;
    private LiveAdapter adapter;
    private List<Live> lives;
    private BooleanSupplier currentLoad;

    public static LiveDialog create() {
        return new LiveDialog();
    }

    public LiveDialog action() {
        Bundle args = getArguments();
        if (args == null) args = new Bundle();
        args.putBoolean(ARG_ACTIONS, true);
        setArguments(args);
        return this;
    }

    public void show(FragmentActivity activity) {
        show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogLiveBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        LiveConfig source = LiveConfig.get();
        currentLoad = source.currentLoad(source.getConfig());
        lives = source.getLives();
        LiveAdapter displayed = adapter = new LiveAdapter(this, lives);
        Bundle args = getArguments();
        adapter.setAction(args != null && args.getBoolean(ARG_ACTIONS));
        binding.recycler.setAdapter(adapter);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.setItemAnimator(null);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        binding.recycler.post(() -> {
            if (!canSelect(displayed)) return;
            Live home = source.getHome();
            for (int i = 0; i < lives.size(); i++) {
                if (lives.get(i) == home) {
                    binding.recycler.scrollToPosition(i);
                    return;
                }
            }
        });
    }

    @Override
    public boolean canSelect(LiveAdapter displayed) {
        FragmentActivity activity = getActivity();
        if (adapter != displayed || activity == null || activity.isFinishing() || activity.isDestroyed()
                || isStateSaved() || getDialog() == null || !getDialog().isShowing()) return false;
        // A reload can replace a catalog with equal labels while this dialog remains on screen.
        if (currentLoad.getAsBoolean() && LiveConfig.get().getLives() == lives) return true;
        dismiss();
        return false;
    }

    @Override
    public void onItemClick(Live item) {
        ((LiveListener) requireActivity()).setLive(item);
        dismiss();
    }

    @Override
    public void onBootClick(int position, Live item) {
        item.boot(!item.isBoot()).saveSettings();
        adapter.notifyItemChanged(position);
    }

    @Override
    public void onPassClick(int position, Live item) {
        item.pass(!item.isPass()).saveSettings();
        adapter.notifyItemChanged(position);
    }

    @Override
    public boolean onBootLongClick(Live item) {
        boolean result = !item.isBoot();
        lives.forEach(live -> live.boot(result));
        Live.saveSettings(lives);
        adapter.notifyItemRangeChanged(0, adapter.getItemCount());
        return true;
    }

    @Override
    public boolean onPassLongClick(Live item) {
        boolean result = !item.isPass();
        lives.forEach(live -> live.pass(result));
        Live.saveSettings(lives);
        adapter.notifyItemRangeChanged(0, adapter.getItemCount());
        return true;
    }

    @Override
    public void onStart() {
        super.onStart();
        if (adapter.getItemCount() == 0) dismiss();
        else setWidth(0.4f);
    }
}
