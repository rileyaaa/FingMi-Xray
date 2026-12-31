package com.fongmi.android.tv.ui.adapter;

import android.content.Context;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.databinding.AdapterQualityBinding;

import java.util.HashSet;
import java.util.Set;

public class QualityAdapter extends RecyclerView.Adapter<QualityAdapter.ViewHolder> {

    private final OnClickListener listener;
    private Result result;
    private int nextFocusDown;
    private int position;
    private long generation;

    public QualityAdapter(OnClickListener listener) {
        this.listener = listener;
        this.result = Result.empty();
        this.nextFocusDown = R.id.episode;
    }

    public interface OnClickListener {

        default boolean canSelectQuality(Result result) {
            return true;
        }

        default boolean canReloadSelectedQuality() {
            return true;
        }

        void onItemClick(Result result);
    }

    public int getPosition() {
        return position;
    }

    public void addAll(Result result) {
        generation++;
        this.result = result;
        notifyDataSetChanged();
    }

    public void setNextFocusDown(int nextFocusDown) {
        if (this.nextFocusDown == nextFocusDown) return;
        this.nextFocusDown = nextFocusDown;
        // Only navigation changes; keep current quality row ownership intact.
        if (getItemCount() > 0) notifyItemRangeChanged(0, getItemCount());
    }

    public void applyFocus(View view) {
        view.setNextFocusDownId(nextFocusDown != 0 ? nextFocusDown : View.NO_ID);
    }

    @Override
    public int getItemCount() {
        return result.getUrl().getValues().size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterQualityBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Result displayed = result;
        long owner = generation;
        holder.bind(displayed, position, owner);
        holder.binding.text.setNextFocusDownId(nextFocusDown);
        holder.binding.text.setText(getQualityLabel(holder.binding.text.getContext(), displayed, position));
        holder.binding.text.setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (v == holder.binding.text && displayed == result && owner == generation
                    && holder.displayed == displayed && holder.owner == owner && holder.position == position
                    && holder.getBindingAdapter() == this && row == position && row >= 0 && row < getItemCount()
                    && holder.itemView.isAttachedToWindow() && holder.itemView.isShown()
                    && v.isAttachedToWindow() && v.isShown() && v.isEnabled()
                    && listener.canSelectQuality(displayed)
                    && (displayed.getUrl().getPosition() != row || listener.canReloadSelectedQuality())) onItemClick(row);
        });
        holder.binding.text.setSelected(result.getUrl().getPosition() == position);
        applyFocus(holder.binding.text);
    }

    @Override
    public void onViewAttachedToWindow(@NonNull ViewHolder holder) {
        super.onViewAttachedToWindow(holder);
        applyFocus(holder.binding.text);
    }

    private static String getQualityLabel(Context context, Result displayed, int position) {
        String name = displayed.getUrl().n(position);
        String visible = trimQualityLabel(name);
        String option = context.getString(R.string.play_quality_option, position + 1);
        // Preserve existing unlabeled options and all unambiguous names.
        if (visible.isEmpty()) return option;
        Set<String> otherLabels = new HashSet<>();
        for (int row = 0; row < displayed.getUrl().getValues().size(); row++) {
            if (row == position) continue;
            String other = trimQualityLabel(displayed.getUrl().n(row));
            otherLabels.add(other.isEmpty() ? context.getString(R.string.play_quality_option, row + 1) : other);
        }
        if (!otherLabels.contains(visible)) return name;
        // Distinguish displayed choices without inferring resolution or exposing a URL.
        String suffix = " (" + option + ")";
        String label = visible + suffix;
        while (otherLabels.contains(label)) label += suffix;
        return label;
    }

    private static String trimQualityLabel(String value) {
        int start = 0, end = value.length();
        while (start < end) {
            int c = value.codePointAt(start);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            start += Character.charCount(c);
        }
        while (end > start) {
            int c = value.codePointBefore(end);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            end -= Character.charCount(c);
        }
        return value.substring(start, end);
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, RecyclerView.NO_POSITION, generation);
        super.onViewRecycled(holder);
    }

    private void onItemClick(int position) {
        this.position = position;
        result.getUrl().set(position);
        listener.onItemClick(result);
        notifyItemRangeChanged(0, getItemCount());
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterQualityBinding binding;
        private Result displayed;
        private int position = RecyclerView.NO_POSITION;
        private long owner;

        private void bind(Result next, int row, long generation) {
            if (displayed == next && position == row && owner == generation) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            displayed = next;
            position = row;
            owner = generation;
        }

        ViewHolder(@NonNull AdapterQualityBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}