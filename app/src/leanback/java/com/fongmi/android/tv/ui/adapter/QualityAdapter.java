package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.databinding.AdapterQualityBinding;

public class QualityAdapter extends RecyclerView.Adapter<QualityAdapter.ViewHolder> {

    private final OnClickListener listener;
    private Result result;
    private int position;

    public QualityAdapter(OnClickListener listener) {
        this.listener = listener;
        this.result = Result.empty();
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
        this.result = result;
        notifyDataSetChanged();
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
        String name = displayed.getUrl().n(position);
        // Some sources provide several playable URLs without a quality name.
        // Number those choices without guessing a resolution or showing the URL.
        holder.binding.text.setText(name.codePoints().allMatch(c -> Character.isWhitespace(c) || Character.isSpaceChar(c))
                ? holder.binding.text.getContext().getString(R.string.play_quality_option, position + 1) : name);
        holder.binding.text.setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (displayed == result && row == position && row >= 0 && row < getItemCount()
                    && listener.canSelectQuality(displayed)
                    && (displayed.getUrl().getPosition() != row || listener.canReloadSelectedQuality())) onItemClick(row);
        });
        holder.binding.text.setSelected(result.getUrl().getPosition() == position);
    }

    private void onItemClick(int position) {
        this.position = position;
        result.getUrl().set(position);
        listener.onItemClick(result);
        notifyItemRangeChanged(0, getItemCount());
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterQualityBinding binding;

        ViewHolder(@NonNull AdapterQualityBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}