package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.AdapterFileBinding;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Map;

public class FileAdapter extends RecyclerView.Adapter<FileAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<File> mItems;
    private long generation;
    private Map<File, String> labels = Map.of();

    public FileAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
    }

    public void addAll(List<File> items) {
        addAll(items, Map.of());
    }

    public void addAll(List<File> items, Map<File, String> labels) {
        generation++;
        this.labels = new LinkedHashMap<>(labels);
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterFileBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        File file = mItems.get(position);
        long owner = generation;
        holder.bind(file, owner);
        boolean directory = file.isDirectory();
        holder.binding.name.setText(labels.getOrDefault(file, file.getName()));
        holder.binding.image.setImageResource(directory ? R.drawable.ic_folder : R.drawable.ic_file);
        holder.binding.getRoot().setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (generation == owner && holder.generation == owner && holder.file == file
                    && v == holder.itemView && v.isAttachedToWindow() && v.isShown() && v.isEnabled()
                    && row >= 0 && row < mItems.size() && mItems.get(row) == file) mListener.onItemClick(file, directory);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, generation);
        holder.itemView.setOnClickListener(null);
        super.onViewRecycled(holder);
    }

    public interface OnClickListener {

        void onItemClick(File file, boolean directory);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterFileBinding binding;
        private File file;
        private long generation;

        private void bind(File next, long owner) {
            if (file == next && generation == owner) return;
            // A pending confirmation belongs to the displayed file, never
            // the next file shown in the same recycled picker row.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            file = next;
            generation = owner;
        }

        ViewHolder(@NonNull AdapterFileBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
