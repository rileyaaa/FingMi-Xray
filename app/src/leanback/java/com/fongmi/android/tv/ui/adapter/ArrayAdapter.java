package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.AdapterArrayBinding;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.ArrayList;
import java.util.List;

public class ArrayAdapter extends RecyclerView.Adapter<ArrayAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<String> mItems;
    private final String backward;
    private final String forward;
    private final String reverse;
    private int generation;

    public ArrayAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        forward = ResUtil.getString(R.string.play_forward);
        reverse = ResUtil.getString(R.string.play_reverse);
        backward = ResUtil.getString(R.string.play_backward);
    }

    public void addAll(List<String> items) {
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void clear() {
        addAll(List.of());
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterArrayBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        // Different episode lists can have identical localized action labels.
        int owner = generation;
        String text = mItems.get(position);
        holder.binding.text.setText(text);
        if (text.equals(reverse) || text.equals(backward) || text.equals(forward)) {
            holder.binding.getRoot().setOnClickListener(view -> {
                if (owner != generation || holder.getBindingAdapterPosition() != position) return;
                if (text.equals(reverse)) {
                    mListener.onRevSort();
                    return;
                }
                String direction = mListener.onRevPlay();
                // Scrolling rebinds the arrow from the row model, not this TextView.
                if (owner != generation) return;
                mItems.set(position, direction);
                if (holder.getBindingAdapterPosition() == position) holder.binding.text.setText(direction);
            });
        } else holder.binding.getRoot().setOnClickListener(null);
    }

    public interface OnClickListener {

        void onRevSort();

        String onRevPlay();
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterArrayBinding binding;

        ViewHolder(@NonNull AdapterArrayBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
