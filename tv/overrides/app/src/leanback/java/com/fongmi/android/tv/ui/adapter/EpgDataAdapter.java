package com.fongmi.android.tv.ui.adapter;

import android.view.ViewGroup;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import java.lang.ref.WeakReference;
import java.time.LocalDate;

public class EpgDataAdapter extends BaseEpgDataAdapter {
    private final OnClickListener listener;
    private GuideOwner owner;

    public EpgDataAdapter(OnClickListener listener) {
        super(listener::onItemClick);
        this.listener = listener;
    }

    public void setEpgOwned(Channel channel, Object request, Object ticket, boolean retainRows,
                            Epg epg, LocalDate today, long catchupStart, @Nullable EpgData selected) {
        if (!retainRows || owner == null || !owner.matches(channel, request, ticket, today)) invalidateRows();
        owner = new GuideOwner(channel, request, ticket, today);
        super.setEpg(epg, today, catchupStart, selected);
    }

    @Override public void clear() {
        owner = null;
        super.clear();
    }

    @NonNull @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        ViewHolder holder = super.onCreateViewHolder(parent, viewType);
        holder.binding.getRoot().setLeftListener(() -> {
            if (!isCurrent(holder)) return;
            holder.cancelRowInput();
            listener.hideEpg();
        });
        return holder;
    }

    private static final class GuideOwner {
        final WeakReference<Object> channel, request, ticket;
        final String source, key;
        final int line;
        final LocalDate day;
        GuideOwner(Channel channel, Object request, Object ticket, LocalDate day) {
            this.channel = new WeakReference<>(channel);
            this.request = new WeakReference<>(request);
            this.ticket = new WeakReference<>(ticket);
            this.source = channel == null ? "" : channel.getEpg();
            this.key = channel == null ? "" : channel.getTvgId();
            this.line = channel == null ? -1 : channel.getIndex();
            this.day = day;
        }
        boolean matches(Channel channel, Object request, Object ticket, LocalDate day) {
            return channel != null && request != null && ticket != null
                    && this.channel.get() == channel && this.request.get() == request && this.ticket.get() == ticket
                    && source.equals(channel.getEpg()) && key.equals(channel.getTvgId())
                    && line == channel.getIndex() && this.day.equals(day);
        }
    }

    public interface OnClickListener {
        void hideEpg();
        void onItemClick(EpgData item);
    }
}
