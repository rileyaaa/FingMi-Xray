/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioStabilizer.java (Git blob 4a446cdd010341bcc7b729cc07ae65fd59ae0aab).
 * Original GPL-3.0 text: repository LICENSE.md. Changes for the fixed TV 5.9.0
 * host contract are described in docs/DEPENDENCIES_5_9.md.
 * This is a source-port candidate, not the unavailable original 5.9 producer.
 */
package androidx.media3.common.audio;

final class AudioStabilizer {

    private static final float INITIAL_ENVELOPE = 0.08f;
    private static final float MIN_ENVELOPE = 0.02f;

    private float envelope = INITIAL_ENVELOPE;
    private float gain = 1.0f;

    float getGain(float peak, AudioEffectParameters config) {
        if (config.getStability() <= 0) return 1.0f;
        updateGain(peak, config.getStability());
        return gain;
    }

    void reset() {
        envelope = INITIAL_ENVELOPE;
        gain = 1.0f;
    }

    private void updateGain(float peak, float intensity) {
        float targetEnvelope = Math.max(peak, MIN_ENVELOPE);
        float envelopeStep = targetEnvelope > envelope ? 0.08f : 0.002f;
        envelope += (targetEnvelope - envelope) * envelopeStep;
        float targetGain = 0.22f / Math.max(envelope, MIN_ENVELOPE);
        float maxGain = 1.0f + 2.2f * intensity;
        float minGain = 1.0f - 0.65f * intensity;
        targetGain = Math.max(minGain, Math.min(targetGain, maxGain));
        targetGain = 1.0f + (targetGain - 1.0f) * intensity;
        float gainStep = targetGain < gain ? 0.025f : 0.001f;
        gain += (targetGain - gain) * gainStep;
    }
}
