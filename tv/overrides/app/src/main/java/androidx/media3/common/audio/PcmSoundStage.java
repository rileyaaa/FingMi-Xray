package androidx.media3.common.audio;

import androidx.media3.common.C;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Objects;

/**
 * PCM audio thread only. Keeps Exo's negotiated channel count and frame count
 * fixed so previews can be changed without recreating AudioTrack or moving PTS.
 * For stereo/mono on 5.1 and 7.1 only the front pair is driven.
 */
public final class PcmSoundStage {
    private final int channels, mode, stride;
    private final boolean f32, neutral;
    private final double[] frame;
    private final Band[] filters;
    private final AudioEffectParameters settings;
    private final double inputGain, centerGain, meanDecay, peakDecay, attack, release;
    private double mean = 0.01, peak, dynamicGain = 1;

    public PcmSoundStage(int rate, int channels, int encoding, AudioEffectParameters parameters) {
        settings = Objects.requireNonNull(parameters);
        f32 = encoding == C.ENCODING_PCM_FLOAT;
        if (channels < 1 || channels > 8 || rate < 8000 || rate > 192000 ||
                !f32 && encoding != C.ENCODING_PCM_16BIT) throw new IllegalArgumentException("Unsupported PCM");
        this.channels = channels;
        stride = (f32 ? 4 : 2) * channels;
        mode = AudioChannelMode.resolve(settings.channelMode, channels);
        frame = new double[channels];
        inputGain = amplitude(settings.boostMillibels + settings.preampMillibels);
        centerGain = AudioEffectParameters.isCenterGainAvailable(channels) ? amplitude(settings.centerGainMillibels) : 1;
        var active = new java.util.ArrayList<Band>();
        for (int i = 0; i < settings.bandCount(); i++) {
            int frequency = settings.frequency(i);
            if (settings.level(i) == 0 || 2 * frequency >= rate) continue;
            active.add(new Band(rate, channels, frequency, settings.level(i)));
        }
        filters = active.toArray(new Band[0]);
        neutral = filters.length == 0 && inputGain == 1 && centerGain == 1 && mode == AudioChannelMode.AUTO &&
                settings.balance == 0 && settings.stability == 0 && !settings.loudnessEnabled;
        // Estimate one programme level for the entire image. Independent gain
        // control per channel would pull a panned sound back to the center.
        meanDecay = Math.exp(-1.0 / (rate * 1.5));
        peakDecay = Math.exp(-1.0 / (rate * 0.3));
        attack = Math.exp(-1.0 / (rate * 0.008));
        release = Math.exp(-1.0 / (rate * 0.45));
    }

    private static double amplitude(int millibels) { return Math.pow(10.0, millibels / 2000.0); }

    private static final class Band {
        private final double b0, b1, b2, a2;
        private final double[] z1, z2;

        Band(int rate, int channels, int hz, int gain) {
            double w = 2 * Math.PI * hz / rate;
            double alpha = Math.sin(w) / (2 * Math.sqrt(2));
            double a = Math.sqrt(amplitude(gain));
            double scale = 1 / (1 + alpha / a);
            b0 = (1 + alpha * a) * scale;
            b1 = -2 * Math.cos(w) * scale;
            b2 = (1 - alpha * a) * scale;
            a2 = (1 - alpha / a) * scale;
            z1 = new double[channels];
            z2 = new double[channels];
        }

        double filter(int channel, double x) {
            double y = b0 * x + z1[channel];
            z1[channel] = b1 * (x - y) + z2[channel];
            z2[channel] = b2 * x - a2 * y;
            return y;
        }
    }

    private void mix() {
        if (!AudioChannelMode.isAvailable(channels)) return;
        if (channels > 2) frame[2] *= centerGain;
        if (mode == AudioChannelMode.STEREO || mode == AudioChannelMode.MONO) {
            // FL, FR, FC, LFE, rear L/R, side L/R. LFE is not a dialog channel.
            if (channels >= 6) {
                for (int c = 0; c < 2; c++) {
                    double rear = frame[4 + c] + (channels == 8 ? frame[6 + c] : 0);
                    frame[c] = (frame[c] + Math.sqrt(0.5) * (frame[2] + rear)) /
                            (1 + Math.sqrt(0.5) * (channels == 8 ? 3 : 2));
                }
                java.util.Arrays.fill(frame, 2, channels, 0);
            }
            if (mode == AudioChannelMode.MONO) {
                frame[0] = frame[1] = (frame[0] + frame[1]) / 2;
                return;
            }
        }
        for (int i = 0; i < channels; i += 2) {
            if (i == 2) continue;
            if (mode == AudioChannelMode.REVERSE) {
                double swap = frame[i];
                frame[i] = frame[i + 1];
                frame[i + 1] = swap;
            }
            frame[i] *= 1 - Math.max(0, settings.balance);
            frame[i + 1] *= 1 + Math.min(0, settings.balance);
        }
    }

    private double gain() {
        if (!settings.loudnessEnabled && settings.stability == 0) return 1;
        double energy = 0;
        peak *= peakDecay;
        for (double x : frame) {
            energy += x * x;
            peak = Math.max(peak, Math.abs(x));
        }
        mean = mean * meanDecay + energy / channels * (1 - meanDecay);
        double target = settings.loudnessEnabled ? Math.max(0.25, Math.min(4, 0.1 / Math.sqrt(Math.max(mean, 1e-8)))) : 1;
        if (peak * target > 0.25 && settings.stability > 0)
            target *= Math.pow(0.25 / (peak * target), 0.8 * settings.stability);
        double decay = target < dynamicGain ? attack : release;
        dynamicGain = dynamicGain * decay + (1 - decay) * target;
        return dynamicGain;
    }

    public void process(ByteBuffer input, ByteBuffer output) {
        if (input == output || output.isReadOnly() || input.remaining() % stride != 0 ||
                output.remaining() < input.remaining()) throw new IllegalArgumentException("Invalid audio block");
        if (neutral) { output.put(input); return; }
        var src = input.slice().order(ByteOrder.LITTLE_ENDIAN);
        var dst = output.slice().order(ByteOrder.LITTLE_ENDIAN);
        while (src.hasRemaining()) {
            for (int c = 0; c < channels; c++) {
                double x = f32 ? src.getFloat() : src.getShort() / 32768.0;
                frame[c] = Double.isFinite(x) ? Math.max(-1, Math.min(1, x)) : 0;
                for (var filter : filters) frame[c] = filter.filter(c, frame[c]);
            }
            mix();
            double scale = gain() * inputGain;
            for (double value : frame) {
                double y = Math.max(-1, Math.min(1, value * scale));
                if (f32) dst.putFloat((float)y);
                else dst.putShort((short)Math.min(32767, Math.round(32768 * y)));
            }
        }
        input.position(input.limit());
        output.position(output.position() + dst.position());
    }
}
