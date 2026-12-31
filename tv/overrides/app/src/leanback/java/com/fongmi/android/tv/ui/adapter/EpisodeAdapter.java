package com.fongmi.android.tv.ui.adapter;

import android.view.Gravity;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.databinding.AdapterEpisodeBinding;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.ArrayList;
import java.util.List;

public class EpisodeAdapter extends RecyclerView.Adapter<EpisodeAdapter.ViewHolder> {

    private final OnClickListener mListener;
    private final List<Episode> mItems;
    private final int defaultMaxWidth;
    private int maxWidth;
    private List<Episode> source;
    private long generation;
    private int nextFocusDown;
    private int nextFocusUp;
    private int rowHeight;
    private int columns;

    public EpisodeAdapter(OnClickListener listener) {
        mListener = listener;
        mItems = new ArrayList<>();
        defaultMaxWidth = ResUtil.getScreenWidth() - ResUtil.dp2px(48);
        maxWidth = defaultMaxWidth;
        rowHeight = ViewGroup.LayoutParams.WRAP_CONTENT;
        columns = 1;
    }

    public void addAll(List<Episode> items) {
        if (source != items) {
            source = items;
            generation++;
        }
        if (mItems != items) {
            mItems.clear();
            mItems.addAll(items);
        }
        notifyDataSetChanged();
    }

    public List<Episode> getItems() {
        return mItems;
    }

    public void clear() {
        source = null;
        generation++;
        mItems.clear();
        notifyDataSetChanged();
    }

    public int findSelectedPosition() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).isSelected()) return i;
        return -1;
    }

    public int getPosition() {
        int selected = findSelectedPosition();
        return selected >= 0 ? selected : 0;
    }

    public Episode getActivated() {
        return mItems.isEmpty() ? new Episode() : mItems.get(getPosition());
    }

    public Episode getNext() {
        int current = getPosition();
        int max = getItemCount() - 1;
        current = ++current > max ? max : current;
        return mItems.get(current);
    }

    public Episode getPrev() {
        int current = getPosition();
        current = --current < 0 ? 0 : current;
        return mItems.get(current);
    }

    public void setLayout(int columns, int rowHeight, int maxWidth) {
        this.columns = columns;
        this.rowHeight = rowHeight;
        this.maxWidth = maxWidth > 0 ? maxWidth : defaultMaxWidth;
    }

    public void setNextFocusDown(int nextFocusDown) {
        if (this.nextFocusDown == nextFocusDown) return;
        this.nextFocusDown = nextFocusDown;
        // A focus-only update does not retire the current episode rows.
        if (!mItems.isEmpty()) notifyItemRangeChanged(0, mItems.size());
    }

    public void setNextFocusUp(int nextFocusUp) {
        if (this.nextFocusUp == nextFocusUp) return;
        this.nextFocusUp = nextFocusUp;
        if (!mItems.isEmpty()) notifyItemRangeChanged(0, mItems.size());
    }

    private boolean isGrid() {
        return columns > 1;
    }

    public int getHorizontalPosition(int position, boolean forward) {
        int next = position + (forward ? 1 : -1);
        if (next < 0 || next >= getItemCount() || (isGrid() && position / columns != next / columns)) return RecyclerView.NO_POSITION;
        return next;
    }

    public int getVerticalPosition(int position, boolean down) {
        int next = position + (down ? columns : -columns);
        return isGrid() && next >= 0 && next < getItemCount() ? next : RecyclerView.NO_POSITION;
    }

    public void applyFocus(View view, int position) {
        boolean rtl = view.getLayoutDirection() == View.LAYOUT_DIRECTION_RTL;
        view.setNextFocusLeftId(isGrid() && getHorizontalPosition(position, rtl) == RecyclerView.NO_POSITION ? view.getId() : View.NO_ID);
        view.setNextFocusRightId(isGrid() && getHorizontalPosition(position, !rtl) == RecyclerView.NO_POSITION ? view.getId() : View.NO_ID);
        view.setNextFocusUpId(getVerticalPosition(position, false) == RecyclerView.NO_POSITION && nextFocusUp != 0 ? nextFocusUp : View.NO_ID);
        view.setNextFocusDownId(getVerticalPosition(position, true) == RecyclerView.NO_POSITION && nextFocusDown != 0 ? nextFocusDown : View.NO_ID);
    }

    public void applyLayout(View view) {
        int targetWidth = isGrid() ? ViewGroup.LayoutParams.MATCH_PARENT : ViewGroup.LayoutParams.WRAP_CONTENT;
        int targetHeight = isGrid() && rowHeight > 0 ? rowHeight : ViewGroup.LayoutParams.WRAP_CONTENT;
        ViewGroup.LayoutParams params = view.getLayoutParams();
        if (params != null && (params.width != targetWidth || params.height != targetHeight)) {
            params.width = targetWidth;
            params.height = targetHeight;
            view.setLayoutParams(params);
        }
        if (view instanceof TextView textView) {
            textView.setMaxWidth(isGrid() ? Integer.MAX_VALUE : maxWidth);
            textView.setGravity(isGrid() ? Gravity.START | Gravity.CENTER_VERTICAL : Gravity.CENTER);
        }
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterEpisodeBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Episode item = mItems.get(position);
        long owner = generation;
        holder.bind(item, owner);
        applyLayout(holder.binding.text);
        applyFocus(holder.binding.text, position);
        holder.binding.text.setSelected(item.isSelected());
        holder.binding.text.setText(item.getDesc().concat(item.getName()));
        holder.binding.getRoot().setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (v == holder.itemView && owner == generation && getCurrentItem(holder, row) == item)
                mListener.onItemClick(item);
        });
    }

    @Nullable
    public Episode getCurrentItem(@Nullable RecyclerView.ViewHolder child, int position) {
        if (!(child instanceof ViewHolder holder) || holder.getBindingAdapter() != this
                || holder.generation != generation || holder.getBindingAdapterPosition() != position
                || position < 0 || position >= mItems.size() || mItems.get(position) != holder.item
                || !holder.itemView.isAttachedToWindow() || !holder.itemView.isShown()
                || !holder.itemView.isEnabled()) return null;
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
        applyLayout(holder.binding.text);
        int position = holder.getBindingAdapterPosition();
        if (position != RecyclerView.NO_POSITION) applyFocus(holder.binding.text, position);
    }

    public interface OnClickListener {

        void onItemClick(Episode item);
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterEpisodeBinding binding;
        @Nullable private Episode item;
        private long generation;

        private void bind(@Nullable Episode next, long owner) {
            if (item == next && generation == owner) return;
            // OK belongs to the episode visible when the press began.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            item = next;
            generation = owner;
        }

        ViewHolder(@NonNull AdapterEpisodeBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
