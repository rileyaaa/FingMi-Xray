package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.databinding.AdapterEpgDataBinding;

import java.util.ArrayList;
import java.util.List;

public class EpgDataAdapter extends RecyclerView.Adapter<EpgDataAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<EpgData> mItems;

    public EpgDataAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
    }

    public void addAll(List<EpgData> items) {
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void clear() {
        mItems.clear();
        notifyDataSetChanged();
    }

    public EpgData get(int position) {
        return mItems.get(position);
    }

    public void setSelected(EpgData selected) {
        for (int i = 0; i < mItems.size(); i++) updateSelection(i, selected);
    }

    private void updateSelection(int position, EpgData selected) {
        EpgData item = mItems.get(position);
        boolean shouldSelect = selected.sameAiring(item);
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
        return new ViewHolder(AdapterEpgDataBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        EpgData item = mItems.get(position);
        holder.bind(item);
        holder.binding.time.setText(item.getTime());
        holder.binding.title.setText(item.getTitle());
        holder.binding.getRoot().setSelected(item.isSelected());
        holder.binding.getRoot().setLeftListener(() -> {
            holder.cancelRowInput();
            mListener.hideEpg();
        });
        holder.binding.getRoot().setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (v.isShown() && holder.item == item && row >= 0 && row < mItems.size()
                    && mItems.get(row) == item && !item.isFuture()) mListener.onItemClick(item);
        });
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position, @NonNull List<Object> payloads) {
        EpgData item = mItems.get(position);
        if (holder.item == item && !payloads.isEmpty() && payloads.stream().allMatch(Boolean.TRUE::equals)) {
            holder.binding.getRoot().setSelected(item.isSelected());
        } else {
            onBindViewHolder(holder, position);
        }
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null);
        super.onViewRecycled(holder);
    }

    public interface OnClickListener {

        void hideEpg();

        void onItemClick(EpgData item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterEpgDataBinding binding;
        @Nullable private EpgData item;

        ViewHolder(@NonNull AdapterEpgDataBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        private void bind(@Nullable EpgData next) {
            if (item == next) return;
            cancelRowInput();
            item = next;
        }

        private void cancelRowInput() {
            // An OK press belongs to the row that was displayed when it began.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }
    }
}
