package com.fongmi.android.tv.ui.presenter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.leanback.widget.Presenter;

import com.bumptech.glide.Glide;
import com.fongmi.android.tv.Product;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.databinding.AdapterVodBinding;
import com.fongmi.android.tv.utils.ImgUtil;
import com.fongmi.android.tv.utils.ResUtil;

public class HistoryPresenter extends Presenter {

    private final OnClickListener listener;
    private int width, height;
    private boolean delete;
    private long modeRevision;

    public HistoryPresenter(OnClickListener listener) {
        this.listener = listener;
        setLayoutSize();
    }

    public interface OnClickListener {

        boolean isCurrentHistory(HistoryPresenter source, History item);

        void onItemClick(History item);

        boolean canAcceptHistoryDeleteGesture();

        void onItemDelete(History item);

        boolean onLongClick(History item);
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
    }

    private void setClickListener(ViewHolder holder, History item, boolean displayedDelete) {
        // Do not turn a queued browse press into an action on a newly bound
        // delete row. Android invokes the current click listener when dispatched.
        holder.view.cancelPendingInputEvents();
        holder.view.setPressed(false);
        long revision = modeRevision;
        Object owner = new Object();
        holder.bindingOwner = owner;
        holder.view.setOnLongClickListener(view -> {
            if (!ownsAction(holder, item, owner, revision) || !listener.canAcceptHistoryDeleteGesture()) return true;
            // After the delete indicator is rendered, a long press clears the
            // current catalog. Do not let a queued gesture hit that path twice.
            if (displayedDelete) holder.bindingOwner = null;
            return listener.onLongClick(item);
        });
        holder.view.setOnClickListener(view -> {
            if (!ownsAction(holder, item, owner, revision)) return;
            if (displayedDelete) {
                // Only an active gesture may retire the one-shot delete owner.
                if (!listener.canAcceptHistoryDeleteGesture()) return;
                holder.bindingOwner = null;
                listener.onItemDelete(item);
            } else listener.onItemClick(item);
        });
    }

    private boolean ownsAction(ViewHolder holder, History item, Object owner, long revision) {
        return holder.bindingOwner == owner && revision == modeRevision && holder.view.isAttachedToWindow()
                && holder.view.isShown() && holder.view.isEnabled() && listener.isCurrentHistory(this, item);
    }

    @NonNull
    @Override
    public Presenter.ViewHolder onCreateViewHolder(@NonNull ViewGroup parent) {
        ViewHolder holder = new ViewHolder(AdapterVodBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
        holder.binding.getRoot().getLayoutParams().width = width;
        holder.binding.image.getLayoutParams().height = height;
        return holder;
    }

    @Override
    public void onBindViewHolder(@NonNull Presenter.ViewHolder viewHolder, Object object) {
        History item = (History) object;
        boolean same = item.getVodName().equals(item.getVodRemarks());
        ViewHolder holder = (ViewHolder) viewHolder;
        boolean displayedDelete = isDelete();
        setClickListener(holder, item, displayedDelete);
        holder.binding.name.setText(item.getVodName());
        holder.binding.site.setText(item.getSiteName());
        holder.binding.remark.setText(item.getVodRemarks());
        holder.binding.site.setVisibility(item.getSiteVisible());
        holder.binding.delete.setVisibility(displayedDelete ? View.VISIBLE : View.GONE);
        holder.binding.remark.setVisibility(displayedDelete || same ? View.GONE : View.VISIBLE);
        ImgUtil.load(item.getVodName(), item.getVodPic(), holder.binding.image);
    }

    @Override
    public void onUnbindViewHolder(@NonNull Presenter.ViewHolder viewHolder) {
        ViewHolder holder = (ViewHolder) viewHolder;
        holder.bindingOwner = null;
        holder.view.cancelPendingInputEvents();
        holder.view.setPressed(false);
        holder.view.setOnClickListener(null);
        holder.view.setOnLongClickListener(null);
        Glide.with(holder.binding.image).clear(holder.binding.image);
    }

    public static class ViewHolder extends Presenter.ViewHolder {

        private final AdapterVodBinding binding;
        private Object bindingOwner;

        public ViewHolder(@NonNull AdapterVodBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }
}