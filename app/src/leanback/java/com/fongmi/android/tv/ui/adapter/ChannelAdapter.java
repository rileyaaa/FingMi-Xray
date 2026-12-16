package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import com.bumptech.glide.Glide;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.databinding.AdapterChannelBinding;

import java.util.ArrayList;
import java.util.List;

public class ChannelAdapter extends RecyclerView.Adapter<ChannelAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Channel> mItems;
    private final java.util.Set<ViewHolder> boundLogos = new java.util.HashSet<>();
    private List<Channel> source;
    private long generation;
    private boolean logosAllowed;

    public void allowLogos(boolean allowed) {
        if (logosAllowed == allowed) return;
        logosAllowed = allowed;
        // Retire already-bound and cached holders now, not at the next layout.
        for (ViewHolder holder : boundLogos) {
            int position = holder.getBindingAdapterPosition();
            if (allowed && holder.generation == generation && position >= 0 && position < mItems.size()
                    && mItems.get(position) == holder.item) {
                holder.item.loadLogo(holder.binding.logo);
            } else clearLogo(holder);
        }
    }

    private static void clearLogo(ViewHolder holder) {
        Glide.with(holder.binding.logo).clear(holder.binding.logo);
        holder.binding.logo.setImageDrawable(null);
    }

    public ChannelAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
    }

    public void addAll(List<Channel> items) {
        if (source != items) {
            source = items;
            generation++;
        }
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void remove(Channel item) {
        int index = mItems.indexOf(item);
        if (index < 0) return;
        mItems.remove(index);
        notifyItemRemoved(index);
    }

    public void clear() {
        source = null;
        generation++;
        mItems.clear();
        notifyDataSetChanged();
    }

    public Channel get(int position) {
        return mItems.get(position);
    }

    public void setSelected(@Nullable Channel selected) {
        for (int i = 0; i < mItems.size(); i++) updateSelection(i, selected);
    }

    private void updateSelection(int position, @Nullable Channel selected) {
        Channel item = mItems.get(position);
        boolean shouldSelect = selected == item;
        if (item.isSelected() == shouldSelect) return;
        item.setSelected(shouldSelect);
        notifyItemChanged(position, Boolean.TRUE);
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterChannelBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Channel item = mItems.get(position);
        long owner = generation;
        holder.bind(item, owner);
        boundLogos.add(holder);
        if (logosAllowed) item.loadLogo(holder.binding.logo);
        else clearLogo(holder);
        holder.binding.name.setText(item.getShow());
        holder.binding.number.setText(item.getNumber());
        holder.binding.getRoot().setSelected(item.isSelected());
        holder.binding.getRoot().setRightListener(() -> {
            if (isCurrent(holder, item, owner)) mListener.showEpg(item);
        });
        holder.binding.getRoot().setOnClickListener(v -> {
            if (isCurrent(holder, item, owner)) mListener.onItemClick(item);
        });
        holder.binding.getRoot().setOnLongClickListener(v -> isCurrent(holder, item, owner) && mListener.onLongClick(item));
    }

    private boolean isCurrent(ViewHolder holder, Channel item, long owner) {
        int row = holder.getBindingAdapterPosition();
        return owner == generation && holder.generation == owner && holder.item == item && holder.itemView.isShown()
                && row >= 0 && row < mItems.size() && mItems.get(row) == item;
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position, @NonNull List<Object> payloads) {
        Channel item = mItems.get(position);
        if (holder.item == item && holder.generation == generation && !payloads.isEmpty() && payloads.stream().allMatch(Boolean.TRUE::equals)) {
            holder.binding.getRoot().setSelected(item.isSelected());
        } else {
            onBindViewHolder(holder, position);
        }
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        boundLogos.remove(holder);
        holder.bind(null, generation);
        clearLogo(holder);
        super.onViewRecycled(holder);
    }

    public interface OnClickListener {

        void showEpg(Channel item);

        void onItemClick(Channel item);

        boolean onLongClick(Channel item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterChannelBinding binding;
        @Nullable private Channel item;
        private long generation;

        private void bind(@Nullable Channel next, long owner) {
            if (item == next && generation == owner) return;
            // A held OK (or a click already posted by Android) belongs to the old row.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            generation = owner;
        }

        ViewHolder(@NonNull AdapterChannelBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
