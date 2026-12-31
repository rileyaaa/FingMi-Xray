package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaEdition;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.databinding.AdapterEditionBinding;
import com.fongmi.android.tv.utils.Util;

import java.util.ArrayList;
import java.util.List;

public class EditionAdapter extends RecyclerView.Adapter<EditionAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<MediaEdition> mItems;

    public EditionAdapter(OnClickListener listener) {
        this.listener = listener;
        this.mItems = new ArrayList<>();
    }

    public interface OnClickListener {

        void onItemClick(MediaEdition item);
    }

    public EditionAdapter addAll(List<MediaEdition> items) {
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
        return new ViewHolder(AdapterEditionBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        MediaEdition item = mItems.get(position);
        if (Util.isLeanback()) holder.bind(item);
        holder.binding.text.setSelected(item.selected);
        holder.binding.text.setText(getText(item));
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        if (Util.isLeanback()) holder.bind(null);
        super.onViewRecycled(holder);
    }

    private String getText(MediaEdition item) {
        if (item.durationUs == C.TIME_UNSET) return item.label;
        return item.label + " [" + Util.timeMs(item.durationUs / 1000) + "]";
    }

    public class ViewHolder extends RecyclerView.ViewHolder implements View.OnClickListener {

        private final AdapterEditionBinding binding;
        @Nullable private MediaEdition item;

        public ViewHolder(@NonNull AdapterEditionBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            itemView.setOnClickListener(this);
        }

        private void bind(@Nullable MediaEdition next) {
            if (item == next) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
        }

        @Override
        public void onClick(View view) {
            if (!Util.isLeanback()) {
                listener.onItemClick(mItems.get(getLayoutPosition()));
                return;
            }
            int position = getBindingAdapterPosition();
            if (item != null && position >= 0 && position < mItems.size() && mItems.get(position) == item) listener.onItemClick(item);
        }
    }
}
