package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.databinding.AdapterRestoreBinding;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.db.TvBackupSelection;

import java.util.ArrayList;
import java.util.List;

public class RestoreAdapter extends RecyclerView.Adapter<RestoreAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<TvBackupSelection> mItems;

    public RestoreAdapter(OnClickListener listener) {
        this.mItems = new ArrayList<>();
        this.listener = listener;
        this.reload();
    }

    public interface OnClickListener {

        boolean canSelect(RestoreAdapter displayed);

        void onItemClick(TvBackupSelection item);

        void onDeleteClick(TvBackupSelection item);
    }

    public void reload() {
        mItems.clear();
        mItems.addAll(BackupManager.getSelections());
        notifyDataSetChanged();
    }

    public boolean containsItem(TvBackupSelection item) {
        for (TvBackupSelection current : mItems) if (current == item) return true;
        return false;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterRestoreBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        TvBackupSelection item = mItems.get(position);
        if (holder.item != item || holder.bindingOwner == null) {
            holder.clearInput();
            holder.item = item;
            holder.bindingOwner = new Object();
        }
        Object owner = holder.bindingOwner;
        holder.binding.text.setText(item.name());
        holder.binding.text.setOnClickListener(v -> {
            if (v == holder.binding.text && v.isShown() && v.isEnabled() && isCurrent(holder, item, owner))
                listener.onItemClick(item);
        });
        holder.binding.delete.setOnClickListener(v -> {
            if (v == holder.binding.delete && v.isShown() && v.isEnabled() && isCurrent(holder, item, owner))
                listener.onDeleteClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.clearInput();
        holder.item = null;
        holder.bindingOwner = null;
        super.onViewRecycled(holder);
    }

    private boolean isCurrent(ViewHolder holder, TvBackupSelection item, Object owner) {
        int row = holder.getBindingAdapterPosition();
        return holder.bindingOwner == owner && holder.item == item && holder.getBindingAdapter() == this
                && holder.itemView.isAttachedToWindow() && holder.itemView.isShown() && holder.itemView.isEnabled()
                && row >= 0 && row < mItems.size() && mItems.get(row) == item && listener.canSelect(this);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterRestoreBinding binding;
        private TvBackupSelection item;
        private Object bindingOwner;

        private void clearInput() {
            binding.text.cancelPendingInputEvents();
            binding.text.setPressed(false);
            binding.delete.cancelPendingInputEvents();
            binding.delete.setPressed(false);
        }

        public ViewHolder(@NonNull AdapterRestoreBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
