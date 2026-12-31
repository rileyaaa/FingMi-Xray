package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.api.config.WallConfig;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.databinding.AdapterConfigBinding;
import com.fongmi.android.tv.utils.Notify;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

public class ConfigAdapter extends RecyclerView.Adapter<ConfigAdapter.ViewHolder> {

    private final OnClickListener listener;
    private List<Config> mItems = new ArrayList<>();
    private boolean readOnly;
    private boolean readFailure;
    private History.StoreAccess store;

    public ConfigAdapter(OnClickListener listener) {
        this.listener = listener;
    }

    public interface OnClickListener {

        void onTextClick(Config item);

        void onDeleteClick(Config item);
    }

    public ConfigAdapter readOnly(boolean readOnly) {
        this.readOnly = readOnly;
        return this;
    }

    public ConfigAdapter addAll(int type) {
        History.StoreAccess next = History.captureStoreAccess();
        List<Config> rows = new ArrayList<>();
        // Hold the same read owner while loading the visible rows; a backup
        // replacement cannot attach a new store identity to an old row.
        boolean current;
        try {
            current = next.use(() -> {
                rows.addAll(Config.getAll(type));
                if (!readOnly) rows.remove(getCurrentConfig(type));
                return true;
            });
        } catch (RuntimeException unavailable) {
            // Never publish a read failure as a valid empty history. Retire
            // the action owner immediately, even if old rows remain visible.
            store = null;
            readFailure = true;
            return this;
        }
        readFailure = false;
        mItems = current ? rows : new ArrayList<>();
        store = current ? next : null;
        return this;
    }

    private Config getCurrentConfig(int type) {
        return switch (type) {
            case 0 -> VodConfig.get().getConfig();
            case 1 -> LiveConfig.get().getConfig();
            case 2 -> WallConfig.get().getConfig();
            default -> null;
        };
    }

    public boolean hasReadFailure() {
        return readFailure;
    }

    public boolean containsItem(Config item) {
        if (mItems == null || item == null) return false;
        for (Config row : mItems) if (row == item) return true;
        return false;
    }

    private Config exactRow(Config displayed) {
        if (!containsItem(displayed) || displayed.getId() <= 0) return null;
        Config current = Config.find(displayed.getId());
        return current != null && current.getType() == displayed.getType()
                && current.getTime() == displayed.getTime()
                && Objects.equals(current.getUrl(), displayed.getUrl())
                && Objects.equals(current.getName(), displayed.getName()) ? current : null;
    }

    public Config resolveItem(Config item) {
        History.StoreAccess owner = store;
        if (owner == null || !containsItem(item)) return null;
        Config[] found = new Config[1];
        try {
            if (!owner.use(() -> {
                found[0] = exactRow(item);
                return found[0] != null;
            })) return null;
        } catch (RuntimeException unavailable) {
            store = null;
            readFailure = true;
            return null;
        }
        return owner.isCurrent() ? found[0] : null;
    }

    public int refresh(int type) {
        addAll(type);
        if (!readFailure) notifyDataSetChanged();
        return getItemCount();
    }

    public int remove(Config item) {
        if (readOnly || !containsItem(item)) return -1;
        int position = mItems.indexOf(item);
        History.StoreAccess owner = store;
        // The row ID is also a key into Keep and History. Recheck it in
        // the same transaction as the three ordinary deletes, and acquire
        // the store read owner before Room (the restore lock order).
        boolean handled;
        try {
            handled = owner != null && owner.use(() -> AppDatabase.get().runInTransaction(() -> {
                Config current = exactRow(item);
                if (current == null) return false;
                Config active = getCurrentConfig(current.getType());
                String url = current.getUrl();
                boolean activeUrl = active != null && url != null && url.equals(active.getUrl());
                if (!current.equals(active) && !activeUrl) current.delete();
                return true;
            }));
        } catch (RuntimeException failure) {
            // Room rolls back the three related deletions together.
            Notify.show(R.string.source_history_delete_failed);
            return getItemCount();
        }
        if (!handled) return refresh(item.getType());
        mItems.remove(position);
        notifyItemRemoved(position);
        return getItemCount();
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new ViewHolder(AdapterConfigBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Config item = mItems.get(position);
        holder.retireBinding();
        Object owner = new Object();
        holder.bindingOwner = owner;
        holder.binding.text.setText(item.getDesc());
        holder.binding.text.setOnClickListener(v -> {
            if (ownsBinding(holder, item, owner)) listener.onTextClick(item);
        });
        holder.binding.delete.setVisibility(readOnly ? View.GONE : View.VISIBLE);
        holder.binding.delete.setOnClickListener(v -> {
            if (!readOnly && ownsBinding(holder, item, owner)) listener.onDeleteClick(item);
        });
    }

    private boolean ownsBinding(ViewHolder holder, Config item, Object owner) {
        int row = holder.getBindingAdapterPosition();
        return holder.bindingOwner == owner && holder.itemView.isShown()
                && row >= 0 && row < mItems.size() && mItems.get(row) == item;
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retireBinding();
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterConfigBinding binding;
        private Object bindingOwner;

        private void retireBinding() {
            bindingOwner = null;
            binding.text.cancelPendingInputEvents();
            binding.delete.cancelPendingInputEvents();
            binding.text.setPressed(false);
            binding.delete.setPressed(false);
        }

        public ViewHolder(@NonNull AdapterConfigBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}
