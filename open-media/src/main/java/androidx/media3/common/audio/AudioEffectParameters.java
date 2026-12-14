package androidx.media3.common.audio;

import java.util.Objects;

/** Immutable snapshot: a UI preview must not mutate the audio thread's current preset. */
public final class AudioEffectParameters {
    public static final AudioEffectParameters DEFAULT = new Builder().build();

    public final int boostMillibels, preampMillibels, centerGainMillibels, channelMode;
    public final float balance, stability;
    public final boolean loudnessEnabled;
    private final int[] frequencies;
    private final short[] levels;

    private AudioEffectParameters(Builder b) {
        boostMillibels = b.boost;
        preampMillibels = b.preamp;
        centerGainMillibels = b.center;
        channelMode = b.mode;
        balance = b.balance;
        stability = b.stability;
        loudnessEnabled = b.loud;
        frequencies = b.frequencies.clone();
        levels = b.levels.clone();
    }

    public static boolean isCenterGainAvailable(int channels) { return channels == 6 || channels == 8; }
    public int bandCount() { return frequencies.length; }
    public int frequency(int i) { return frequencies[i]; }
    public short level(int i) { return levels[i]; }

    public static final class Builder {
        private int boost, preamp, center, mode;
        private float balance, stability;
        private boolean loud;
        private int[] frequencies = new int[0];
        private short[] levels = new short[0];

        private static int range(int value, int min, int max) {
            if (value < min || value > max) throw new IllegalArgumentException("Outside TV audio adjustment range");
            return value;
        }

        public Builder setEqualizerBands(int[] hz, short[] levels) {
            int[] bands = Objects.requireNonNull(hz).clone();
            short[] gains = Objects.requireNonNull(levels).clone();
            if (bands.length != gains.length || bands.length > 32) throw new IllegalArgumentException("Invalid equalizer");
            for (int i = 0; i < bands.length; i++) {
                range(bands[i], i == 0 ? 1 : bands[i - 1] + 1, 96000);
                range(gains[i], -1200, 1200);
            }
            frequencies = bands;
            this.levels = gains;
            return this;
        }

        public Builder setStability(float value) {
            if (!(value >= 0 && value <= 1)) throw new IllegalArgumentException("Invalid stability");
            stability = value;
            return this;
        }

        public Builder setBalance(float value) {
            if (!(value >= -1 && value <= 1)) throw new IllegalArgumentException("Invalid balance");
            balance = value;
            return this;
        }

        public Builder setBoostMillibels(int value) { boost = range(value, 0, 2000); return this; }
        // The TV subtracts the strongest positive EQ band from its user preamp.
        public Builder setPreampMillibels(int value) { preamp = range(value, -2400, 0); return this; }
        public Builder setCenterGainMillibels(int value) { center = range(value, 0, 1200); return this; }
        public Builder setChannelMode(int value) { mode = range(value, 0, AudioChannelMode.REVERSE); return this; }
        public Builder setLoudnessEnabled(boolean value) { loud = value; return this; }
        public AudioEffectParameters build() { return new AudioEffectParameters(this); }
    }
}
