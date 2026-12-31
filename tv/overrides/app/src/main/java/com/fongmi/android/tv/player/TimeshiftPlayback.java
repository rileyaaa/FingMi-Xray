package com.fongmi.android.tv.player;

import androidx.annotation.NonNull;
import androidx.media3.common.C;
import androidx.media3.common.SimpleBasePlayer.State;
import androidx.media3.common.TimeshiftSession;
import androidx.media3.common.util.Clock;

import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Timeshift;
import com.fongmi.android.tv.player.media.ConcatenatingUrl;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.github.catvod.net.OkHttp;
import com.google.common.base.Supplier;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import com.google.common.util.concurrent.SettableFuture;

import java.io.IOException;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.Request;
import okhttp3.Response;

public final class TimeshiftPlayback {

    private final PlayerManager owner;
    private final Call.Factory requests;
    private final Clock clock;
    private final TimeshiftSession<Result> session;
    private PlaySpec currentSpec;
    private boolean parked;
    private boolean parkedReplay;
    private long parkedDuration;
    private long parkedPosition;
    private long parkedSourcePosition;
    private long generation;
    private final java.util.Set<SettableFuture<Result>> outstanding = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());

    TimeshiftPlayback(PlayerManager owner) {
        this(owner, OkHttp.client(), Clock.DEFAULT);
    }

    TimeshiftPlayback(PlayerManager owner, Call.Factory requests, Clock clock) {
        this.owner = owner;
        this.requests = requests;
        this.clock = clock;
        this.session = new TimeshiftSession<>(owner.getPlayer().getApplicationLooper(), clock, () -> { if (!parked) owner.onTimeshiftChanged(); }, result -> { if (!parked) owner.applyTimeshift(result); }, () -> { if (!parked) owner.onTimeshiftError(); });
    }

    void start(PlaySpec spec) {
        clear();
        Timeshift config = spec.getTimeshift();
        if (config == null || !config.isValid(clock.currentTimeMillis())) return;
        currentSpec = spec;
        session.start(MediaItemFactory.from(spec), config::getStart, time -> resolveSource(config, time));
    }

    void clear() {
        generation++;
        currentSpec = null;
        cancelOutstanding();
        session.clear();
        parked = false;
    }

    private void cancelOutstanding() {
        for (SettableFuture<Result> future : outstanding) future.cancel(false);
        outstanding.clear();
    }

    void park() {
        if (parked || !session.isActive()) return;
        parkedReplay = session.isReplaying();
        parkedDuration = session.getDurationMs();
        parkedPosition = session.getPositionMs(owner.getPlayer());
        parkedSourcePosition = owner.getPlayer().getCurrentPosition();
        parked = true;
        generation++;
        cancelOutstanding();
        // The upstream session owns its timer and pending source. Clearing it is
        // the public cancellation boundary; keep only immutable resume facts here.
        session.clear();
    }

    void restoreParked() {
        if (!parked) return;
        PlaySpec spec = currentSpec;
        Timeshift config = spec == null ? null : spec.getTimeshift();
        parked = false;
        if (config == null || !config.isValid(clock.currentTimeMillis())) {
            clear();
            return;
        }
        generation++;
        session.start(MediaItemFactory.from(spec), config::getStart, time -> resolveSource(config, time));
        session.onSourceRestart(parkedSourcePosition);
    }

    public boolean isActive() {
        return parked ? currentSpec != null : session.isActive();
    }

    public boolean isReplaying() {
        return parked ? parkedReplay : session.isReplaying();
    }

    long onSourceRestart(long sourcePositionMs) {
        return session.onSourceRestart(sourcePositionMs);
    }

    long getDuration() {
        return parked ? parkedDuration : session.getDurationMs();
    }

    long getPosition() {
        return parked ? parkedPosition : session.getPositionMs(owner.getPlayer());
    }

    public State getState(State state) {
        return parked ? state : session.projectState(owner.getPlayer(), state);
    }

    public ListenableFuture<?> seekTo(long position) {
        return seekTo(position, () -> {
            if (position == C.TIME_UNSET) owner.getPlayer().seekToDefaultPosition();
            else owner.getPlayer().seekTo(position);
            return Futures.immediateVoidFuture();
        });
    }

    public ListenableFuture<?> seekTo(long position, Supplier<ListenableFuture<?>> forwardSeek) {
        return parked ? Futures.immediateVoidFuture() : session.seekTo(position, forwardSeek);
    }

    private ListenableFuture<Result> resolveSource(Timeshift config, long time) {
        SettableFuture<Result> future = SettableFuture.create();
        PlaySpec spec = currentSpec;
        long admitted = generation;
        if (parked || spec == null) {
            future.cancel(false);
            return future;
        }
        Call.Factory transport = spec.getScopedCalls() == null ? requests : spec.getScopedCalls();
        final Call call;
        try {
            call = transport.newCall(new Request.Builder().url(config.getUrl(time)).build());
        } catch (RuntimeException error) {
            future.setException(error);
            return future;
        }
        outstanding.add(future);
        future.addListener(() -> {
            outstanding.remove(future);
            if (future.isCancelled()) call.cancel();
        }, MoreExecutors.directExecutor());
        call.enqueue(new Callback() {
            @Override
            public void onFailure(@NonNull Call call, @NonNull IOException error) {
                future.setException(error);
            }

            @Override
            public void onResponse(@NonNull Call call, @NonNull Response response) {
                try (response) {
                    Result result = readSource(response);
                    if (parked || admitted != generation || currentSpec != spec) future.cancel(false);
                    else future.set(result);
                } catch (Exception error) {
                    future.setException(error);
                }
            }
        });
        return future;
    }

    private Result readSource(Response response) throws IOException {
        if (!response.isSuccessful() || response.body() == null) throw new IOException("Invalid timeshift response");
        Result result = Result.fromJson(response.body().string());
        if (result.hasMsg() || result.needParse()) throw new IOException("Missing direct timeshift source");
        String url = result.getRealUrl();
        if (url.isEmpty() || !ConcatenatingUrl.isValid(url)) throw new IOException("Invalid timeshift URL");
        return result;
    }
}
