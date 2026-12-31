package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.media3.common.C;
import androidx.media3.common.MediaChapter;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.databinding.AdapterChapterBinding;
import com.fongmi.android.tv.utils.Util;

import java.util.ArrayList;
import java.util.List;

public class ChapterAdapter extends RecyclerView.Adapter<ChapterAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<MediaChapter> mItems;
    private long generation;

    public ChapterAdapter(OnClickListener listener) {
        this.listener = listener;
        this.mItems = new ArrayList<>();
    }

    public interface OnClickListener {

        void onItemClick(MediaChapter item);
    }

    public ChapterAdapter addAll(List<MediaChapter> items) {
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
        return this;
    }

    public int getSelected() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).selected) return i;
        return 0;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterChapterBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        MediaChapter item = mItems.get(position);
        long owner = generation;
        holder.bind(item, position, owner);
        holder.binding.text.setSelected(item.selected);
        holder.binding.text.setText(getText(item));
        holder.itemView.setOnClickListener(view -> {
            int row = holder.getBindingAdapterPosition();
            if (view == holder.itemView && holder.getBindingAdapter() == this
                    && owner == generation && holder.owner == owner && holder.item == item
                    && holder.position == position && row == position && row >= 0 && row < mItems.size()
                    && mItems.get(row) == item && view.isAttachedToWindow() && view.isShown() && view.isEnabled())
                listener.onItemClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, RecyclerView.NO_POSITION, generation);
        holder.itemView.setOnClickListener(null);
        super.onViewRecycled(holder);
    }

    private String getText(MediaChapter item) {
        if (item.timeUs == C.TIME_UNSET) return item.label;
        return item.label + " [" + Util.timeMs(item.timeUs / 1000) + "]";
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterChapterBinding binding;
        private MediaChapter item;
        private int position = RecyclerView.NO_POSITION;
        private long owner;

        private void bind(MediaChapter item, int position, long owner) {
            if (this.item == item && this.position == position && this.owner == owner) return;
            // A queued confirmation belongs to the displayed chapter, not
            // a different chapter later rebound at the same recycler slot.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            this.item = item;
            this.position = position;
            this.owner = owner;
        }

        public ViewHolder(@NonNull AdapterChapterBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
