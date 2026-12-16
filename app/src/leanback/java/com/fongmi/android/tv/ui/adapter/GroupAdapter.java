package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.databinding.AdapterGroupBinding;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class GroupAdapter extends RecyclerView.Adapter<GroupAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Group> mItems;
    private long generation;

    public GroupAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
    }

    public void addAll(List<Group> items) {
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void add(int position, Group item) {
        mItems.add(position, item);
        notifyItemInserted(position);
    }

    public void clear() {
        generation++;
        mItems.clear();
        notifyDataSetChanged();
    }

    public Group get(int position) {
        return mItems.get(position);
    }

    public int indexOf(Group item) {
        // Group.equals compares only label and size. A rebound catalog can
        // have both in common with a detached row that still has a listener.
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i) == item) return i;
        return -1;
    }

    public List<Group> unmodifiableList() {
        return Collections.unmodifiableList(mItems);
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterGroupBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Group item = mItems.get(position);
        long displayedGeneration = generation;
        holder.bind(item, displayedGeneration);
        holder.binding.name.setText(item.getName());
        holder.itemView.setOnClickListener(view -> {
            int row = holder.getBindingAdapterPosition();
            if (generation == displayedGeneration && holder.generation == displayedGeneration && holder.item == item
                    && holder.itemView.isAttachedToWindow() && holder.itemView.isShown()
                    && row >= 0 && row < mItems.size()
                    && mItems.get(row) == item) mListener.onItemClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, 0);
        super.onViewRecycled(holder);
    }

    public interface OnClickListener {
        void onItemClick(Group item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterGroupBinding binding;
        private Group item;
        private long generation;

        private void bind(Group next, long nextGeneration) {
            if (item == next && generation == nextGeneration) return;
            // A held or queued OK belongs to the row shown before the rebind.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            generation = nextGeneration;
        }

        ViewHolder(@NonNull AdapterGroupBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
