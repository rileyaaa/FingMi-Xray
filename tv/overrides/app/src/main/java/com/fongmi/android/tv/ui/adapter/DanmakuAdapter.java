package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Danmaku;
import com.fongmi.android.tv.databinding.AdapterDanmakuBinding;

import java.util.ArrayList;
import java.util.List;

public class DanmakuAdapter extends RecyclerView.Adapter<DanmakuAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<Danmaku> mItems;

    public DanmakuAdapter(OnClickListener listener) {
        this.listener = listener;
        this.mItems = new ArrayList<>();
    }

    public interface OnClickListener {

        void onItemClick(Danmaku item);
    }

    private long rowsRevision;

    public boolean containsItem(Danmaku item) {
        return item != null && mItems.stream().anyMatch(current -> current == item);
    }

    public void clear() {
        rowsRevision++;
        int size = mItems.size();
        mItems.clear();
        notifyItemRangeRemoved(0, size);
    }

    public DanmakuAdapter addAll(List<Danmaku> items) {
        if (items == null || items.isEmpty()) return this;
        int start = mItems.size();
        mItems.addAll(items);
        notifyItemRangeInserted(start, items.size());
        return this;
    }

    public int getSelected() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).isSelected()) return i;
        return 0;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterDanmakuBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Danmaku item = mItems.get(position);
        holder.bindInput(item);
        holder.binding.text.setText(item.getName());
        holder.binding.text.setSelected(item.isSelected());
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retireInput();
        super.onViewRecycled(holder);
    }

    @Override
    public void onViewDetachedFromWindow(@NonNull ViewHolder holder) {
        holder.cancelInput();
        super.onViewDetachedFromWindow(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterDanmakuBinding binding;
        private Object bindingOwner;

        public ViewHolder(@NonNull AdapterDanmakuBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        private void bindInput(Danmaku item) {
            retireInput();
            Object owner = new Object();
            bindingOwner = owner;
            long revision = rowsRevision;
            itemView.setOnClickListener(view -> {
                int position = getBindingAdapterPosition();
                if (bindingOwner != owner || revision != rowsRevision || getBindingAdapter() != DanmakuAdapter.this
                        || view != itemView || !view.isAttachedToWindow() || !view.isShown() || !view.isEnabled()
                        || !view.hasWindowFocus() || position < 0 || position >= mItems.size()
                        || mItems.get(position) != item) return;
                listener.onItemClick(item);
            });
        }

        private void cancelInput() {
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }

        private void retireInput() {
            bindingOwner = null;
            cancelInput();
            itemView.setOnClickListener(null);
        }
    }
}
