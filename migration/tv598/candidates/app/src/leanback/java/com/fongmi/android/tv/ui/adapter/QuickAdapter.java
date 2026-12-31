package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.databinding.AdapterQuickBinding;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.ArrayList;
import java.util.List;

public class QuickAdapter extends RecyclerView.Adapter<QuickAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Row> mItems;
    private final int width;

    public QuickAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        int space = ResUtil.dp2px(24) + ResUtil.dp2px(32);
        width = (ResUtil.getScreenWidth() - space) / 4;
    }

    public void addAll(List<Vod> items) {
        int start = mItems.size();
        for (Vod item : items) mItems.add(new Row(item));
        notifyItemRangeInserted(start, items.size());
    }

    public void replaceSources(List<Vod> items) {
        // Retain the focused prefix when another provider completes. Vod.equals
        // only compares IDs and cannot distinguish same-ID titles across sites.
        int shared = 0;
        while (shared < mItems.size() && shared < items.size() && mItems.get(shared).item == items.get(shared)) shared++;
        int removed = mItems.size() - shared;
        if (removed > 0) {
            mItems.subList(shared, mItems.size()).clear();
            notifyItemRangeRemoved(shared, removed);
        }
        if (shared < items.size()) addAll(items.subList(shared, items.size()));
    }

    public void remove(int position) {
        mItems.remove(position);
        notifyItemRemoved(position);
    }

    public void clear() {
        mItems.clear();
        notifyDataSetChanged();
    }

    public Vod get(int position) {
        return mItems.get(position).item;
    }

    public boolean isEmpty() {
        return getItemCount() == 0;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        ViewHolder holder = new ViewHolder(AdapterQuickBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
        holder.binding.getRoot().getLayoutParams().width = width;
        return holder;
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Row row = mItems.get(position);
        Vod item = row.item;
        Object owner = holder.bind(row);
        holder.binding.name.setText(item.getName());
        holder.binding.site.setText(item.getSiteName());
        holder.binding.remark.setText(item.getRemarks());
        holder.binding.getRoot().setOnClickListener(v -> {
            int current = holder.getBindingAdapterPosition();
            if (holder.owner == owner && holder.row == row && holder.getBindingAdapter() == this
                    && v == holder.binding.getRoot() && v.isAttachedToWindow() && v.isShown() && v.isEnabled()
                    && current >= 0 && current < mItems.size() && mItems.get(current) == row) mListener.onItemClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retire();
        holder.binding.getRoot().setOnClickListener(null);
        super.onViewRecycled(holder);
    }

    // Each displayed occurrence owns its confirm gesture, even if a search
    // later reuses the same Vod instance. Unchanged prefixes retain their row.
    private static class Row {

        private final Vod item;

        Row(Vod item) {
            this.item = item;
        }
    }

    public interface OnClickListener {

        void onItemClick(Vod item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterQuickBinding binding;
        private Row row;
        private Object owner;

        private Object bind(Row next) {
            if (row != next) {
                retire();
                row = next;
                owner = new Object();
            }
            return owner;
        }

        private void retire() {
            row = null;
            owner = null;
            binding.getRoot().cancelPendingInputEvents();
            binding.getRoot().setPressed(false);
        }

        ViewHolder(@NonNull AdapterQuickBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
