package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.databinding.AdapterLiveBinding;

import java.util.List;
import java.util.function.BooleanSupplier;

public class LiveAdapter extends RecyclerView.Adapter<LiveAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<Live> mItems;
    private boolean action;

    public LiveAdapter(OnClickListener listener, List<Live> items) {
        this.listener = listener;
        this.mItems = items;
    }

    public interface OnClickListener {

        boolean canSelect(LiveAdapter displayed);

        void onItemClick(Live item);

        void onBootClick(int position, Live item);

        void onPassClick(int position, Live item);

        boolean onBootLongClick(Live item);

        boolean onPassLongClick(Live item);
    }

    public void setAction(boolean action) {
        this.action = action;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterLiveBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Live item = mItems.get(position);
        holder.binding.text.setText(item.getName());
        holder.binding.text.setSelected(item == LiveConfig.get().getHome());
        holder.binding.boot.setImageResource(item.getBootIcon());
        holder.binding.pass.setImageResource(item.getPassIcon());
        holder.binding.boot.setVisibility(action ? View.VISIBLE : View.GONE);
        holder.binding.pass.setVisibility(action ? View.VISIBLE : View.GONE);
        BooleanSupplier current = () -> holder.itemView.isAttachedToWindow()
                && holder.getBindingAdapterPosition() == position && position < mItems.size()
                && mItems.get(position) == item && listener.canSelect(this);
        holder.binding.text.setOnClickListener(v -> {
            if (current.getAsBoolean()) listener.onItemClick(item);
        });
        holder.binding.boot.setOnClickListener(v -> {
            if (action && current.getAsBoolean()) listener.onBootClick(position, item);
        });
        holder.binding.pass.setOnClickListener(v -> {
            if (action && current.getAsBoolean()) listener.onPassClick(position, item);
        });
        // Consume a stale long press; never turn it into a click on a refreshed row.
        holder.binding.boot.setOnLongClickListener(v -> !action || !current.getAsBoolean() || listener.onBootLongClick(item));
        holder.binding.pass.setOnLongClickListener(v -> !action || !current.getAsBoolean() || listener.onPassLongClick(item));
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterLiveBinding binding;

        public ViewHolder(@NonNull AdapterLiveBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
