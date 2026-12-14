package androidx.media3.decoder.ffmpeg;

import androidx.media3.decoder.DecoderException;
import androidx.media3.decoder.VideoDecoderOutputBuffer;

import java.io.DataInputStream;
import java.io.FileInputStream;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Arrays;

/** Exact samples at the clear packet boundary, no Android stubs and no network. */
public final class TvVideoCheck {
    private static void check(boolean pass) { if (!pass) throw new AssertionError(); }

    private record Packet(long pts, ByteBuffer data) {}
    private static final int W = 96, H = 64, BYTES = W * H * 3 / 2;
    private final byte[] reference;
    private int index;

    private TvVideoCheck(String prefix) throws Exception {
        reference = Files.readAllBytes(Path.of(prefix + ".yuv"));
        check(reference.length == BYTES * 16);
    }

    private boolean receive(TvVideoFrames frames, boolean draining) throws DecoderException {
        int status = frames.poll();
        if (status == TvVideoFrames.INPUT) {
            check(!draining);
            return false;
        }
        if (status == TvVideoFrames.END) {
            check(draining && index == 16);
            return false;
        }
        check(frames.width() == W && frames.height() == H && frames.timeUs() == index * 40000L);
        check(frames.poll() == TvVideoFrames.READY);
        // Real AndroidX output-buffer allocation and plane views, not an imitation.
        var out = new VideoDecoderOutputBuffer(unused -> {});
        out.init(frames.timeUs(), 0, null);
        check(out.initForYuvFrame(W, H, W, W / 2, frames.color()));
        frames.copy(out.data);
        byte[] actual = new byte[BYTES];
        int off = 0;
        for (ByteBuffer plane : out.yuvPlanes) {
            int size = plane.remaining();
            plane.get(actual, off, size);
            off += size;
        }
        check(off == BYTES && Arrays.equals(actual, 0, BYTES, reference, index * BYTES, (index+1)*BYTES));
        out.release();
        index++;
        return true;
    }

    private void exercise(String mime, String packets) throws Exception {
        try (var in = new DataInputStream(new FileInputStream(packets))) {
            byte[] init = in.readNBytes(in.readInt());
            Packet[] queue = new Packet[16];
            for (int i = 0; i < queue.length; ++i) {
                long pts = in.readLong();
                byte[] data = in.readNBytes(in.readInt());
                var bytes = ByteBuffer.allocateDirect(data.length + 11);
                bytes.position(7);
                bytes.put(data).flip().position(7);
                queue[i] = new Packet(pts, bytes);
            }
            check(in.read() == -1);
            try (var frames = new TvVideoFrames(mime, List.of(init))) {
                int blocks = 0;
                for (int iteration = 0; iteration < 3; iteration++) {
                    // Abort an in-flight GOP, then decode and replay all frames from a reset decoder.
                    int count = iteration == 0 ? 7 : 16;
                    index = 0;
                    for (int i = 0; i < count; ++i) {
                        var p = queue[i];
                        while (!frames.offer(p.data(), p.pts())) {
                            check(receive(frames, false));
                            blocks++;
                        }
                        check(p.data().position() == 7);
                    }
                    if (iteration > 0) {
                        while (!frames.offer(null, 0)) check(receive(frames, false));
                        int beforeEof = index;
                        while (receive(frames, true)) { /* decoder drain */ }
                        check(index == 16 && index > beforeEof && frames.poll() == TvVideoFrames.END);
                    }
                    frames.reset();
                    check(frames.poll() == TvVideoFrames.INPUT);
                }
                check(blocks > 0);
                System.out.println("OPEN_VIDEO_JNI " + packets + " 2x16 exact YUV frames and PTS, mid-GOP reset, EOS, retries=" + blocks);
            }
        }
    }

