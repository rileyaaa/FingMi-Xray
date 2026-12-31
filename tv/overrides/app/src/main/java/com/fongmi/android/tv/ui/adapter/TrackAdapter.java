package com.fongmi.android.tv.ui.adapter;

import android.content.res.ColorStateList;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.StringRes;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.AdapterTrackBinding;
import com.google.android.material.color.MaterialColors;
import com.google.android.material.textview.MaterialTextView;

import java.util.List;

public class TrackAdapter extends RecyclerView.Adapter<TrackAdapter.ViewHolder> {

    private final List<TrackItem> mItems;
    private final boolean numberedRows;

    public TrackAdapter(List<TrackItem> items) {
        this.mItems = List.copyOf(items);
        this.numberedRows = needsNumberedRows(mItems);
    }

    public int getSelected() {
        for (int i = 0; i < mItems.size(); i++) if (mItems.get(i).selected()) return i;
        return 0;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @Override
    public int getItemViewType(int position) {
        return position + 1;
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterTrackBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false), mItems.get(viewType - 1));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        TrackItem item = mItems.get(position);
        if (holder.pinnedRow != item) {
            holder.itemView.setEnabled(false);
            return;
        }
        boolean selected = item.selected();
        holder.binding.getRoot().setSelected(selected);
        holder.binding.text.setText(rowName(item, position));
        holder.binding.text.setSelected(selected || holder.itemView.hasFocus());
        bindRole(holder.binding.role, item.role());
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.itemView.cancelPendingInputEvents();
        holder.itemView.setPressed(false);
        super.onViewRecycled(holder);
    }

    private static boolean needsNumberedRows(List<TrackItem> items) {
        java.util.Set<String> names = new java.util.HashSet<>();
        for (TrackItem item : items) {
            String name = visibleName(item.name());
            if (name.isEmpty() || !names.add(name)) return true;
        }
        return false;
    }

    private static String visibleName(String name) {
        if (name == null) return "";
        int start = 0, end = name.length();
        // Provider labels may use ideographic or nonbreaking spaces.
        while (start < end) {
            int c = name.codePointAt(start);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            start += Character.charCount(c);
        }
        while (end > start) {
            int c = name.codePointBefore(end);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            end -= Character.charCount(c);
        }
        return name.substring(start, end);
    }

    private String rowName(TrackItem item, int position) {
        String name = item.name();
        if (!numberedRows) return name;
        // Number the whole ambiguous inventory, otherwise a provider label
        // already containing a number could collide with a generated label.
        String number = String.valueOf(position + 1);
        String visible = visibleName(name);
        return visible.isEmpty() ? number : number + " · " + visible;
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

        public ViewHolder(@NonNull AdapterTrackBinding binding, TrackItem pinnedRow) {
            super(binding.getRoot());
            this.binding = binding;
            this.pinnedRow = pinnedRow;
            itemView.setOnClickListener(this);
            itemView.setOnFocusChangeListener((view, hasFocus) -> binding.text.setSelected(hasFocus || view.isSelected()));
        }

        private boolean ownsRow(View view) {
            int position = getBindingAdapterPosition();
            return view == itemView && view.isEnabled() && view.isShown() && view.isAttachedToWindow()
                    && getBindingAdapter() == TrackAdapter.this && position >= 0 && position < mItems.size()
                    && mItems.get(position) == pinnedRow;
        }

        @Override
        public void onClick(View view) {
            if (!ownsRow(view)) return;
            if (pinnedRow.ownedSelect() != null) pinnedRow.ownedSelect().accept(() -> ownsRow(view));
            else pinnedRow.select().run();
        }
    }

    public record TrackItem(String name, boolean selected, @StringRes int role, Runnable select,
                            java.util.function.Consumer<java.util.function.BooleanSupplier> ownedSelect) {
        public TrackItem(String name, boolean selected, @StringRes int role, Runnable select) {
            this(name, selected, role, select, null);
        }
    }
}
