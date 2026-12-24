package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Word;
import com.fongmi.android.tv.databinding.AdapterSearchWordBinding;

public class WordAdapter extends BaseDiffAdapter<Word.Data, WordAdapter.ViewHolder> {

    private final OnClickListener listener;

    public WordAdapter(OnClickListener listener) {
        this.listener = listener;
    }

    public interface OnClickListener {

        void onItemClick(String text);
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterSearchWordBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Word.Data item = getItem(position);
        Object owner = holder.bind();
        holder.binding.text.setText(item.getTitle());
        holder.binding.text.setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            // A retained unchanged title still has the same search action,
            // but a queued click cannot belong to a newly rebound suggestion.
            if (holder.bindingOwner == owner && v == holder.binding.text && v.isAttachedToWindow()
                    && v.isShown() && v.isEnabled() && row >= 0 && row < getItemCount()
                    && item.getTitle().equals(getItem(row).getTitle())) listener.onItemClick(item.getTitle());
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retire();
        holder.binding.text.setOnClickListener(null);
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterSearchWordBinding binding;
        private Object bindingOwner;

        private Object bind() {
            retire();
            return bindingOwner = new Object();
        }

        private void retire() {
            bindingOwner = null;
            binding.text.cancelPendingInputEvents();
            binding.text.setPressed(false);
        }

        public ViewHolder(@NonNull AdapterSearchWordBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
