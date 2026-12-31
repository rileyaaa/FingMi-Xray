package com.fongmi.android.tv.playback.live;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.EpgData;

import java.util.Objects;

public final class LivePlayRequest {

    private final Channel channel;
    private final EpgData data;
    private final String group;
    private final long position;
    private final int line;
    private final String source;
    private final Object provider;

    private LivePlayRequest(@NonNull Channel channel, @Nullable EpgData data, long position) {
        this.channel = channel;
        this.data = data;
        synchronized (channel) {
            this.group = channel.getGroup() == null ? "" : channel.getGroup().getName();
            this.position = position;
            this.line = channel.getIndex();
            this.source = channel.getCurrent();
            // Different stations can share labels and a URL but use different playback metadata.
            // Rebuilt favorite rows keep the original contributing provider's scope.
            this.provider = channel.manualPlaybackScope();
        }
    }

    public static LivePlayRequest live(@NonNull Channel channel, long position) {
        return new LivePlayRequest(channel, null, position);
    }

    public static LivePlayRequest catchup(@NonNull Channel channel, @NonNull EpgData data, long position) {
        return new LivePlayRequest(channel, data, position);
    }

    public Channel getChannel() {
        return channel;
    }

    @NonNull
    public EpgData getCatchupData() {
        if (data == null) throw new IllegalStateException("Not a catchup request");
        return data;
    }

    /** Group captured with this playback request, independent of later UI focus. */
    public String getGroupName() {
        return group;
    }

    public String getSource() { return source; }

    public long getPosition() {
        return position;
    }

    public boolean isCatchup() {
        return data != null;
    }

    public boolean matches(@Nullable Channel current) {
        if (current == null) return false;
        synchronized (current) {
            String currentGroup = current.getGroup() == null ? "" : current.getGroup().getName();
            return provider == current.manualPlaybackScope() && channel.equals(current)
                    && group.equals(currentGroup) && line == current.getIndex()
                    && Objects.equals(source, current.getCurrent());
        }
    }

    public boolean matches(@Nullable LivePlayRequest request) {
        return request != null && provider == request.provider && channel.equals(request.channel) && group.equals(request.group)
                && line == request.line && Objects.equals(source, request.source)
                && position == request.position && Objects.equals(data, request.data);
    }
}
