package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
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
    private boolean focusConfigured;
    private int nextFocusUp;
    private int nextFocusDown;

    public ArrayAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        forward = ResUtil.getString(R.string.play_forward);
        reverse = ResUtil.getString(R.string.play_reverse);
        backward = ResUtil.getString(R.string.play_backward);
        nextFocusDown = R.id.part;
        nextFocusUp = R.id.episode;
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

    public void setFocusTargets(int up, int down) {
        if (focusConfigured && nextFocusUp == up && nextFocusDown == down) return;
        focusConfigured = true;
        nextFocusUp = up;
        nextFocusDown = down;
        // Update both navigation links together without retiring current rows.
        if (!mItems.isEmpty()) notifyItemRangeChanged(0, mItems.size());
    }

    public void setNextFocusDown(int nextFocusDown) {
        this.nextFocusDown = nextFocusDown;
    }

    public void setNextFocusUp(int nextFocusUp) {
        this.nextFocusUp = nextFocusUp;
    }

    public void applyFocus(View view) {
        view.setNextFocusUpId(nextFocusUp != 0 ? nextFocusUp : View.NO_ID);
        view.setNextFocusDownId(nextFocusDown != 0 ? nextFocusDown : View.NO_ID);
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
        holder.bind(owner, position);
        String text = mItems.get(position);
        holder.binding.text.setText(text);
        applyFocus(holder.binding.text);
        holder.binding.text.setOnFocusChangeListener((view, hasFocus) -> onRangeFocus(holder, hasFocus));
        if (text.equals(reverse) || text.equals(backward) || text.equals(forward)) {
            holder.binding.getRoot().setOnClickListener(view -> {
                if (view != holder.itemView || owner != generation || !isCurrentRow(holder, position)) return;
                if (text.equals(reverse)) {
                    mListener.onRevSort();
                    return;
                }
                String direction = mListener.onRevPlay();
                // Scrolling rebinds the arrow from the row model, not this TextView.
                if (owner != generation) return;
                mItems.set(position, direction);
                if (isCurrentRow(holder, position)) holder.binding.text.setText(direction);
            });
        } else holder.binding.getRoot().setOnClickListener(null);
    }

    // Leanback can report selection for an attached child from an old
    // episode list. The localized range may still have identical text.
    public boolean isCurrentRow(RecyclerView.ViewHolder child, int position) {
        return child instanceof ViewHolder holder && holder.getBindingAdapter() == this
                && holder.generation == generation && holder.position == position
                && holder.getBindingAdapterPosition() == position
                && position >= 0 && position < mItems.size()
                && holder.itemView.isAttachedToWindow() && holder.itemView.isShown() && holder.itemView.isEnabled();
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(generation, RecyclerView.NO_POSITION);
        super.onViewRecycled(holder);

    }

    private void onRangeFocus(ViewHolder holder, boolean hasFocus) {
        int position = holder.getBindingAdapterPosition();
        if (hasFocus && position > 1 && isCurrentRow(holder, position)) mListener.onArrayFocus(position);
    }

    @Override
    public void onViewAttachedToWindow(@NonNull ViewHolder holder) {
        super.onViewAttachedToWindow(holder);
        applyFocus(holder.binding.text);
    }

    public interface OnClickListener {

        void onRevSort();

        String onRevPlay();

        void onArrayFocus(int position);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterArrayBinding binding;
        private int generation;
        private int position = RecyclerView.NO_POSITION;

        private void bind(int owner, int row) {
            if (generation == owner && position == row) return;
            // A rebind may replace the target of a queued click with this row.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            generation = owner;
            position = row;
        }

        ViewHolder(@NonNull AdapterArrayBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
