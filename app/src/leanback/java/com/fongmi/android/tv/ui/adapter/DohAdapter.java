package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.databinding.AdapterDohBinding;
import com.github.catvod.bean.Doh;

import java.util.ArrayList;
import java.util.List;

public class DohAdapter extends RecyclerView.Adapter<DohAdapter.ViewHolder> {

    private final OnClickListener listener;
    private final List<Doh> mItems;
    private int select;

    public DohAdapter(OnClickListener listener) {
        this.mItems = VodConfig.get().getDoh();
        this.listener = listener;
    }

    public interface OnClickListener {

        boolean canSelect(DohAdapter displayed);

        void onItemClick(Doh item);
    }

    public void setSelect(Doh selected) {
        select = findEffectiveSelection(mItems, selected);
    }

    // The stored resolver's effective configuration includes bootstrap IPs;
    // a catalog label may change with the language without changing that configuration.
    public static int findEffectiveSelection(List<Doh> choices, Doh selected) {
        if (selected == null) return -1;
        int equivalent = -1;
        for (int i = 0; i < choices.size(); i++) {
            Doh choice = choices.get(i);
            if (choice == null || !selected.getUrl().equals(choice.getUrl())
                    || !selected.getIps().equals(choice.getIps())) continue;
            if (selected.getName().equals(choice.getName())) return i;
            if (equivalent < 0) equivalent = i;
        }
        return equivalent;
    }

    public int getSelect() {
        return select;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterDohBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Doh item = mItems.get(position);
        holder.retireInput();
        Object owner = new Object();
        holder.owner = owner;
        String name = item.getName();
        String url = item.getUrl();
        List<String> ips = new ArrayList<>(item.getIps());
        holder.binding.text.setText(name);
        holder.binding.text.setSelected(select == position);
        holder.binding.text.setOnClickListener(v -> {
            int row = holder.getBindingAdapterPosition();
            if (holder.owner == owner && v == holder.binding.text && v.isAttachedToWindow() && v.isShown() && v.isEnabled()
                    && holder.getBindingAdapter() == this && row == position && row >= 0 && row < mItems.size()
                    && mItems.get(row) == item && name.equals(item.getName()) && url.equals(item.getUrl()) && ips.equals(item.getIps())
                    && listener.canSelect(this)) listener.onItemClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retireInput();
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterDohBinding binding;
        private Object owner;

        private void retireInput() {
            owner = null;
            binding.text.cancelPendingInputEvents();
            binding.text.setPressed(false);
        }

        public ViewHolder(@NonNull AdapterDohBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
