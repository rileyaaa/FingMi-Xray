package com.fongmi.android.tv.ui.dialog;

import android.os.Bundle;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import androidx.fragment.app.FragmentActivity;
import androidx.recyclerview.widget.GridLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.databinding.DialogSiteBinding;
import com.fongmi.android.tv.impl.SiteListener;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.SiteAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import java.util.List;
import java.util.function.BooleanSupplier;

public class SiteDialog extends BaseAlertDialog implements SiteAdapter.OnClickListener {

    private static final int GRID_COUNT = 10;
    private static final String ACTION = "action";
    private static final String TYPE = "type";

    private RecyclerView.ItemDecoration decoration;
    private DialogSiteBinding binding;
    private SiteAdapter adapter;
    private BooleanSupplier currentCatalog;
    private boolean firstStart;
    private boolean action;
    private boolean grid;
    private int type;

    public static SiteDialog create() {
        SiteDialog dialog = new SiteDialog();
        dialog.setArguments(new Bundle());
        return dialog;
    }

    public SiteDialog search() {
        requireArguments().putInt(TYPE, 1);
        return this;
    }

    public SiteDialog action() {
        requireArguments().putBoolean(ACTION, true);
        return this;
    }

    @Override
    public void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Bundle arguments = getArguments();
        if (arguments == null) return;
        action = arguments.getBoolean(ACTION);
        type = (savedInstanceState == null ? arguments : savedInstanceState).getInt(TYPE);
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putInt(TYPE, type);
    }

    public void show(FragmentActivity activity) {
        show(activity.getSupportFragmentManager(), null);
    }

    private boolean canUseGrid() {
        return adapter.getItemCount() >= GRID_COUNT;
    }

    private int getCount() {
        return grid ? Math.clamp((int) Math.ceil((double) adapter.getItemCount() / GRID_COUNT), 2, 3) : 1;
    }

    @Override
    protected ViewBinding getBinding() {
        decoration = null;
        firstStart = true;
        return binding = DialogSiteBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        VodConfig source = VodConfig.get();
        BooleanSupplier load = source.currentLoad(source.getSelectedConfig());
        List<Site> sites = source.getSites();
        currentCatalog = () -> load.getAsBoolean() && source.hasCompletedAsyncLoad() && source.getSites() == sites;
        adapter = new SiteAdapter(this, sites);
        // Small catalogs use list layout without resetting the saved preference.
        grid = canUseGrid() && Setting.getSiteMode() != 0;
        binding.action.setVisibility(action ? View.VISIBLE : View.GONE);
        setType(type);
        setRecyclerView();
        setMode();
    }

    @Override
    protected void initEvent() {
        SiteAdapter displayed = adapter;
        binding.mode.setOnClickListener(v -> {
            if (canSelect(displayed)) onMode();
        });
        binding.select.setOnClickListener(v -> displayed.selectAll());
        binding.cancel.setOnClickListener(v -> displayed.cancelAll());
        binding.search.setOnClickListener(v -> {
            if (canSelect(displayed)) setType(v.isSelected() ? 0 : 1);
        });
        binding.change.setOnClickListener(v -> {
            if (canSelect(displayed)) setType(v.isSelected() ? 0 : 2);
        });
    }

    private void setRecyclerView() {
        adapter.setGrid(grid);
        binding.recycler.setAdapter(adapter);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.setItemAnimator(null);
        if (decoration != null) binding.recycler.removeItemDecoration(decoration);
        binding.recycler.addItemDecoration(decoration = new SpaceItemDecoration(getCount(), 16));
        binding.recycler.setLayoutManager(new GridLayoutManager(requireContext(), getCount()));
    }

    private void scrollToHome() {
        DialogSiteBinding displayed = binding;
        SiteAdapter rows = adapter;
        RecyclerView.LayoutManager layout = displayed.recycler.getLayoutManager();
        if (displayed.mode.hasFocus()) return;
        displayed.recycler.post(() -> {
            if (!canSelect(rows) || displayed.recycler.getLayoutManager() != layout || displayed.mode.hasFocus()) return;
            int position = rows.indexOf(VodConfig.get().getHome());
            if (position >= 0) displayed.recycler.scrollToPosition(position);
        });
    }

    private void setType(int type) {
        if (this.type != type) {
            // A held or queued button belongs to the previous editing mode.
            cancelInput(binding.search);
            cancelInput(binding.change);
            cancelInput(binding.select);
            cancelInput(binding.cancel);
        }
        binding.search.setSelected(type == 1);
        binding.change.setSelected(type == 2);
        binding.select.setClickable(type > 0);
        binding.cancel.setClickable(type > 0);
        adapter.setType(this.type = type);
    }

    private static void cancelInput(View view) {
        view.cancelPendingInputEvents();
        view.setPressed(false);
    }

    private void setMode() {
        binding.mode.setEnabled(canUseGrid());
        binding.mode.setImageResource(grid ? R.drawable.ic_site_list : R.drawable.ic_site_grid);
        binding.mode.setContentDescription(getString(grid ? R.string.dialog_action_list : R.string.dialog_action_grid));
    }

    private void setWidth() {
        setWidth(0.4f + (getCount() - 1) * 0.2f);
    }

    private void onMode() {
        if (!canUseGrid()) return;
        grid = !grid;
        Setting.putSiteMode(grid ? 1 : 0);
        setRecyclerView();
        setMode();
        setWidth();
        scrollToHome();
    }

    @Override
    public boolean canSelect(SiteAdapter displayed) {
        FragmentActivity activity = getActivity();
        if (displayed != adapter || activity == null || activity.isFinishing() || activity.isDestroyed()
                || isStateSaved() || getDialog() == null || !getDialog().isShowing()) return false;
        if (currentCatalog.getAsBoolean()) return true;
        dismiss();
        return false;
    }

    @Override
    public void onItemClick(Site item) {
        if (!canSelect(adapter)) return;
        FragmentActivity activity = getActivity();
        dismiss();
        if (activity instanceof SiteListener listener) listener.setSite(item);
    }

    @Override
    public void onStart() {
        super.onStart();
        if (getArguments() == null || adapter.getItemCount() == 0 || !currentCatalog.getAsBoolean()) {
            dismiss();
        } else {
            setWidth();
            if (firstStart) {
                firstStart = false;
                scrollToHome();
            }
        }
    }
}
