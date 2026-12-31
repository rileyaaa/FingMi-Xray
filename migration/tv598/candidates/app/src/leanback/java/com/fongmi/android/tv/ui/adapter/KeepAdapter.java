package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.databinding.AdapterVodBinding;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.ResUtil;

import java.util.Objects;

public class KeepAdapter extends BaseDiffAdapter<Keep, KeepAdapter.ViewHolder> {

    private final OnClickListener listener;
    private int width, height;
    private boolean delete;
    private long modeRevision;

    public KeepAdapter(OnClickListener listener) {
        this.listener = listener;
        setLayoutSize();
    }

    public interface OnClickListener {

        void onItemClick(Keep item);

        boolean canAcceptFavoriteDelete(Keep item);

        void onItemDelete(Keep item);

        boolean onLongClick();
    }

    private void setLayoutSize() {
        int space = ResUtil.dp2px(48) + ResUtil.dp2px(16 * (Product.getColumn() - 1));
        int base = ResUtil.getScreenWidth() - space;
        width = base / Product.getColumn();
        height = (int) (width / 0.75f);
    }

    public boolean isDelete() {
        return delete;
    }

    public void setDelete(boolean delete) {
        if (this.delete != delete) modeRevision++;
        this.delete = delete;
        notifyItemRangeChanged(0, getItemCount());
    }

    public void retireStore() {
        modeRevision++;
        delete = false;
        notifyItemRangeChanged(0, getItemCount());
    }

    private void setClickListener(ViewHolder holder, Keep item, boolean displayedDelete) {
        // A mode change posts a rebind; an already visible card must not take on
        // a different (potentially destructive) action in the meantime.
        // A posted View.performClick uses the listener installed when it runs.
        // Retire that queued press before rendering a different action mode.
        holder.itemView.cancelPendingInputEvents();
        holder.itemView.setPressed(false);
        long revision = modeRevision;
        Object owner = new Object();
        holder.bindingOwner = owner;
        holder.boundFavorite = item;
        holder.boundRevision = revision;
        holder.itemView.setOnLongClickListener(view -> !ownsAction(holder, item, owner, revision) || listener.onLongClick());
        holder.itemView.setOnClickListener(view -> {
            if (!ownsAction(holder, item, owner, revision)) return;
            if (displayedDelete) {
                // A refused inactive-window press must not consume this visible row.
                if (!listener.canAcceptFavoriteDelete(item)) return;
                holder.bindingOwner = null;
                listener.onItemDelete(item);
            } else listener.onItemClick(item);
        });
    }

    private boolean ownsAction(ViewHolder holder, Keep item, Object owner, long revision) {
        int row = holder.getBindingAdapterPosition();
        if (holder.bindingOwner != owner || revision != modeRevision || !holder.itemView.isAttachedToWindow()
                || !holder.itemView.isShown() || !holder.itemView.isEnabled() || row < 0 || row >= getItemCount()) return false;
        Keep current = getItem(row);
        return current.getCid() == item.getCid() && current.getCreateTime() == item.getCreateTime()
                && Objects.equals(current.getKey(), item.getKey());
    }

    // A positional RecyclerView restore does not prove which bookmark was
    // actually rendered in a holder while a new list is being applied.
    public Keep boundFavorite(RecyclerView.ViewHolder candidate) {
        if (!(candidate instanceof ViewHolder holder) || holder.getBindingAdapter() != this
                || holder.boundFavorite == null || holder.bindingOwner == null
                || !ownsAction(holder, holder.boundFavorite, holder.bindingOwner, holder.boundRevision)) return null;
        return holder.boundFavorite;
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        ViewHolder holder = new ViewHolder(AdapterVodBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
        holder.binding.getRoot().getLayoutParams().width = width;
        holder.binding.image.getLayoutParams().height = height;
        return holder;
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        Keep item = getItem(position);
        boolean displayedDelete = isDelete();
        setClickListener(holder, item, displayedDelete);
        holder.binding.name.setText(item.getVodName());
        holder.binding.remark.setVisibility(View.GONE);
        holder.binding.site.setVisibility(View.VISIBLE);
        holder.binding.site.setText(item.getSiteName());
        holder.binding.delete.setVisibility(displayedDelete ? View.VISIBLE : View.GONE);
        ImgUtil.load(item.getVodName(), item.getVodPic(), holder.binding.image);
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bindingOwner = null;
        holder.boundFavorite = null;
        holder.itemView.cancelPendingInputEvents();
        holder.itemView.setPressed(false);
        holder.itemView.setOnClickListener(null);
        holder.itemView.setOnLongClickListener(null);
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterVodBinding binding;
        private Object bindingOwner;
        private Keep boundFavorite;
        private long boundRevision;

        public ViewHolder(@NonNull AdapterVodBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            setFocusListener();
        }

        private void setFocusListener() {
            itemView.setOnFocusChangeListener((v, hasFocus) -> {
                if (hasFocus) {
                    v.animate().scaleX(1.1f).scaleY(1.1f).setDuration(150).start();
                    v.setTranslationZ(10f);
                    v.setSelected(true);
                } else {
                    v.animate().scaleX(1f).scaleY(1f).setDuration(150).start();
                    v.setTranslationZ(0f);
                    v.setSelected(false);
                }
            });
        }
    }
}
