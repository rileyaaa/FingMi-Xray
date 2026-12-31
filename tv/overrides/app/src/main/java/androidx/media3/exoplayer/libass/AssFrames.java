package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Objects;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** At most one pair of direct buffers in flight. Never reuse them while the view
 * copies their pixels. All methods except the decoder worker run on the view thread. */
final class AssFrames implements AutoCloseable {
    interface Output {
        void show(ByteBuffer primary, ByteBuffer secondary, int width, int height);
    }
    record Scene(AssTimeline primary, AssTimeline secondary, SubtitleFontFile font,
                 int width, int height, float scale, float firstBottom, float secondBottom,
                 long firstDelay, long secondDelay) {}

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Executor view;
    private final LibassConfiguration config;
    private final Lane first = new Lane(), second = new Lane();
    private boolean busy, closed, attached;
    private Scene scene;
    private Runnable next;
    private Output output;
    private long generation;

    AssFrames(LibassConfiguration config, Executor view) {
        this.config = config;
        this.view = view;
    }

    private final class Lane {
        private AssTimeline source;
        private AssTimeline.Reader reader;
        private SubtitleFontFile font;
        private ByteBuffer buffer;

        void release() {
            if (reader != null) reader.close();
            reader = null;
            source = null;
            font = null;
            buffer = null;
        }

        ByteBuffer render(AssTimeline track, Scene request, long at, float bottom) {
            try {
                if (track != source || !Objects.equals(font, request.font)) {
                    release();
                    source = track;
                    font = request.font;
                    if (track != null) reader = track.new Reader(config, font);
                }
                if (reader == null) return null;
                int bytes = request.width * request.height * 4;
                if (buffer == null || buffer.capacity() != bytes) buffer = ByteBuffer.allocateDirect(bytes);
                return reader.draw(buffer, request.width, request.height, at, request.scale, bottom) ? buffer : null;
            } catch (IOException | LinkageError | RuntimeException failure) {
                // Avoid retrying the same broken font or stream every video frame.
                if (reader != null) reader.close();
                reader = null;
                return null;
            }
        }
    }

    void invalidate() {
        generation++;
        next = null;
        if (output != null) output.show(null, null, 0, 0);
        output = null;
        scene = null;
    }

    void detach() {
        if (closed || !attached) return;
        attached = false;
        invalidate();
        worker.execute(() -> {
            first.release();
            second.release();
        });
    }

    boolean render(Scene request, long time, Output sink) {
        if (closed) return false;
        if (request.width <= 0 || request.height <= 0 ||
                (long) request.width * request.height > config.maxPixels)
            throw new IllegalArgumentException("Invalid caption resolution");
        if (sink != output || !request.equals(scene)) {
            invalidate();
            output = Objects.requireNonNull(sink);
            scene = request;
        }
        if (busy) {
            next = () -> render(request, time, sink);
            return false;
        }
        busy = attached = true;
        long lease = generation;
        worker.execute(() -> {
            ByteBuffer a = first.render(request.primary, request, time - request.firstDelay, request.firstBottom);
            ByteBuffer b = second.render(request.secondary, request, time - request.secondDelay, request.secondBottom);
            view.execute(() -> {
                try {
                    if (!closed && generation == lease) sink.show(a, b, request.width, request.height);
                } finally {
                    busy = false;
                    Runnable pending = next;
                    next = null;
                    if (pending != null && !closed) pending.run();
                }
            });
        });
        return true;
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        invalidate();
        worker.execute(() -> {
            first.release();
            second.release();
        });
        worker.shutdown();
    }
}
