package com.fongmi.android.tv.ui.adapter;

import android.content.res.ColorStateList;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.StringRes;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Track;
import com.fongmi.android.tv.databinding.AdapterTrackBinding;
import com.google.android.material.color.MaterialColors;
import com.google.android.material.textview.MaterialTextView;

import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;

public class TrackAdapter extends RecyclerView.Adapter<TrackAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final OnPinnedClickListener pinnedListener;
    private final List<TrackItem> mItems;
    private final boolean pinnedRows;

    public TrackAdapter(OnClickListener listener) {
        this.listener = listener;
        this.pinnedListener = null;
        this.mItems = new ArrayList<>();
        this.pinnedRows = false;
    }

    private TrackAdapter(List<TrackItem> items, OnPinnedClickListener listener) {
        this.listener = null;
        this.pinnedListener = listener;
        this.mItems = List.copyOf(items);
        this.pinnedRows = true;
    }

    /** Use with one ordinary TV render and an unshared, fresh RecycledViewPool. */
    public static TrackAdapter pinnedTvRows(List<TrackItem> items, OnPinnedClickListener listener) {
        return new TrackAdapter(items, listener);
    }

    public interface OnClickListener {

        void onItemClick(Track item);
    }

    public interface OnPinnedClickListener {

        void onItemClick(Track displayed, BooleanSupplier ownsRowView);
    }

    public TrackAdapter addAll(List<TrackItem> items) {
        mItems.addAll(items);
        notifyDataSetChanged();
        return this;
    }

    public int getSelected() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).track().isSelected()) return i;
        return 0;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @Override
    public int getItemViewType(int position) {
        // A holder in this immutable render can only be recycled for the same row.
        return pinnedRows ? position + 1 : super.getItemViewType(position);
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        var binding = AdapterTrackBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false);
        return new ViewHolder(binding, pinnedRows ? mItems.get(viewType - 1) : null);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        TrackItem item = mItems.get(position);
        if (pinnedRows && holder.pinnedRow != item) {
            // Do not retarget a View that may already have a queued native click.
            holder.itemView.setEnabled(false);
            return;
        }
        boolean selected = item.track().isSelected();
        holder.binding.getRoot().setSelected(selected);
        holder.binding.text.setText(item.track().getName());
        holder.binding.text.setSelected(selected || holder.itemView.hasFocus());
        bindRole(holder.binding.role, item.role());
    }

    private static void bindRole(MaterialTextView view, @StringRes int role) {
        view.setVisibility(role == 0 ? View.GONE : View.VISIBLE);
        if (role == 0) return;
        boolean primary = role == R.string.subtitle_primary_role;
        int container = primary ? com.google.android.material.R.attr.colorPrimaryContainer : com.google.android.material.R.attr.colorTertiaryContainer;
        int content = primary ? com.google.android.material.R.attr.colorOnPrimaryContainer : com.google.android.material.R.attr.colorOnTertiaryContainer;
        view.setText(role);
        view.setTextColor(MaterialColors.getColor(view, content));
        view.setBackgroundTintList(ColorStateList.valueOf(MaterialColors.getColor(view, container)));
    }

    public class ViewHolder extends RecyclerView.ViewHolder implements View.OnClickListener {

        private final AdapterTrackBinding binding;
        private final TrackItem pinnedRow;

        public ViewHolder(@NonNull AdapterTrackBinding binding) {
            this(binding, null);
        }

        private ViewHolder(@NonNull AdapterTrackBinding binding, TrackItem pinnedRow) {
            super(binding.getRoot());
            this.binding = binding;
            this.pinnedRow = pinnedRow;
            itemView.setOnClickListener(this);
            itemView.setOnFocusChangeListener((view, hasFocus) -> binding.text.setSelected(hasFocus || view.isSelected()));
        }

        @Override
        public void onClick(View view) {
            if (!pinnedRows) {
                listener.onItemClick(mItems.get(getLayoutPosition()).track().toggle());
                return;
            }
            if (ownsPinnedRowView(view)) pinnedListener.onItemClick(pinnedRow.track(), () -> ownsPinnedRowView(view));
        }

        private boolean ownsPinnedRowView(View view) {
            if (pinnedRow == null || view != itemView || !view.isEnabled() || !view.isAttachedToWindow() ||
                    getBindingAdapter() != TrackAdapter.this) return false;
            int position = getBindingAdapterPosition();
            return position >= 0 && position < mItems.size() && mItems.get(position) == pinnedRow;
        }
    }

    public record TrackItem(Track track, @StringRes int role) {
    }
}
