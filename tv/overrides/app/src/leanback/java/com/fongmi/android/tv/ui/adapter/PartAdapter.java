package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.databinding.AdapterPartBinding;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.ArrayList;
import java.util.List;

public class PartAdapter extends RecyclerView.Adapter<PartAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<String> mItems;
    private final int maxWidth;
    private int nextFocusUp;
    private int generation;

    public PartAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        maxWidth = ResUtil.getScreenWidth() - ResUtil.dp2px(48);
    }

    public void addAll(List<String> items) {
        if (mItems.equals(items)) return;
        generation++;
        mItems.clear();
        mItems.addAll(items);
        notifyDataSetChanged();
    }

    public void clear() {
        addAll(List.of());
    }

    public void setNextFocusUp(int nextFocusUp) {
        if (this.nextFocusUp == nextFocusUp) return;
        this.nextFocusUp = nextFocusUp;
        // A focus-only update must keep the attached rows' adapter positions valid.
        if (!mItems.isEmpty()) notifyItemRangeChanged(0, mItems.size(), Boolean.TRUE);
    }

    public void applyFocus(View view) {
        view.setNextFocusUpId(nextFocusUp != 0 ? nextFocusUp : View.NO_ID);
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterPartBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        int owner = generation;
        String text = mItems.get(position);
        holder.bind(owner, position);
        holder.binding.text.setText(text);
        holder.binding.text.setMaxWidth(maxWidth);
        applyFocus(holder.binding.text);
        holder.binding.getRoot().setOnClickListener(v -> {
            if (owner == generation && holder.owner == owner && holder.position == position
                    && holder.getBindingAdapterPosition() == position && v.isShown()) mListener.onItemClick(text);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(generation, RecyclerView.NO_POSITION);
        super.onViewRecycled(holder);
    }

    @Override
    public void onViewAttachedToWindow(@NonNull ViewHolder holder) {
        super.onViewAttachedToWindow(holder);
        applyFocus(holder.binding.text);
    }

    public interface OnClickListener {

        void onItemClick(String item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterPartBinding binding;
        private int owner;
        private int position = RecyclerView.NO_POSITION;

        private void bind(int owner, int position) {
            if (this.owner == owner && this.position == position) return;
            // A held TV confirm belongs to the term displayed before this rebind.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            this.owner = owner;
            this.position = position;
        }

        ViewHolder(@NonNull AdapterPartBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
