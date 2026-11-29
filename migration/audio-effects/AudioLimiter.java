/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioLimiter.java (Git blob 86dd59f193f86b32a2e4a56e367489c2e648ef65).
 * Original GPL-3.0 text: repository LICENSE.md. Changes for the fixed TV 5.9.0
 * host contract are described in docs/DEPENDENCIES_5_9.md.
 * This is a source-port candidate, not the unavailable original 5.9 producer.
 */
package androidx.media3.common.audio;

final class AudioLimiter {

    private static final float LIMIT = 0.98f;
    private static final float RELEASE_SECONDS = 0.05f;

    private float envelope;
    private float releaseStep = 1.0f;

    void configure(int sampleRate) {
        releaseStep = smoothingStep(sampleRate, RELEASE_SECONDS);
    }

    float getGain(float peak, float gain) {
        float amplifiedPeak = peak * gain;
        if (amplifiedPeak > envelope) envelope = amplifiedPeak;
        else envelope += (amplifiedPeak - envelope) * releaseStep;
        return envelope > LIMIT ? gain * LIMIT / envelope : gain;
    }

    float limit(float sample) {
        return Math.max(-LIMIT, Math.min(sample, LIMIT));
    }

    void reset() {
        envelope = 0.0f;
    }

    private static float smoothingStep(int sampleRate, float seconds) {
        return 1.0f - (float) Math.exp(-1.0f / (sampleRate * seconds));
    }
}
