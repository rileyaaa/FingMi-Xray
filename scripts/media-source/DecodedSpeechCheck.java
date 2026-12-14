package androidx.media3.common.audio;

import androidx.media3.common.C;
import com.fongmi.android.tv.player.audio.AudioSubtitleCaptureScope;
import com.fongmi.android.tv.player.audio.AudioSubtitlePcmInput;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.LongConsumer;

public final class DecodedSpeechCheck {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static byte[] process(byte[] bytes, int type, int channels, int inHz, int outHz) {
        var converter = new Pcm16MonoConverter(inHz, channels, type, outHz);
        var out = new ByteArrayOutputStream();
        out.writeBytes(converter.encode(bytes));
        out.writeBytes(converter.finish());
        check(converter.finish().length == 0);
        return out.toByteArray();
    }

    private static void queue() {
        Object token = new Object();
        var q = new TimedPcmBuffer(token);
        byte[] a = new byte[]{42, 14, 15, 16, 17, 88};
        ByteBuffer source = ByteBuffer.wrap(a, 1, 4);
        check(q.offerFrames(source, 3, 2, 16000, 2050));
        check(q.token == token && source.position() == 1 && source.limit() == 5);
        a[1] = 113;
        check(q.peek().pcm()[0] == 14 && q.peek().pcm().length == 4);
        check(q.peek().startUs() == 2237 && q.peek().endUs() == 2362);
        var calls = new AtomicInteger();
        LongConsumer listener = time -> {
            check(!Thread.holdsLock(q) && time == 2362);
            calls.incrementAndGet();
        };
        q.setInputListener(listener);
        q.clearInputListener(time -> { throw new AssertionError(); });
        check(q.offerFrames(source, 5, 2, 16000, 2050) && calls.get() == 2);
        q.clearInputListener(listener);
        q.remove();
        check(q.peek().startUs() == 2362);
        q.remove();
        check(q.peek() == null && !q.hasOverflowed());
        var buf = ByteBuffer.allocate(65536);
        for (int i = 0; i < 64; i++) check(q.offerTimed(buf, i, i + 1));
        check(!q.offerTimed(buf, 64, 65) && q.hasOverflowed() && q.peek().startUs() == 0);
        q.remove();
        check(!q.offerTimed(buf, 65, 66) && calls.get() == 2);
        var tiny = new TimedPcmBuffer(new Object());
        for (int i = 0; i < 2048; i++) check(tiny.offerTimed(source, i, i + 1));
        check(!tiny.offerTimed(source, 2048, 2049) && tiny.hasOverflowed());
        var fragments = new TimedPcmBuffer(new Object());
        try {
            fragments.offerFrames(ByteBuffer.allocate(3), 0, 2, 44100, 0);
            throw new AssertionError("partial frame");
        } catch (IllegalArgumentException expected) { check(fragments.peek() == null); }
    }

