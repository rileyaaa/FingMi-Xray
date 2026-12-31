package androidx.media3.common.audio;

import androidx.media3.common.C;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Downmix and convert timed, interleaved PCM to signed little-endian mono for the subtitle engine. */
public final class Pcm16MonoConverter {
    // The phase table and circular history are bounded independently of stream length.
    private static final int PHASES = 256;
    private final int inputHz, channels, encoding, outputHz, width, radius;
    private final ByteOrder order;
    private final double[][] kernels = new double[PHASES][];
    private final double[] ring;
    private long written, next;
    private boolean finished;

    public Pcm16MonoConverter(AudioProcessor.AudioFormat format, int targetHz) {
        this(format.sampleRate, format.channelCount, format.encoding, targetHz);
    }

    Pcm16MonoConverter(int inputHz, int channels, int encoding, int outputHz) {
        if (inputHz < 8000 || inputHz > 192000 || outputHz < 8000 || outputHz > 192000
                || channels < 1 || channels > 32) throw new IllegalArgumentException("Unsupported PCM format");
        this.inputHz = inputHz;
        this.outputHz = outputHz;
        this.channels = channels;
        this.encoding = encoding;
        this.width = channels * sampleBytes(encoding);
        order = orderOf(encoding);
        radius = (int) Math.ceil(16 * Math.max(1d, (double) inputHz / outputHz));
        ring = new double[2 * radius + 2];
    }

    static boolean supports(int rate, int channels, int encoding, int length) {
        try {
            return rate >= 8000 && rate <= 192000 && channels >= 1 && channels <= 32 &&
                    length > 0 && length % (channels * sampleBytes(encoding)) == 0;
        } catch (IllegalArgumentException unsupported) { return false; }
    }

    private static int sampleBytes(int encoding) {
        return switch (encoding) {
            case C.ENCODING_PCM_8BIT -> 1;
            case C.ENCODING_PCM_16BIT, C.ENCODING_PCM_16BIT_BIG_ENDIAN -> 2;
            case C.ENCODING_PCM_24BIT, C.ENCODING_PCM_24BIT_BIG_ENDIAN -> 3;
            case C.ENCODING_PCM_32BIT, C.ENCODING_PCM_32BIT_BIG_ENDIAN,
                 C.ENCODING_PCM_FLOAT, C.ENCODING_PCM_FLOAT_BIG_ENDIAN -> 4;
            case C.ENCODING_PCM_DOUBLE, C.ENCODING_PCM_DOUBLE_BIG_ENDIAN -> 8;
            default -> throw new IllegalArgumentException("Not linear PCM");
        };
    }

    private static ByteOrder orderOf(int encoding) {
        return switch (encoding) {
            case C.ENCODING_PCM_16BIT_BIG_ENDIAN, C.ENCODING_PCM_24BIT_BIG_ENDIAN,
                 C.ENCODING_PCM_32BIT_BIG_ENDIAN, C.ENCODING_PCM_FLOAT_BIG_ENDIAN,
                 C.ENCODING_PCM_DOUBLE_BIG_ENDIAN -> ByteOrder.BIG_ENDIAN;
            default -> ByteOrder.LITTLE_ENDIAN;
        };
    }

    private double sample(ByteBuffer input) {
        var value = switch (encoding) {
            case C.ENCODING_PCM_8BIT -> ((input.get() & 255) - 128) * 256d;
            case C.ENCODING_PCM_16BIT, C.ENCODING_PCM_16BIT_BIG_ENDIAN -> (double) input.getShort();
            case C.ENCODING_PCM_24BIT -> (input.get() & 255) / 256d + (input.get() & 255) + (input.get() << 8);
            case C.ENCODING_PCM_24BIT_BIG_ENDIAN -> (input.get() << 8) + (input.get() & 255) + (input.get() & 255) / 256d;
            case C.ENCODING_PCM_32BIT, C.ENCODING_PCM_32BIT_BIG_ENDIAN -> input.getInt() / 65536d;
            case C.ENCODING_PCM_FLOAT, C.ENCODING_PCM_FLOAT_BIG_ENDIAN -> input.getFloat() * 32768d;
            default -> input.getDouble() * 32768d;
        };
        return Double.isFinite(value) ? Math.max(-32768, Math.min(32768, value)) : 0;
    }

    private static void emit(ByteArrayOutputStream result, double sample) {
        int s = (int) Math.max(-32768, Math.min(32767, Math.round(sample)));
        result.write(s & 255);
        result.write((s >>> 8) & 255);
    }

    private double[] kernel(int phase) {
        if (kernels[phase] != null) return kernels[phase];
        double[] row = new double[2 * radius];
        double cutoff = 0.91 * Math.min(1d, (double) outputHz / inputHz);
        double sum = 0;
        for (int i = 0; i < row.length; i++) {
            double x = i - radius + 1 - (double) phase / PHASES;
            double y = Math.PI * cutoff * x;
            double hann = 0.5 + 0.5 * Math.cos(Math.PI * x / radius);
            double weight = hann * (y == 0 ? 1 : Math.sin(y) / y);
            sum += weight;
            row[i] = weight;
        }
        for (int i = 0; i < row.length; i++) row[i] /= sum;
        return kernels[phase] = row;
    }

    private void convertReady(ByteArrayOutputStream result, boolean end) {
        // Integer timestamps: chunk boundaries never reset fractional sample positions.
        while (end ? next + inputHz <= written * outputHz : next / outputHz + radius < written) {
            long frame = next / outputHz;
            var taps = kernel((int) ((next % outputHz) * PHASES / outputHz));
            double sample = 0;
            for (int i = 0; i < taps.length; i++) {
                long pos = Math.max(0, Math.min(written - 1, frame + i - radius + 1));
                sample += taps[i] * ring[(int) (pos % ring.length)];
            }
            emit(result, sample);
            next += inputHz;
        }
    }

    public byte[] encode(byte[] pcm) {
        if (finished) throw new IllegalStateException("PCM stream already finished");
        if (pcm.length % width != 0) throw new IllegalArgumentException("Incomplete PCM frame");
        var result = new ByteArrayOutputStream();
        var input = ByteBuffer.wrap(pcm).order(order);
        while (input.hasRemaining()) {
            double mono = 0;
            for (int j = 0; j < channels; j++) mono += sample(input);
            if (inputHz == outputHz) {
                emit(result, mono / channels);
            } else {
                ring[(int) (written++ % ring.length)] = mono / channels;
                convertReady(result, false);
            }
        }
        return result.toByteArray();
    }

    /** Mix exactly the requested interleaved little-endian frames, consuming only those bytes. */
    public static void mixToFloat(ByteBuffer input, int channels, float[] output, int frames) {
        if (channels < 1 || channels > 32 || frames < 0 || frames > output.length ||
                (long) frames * channels * Short.BYTES > input.remaining())
            throw new IllegalArgumentException("Invalid PCM16 frame range");
        ByteBuffer pcm = input.duplicate().order(ByteOrder.LITTLE_ENDIAN);
        for (int frame = 0; frame < frames; frame++) {
            long sum = 0;
            for (int channel = 0; channel < channels; channel++) sum += pcm.getShort();
            output[frame] = sum / (channels * 32768f);
        }
        ((java.nio.Buffer) input).position(pcm.position());
    }

    public byte[] finish() {
        if (finished) return new byte[0];
        finished = true;
        var result = new ByteArrayOutputStream();
        if (written != 0) convertReady(result, true);
        return result.toByteArray();
    }
}
