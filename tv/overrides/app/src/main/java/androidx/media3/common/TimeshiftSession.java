package androidx.media3.common;

import android.os.Looper;
import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import com.google.common.base.Supplier;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import com.google.common.util.concurrent.SettableFuture;
import java.util.Objects;
import java.util.concurrent.CancellationException;
import java.util.concurrent.ExecutionException;
import java.util.function.Consumer;
import java.util.function.LongFunction;
import java.util.function.LongUnaryOperator;

/** Cancelable source resolution around the existing source-backed TV catch-up timeline. */
public final class TimeshiftSession<T> {
    private final Clock clock;
    private final HandlerWrapper handler;
    private final TimeshiftTimeline timeline;
    private final Runnable changed, error, update = this::updateWindow;
    private final Consumer<T> apply;
    private LongUnaryOperator start;
    private LongFunction<ListenableFuture<T>> resolve;
    private ListenableFuture<T> request;
    private SettableFuture<Void> completion;
    private long generation;
    public TimeshiftSession(Looper looper, Clock clock, Runnable changed, Consumer<T> apply, Runnable error) {
        this.clock = Objects.requireNonNull(clock);
        this.changed = Objects.requireNonNull(changed);
        this.apply = Objects.requireNonNull(apply);
        this.error = Objects.requireNonNull(error);
        handler = clock.createHandler(looper, null);
        timeline = new TimeshiftTimeline(clock);
    }
    public void start(MediaItem item, LongUnaryOperator start, LongFunction<ListenableFuture<T>> resolve) {
        clear();
        this.start = Objects.requireNonNull(start);
        this.resolve = Objects.requireNonNull(resolve);
        timeline.start(item);
        updateWindow();
    }
    public void clear() {
        boolean active = isActive();
        generation++;
        start = null; resolve = null;
        cancelPending();
        handler.removeCallbacks(update);
        timeline.clear();
        if (active) changed.run();
    }
    private void cancelPending() {
        ListenableFuture<T> old = request; request = null;
        SettableFuture<Void> done = completion; completion = null;
        if (old != null) old.cancel(false);
        if (done != null) done.cancel(false);
    }
    public boolean isActive() { return start != null; }
    public boolean isReplaying() { return isActive() && timeline.isReplaying(); }
    public long getDurationMs() { return timeline.getDurationMs(); }
    public long getPositionMs(Player player) { return timeline.getPositionMs(player); }
    public SimpleBasePlayer.State projectState(Player player, SimpleBasePlayer.State state) { return timeline.projectState(player, state); }
    public long onSourceRestart(long sourcePositionMs) {
        boolean replay = isReplaying();
        timeline.onSourceRestart();
        return replay && sourcePositionMs >= 0 ? sourcePositionMs : C.TIME_UNSET;
    }
    private void updateWindow() {
        if (!isActive()) return;
        handler.removeCallbacks(update);
        long ticket = generation;
        long now = clock.currentTimeMillis();
        timeline.updateWindow(start.applyAsLong(now), now);
        changed.run();
        if (isActive() && generation == ticket) handler.postDelayed(update, 1000);
    }
    public ListenableFuture<?> seekTo(long position, Supplier<ListenableFuture<?>> forward) {
        Objects.requireNonNull(forward);
        if (!isActive()) return forward.get();
        cancelPending();
        long ticket = ++generation;
        long time = timeline.getSeekTimeMs(position);
        SettableFuture<Void> done = SettableFuture.create();
        completion = done;
        final ListenableFuture<T> source;
        try { source = Objects.requireNonNull(resolve.apply(time)); }
        catch (RuntimeException failure) {
            completion = null;
            done.setException(failure);
            error.run();
            return done;
        }
        request = source;
        done.addListener(() -> { if (done.isCancelled()) source.cancel(false); }, MoreExecutors.directExecutor());
        source.addListener(() -> handler.post(() -> {
            if (!isActive() || generation != ticket || request != source || completion != done || done.isCancelled()) return;
            request = null; completion = null;
            try {
                T value = Futures.getDone(source);
                timeline.onSourceResolved(time);
                apply.accept(value);
                if (generation == ticket && isActive()) changed.run();
                done.set(null);
            } catch (CancellationException cancelled) {
                done.cancel(false);
            } catch (ExecutionException | RuntimeException failure) {
                done.setException(failure instanceof ExecutionException && failure.getCause() != null ? failure.getCause() : failure);
                if (generation == ticket && isActive()) error.run();
            }
        }), MoreExecutors.directExecutor());
        return done;
    }
}
