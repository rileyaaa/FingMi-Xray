package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.SubtitleSearchItem;
import com.fongmi.android.tv.databinding.AdapterSubtitleBinding;
import com.fongmi.android.tv.setting.SubtitleServiceSetting.Service;

import java.util.ArrayList;
import java.util.List;

public class SubtitleAdapter extends RecyclerView.Adapter<SubtitleAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<SubtitleSearchItem> mItems;
    private boolean showSource;

    public SubtitleAdapter(OnClickListener listener) {
        this.listener = listener;
        this.mItems = new ArrayList<>();
    }

    public interface OnClickListener {

        void onItemClick(SubtitleSearchItem item);
    }

    public void setShowSource(boolean showSource) {
        if (this.showSource == showSource) return;
        this.showSource = showSource;
        notifyItemRangeChanged(0, getItemCount());
    }

    private long rowsRevision;

    public boolean containsItem(SubtitleSearchItem item) {
        return item != null && mItems.stream().anyMatch(current -> current == item);
    }

    public void clear() {
        rowsRevision++;
        int size = mItems.size();
        mItems.clear();
        notifyItemRangeRemoved(0, size);
    }

    public List<SubtitleSearchItem> getItems() {
        return new ArrayList<>(mItems);
    }

    public void setItems(List<SubtitleSearchItem> items) {
        clear();
        addAll(items);
    }

    public void addAll(List<SubtitleSearchItem> items) {
        if (items == null || items.isEmpty()) return;
        int position = mItems.size();
        mItems.addAll(items);
        notifyItemRangeInserted(position, items.size());
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterSubtitleBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        SubtitleSearchItem item = mItems.get(position);
        holder.bindInput(item);
        Service service = item.getService();
        String text = item.getText();
        if (showSource && service != null) text = holder.itemView.getResources().getString(service.label) + " · " + text;
        holder.binding.text.setText(text);
        holder.binding.text.setSelected(false);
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

        private final AdapterSubtitleBinding binding;
        private Object bindingOwner;

        public ViewHolder(@NonNull AdapterSubtitleBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        private void bindInput(SubtitleSearchItem item) {
            retireInput();
            Object owner = new Object();
            bindingOwner = owner;
            long revision = rowsRevision;
            itemView.setOnClickListener(view -> {
                int position = getBindingAdapterPosition();
                if (bindingOwner != owner || revision != rowsRevision || getBindingAdapter() != SubtitleAdapter.this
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
