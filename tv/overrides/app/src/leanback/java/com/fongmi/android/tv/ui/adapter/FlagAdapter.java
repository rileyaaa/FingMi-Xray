package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.databinding.AdapterFlagBinding;

import java.util.ArrayList;
import java.util.List;

public class FlagAdapter extends RecyclerView.Adapter<FlagAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Flag> mItems;
    private int nextFocusDown;
    private long generation;

    public FlagAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        nextFocusDown = R.id.episode;
    }

    public void addAll(List<Flag> items) {
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void clear() {
        generation++;
        mItems.clear();
        notifyDataSetChanged();
    }

    public Flag get(int position) {
        return mItems.get(position);
    }

    public int indexOf(Flag item) {
        return mItems.indexOf(item);
    }

    public int getPosition() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).isSelected()) return i;
        return 0;
    }

    public void setNextFocusDown(int nextFocusDown) {
        this.nextFocusDown = nextFocusDown;
    }

    public void applyFocus(View view) {
        view.setNextFocusDownId(nextFocusDown != 0 ? nextFocusDown : View.NO_ID);
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterFlagBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Flag item = mItems.get(position);
        long owner = generation;
        holder.bind(item, owner);
        holder.binding.text.setText(item.getShow());
        holder.binding.text.setSelected(item.isSelected());
        applyFocus(holder.binding.text);
        holder.binding.getRoot().setOnClickListener(v -> {
            if (v == holder.itemView && owner == generation && getCurrentItem(holder, holder.getBindingAdapterPosition()) == item)
                mListener.onItemClick(item);
        });
    }

    // Leanback can deliver a selection callback for a child from the previous layout.
    @Nullable
    public Flag getCurrentItem(@Nullable RecyclerView.ViewHolder child, int position) {
        if (!(child instanceof ViewHolder holder) || holder.getBindingAdapter() != this
                || holder.generation != generation || holder.getBindingAdapterPosition() != position
                || !holder.itemView.isAttachedToWindow() || !holder.itemView.isShown() || !holder.itemView.isEnabled()
                || position < 0 || position >= mItems.size() || mItems.get(position) != holder.item) return null;
        return holder.item;
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, generation);
        super.onViewRecycled(holder);
    }

    @Override
    public void onViewAttachedToWindow(@NonNull ViewHolder holder) {
        super.onViewAttachedToWindow(holder);
        applyFocus(holder.binding.text);
    }

    public interface OnClickListener {

        void onItemClick(Flag item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterFlagBinding binding;
        private Flag item;
        private long generation;

        private void bind(@Nullable Flag next, long owner) {
            if (item == next && generation == owner) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            generation = owner;
        }

        ViewHolder(@NonNull AdapterFlagBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
