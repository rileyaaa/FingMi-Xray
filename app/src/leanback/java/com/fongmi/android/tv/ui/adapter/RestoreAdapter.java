package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.databinding.AdapterRestoreBinding;
import com.fongmi.android.tv.db.BackupManager;
import com.github.catvod.utils.Path;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

public class RestoreAdapter extends RecyclerView.Adapter<RestoreAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<File> mItems;

    public RestoreAdapter(OnClickListener listener) {
        this.mItems = new ArrayList<>();
        this.listener = listener;
        this.addAll();
    }

    public interface OnClickListener {

        boolean canSelect(RestoreAdapter displayed);

        void onItemClick(File item);

        void onDeleteClick(File item);
    }

    public void addAll() {
        mItems.addAll(BackupManager.getFiles());
        notifyDataSetChanged();
    }

    public int remove(File item) throws IOException {
        int position = mItems.indexOf(item);
        if (position == -1) return -1;
        // Keep the visible backup until storage confirms it was removed or is already absent.
        if (item.isDirectory()) throw new IOException("Expected a backup file");
        Path.deleteIfExists(item);
        mItems.remove(position);
        notifyItemRemoved(position);
        return getItemCount();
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
        File item = mItems.get(position);
        if (holder.item != item) holder.clearInput();
        holder.item = item;
        holder.binding.text.setText(item.getName());
        holder.binding.text.setOnClickListener(v -> {
            if (isCurrent(holder, item)) listener.onItemClick(item);
        });
        holder.binding.delete.setOnClickListener(v -> {
            if (isCurrent(holder, item)) listener.onDeleteClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.clearInput();
        holder.item = null;
        super.onViewRecycled(holder);
    }

    private boolean isCurrent(ViewHolder holder, File item) {
        int row = holder.getBindingAdapterPosition();
        return holder.item == item && row >= 0 && row < mItems.size()
                && mItems.get(row) == item && listener.canSelect(this);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterRestoreBinding binding;
        private File item;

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
