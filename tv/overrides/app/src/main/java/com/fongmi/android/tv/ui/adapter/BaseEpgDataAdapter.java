package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.DiffUtil;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.databinding.AdapterEpgDataBinding;
import com.fongmi.android.tv.utils.EpgLayout;

import java.time.LocalDate;
import java.util.Collections;
import java.util.List;
import java.util.function.Consumer;

public abstract class BaseEpgDataAdapter extends RecyclerView.Adapter<BaseEpgDataAdapter.ViewHolder> {

    private final Consumer<EpgData> onClick;
    private List<EpgData> items = Collections.emptyList();
    private LocalDate today;
    private long catchupStart;
    private EpgData selected;
    private List<RowState> snapshots = List.of();
    private long generation;

    protected BaseEpgDataAdapter(Consumer<EpgData> onClick) {
        this.onClick = onClick;
    }

    public void setEpg(Epg epg, LocalDate today, long catchupStart, @Nullable EpgData selected) {
        List<EpgData> next = List.copyOf(epg.getList());
        List<RowState> nextStates = next.stream().map(RowState::capture).toList();
        boolean changed = !snapshots.equals(nextStates);
        DiffUtil.DiffResult diff = calculateDiff(next, nextStates, changed, today, catchupStart, selected);
        if (changed) generation++;
        snapshots = nextStates;
        this.items = next;
        this.today = today;
        this.catchupStart = catchupStart;
        this.selected = selected;
        for (EpgData item : items) item.setSelected(selected);
        diff.dispatchUpdatesTo(this);
    }

    private DiffUtil.DiffResult calculateDiff(List<EpgData> next, List<RowState> nextStates, boolean changed, LocalDate today, long catchupStart, @Nullable EpgData selected) {
        List<RowState> previousStates = snapshots;
        List<EpgData> previous = items;
        boolean dateChanged = !today.equals(this.today);
        long previousStart = this.catchupStart;
        EpgData previousSelection = this.selected;
        return DiffUtil.calculateDiff(new DiffUtil.Callback() {
            @Override
            public int getOldListSize() {
                return previous.size();
            }

            @Override
            public int getNewListSize() {
                return next.size();
            }

            @Override
            public boolean areItemsTheSame(int oldPosition, int newPosition) {
                return previousStates.get(oldPosition).sameAiring(nextStates.get(newPosition));
            }

            @Override
            public boolean areContentsTheSame(int oldPosition, int newPosition) {
                EpgData oldItem = previous.get(oldPosition);
                EpgData newItem = next.get(newPosition);
                boolean sameSelection = oldItem.equals(previousSelection) == newItem.equals(selected);
                boolean sameRangeLabel = oldItem.isOutsideCatchupRange(previousStart) == newItem.isOutsideCatchupRange(catchupStart);
                return !changed && !dateChanged && sameSelection && sameRangeLabel && oldItem.getStart().equals(newItem.getStart()) && oldItem.getEnd().equals(newItem.getEnd());
            }
        }, false);
    }

    public void clear() {
        int size = items.size();
        items = Collections.emptyList();
        snapshots = List.of();
        generation++;
        selected = null;
        if (size > 0) notifyItemRangeRemoved(0, size);
    }

    public void setSelected(@Nullable EpgData selected) {
        EpgData previous = this.selected;
        this.selected = selected;
        for (int i = 0; i < items.size(); i++) {
            EpgData item = items.get(i);
            boolean shouldSelect = item.equals(selected);
            item.setSelected(shouldSelect);
            if (item.equals(previous) != shouldSelect) notifyItemChanged(i, Boolean.TRUE);
        }
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        ViewHolder holder = new ViewHolder(AdapterEpgDataBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
        holder.itemView.setOnClickListener(view -> {
            if (view == holder.itemView && isCurrent(holder)) onClick(holder.getBindingAdapterPosition());
        });
        return holder;
    }

    private void onClick(int position) {
        if (position < 0 || position >= items.size()) return;
        EpgData item = items.get(position);
        item.setSelected(selected);
        if (!item.isFuture()) onClick.accept(item);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        EpgData item = items.get(position);
        holder.bind(item, generation);
        holder.binding.time.setText(EpgLayout.getTime(holder.itemView.getContext(), item, today));
        holder.binding.title.setText(item.getTitle());
        holder.binding.catchupRange.setVisibility(item.isOutsideCatchupRange(catchupStart) ? View.VISIBLE : View.GONE);
        holder.itemView.setSelected(item.equals(selected));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position, @NonNull List<Object> payloads) {
        if (holder.item == items.get(position) && holder.generation == generation && !payloads.isEmpty() && payloads.stream().allMatch(Boolean.TRUE::equals)) holder.itemView.setSelected(items.get(position).equals(selected));
        else onBindViewHolder(holder, position);
    }

    public EpgData get(int position) {
        return items.get(position);
    }

    protected final void invalidateRows() {
        generation++;
        notifyDataSetChanged();
    }

    protected final boolean isCurrent(ViewHolder holder) {
        int position = holder.getBindingAdapterPosition();
        return holder.getBindingAdapter() == this && holder.generation == generation
                && holder.itemView.isEnabled() && holder.itemView.isAttachedToWindow() && holder.itemView.isShown()
                && position >= 0 && position < items.size() && holder.item == items.get(position)
                && snapshots.get(position).equals(RowState.capture(holder.item));
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, generation);
        super.onViewRecycled(holder);
    }

    private record RowState(EpgData item, String title, String startLabel, String endLabel, long start, long end) {
        static RowState capture(EpgData item) {
            return new RowState(item, item.getTitle(), item.getStart(), item.getEnd(), item.getStartTime(), item.getEndTime());
        }

        @Override public boolean equals(Object value) {
            return value instanceof RowState other && item == other.item && start == other.start && end == other.end
                    && title.equals(other.title) && startLabel.equals(other.startLabel) && endLabel.equals(other.endLabel);
        }

        @Override public int hashCode() {
            return java.util.Objects.hash(System.identityHashCode(item), title, startLabel, endLabel, start, end);
        }

        boolean sameAiring(RowState other) {
            return title.equals(other.title) && start == other.start && end == other.end;
        }
    }

    public static class ViewHolder extends RecyclerView.ViewHolder {

        final AdapterEpgDataBinding binding;
        private EpgData item;
        private long generation;

        ViewHolder(@NonNull AdapterEpgDataBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        void cancelRowInput() {
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }

        void bind(EpgData next, long generation) {
            if (item == next && this.generation == generation) return;
            cancelRowInput();
            item = next;
            this.generation = generation;
        }
    }
}