    private static void formats() {
        for (int encoding : new int[]{C.ENCODING_PCM_8BIT, C.ENCODING_PCM_16BIT, C.ENCODING_PCM_16BIT_BIG_ENDIAN,
                C.ENCODING_PCM_24BIT, C.ENCODING_PCM_24BIT_BIG_ENDIAN, C.ENCODING_PCM_32BIT,
                C.ENCODING_PCM_32BIT_BIG_ENDIAN, C.ENCODING_PCM_FLOAT, C.ENCODING_PCM_FLOAT_BIG_ENDIAN,
                C.ENCODING_PCM_DOUBLE, C.ENCODING_PCM_DOUBLE_BIG_ENDIAN}) {
            var b = ByteBuffer.allocate(48);
            b.order(encoding >= 0x10000000 && encoding != C.ENCODING_PCM_DOUBLE ?
                    ByteOrder.BIG_ENDIAN : ByteOrder.LITTLE_ENDIAN);
            for (int value : new int[]{-96, 0, 64}) {
                switch (encoding) {
                    case C.ENCODING_PCM_8BIT -> b.put((byte) (128 + value));
                    case C.ENCODING_PCM_16BIT, C.ENCODING_PCM_16BIT_BIG_ENDIAN -> b.putShort((short)(value << 8));
                    case C.ENCODING_PCM_24BIT -> b.putShort((short) 0).put((byte) value);
                    case C.ENCODING_PCM_24BIT_BIG_ENDIAN -> b.put((byte) value).putShort((short) 0);
                    case C.ENCODING_PCM_32BIT, C.ENCODING_PCM_32BIT_BIG_ENDIAN -> b.putInt(value << 24);
                    case C.ENCODING_PCM_FLOAT, C.ENCODING_PCM_FLOAT_BIG_ENDIAN -> b.putFloat(value / 128f);
                    default -> b.putDouble(value / 128d);
                }
            }
            var out = process(Arrays.copyOf(b.array(), b.position()), encoding, 1, 16000, 16000);
            check(Arrays.equals(out, new byte[]{0, -96, 0, 0, 0, 64}));
        }
        var invalid = ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN)
                .putFloat(Float.NaN).putFloat(Float.POSITIVE_INFINITY).array();
        check(Arrays.equals(process(invalid, C.ENCODING_PCM_FLOAT, 1, 16000, 16000), new byte[4]));
    }

    private static void rates() {
        for (int input : new int[]{8000, 11025, 16000, 24000, 44100, 48000, 96000, 192000}) {
            var data = new byte[input * 2 + 6];
            new java.util.Random(input).nextBytes(data);
            for (int out : new int[]{16000, 24000}) {
                var expected = process(data, C.ENCODING_PCM_16BIT, 1, input, out);
                check(expected.length == (data.length / 2 * (long)out / input) * 2);
                var c = new Pcm16MonoConverter(input, 1, C.ENCODING_PCM_16BIT, out);
                var sliced = new ByteArrayOutputStream();
                for (int index = 0; index < data.length; index += 74)
                    sliced.writeBytes(c.encode(Arrays.copyOfRange(data, index, Math.min(data.length, index + 74))));
                sliced.writeBytes(c.finish());
                check(Arrays.equals(expected, sliced.toByteArray()));
            }
        }
        var stereo = ByteBuffer.allocate(48000 * 4).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < 48000; i++) {
            var sample = (short) Math.round(22000 * Math.sin(Math.PI * i / 2));
            stereo.putShort(sample).putShort(sample);
        }
        // A 12 kHz tone must not turn into a loud 4 kHz alias at 16 kHz.
        byte[] down = process(stereo.array(), C.ENCODING_PCM_16BIT, 2, 48000, 16000);
        var checkStopBand = ByteBuffer.wrap(down).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 64; i < down.length - 64; i += 2) check(Math.abs(checkStopBand.getShort(i)) < 55);
    }

    private static void retire() {
        var tap = new PlaybackPcmCapture();
        var client = new BufferedPlaybackPcmCapture(tap);
        var late = new BufferedPlaybackPcmCapture(tap);
        Object a = new Object(), b = new Object(), period = new Object(), epoch = new Object();
        check(client.capture(a) && tap.ticket() == null && !late.capture(b));
        tap.changeOutput(PlaybackPcmCapture.Status.AVAILABLE);
        Object first = tap.ticket();
        var pcm = ByteBuffer.wrap(new byte[]{1, 2, 3, 4});
        check(first != null && tap.publish(first, period, epoch, 8000, 1, C.ENCODING_PCM_16BIT, pcm, 0, 250));
        var previous = client.stream();
        check(previous != null && previous.generation() == epoch && previous.periodUid() == period);
        check(late.stream() == null && !late.capture(null));
        check(client.capture(b) && !tap.publish(first, period, epoch, 8000, 1, C.ENCODING_PCM_16BIT, pcm, 0, 250));
        check(client.stream() == null && previous.queue().token == a);
        var second = tap.ticket();
        check(tap.publish(second, period, epoch, 8000, 1, C.ENCODING_PCM_16BIT, pcm, 250, 500));
        var next = client.stream();
        check(next != previous && next.queue().token == b);
        var drain = new AtomicInteger();
        late.drain(drain::incrementAndGet);
        check(drain.get() == 0);
        client.drain(drain::incrementAndGet);
        client.drain(drain::incrementAndGet);
        check(drain.get() == 1 && client.stream() == next);
        check(!tap.publish(second, period, epoch, 8000, 1, C.ENCODING_PCM_16BIT, pcm, 500, 750));
        check(client.capture(null) && client.stream() == null);
        for (var status : PlaybackPcmCapture.Status.values()) {
            tap.changeOutput(status);
            check(tap.getStatus() == status);
            boolean admitted = status == PlaybackPcmCapture.Status.AVAILABLE || status == PlaybackPcmCapture.Status.PENDING;
            check(client.capture(a) == admitted);
            check(client.capture(null));
        }
        tap.changeOutput(PlaybackPcmCapture.Status.AVAILABLE);
        check(client.capture(a));
        Object third = tap.ticket();
        tap.changeOutput(PlaybackPcmCapture.Status.AVAILABLE);
        check(tap.ticket() != third && !tap.publish(third, period, epoch, 8000, 1, C.ENCODING_PCM_16BIT, pcm, 0, 250));
        check(!tap.publish(tap.ticket(), period, epoch, 8000, 2, -1, pcm, 0, 250));
        check(tap.getStatus() == PlaybackPcmCapture.Status.UNSUPPORTED_OUTPUT && tap.ticket() == null);
        System.out.println("OPEN_PCM_CAPTURE replacement, status, stream identity, output epoch and exactly-one drain");
    }

    public static void main(String[] args) throws Exception {
        retire();
        queue();
        formats();
        rates();
        var scope = new AudioSubtitleCaptureScope();
        var period = new Object();
        var mode = AudioSubtitleCaptureScope.Mode.PCM;
        var owner = scope.open(period, mode);
        var tap = new PlaybackPcmCapture();
        AudioPcmSource source = new BufferedPlaybackPcmCapture(tap);
        check(source.capture(owner));
        tap.changeOutput(PlaybackPcmCapture.Status.AVAILABLE);
        var receipt = tap.ticket();
        var epoch = new Object();
        var intake = new AudioSubtitlePcmInput(scope, owner, period, 5, 2, 2, new AudioSubtitlePcmInput.Sink() {
            @Override public void samples(AudioSubtitlePcmInput.Frame frame, boolean gap,
                                          java.util.function.BooleanSupplier current) {
                check(current.getAsBoolean() && gap == (frame.startUs == 0));
                check(tap.publish(receipt, period, epoch, frame.rate, frame.channels, C.ENCODING_PCM_16BIT,
                        frame.samples(), frame.startUs, frame.endUs));
            }
            @Override public void finish(AudioSubtitlePcmInput.Terminal end) {
                check(end.isCurrent() && end.lastSourceEndUs >= 3_900_000);
                source.drain(() -> check(source.stream().queue().peek() == null));
            }
        });
        var data = Files.readAllBytes(Path.of(args[0]));
        var encoder = new Pcm16MonoConverter(48000, 1, C.ENCODING_PCM_16BIT, 16000);
        var out = new ByteArrayOutputStream();
        long clock = 0;
        int frames = 0;
        for (int offset = 0; offset < data.length; offset += 2054) {
            int length = Math.min(data.length - offset, 2054);
            var frame = new AudioSubtitlePcmInput.Frame(5, 31, 2, 4, 2, AudioSubtitlePcmInput.PCM_S16,
                    1, 48000, length / 2, clock, (offset + length) / 2 * 1_000_000L / 48000,
                    ByteBuffer.wrap(data, offset, length));
            check(!intake.offer(frame, period, mode, false, () -> false));
            check(intake.offer(frame, period, mode, false, () -> true));
            var stream = source.stream();
            check(stream.generation() == epoch && stream.periodUid() == period);
            var queue = stream.queue();
            check(queue.token == owner);
            var first = queue.peek();
            check(first.startUs() == clock);
            clock = first.endUs();
            queue.remove();
            out.writeBytes(encoder.encode(first.pcm()));
            frames++;
        }
        var drain = scope.requestDrain(owner, period, mode);
        check(!intake.finish(drain, 5, 31, 2, 2, 4, clock - 1, period, mode, () -> true));
        check(intake.finish(drain, 5, 31, 2, 2, 4, clock, period, mode, () -> true));
        check(!intake.finish(drain, 5, 31, 2, 2, 4, clock, period, mode, () -> true));
        out.writeBytes(encoder.finish());
        check(out.size() == data.length / 6 * 2 && out.size() >= 126000);
        Files.write(Path.of(args[1]), out.toByteArray());
        System.out.println("OPEN_PCM 11 formats, 16 rates, chunk-independent, stop band, overflow, "
                + frames + " owned frames -> " + out.size() / 2 + " PCM16 mono samples");
    }
}
