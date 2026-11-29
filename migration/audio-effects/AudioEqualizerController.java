/* SPDX-License-Identifier: GPL-3.0-only
 * Source port of FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEqualizerController.java
 * blob 59a07daaaf060f09269b001c5d8c4ed74c289270, LICENSE.md
 * f288702d2fa16d3cdf0035b15a9fcbc552cd88e7.
 * Adapted to the fixed TV 5.9 host and AudioEffectParameters (Hz/millibels).
 * Android DynamicsProcessing is the actual hardware/session backend.
 */
package androidx.media3.exoplayer.audio;

import android.content.Context;
import android.media.audiofx.AudioEffect;
import android.media.audiofx.DynamicsProcessing;
import android.os.Build;
import androidx.annotation.RequiresApi;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.audio.AudioEffectParameters;
import androidx.media3.common.util.Util;
import androidx.media3.exoplayer.ExoPlayer;
import java.util.Arrays;
import java.util.Objects;

public final class AudioEqualizerController {
    private static final float MAX_CUTOFF_FREQUENCY_HZ = 20_000.0f;
    private final Context context;
    private DynamicsController dynamics;

    public AudioEqualizerController(Context context) {
        Context application = Objects.requireNonNull(context).getApplicationContext();
        this.context = application != null ? application : context;
    }

    public boolean apply(ExoPlayer player, AudioEffectParameters config) {
        Objects.requireNonNull(player);
        Objects.requireNonNull(config);
        if (!config.hasBands()) {
            release();
            return true;
        }
        if (Build.VERSION.SDK_INT < 28) {
            release();
            return false;
        }
        boolean success;
        try {
            Format format = player.getAudioFormat();
            success = format != null && format.channelCount > 0
                    && applySession(player, config, format.channelCount);
        } catch (RuntimeException failure) {
            success = false;
        }
        if (!success) release();
        return success;
    }

    public void release() {
        DynamicsController previous = dynamics;
        dynamics = null;
        if (Build.VERSION.SDK_INT >= 28 && previous != null) previous.release();
    }

    // The historical STANDARD bands were in mHz. The fixed new host supplies
    // their positive, increasing centres in Hz. Keep the actual geometric
    // midpoint / final 20 kHz cutoff, using the same source for native config
    // and the numerical JVM contract.
    static float[] cutoffs(int[] frequenciesHz) {
        if (frequenciesHz.length == 0) throw new IllegalArgumentException("No bands");
        float[] result = new float[frequenciesHz.length];
        for (int i = 0; i < frequenciesHz.length; i++) {
            if (frequenciesHz[i] <= 0 || frequenciesHz[i] > MAX_CUTOFF_FREQUENCY_HZ
                    || (i > 0 && frequenciesHz[i] <= frequenciesHz[i - 1]))
                throw new IllegalArgumentException("Invalid equalizer band");
        }
        for (int i = 0; i < result.length; i++) {
            result[i] = i == result.length - 1 ? MAX_CUTOFF_FREQUENCY_HZ
                    : (float) Math.sqrt((double) frequenciesHz[i] * frequenciesHz[i + 1]);
        }
        return result;
    }

    @RequiresApi(28)
    private boolean applySession(ExoPlayer player, AudioEffectParameters config, int channelCount) {
        float[] frequencies = cutoffs(config.getEqualizerFrequenciesHz());
        short[] levels = config.getEqualizerLevelsMillibels();
        if (levels.length != frequencies.length) return false;
        int sessionId = player.getAudioSessionId();
        if (sessionId == C.AUDIO_SESSION_ID_UNSET) {
            sessionId = Util.generateAudioSessionIdV21(context);
            if (sessionId <= 0 || sessionId == C.AUDIO_SESSION_ID_UNSET) return false;
            player.setAudioSessionId(sessionId);
        }
        if (sessionId <= 0) return false;
        if (dynamics == null || !dynamics.matches(sessionId, channelCount, frequencies)) {
            release();
            dynamics = DynamicsController.create(sessionId, channelCount, frequencies);
        }
        return dynamics != null && dynamics.apply(levels, config.shouldLimitOutput(channelCount));
    }

    @RequiresApi(28)
    private static final class DynamicsController {
        private final DynamicsProcessing effect;
        private final int sessionId;
        private final int channelCount;
        private final float[] cutoffs;
        private short[] levels;
        private boolean limiter;

        static DynamicsController create(int sessionId, int channelCount, float[] cutoffs) {
            DynamicsProcessing effect = null;
            try {
                DynamicsProcessing.Eq eq = new DynamicsProcessing.Eq(true, true, cutoffs.length);
                for (int i = 0; i < cutoffs.length; i++) eq.setBand(i, band(cutoffs[i], (short) 0));
                DynamicsProcessing.Config config = new DynamicsProcessing.Config.Builder(
                        DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION, channelCount,
                        false, 0, false, 0, true, cutoffs.length, true)
                        .setPostEqAllChannelsTo(eq).setLimiterAllChannelsTo(limiter(false)).build();
                effect = new DynamicsProcessing(0, sessionId, config);
                if (effect.setEnabled(true) != AudioEffect.SUCCESS) {
                    effect.release();
                    return null;
                }
                return new DynamicsController(effect, sessionId, channelCount, cutoffs);
            } catch (RuntimeException failure) {
                if (effect != null) {
                    try { effect.release(); } catch (RuntimeException ignored) {}
                }
                return null;
            }
        }

        DynamicsController(DynamicsProcessing effect, int sessionId, int channelCount, float[] cutoffs) {
            this.effect = effect;
            this.sessionId = sessionId;
            this.channelCount = channelCount;
            this.cutoffs = cutoffs.clone();
            this.levels = new short[cutoffs.length];
        }

        boolean matches(int sessionId, int channelCount, float[] cutoffs) {
            return this.sessionId == sessionId && this.channelCount == channelCount
                    && Arrays.equals(this.cutoffs, cutoffs);
        }

        boolean apply(short[] target, boolean enableLimiter) {
            try {
                for (int i = 0; i < levels.length; i++) {
                    if (levels[i] != target[i])
                        effect.setPostEqBandAllChannelsTo(i, band(cutoffs[i], target[i]));
                }
                if (limiter != enableLimiter) effect.setLimiterAllChannelsTo(limiter(enableLimiter));
                levels = target.clone();
                limiter = enableLimiter;
                return true;
            } catch (RuntimeException failure) {
                // Outer owner releases the partially updated real effect.
                return false;
            }
        }

        void release() {
            try { effect.release(); } catch (RuntimeException ignored) {}
        }

        private static DynamicsProcessing.EqBand band(float cutoff, short millibels) {
            return new DynamicsProcessing.EqBand(true, cutoff, millibels / 100.0f);
        }

        private static DynamicsProcessing.Limiter limiter(boolean enabled) {
            return new DynamicsProcessing.Limiter(true, enabled, 0, 1.0f, 60.0f, 20.0f, -0.2f, 0.0f);
        }
    }
}
