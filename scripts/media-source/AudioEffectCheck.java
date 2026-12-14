package androidx.media3.common.audio;

import androidx.media3.common.C;
import com.fongmi.android.tv.player.effect.audio.AudioEffectBands;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;

public final class AudioEffectCheck {
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    private static void reject(Runnable body) {
        try { body.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Invalid adjustment was accepted");
    }
    private static short[] apply(AudioEffectParameters settings, int channels, int step, short... input) {
        var fx = new PcmSoundStage(48000, channels, C.ENCODING_PCM_16BIT, settings);
        ByteBuffer data = ByteBuffer.allocate(2 * input.length + 6).order(ByteOrder.LITTLE_ENDIAN);
        data.position(3);
        data.asShortBuffer().put(input);
        int end = data.limit() - 3;
        ByteBuffer sink = ByteBuffer.allocateDirect(end + 2).order(ByteOrder.LITTLE_ENDIAN);
        sink.position(5);
        while (data.position() < end) {
            int before = data.position();
            data.limit(Math.min(end, before + 2 * channels * step));
            fx.process(data, sink);
            check(!data.hasRemaining() && sink.position() == data.position() + 2);
        }
        sink.flip().position(5);
        short[] out = new short[input.length];
        sink.asShortBuffer().get(out);
        return out;
    }

    private static short[] sine(int hz, int amplitude, int seconds) {
        var source = new short[48000 * seconds];
        for (int n = 0; n < source.length; n++) source[n] = (short)Math.round(amplitude * Math.sin(2 * Math.PI * hz * n / 48000));
        return source;
    }

    private static double rms(short[] x) {
        double power = 0;
        for (int n = x.length - 12000; n < x.length; ++n) power += (double)x[n] * x[n];
        return Math.sqrt(power / 12000);
    }

    public static void main(String[] args) {
        var idle = AudioEffectParameters.DEFAULT;
        var tv = AudioEffectBands.STANDARD;
        int[] hz = new int[tv.getCount()];
        short[] levels = new short[hz.length];
        for (int i = 0; i < hz.length; i++) {
            hz[i] = tv.getCenterFrequency(i) / 1000;
            if (hz[i] == 1000) levels[i] = tv.clamp(600);
        }
        var preset = new AudioEffectParameters.Builder().setEqualizerBands(hz, levels);
        Arrays.fill(hz, 0);
        Arrays.fill(levels, tv.getMinLevel());
        var eq = preset.build();
        check(eq.bandCount() == 10 && eq.frequency(5) == 1000 && eq.level(5) == 600);
        var tone = sine(1000, 5000, 1);
        check(Arrays.equals(tone, apply(idle, 1, 1, tone)));
        var adjusted = apply(eq, 1, 257, tone);
        check(Arrays.equals(adjusted, apply(eq, 1, 1, tone)));
        double ratio = rms(adjusted) / rms(tone);
        check(Math.abs(ratio - Math.pow(10, 0.3)) < 0.001);
        var bass = sine(50, 2000, 3);
        check(Math.abs(rms(apply(eq, 1, 64, bass)) / rms(bass) - 1) < 0.01);
        preset.setPreampMillibels(-600);
        check(Math.abs(rms(apply(preset.build(), 1, 512, tone)) / rms(tone) - 1) < 0.001);
        check(AudioChannelMode.resolve(AudioChannelMode.MONO, 1) == AudioChannelMode.AUTO);
        check(!AudioChannelMode.canBalance(AudioChannelMode.MONO) && !AudioChannelMode.isAvailable(7));
        short[] stereo = {1000, -500};
        check(Arrays.equals(apply(new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.REVERSE)
                .setBalance(.5f).build(), 2, 1, stereo), new short[] {-250, 1000}));
        check(Arrays.equals(apply(new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.MONO)
                .setBalance(1).build(), 2, 1, stereo), new short[] {250, 250}));
        for (int count : new int[] {6, 8}) {
            short[] surround = new short[count];
            surround[2] = 2000;
            surround[3] = 3000;
            check(apply(new AudioEffectParameters.Builder().setCenterGainMillibels(600).build(),
                    count, 1, surround)[2] == 3991);
            var mix = apply(new AudioEffectParameters.Builder().setChannelMode(AudioChannelMode.STEREO).build(),
                    count, 1, surround);
            check(mix[0] > 400 && mix[0] == mix[1] && mix[2] == 0 && mix[3] == 0);
        }
        var limit = new AudioEffectParameters.Builder().setBoostMillibels(2000).build();
        check(Arrays.equals(apply(limit, 2, 1, new short[]{32767,-32768}), new short[]{32767,-32768}));
        var loud = sine(440, 30000, 4);
        double stable = rms(apply(new AudioEffectParameters.Builder().setStability(1).build(), 1, 211, loud));
        check(stable < rms(loud) / 2);
        var normalize = new AudioEffectParameters.Builder().setLoudnessEnabled(true).build();
        check(rms(apply(normalize, 1, 64, loud)) < rms(loud) / 2);
        check(rms(apply(normalize, 1, 64, bass)) > rms(bass) * 1.05);
        var f32 = new PcmSoundStage(48000, 1, C.ENCODING_PCM_FLOAT, limit);
        var in = ByteBuffer.allocate(12).order(ByteOrder.LITTLE_ENDIAN).putFloat(0.05f).putFloat(-0.9f).putFloat(Float.NaN);
        var out = ByteBuffer.allocate(12).order(ByteOrder.LITTLE_ENDIAN);
        f32.process(in.flip(), out);
        out.flip();
        check(out.getFloat() == 0.5f && out.getFloat() == -1 && out.getFloat() == 0);
        reject(() -> f32.process(ByteBuffer.allocate(3), ByteBuffer.allocate(3)));
        reject(() -> new AudioEffectParameters.Builder().setBalance(Float.NaN));
        reject(() -> new AudioEffectParameters.Builder().setEqualizerBands(new int[]{40, 40}, new short[]{0, 1}));
        reject(() -> new AudioEffectParameters.Builder().setPreampMillibels(-2401));
        System.out.println("OPEN_EQ TV 10 bands; 1k +600mB ratio=" + ratio + "; stable RMS=" + stable +
                "; mono, stereo, reverse, balance, center, 5.1/7.1, loudness, PCM16/F32");
    }
}
