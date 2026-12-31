package androidx.media3.exoplayer.text;

import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.TrackSelectionOverride;
import java.util.ArrayList;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Predicate;

/** Exactly-once completion for each admitted request, with explicit stale-owner reporting. */
public final class SideloadedSubtitleRequests<T> {
    @FunctionalInterface public interface Adder {
        boolean add(SubtitleConfiguration subtitle, boolean select, Consumer<TrackSelectionOverride> completed);
    }
    @FunctionalInterface public interface Completion<T> {
        void complete(SubtitleConfiguration subtitle, T owner, TrackSelectionOverride selection, boolean current);
    }
    private final Predicate<T> current;
    private final ArrayList<Pending> requests = new ArrayList<>();
    private long generation;
    public SideloadedSubtitleRequests(Predicate<T> current) { this.current = Objects.requireNonNull(current); }
    private final class Pending {
        final SubtitleConfiguration subtitle;
        final T owner;
        final Completion<T> callback;
        final long ticket = generation;
        Boolean accepted;
        boolean received, finished;
        TrackSelectionOverride result;
        Pending(SubtitleConfiguration subtitle, T owner, Completion<T> callback) {
            this.subtitle = subtitle; this.owner = owner; this.callback = callback;
        }
        void receive(TrackSelectionOverride selection) {
            if (finished || received) return;
            received = true; result = selection; deliver();
        }
        void deliver() {
            if (finished || !received || accepted == null) return;
            finished = true; requests.remove(this);
            if (accepted) callback.complete(subtitle, owner, result, ticket == generation && current.test(owner));
        }
    }
    public boolean add(SubtitleConfiguration subtitle, boolean select, T owner, Adder adder, Completion<T> callback) {
        Objects.requireNonNull(subtitle); Objects.requireNonNull(adder); Objects.requireNonNull(callback);
        if (!current.test(owner)) return false;
        Pending request = new Pending(subtitle, owner, callback);
        requests.add(request);
        try { request.accepted = adder.add(subtitle, select, request::receive); }
        catch (RuntimeException failure) { requests.remove(request); request.finished = true; throw failure; }
        if (!request.accepted) { requests.remove(request); request.finished = true; }
        else request.deliver();
        return request.accepted;
    }
    public void clear() {
        generation++;
        for (Pending request : new ArrayList<>(requests)) {
            request.received = true; request.result = null;
            request.deliver();
        }
    }
}