    private void motion() throws Exception {
        try (var in = new DataInputStream(new FileInputStream("h264.annexb"));
             var frames = new TvVideoFrames("video/avc", List.of(in.readNBytes(in.readInt())))) {
            Packet[] queue = new Packet[16];
            for (int i = 0; i < queue.length; i++) {
                long pts = in.readLong();
                int size = in.readInt();
                queue[i] = new Packet(pts, ByteBuffer.allocateDirect(size).put(in.readNBytes(size)).flip());
            }
            long origin = 43_201_123_456L;
            for (int fps : new int[]{60, 120, 0}) {
                int width = fps == 120 ? 72 : W, height = fps == 120 ? 48 : H;
                int size = width * height * 3 / 2;
                ByteBuffer pixels = ByteBuffer.allocateDirect(size);
                byte[] bytes = new byte[size];
                frames.motion(fps, fps == 120 ? 48 : 480);
                int sent = 0, got = 0, unique = 0;
                for (int loop = 0; ; loop++) {
                    check(loop < 240);
                    if (sent < queue.length) {
                        Packet p = queue[sent];
                        if (frames.offer(p.data(), p.pts() + origin)) sent++;
                    } else if (sent == queue.length && frames.offer(null, 0)) sent++;
                    int status = frames.poll();
                    if (status == TvVideoFrames.END) break;
                    if (status == TvVideoFrames.INPUT) continue;
                    long expected = origin + Math.round(got * 1_000_000.0 / (fps == 0 ? 25 : fps));
                    if (frames.timeUs() != expected || frames.width() != width || frames.height() != height)
                        throw new AssertionError(fps + " index=" + got + " got=" + frames.timeUs() + " expected=" + expected);
                    frames.copy(pixels.clear());
                    pixels.get(bytes);
                    if (fps == 60) {
                        int same = 0;
                        for (int i = 0; i < 16; ++i)
                            if (Arrays.equals(bytes, 0, BYTES, reference, i * BYTES, (i+1)*BYTES)) same++;
                        if (same == 0) unique++;
                    }
                    if (fps == 0) check(Arrays.equals(bytes, 0, BYTES, reference, got * BYTES, (got+1)*BYTES));
                    got++;
                }
                if (got != (fps == 0 ? 16 : fps * 3 / 5 + 1)) throw new AssertionError(fps + " frames=" + got);
                if (fps == 60) check(unique > 0);
                System.out.println("OPEN_MOTION " + fps + " Hz " + width + "x" + height + " frames=" + got +
                        (fps == 60 ? " distinct interpolated=" + unique : "") + " exact timestamps, flush and EOS");
                frames.reset();
                origin += 1_234_567;
            }
        }
    }

    private static void policy() {
        int[] selections = {0};
        var first = new TvMotion(0, 480, () -> selections[0]++);
        var second = new TvMotion(120, 540, null);
        check(first.effective(-1, -1, -1) == 0);
        first.select(60);
        check(first.effective(59.94f, 1280, 720) == 60 && first.effective(60, 1280, 720) == 0);
        first.select(120);
        check(first.effective(60, 1280, 720) == 120 && first.effective(25, 30, 50) == 0);
        check(selections[0] == 1);
        first.select(0);
        check(selections[0] == 2 && second.targetFps() == 120);
        try { first.select(30); throw new AssertionError(); }
        catch (IllegalArgumentException good) { check(first.targetFps() == 0); }
        var failed = new TvMotion(60, 480, () -> { throw new IllegalStateException(); });
        try { failed.select(0); throw new AssertionError(); }
        catch (IllegalStateException good) { check(failed.targetFps() == 60); }
        System.out.println("OPEN_MOTION_POLICY no source downsampling; per-owner and rollback OK");
    }

    private static void color() {
        // Odd dimensions, padded RGBA destination. Keep the three padding pixels untouched.
        int width = 7, height = 5;
        var yuv = ByteBuffer.allocateDirect(width * height + 2 * 4 * 3);
        for (int i = 0; i < width * height; i++) yuv.put((byte) (i % 2 == 0 ? 16 : 235));
        while (yuv.hasRemaining()) yuv.put((byte)128);
        var dst = ByteBuffer.allocateDirect((width + 3) * height * 4);
        check(TvVideoFrames.draw(dst, yuv, width, height, VideoDecoderOutputBuffer.COLORSPACE_BT709));
        for (int y = 0; y < height; ++y) for (int x = 0; x < width + 3; ++x)
            check(dst.getInt() == (x >= width ? 0 : (y * width + x) % 2 == 0 ? 255 : -1));
        System.out.println("OPEN_VIDEO_RGBA 7x5 odd frame, range and stride");
    }

    public static void main(String[] args) throws Exception {
        new TvVideoCheck("h264").exercise("video/avc", "h264.packets");
        new TvVideoCheck("hevc").exercise("video/hevc", "hevc.packets");
        new TvVideoCheck("vp9").exercise("video/x-vnd.on2.vp9", "vp9.packets");
        new TvVideoCheck("h264").exercise("video/avc", "h264.annexb");
        new TvVideoCheck("hevc").exercise("video/hevc", "hevc.annexb");
        color();
        policy();
        new TvVideoCheck("h264").motion();
    }
}
