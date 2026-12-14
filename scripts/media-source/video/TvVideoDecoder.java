package androidx.media3.decoder.ffmpeg;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.decoder.Decoder;
import androidx.media3.decoder.DecoderException;
import androidx.media3.decoder.DecoderInputBuffer;
import androidx.media3.decoder.VideoDecoderOutputBuffer;

import java.util.ArrayDeque;

/** A pull decoder: EAGAIN preserves the packet, delayed B frames are drained before EOS. */
final class TvVideoDecoder implements Decoder<DecoderInputBuffer, VideoDecoderOutputBuffer, DecoderException> {
    private final TvVideoFrames frames;
    private final Format format;
    private final TvMotion motion;
    private final DecoderInputBuffer input =
            new DecoderInputBuffer(DecoderInputBuffer.BUFFER_REPLACEMENT_MODE_DIRECT);
    private final ArrayDeque<VideoDecoderOutputBuffer> pool = new ArrayDeque<>();
    private long startUs = Long.MIN_VALUE;
    private boolean loaned, waiting, draining, done, closed;
    private int mode = C.VIDEO_OUTPUT_MODE_NONE;

    TvVideoDecoder(Format format, TvMotion motion) throws DecoderException {
        this.format = format;
        this.motion = motion;
        frames = new TvVideoFrames(format.sampleMimeType, format.initializationData);
        for (int i = 0; i < 3; i++) pool.add(new VideoDecoderOutputBuffer(this::recycle));
    }

    @Override public String getName() { return "FingMi-FFmpeg-video"; }
    @Override public synchronized void setOutputStartTimeUs(long timeUs) { startUs = timeUs; }
    synchronized void outputMode(int output) { mode = output; }

    private synchronized void recycle(VideoDecoderOutputBuffer frame) {
        if (closed || pool.contains(frame)) return;
        frame.clear();
        pool.addLast(frame);
    }

    @Override public synchronized DecoderInputBuffer dequeueInputBuffer() {
        if (closed || loaned || waiting || draining || done) return null;
        loaned = true;
        input.clear();
        return input;
    }

    @Override public synchronized void queueInputBuffer(DecoderInputBuffer sample) throws DecoderException {
        if (closed || !loaned || sample != input) throw new IllegalStateException("Unexpected video packet");
        loaned = false;
        if (input.isEncrypted()) throw new DecoderException("Not a secure renderer");
        // Some demuxers emit empty samples. Only an explicit EOS can drain the decoder.
        if (!input.isEndOfStream() && (input.data == null || !input.data.hasRemaining())) return;
        waiting = true;
        submit();
    }

    private void submit() throws DecoderException {
        boolean end = input.isEndOfStream();
        if (frames.offer(end ? null : input.data, input.timeUs)) {
            waiting = false;
            draining = end;
        }
    }

    @Override public synchronized VideoDecoderOutputBuffer dequeueOutputBuffer() throws DecoderException {
        if (closed || done || pool.isEmpty()) return null;
        frames.motion(motion.effective(format.frameRate, format.width, format.height), motion.heightLimit);
        int status = frames.poll();
        if (waiting) {
            submit();
            if (status == TvVideoFrames.INPUT) status = frames.poll();
        }
        if (status == TvVideoFrames.INPUT) return null;
        VideoDecoderOutputBuffer output = pool.removeFirst();
        if (status == TvVideoFrames.END) {
            done = true;
            output.addFlag(C.BUFFER_FLAG_END_OF_STREAM);
            return output;
        }
        try {
            int w = frames.width(), h = frames.height();
            output.init(frames.timeUs(), mode, null);
            output.format = format;
            output.shouldBeSkipped = frames.timeUs() < startUs;
            if (!output.initForYuvFrame(w, h, w, (w + 1) / 2, frames.color()))
                throw new DecoderException("Invalid decoded picture");
            frames.copy(output.data);
            return output;
        } catch (DecoderException | RuntimeException e) {
            recycle(output);
            throw e;
        }
    }

    @Override public synchronized void flush() {
        if (closed) return;
        frames.reset();
        loaned = waiting = draining = done = false;
        startUs = Long.MIN_VALUE;
        input.clear();
    }

    @Override public synchronized void release() {
        if (closed) return;
        closed = true;
        pool.clear();
        frames.close();
    }
}
