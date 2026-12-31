package com.fongmi.android.tv.ui.adapter;

import android.view.Gravity;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.databinding.AdapterSiteBinding;

import java.util.ArrayList;
import java.util.List;

public class SiteAdapter extends RecyclerView.Adapter<SiteAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<Site> mItems;
    private int type;
    private long modeEpoch;
    private boolean grid;

    public SiteAdapter(OnClickListener listener, List<Site> sites) {
        this.listener = listener;
        this.mItems = new ArrayList<>();
        for (Site site : sites) if (!site.isHide()) mItems.add(site);
    }

    public interface OnClickListener {

        boolean canSelect(SiteAdapter displayed);

        void onItemClick(Site item);
    }

    public void setType(int type) {
        if (this.type == type) return;
        this.type = type;
        modeEpoch++;
        notifyDataSetChanged();
    }

    public void setGrid(boolean grid) {
        this.grid = grid;
    }

    public void selectAll() {
        setEnable(type != 3);
    }

    public void cancelAll() {
        setEnable(type == 3);
    }

    public int indexOf(Site site) {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i) == site) return i;
        return -1;
    }

    public List<Site> getItems() {
        return mItems;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterSiteBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Site item = mItems.get(position);
        long displayedMode = modeEpoch;
        holder.bind(item, displayedMode);
        holder.binding.text.setText(item.getName());
        holder.binding.check.setChecked(getChecked(item));
        holder.binding.text.setSelected(item.isSelected());
        holder.binding.check.setVisibility(type == 0 ? View.GONE : View.VISIBLE);
        holder.binding.getRoot().setOnLongClickListener(v ->
                currentRow(holder, item, displayedMode) >= 0 && setLongListener(item));
        holder.binding.getRoot().setOnClickListener(v -> {
            int row = currentRow(holder, item, displayedMode);
            if (row >= 0) setListener(item, row);
        });
        holder.binding.text.setGravity(grid ? Gravity.START : Gravity.CENTER);
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, 0);
        super.onViewRecycled(holder);
    }

    private int currentRow(ViewHolder holder, Site item, long displayedMode) {
        int row = holder.getBindingAdapterPosition();
        return modeEpoch == displayedMode && holder.item == item && holder.modeEpoch == displayedMode
                && row >= 0 && row < mItems.size() && mItems.get(row) == item
                // Ordinary preference checkboxes and their long-press bulk
                // action must still belong to the actual displayed adapter.
                && (type == 0 || (holder.getBindingAdapter() == this && holder.itemView.isAttachedToWindow()
                        && holder.itemView.isShown() && holder.itemView.isEnabled()))
                && listener.canSelect(this) ? row : -1;
    }

    private boolean getChecked(Site item) {
        if (type == 1) return item.isSearchable();
        if (type == 2) return item.isChangeable();
        return false;
    }

    private void setListener(Site item, int position) {
        if (type == 0) listener.onItemClick(item);
        if (type == 1) item.setSearchable(!item.isSearchable()).saveSettings();
        if (type == 2) item.setChangeable(!item.isChangeable()).saveSettings();
        if (type != 0) notifyItemChanged(position);
    }

    private boolean setLongListener(Site item) {
        if (type == 1) setEnable(!item.isSearchable());
        if (type == 2) setEnable(!item.isChangeable());
        return true;
    }

    private void setEnable(boolean enable) {
        if (!listener.canSelect(this)) return;
        if (type == 1) for (Site site : mItems) site.setSearchable(enable);
        if (type == 2) for (Site site : mItems) site.setChangeable(enable);
        if (type == 1 || type == 2) Site.saveSettings(mItems);
        notifyItemRangeChanged(0, getItemCount());
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterSiteBinding binding;
        private Site item;
        private long modeEpoch;

        private void bind(Site next, long nextMode) {
            if (item == next && modeEpoch == nextMode) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            modeEpoch = nextMode;
        }

        ViewHolder(@NonNull AdapterSiteBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
