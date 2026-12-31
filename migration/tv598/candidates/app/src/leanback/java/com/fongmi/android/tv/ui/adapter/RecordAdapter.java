package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.databinding.AdapterSearchRecordBinding;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.utils.TvSearchRecords;

import java.util.List;

public class RecordAdapter extends RecyclerView.Adapter<RecordAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<String> mItems;
    private long generation;

    public RecordAdapter(OnClickListener listener) {
        this.listener = listener;
        this.mItems = getItems();
        this.listener.onDataChanged(mItems.size());
    }

    public interface OnClickListener {

        void onItemClick(String text);

        void onDataChanged(int size);
    }

    private List<String> getItems() {
        return TvSearchRecords.read(Setting.getKeyword());
    }

    private void checkToAdd(String item) {
        mItems.remove(item);
        mItems.add(0, item);
        if (mItems.size() > 9) mItems.remove(9);
    }

    public void add(String item) {
        checkToAdd(item);
        generation++;
        notifyDataSetChanged();
        listener.onDataChanged(getItemCount());
    }

    /** The normal result screen persists a query; a returned search sees that actual history. */
    public void reload() {
        List<String> saved = getItems();
        if (mItems.equals(saved)) return;
        mItems.clear();
        mItems.addAll(saved);
        generation++;
        notifyDataSetChanged();
        listener.onDataChanged(getItemCount());
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterSearchRecordBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        String text = mItems.get(position);
        long owner = generation;
        long binding = holder.bind(text, owner);
        holder.binding.text.setText(text);
        holder.itemView.setOnClickListener(v -> {
            if (currentRow(holder, text, owner, binding) != RecyclerView.NO_POSITION) listener.onItemClick(text);
        });
        holder.itemView.setOnLongClickListener(v -> {
            int row = currentRow(holder, text, owner, binding);
            if (row != RecyclerView.NO_POSITION) removeRecord(row, text);
            return true;
        });
    }

    private int currentRow(ViewHolder holder, String text, long owner, long binding) {
        int row = holder.getBindingAdapterPosition();
        return owner == generation && holder.bindingRevision == binding && holder.itemView.isShown()
                && row >= 0 && row < mItems.size() && mItems.get(row) == text ? row : RecyclerView.NO_POSITION;
    }

    private void removeRecord(int row, String text) {
        mItems.remove(row);
        notifyItemRemoved(row);
        listener.onDataChanged(getItemCount());
        // Search results may already have saved a newer term. Do not overwrite them with this screen's snapshot.
        List<String> saved = getItems();
        if (saved.remove(text)) Setting.putKeyword(App.gson().toJson(saved));
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, generation);
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterSearchRecordBinding binding;
        @Nullable private String item;
        private long owner;
        private long bindingRevision;

        public ViewHolder(@NonNull AdapterSearchRecordBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        private long bind(@Nullable String next, long generation) {
            if (item != next || owner != generation) {
                itemView.cancelPendingInputEvents();
                itemView.setPressed(false);
                item = next;
                owner = generation;
                bindingRevision++;
            }
            return bindingRevision;
        }
    }
}
