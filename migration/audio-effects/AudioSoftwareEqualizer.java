/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioSoftwareEqualizer.java (Git blob ae747a1cb5887790f0805b87eb663385657f8486).
 * Original GPL-3.0 text: repository LICENSE.md. Changes for the fixed TV 5.9.0
 * host contract are described in docs/DEPENDENCIES_5_9.md.
 * This is a source-port candidate, not the unavailable original 5.9 producer.
 */
package androidx.media3.common.audio;

import java.util.Arrays;

final class AudioSoftwareEqualizer {

    private static final double Q = 1.0;

    private double[] a1 = new double[0];
    private double[] a2 = new double[0];
    private double[] b0 = new double[0];
    private double[] b1 = new double[0];
    private double[] b2 = new double[0];
    private boolean[] active = new boolean[0];
    private int[] frequencies = new int[0];
    private AudioEffectParameters config;
    private short[] levels;
    private double[][] x1;
    private double[][] x2;
    private double[][] y1;
    private double[][] y2;
    private int sampleRate;
    private int channelCount;

    private void allocateBands(int count) {
        a1 = new double[count];
        a2 = new double[count];
        b0 = new double[count];
        b1 = new double[count];
        b2 = new double[count];
        active = new boolean[count];
    }

    void configure(int sampleRate, int channelCount, AudioEffectParameters config) {
        if (sampleRate <= 0 || channelCount <= 0) return;
        boolean rateChanged = this.sampleRate != sampleRate;
        boolean channelsChanged = this.channelCount != channelCount;
        boolean configChanged = this.config != config;
        if (!rateChanged && !channelsChanged && !configChanged) return;
        updateConfiguration(sampleRate, channelCount, config, rateChanged, channelsChanged);
    }

    private void updateConfiguration(int sampleRate, int channelCount, AudioEffectParameters config, boolean rateChanged, boolean channelsChanged) {
        int[] nextFrequencies = config.getEqualizerFrequenciesHz();
        short[] nextLevels = config.getEqualizerLevelsMillibels();
        boolean topologyChanged = !Arrays.equals(frequencies, nextFrequencies);
        if (topologyChanged) {
            frequencies = nextFrequencies;
            allocateBands(frequencies.length);
            levels = null;
        }
        if (channelsChanged || topologyChanged || x1 == null) allocateState(channelCount);
        updateBands(nextLevels, sampleRate, rateChanged || topologyChanged);
        if (rateChanged && !channelsChanged && !topologyChanged) clearState();
        setConfiguration(nextLevels, sampleRate, config);
    }

    private void updateBands(short[] nextLevels, int sampleRate, boolean rateChanged) {
        for (int index = 0; index < nextLevels.length; index++) {
            if (rateChanged || levels == null || levels[index] != nextLevels[index]) setBand(index, nextLevels[index], sampleRate);
        }
    }

    private void setConfiguration(short[] levels, int sampleRate, AudioEffectParameters config) {
        this.levels = levels;
        this.sampleRate = sampleRate;
        this.config = config;
    }

    void process(float[] samples) {
        int channels = Math.min(samples.length, channelCount);
        for (int channel = 0; channel < channels; channel++) samples[channel] = processChannel(samples[channel], channel);
    }

    private float processChannel(float sample, int channel) {
        double value = sample;
        for (int band = 0; band < active.length; band++) {
            if (active[band]) value = processBand(value, band, channel);
        }
        return Double.isFinite(value) ? (float) value : 0.0f;
    }

    private double processBand(double value, int band, int channel) {
        double output = b0[band] * value + b1[band] * x1[band][channel] + b2[band] * x2[band][channel] - a1[band] * y1[band][channel] - a2[band] * y2[band][channel];
        x2[band][channel] = x1[band][channel];
        x1[band][channel] = value;
        y2[band][channel] = y1[band][channel];
        y1[band][channel] = output;
        return output;
    }

    void reset() {
        clearState();
    }

    private void setBand(int index, short level, int sampleRate) {
        double frequency = frequencies[index];
        if (level == 0 || frequency >= sampleRate * 0.5) {
            active[index] = false;
            clearBandState(index);
        } else {
            double amplitude = Math.pow(10.0, level / 4000.0);
            double omega = 2.0 * Math.PI * frequency / sampleRate;
            double alpha = Math.sin(omega) / (2.0 * Q);
            double a0 = 1.0 + alpha / amplitude;
            b0[index] = (1.0 + alpha * amplitude) / a0;
            b1[index] = -2.0 * Math.cos(omega) / a0;
            b2[index] = (1.0 - alpha * amplitude) / a0;
            a1[index] = -2.0 * Math.cos(omega) / a0;
            a2[index] = (1.0 - alpha / amplitude) / a0;
            active[index] = true;
        }
    }

    private void allocateState(int channelCount) {
        this.channelCount = channelCount;
        this.x1 = new double[active.length][channelCount];
        this.x2 = new double[active.length][channelCount];
        this.y1 = new double[active.length][channelCount];
        this.y2 = new double[active.length][channelCount];
    }

    private void clearState() {
        if (x1 != null) for (int band = 0; band < active.length; band++) clearBandState(band);
    }

    private void clearBandState(int band) {
        Arrays.fill(x1[band], 0.0);
        Arrays.fill(x2[band], 0.0);
        Arrays.fill(y1[band], 0.0);
        Arrays.fill(y2[band], 0.0);
    }
}
