package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Objects;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** At most the primary and secondary selections. Only a new explicit retry reopens an error. */
final class TranscriptLoads<K> implements AutoCloseable {
    @FunctionalInterface interface Reader { SubtitleContent read() throws IOException; }

    private static final SubtitleContent ERROR =
            new SubtitleContent(java.util.List.of(), SubtitleContent.State.ERROR);

    private static final class Slot {
        SubtitleContent value = SubtitleContent.LOADING;
        Future<?> running;
        void cancel() { if (running != null) running.cancel(true); }
    }

    private final LinkedHashMap<K, Slot> entries = new LinkedHashMap<>(4, .75f, true);
    private final ThreadPoolExecutor workers = new ThreadPoolExecutor(
            2, 2, 20, TimeUnit.SECONDS, new ArrayBlockingQueue<>(2),
            job -> new Thread(job, "TV-caption-reader"));
    private Object owner;
    private boolean closed;

    TranscriptLoads() { workers.allowCoreThreadTimeOut(true); }

    synchronized void changeOwner(Object next) {
        if (closed || owner == next) return;
        owner = next;
        for (Slot slot : entries.values()) slot.cancel();
        entries.clear();
        workers.purge();
    }

    synchronized SubtitleContent content(Object source, K key, Reader read) {
        if (closed || source == null || owner != source) return SubtitleContent.UNSUPPORTED;
        Slot slot = entries.get(key);
        if (slot != null) return slot.value;
        if (entries.size() == 2) {
            var eldest = entries.values().iterator();
            eldest.next().cancel();
            eldest.remove();
            workers.purge();
        }
        Slot next = new Slot();
        entries.put(key, next);
        try {
            next.running = workers.submit(() -> {
                SubtitleContent loaded;
                try {
                    loaded = Objects.requireNonNull(read.read());
                    if (loaded.state == SubtitleContent.State.LOADING) loaded = ERROR;
                } catch (IOException | RuntimeException failure) {
                    loaded = ERROR;
                }
                synchronized (TranscriptLoads.this) {
                    // Only a still-reachable identical slot can publish. Stale callbacks
                    // neither mutate another item's cache nor reorder the active LRU.
                    if (source == owner && entries.containsValue(next)) {
                        next.value = loaded;
                        next.running = null;
                    }
                }
            });
        } catch (RejectedExecutionException busy) {
            next.value = ERROR;
        }
        return next.value;
    }

    synchronized boolean retryable(Object source, K key) {
        if (closed || source == null || owner != source) return false;
        Slot slot = entries.get(key);
        return slot != null && slot.value.state == SubtitleContent.State.ERROR;
    }

    synchronized void retry(Object source, K key) {
        if (retryable(source, key)) entries.remove(key);
    }

    @Override public synchronized void close() {
        changeOwner(null);
        closed = true;
        workers.shutdownNow();
    }
}
