/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEffectConfig.java (Git blob 3df57178de690a71d2967ee854b3a883871f5c25).
 * Original GPL-3.0 text: repository LICENSE.md. Changes for the fixed TV 5.9.0
 * host contract are described in docs/DEPENDENCIES_5_9.md.
 * This is a source-port candidate, not the unavailable original 5.9 producer.
 */
package androidx.media3.common.audio;

/**
 * Immutable PCM effect settings adapted to the fixed TV 5.9 consumer.
 * Frequencies are Hz, levels and gains are millibels, stability is [0,1],
 * balance is [-1,1]. The host supplies an already compensated preamp.
 */
public final class AudioEffectParameters {
    public static final AudioEffectParameters DEFAULT = new Builder().build();

    private final int[] frequencies;
    private final short[] levels;
    private final float stability;
    private final int boost, preamp, centerGain, channelMode;
    private final float balance, boostGain, preampGain, centerGainFactor;
    private final boolean loudness, positiveBandGain;

    private AudioEffectParameters(Builder b) {
        frequencies = b.frequencies.clone();
        levels = b.levels.clone();
        stability = b.stability;
        boost = b.boost;
        preamp = b.preamp;
        centerGain = b.centerGain;
        channelMode = AudioChannelMode.clamp(b.channelMode);
        balance = AudioChannelMode.canBalance(channelMode) ? b.balance : 0;
        boostGain = gain(boost);
        preampGain = gain(preamp);
        centerGainFactor = gain(centerGain);
        loudness = b.loudness;
        boolean positive = false;
        for (short level : levels) positive |= level > 0;
        positiveBandGain = positive;
    }

    public static final class Builder {
        private int[] frequencies = new int[0];
        private short[] levels = new short[0];
        private float stability, balance;
        private int boost, preamp, centerGain, channelMode = AudioChannelMode.AUTO;
        private boolean loudness;

        public Builder setEqualizerBands(int[] frequenciesHz, short[] levelsMillibels) {
            if (frequenciesHz == null || levelsMillibels == null
                    || frequenciesHz.length != levelsMillibels.length)
                throw new IllegalArgumentException("Equalizer band count mismatch");
            int[] f = frequenciesHz.clone();
            short[] l = levelsMillibels.clone();
            for (int i = 0; i < f.length; i++) {
                if (f[i] <= 0 || (i > 0 && f[i] <= f[i - 1]))
                    throw new IllegalArgumentException("Equalizer frequencies must be positive and increasing");
                if (l[i] < -1200 || l[i] > 1200)
                    throw new IllegalArgumentException("Equalizer level outside fixed TV range");
            }
            frequencies = f;
            levels = l;
            return this;
        }

        public Builder setStability(float value) {
            stability = bounded(value, 0, 1);
            return this;
        }

        public Builder setBoostMillibels(int value) {
            boost = Math.max(0, Math.min(value, 2000));
            return this;
        }

        public Builder setPreampMillibels(int value) {
            // Host has already applied headroom for positive EQ gains. In the
            // fixed TV host its valid range is -1200 minus up to 1200 mB.
            // Do not clamp to -1200 or subtract the band gain a second time.
            preamp = Math.max(-2400, Math.min(value, 0));
            return this;
        }

        public Builder setCenterGainMillibels(int value) {
            centerGain = Math.max(0, Math.min(value, 1200));
            return this;
        }

        public Builder setBalance(float value) {
            balance = bounded(value, -1, 1);
            return this;
        }

        public Builder setChannelMode(int value) {
            channelMode = AudioChannelMode.clamp(value);
            return this;
        }

        public Builder setLoudnessEnabled(boolean enabled) {
            loudness = enabled;
            return this;
        }

        public AudioEffectParameters build() {
            return new AudioEffectParameters(this);
        }
    }

    private static float bounded(float value, float min, float max) {
        if (!Float.isFinite(value)) throw new IllegalArgumentException("Non-finite parameter");
        return Math.max(min, Math.min(value, max));
    }

    private static float gain(int millibels) {
        return millibels == 0 ? 1.0f : (float) Math.pow(10.0, millibels / 2000.0);
    }

    public int[] getEqualizerFrequenciesHz() { return frequencies.clone(); }
    public short[] getEqualizerLevelsMillibels() { return levels.clone(); }
    public float getStability() { return stability; }
    public int getBoostMillibels() { return boost; }
    public int getPreampMillibels() { return preamp; }
    public int getCenterGainMillibels() { return centerGain; }
    public float getBalance() { return balance; }
    public int getChannelMode() { return channelMode; }
    public boolean isLoudnessEnabled() { return loudness; }
    public float getCenterGainFactor() { return centerGainFactor; }
    float getBoostGain() { return boostGain; }
    float getPreampGain() { return preampGain; }

    public static boolean isCenterGainAvailable(int channelCount) {
        return channelCount == 6 || channelCount == 8;
    }

    public boolean hasCenterGain(int channelCount) {
        return centerGain > 0 && isCenterGainAvailable(channelCount);
    }

    public boolean hasBands() { return levels.length > 0; }

    public boolean hasEffect() {
        return hasBands() || hasAmplifyingProcessorEffect() || preamp != 0
                || balance != 0 || !AudioChannelMode.isAuto(channelMode) || centerGain > 0;
    }

    boolean hasProcessorEffect(int channelCount) {
        return hasAmplifyingProcessorEffect() || preamp != 0 || hasCenterGain(channelCount)
                || (AudioChannelMode.isAvailable(channelMode, channelCount)
                    && (balance != 0 || !AudioChannelMode.isAuto(channelMode)));
    }

    public boolean shouldLimitProcessor(int channelCount) {
        return hasAmplifyingProcessorEffect() || hasCenterGain(channelCount)
                || AudioChannelMode.canClip(channelMode, channelCount);
    }

    public boolean shouldLimitOutput(int channelCount) {
        return shouldLimitProcessor(channelCount) || positiveBandGain;
    }

    private boolean hasAmplifyingProcessorEffect() {
        return stability > 0 || boost > 0 || loudness;
    }
}
