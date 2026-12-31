package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Class;
import com.fongmi.android.tv.databinding.AdapterTypeBinding;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.ArrayList;
import java.util.List;

public class TypeAdapter extends RecyclerView.Adapter<TypeAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Class> mItems;
    private long generation;

    public TypeAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
    }

    public void addAll(List<Class> items) {
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public Class get(int position) {
        return mItems.get(position);
    }

    public int indexOf(Class item) {
        return mItems.indexOf(item);
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterTypeBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Class item = mItems.get(position);
        long owner = generation;
        holder.bind(item, owner);
        holder.binding.text.setText(item.getTypeName());
        holder.binding.text.setCompoundDrawablePadding(ResUtil.dp2px(4));
        holder.binding.text.setCompoundDrawablesWithIntrinsicBounds(0, 0, getIcon(item), 0);
        holder.binding.text.setListener(() -> {
            if (isCurrent(holder, item, owner) && holder.binding.text.isShown() && holder.binding.text.isEnabled())
                mListener.onRefresh(item);
        });
        holder.binding.getRoot().setOnClickListener(v -> {
            if (v == holder.itemView && isCurrent(holder, item, owner)) mListener.onItemClick(item);
        });
    }

    private boolean isCurrent(ViewHolder holder, Class item, long owner) {
        int row = holder.getBindingAdapterPosition();
        return owner == generation && holder.owner == owner && holder.item == item
                && holder.getBindingAdapter() == this && holder.itemView.isAttachedToWindow()
                && holder.itemView.isShown() && holder.itemView.isEnabled()
                && row >= 0 && row < mItems.size() && mItems.get(row) == item;
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, generation);
        super.onViewRecycled(holder);
    }

    private int getIcon(Class item) {
        return item.getFilters().isEmpty() ? 0 : item.getFilter() ? R.drawable.ic_vod_filter_off : R.drawable.ic_vod_filter_on;
    }

    public interface OnClickListener {

        void onItemClick(Class item);

        void onRefresh(Class item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterTypeBinding binding;
        private Class item;
        private long owner;

        private void bind(Class next, long generation) {
            if (item == next && owner == generation) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            owner = generation;
        }

        ViewHolder(@NonNull AdapterTypeBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
