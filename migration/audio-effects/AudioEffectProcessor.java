/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEffectProcessor.java (Git blob daf5d21646531cad476325dec0185691ed1df1ab).
 * Original GPL-3.0 text: repository LICENSE.md. Changes for the fixed TV 5.9.0
 * host contract are described in docs/DEPENDENCIES_5_9.md.
 * This is a source-port candidate, not the unavailable original 5.9 producer.
 */
package androidx.media3.common.audio;

import androidx.annotation.NonNull;
import androidx.media3.common.C;

import java.nio.ByteBuffer;

public final class AudioEffectProcessor extends BaseAudioProcessor {

    private final AudioSoftwareEqualizer equalizer = new AudioSoftwareEqualizer();
    private final AudioLimiter limiter = new AudioLimiter();
    private final AudioLoudnessNormalizer loudness = new AudioLoudnessNormalizer();
    private final AudioStabilizer stabilizer = new AudioStabilizer();
    private ProcessorSettings settings = new ProcessorSettings(AudioEffectParameters.DEFAULT, false);
    private float[] frame = new float[0];
    private boolean resetRequested;

    private static boolean shouldResetState(AudioEffectParameters current, AudioEffectParameters next) {
        return current.getStability() != next.getStability() || current.getBoostMillibels() != next.getBoostMillibels() || current.getPreampMillibels() != next.getPreampMillibels() || current.isLoudnessEnabled() != next.isLoudnessEnabled() || current.getCenterGainMillibels() != next.getCenterGainMillibels() || current.getBalance() != next.getBalance() || current.getChannelMode() != next.getChannelMode();
    }

    private static float getPeak(float[] samples) {
        float peak = 0.0f;
        for (float sample : samples) peak = Math.max(peak, Math.abs(sample));
        return peak;
    }

    private static float sanitize(float sample) {
        return Float.isFinite(sample) ? sample : 0.0f;
    }

    private static short toPcm16(float sample) {
        sample = Math.max(-1.0f, Math.min(sample, 1.0f));
        return sample <= -1.0f ? Short.MIN_VALUE : (short) Math.round(sample * Short.MAX_VALUE);
    }

    public void resetParameters() {
        setParameters(AudioEffectParameters.DEFAULT, false);
    }

    public synchronized void setParameters(AudioEffectParameters config, boolean softwareEqualizer) {
        if (config == null) throw new NullPointerException("parameters");
        if (shouldResetState(settings.config, config) || settings.softwareEqualizer != softwareEqualizer) resetRequested = true;
        settings = new ProcessorSettings(config, softwareEqualizer);
    }

    @NonNull
    @Override
    protected AudioFormat onConfigure(AudioFormat inputAudioFormat) {
        boolean supported = inputAudioFormat.sampleRate > 0 && inputAudioFormat.channelCount > 0
                && (inputAudioFormat.encoding == C.ENCODING_PCM_16BIT || inputAudioFormat.encoding == C.ENCODING_PCM_FLOAT);
        return supported ? inputAudioFormat : AudioFormat.NOT_SET;
    }

    @Override
    public void queueInput(ByteBuffer inputBuffer) {
        if (!inputBuffer.hasRemaining()) return;
        int remaining = inputBuffer.remaining();
        checkCompleteFrames(remaining);
        ByteBuffer outputBuffer = replaceOutputBuffer(remaining);
        ProcessorSettings settings = getCurrentSettings();
        if (settings.isActive(inputAudioFormat.channelCount)) processInput(inputBuffer, outputBuffer, settings);
        else outputBuffer.put(inputBuffer);
        outputBuffer.flip();
    }

    @Override
    protected void onFlush(@NonNull StreamMetadata streamMetadata) {
        // Apply the new sample rate only when BaseAudioProcessor promotes the
        // pending format. An old queued buffer must use the old smoothing rate.
        if (inputAudioFormat.sampleRate > 0) {
            limiter.configure(inputAudioFormat.sampleRate);
            loudness.configure(inputAudioFormat.sampleRate);
        }
        resetState();
    }

    @Override
    protected void onReset() {
        resetState();
    }

    private void checkCompleteFrames(int bytes) {
        if (inputAudioFormat.bytesPerFrame <= 0 || bytes % inputAudioFormat.bytesPerFrame != 0)
            throw new IllegalStateException("Queued an incomplete or unconfigured frame.");
    }

    private synchronized ProcessorSettings getCurrentSettings() {
        ProcessorSettings current = settings;
        if (resetRequested) resetState();
        resetRequested = false;
        return current;
    }

    private void processInput(ByteBuffer inputBuffer, ByteBuffer outputBuffer, ProcessorSettings settings) {
        if (settings.softwareEqualizer) equalizer.configure(inputAudioFormat.sampleRate, inputAudioFormat.channelCount, settings.config);
        float[] samples = getFrame(inputAudioFormat.channelCount);
        if (inputAudioFormat.encoding == C.ENCODING_PCM_FLOAT) processFloatInput(inputBuffer, outputBuffer, samples, settings);
        else processPcm16Input(inputBuffer, outputBuffer, samples, settings);
    }

    private float[] getFrame(int channelCount) {
        if (frame.length != channelCount) frame = new float[channelCount];
        return frame;
    }

    private void processPcm16Input(ByteBuffer inputBuffer, ByteBuffer outputBuffer, float[] samples, ProcessorSettings settings) {
        while (inputBuffer.hasRemaining()) {
            for (int channel = 0; channel < samples.length; channel++) samples[channel] = inputBuffer.getShort() / 32768.0f;
            processFrame(samples, settings);
            for (float sample : samples) outputBuffer.putShort(toPcm16(sample));
        }
    }

    private void processFloatInput(ByteBuffer inputBuffer, ByteBuffer outputBuffer, float[] samples, ProcessorSettings settings) {
        while (inputBuffer.hasRemaining()) {
            for (int channel = 0; channel < samples.length; channel++) samples[channel] = sanitize(inputBuffer.getFloat());
            processFrame(samples, settings);
            for (float sample : samples) outputBuffer.putFloat(sample);
        }
    }

    private void processFrame(float[] samples, ProcessorSettings settings) {
        AudioEffectParameters config = settings.config;
        applyCenterGain(samples, config);
        applyChannelMode(samples, config.getChannelMode());
        applyBalance(samples, config.getBalance(), config.getChannelMode());
        applyGain(samples, config, !settings.softwareEqualizer);
        if (settings.softwareEqualizer) applySoftwareEqualizer(samples, config);
    }

    private void applyGain(float[] samples, AudioEffectParameters config, boolean applyLimiter) {
        float peak = getPeak(samples);
        float gain = config.getPreampGain() * loudness.getGain(samples, config) * stabilizer.getGain(peak, config) * config.getBoostGain();
        boolean limit = applyLimiter && config.shouldLimitProcessor(samples.length);
        if (limit) gain = limiter.getGain(peak, gain);
        for (int i = 0; i < samples.length; i++) {
            float sample = sanitize(samples[i] * gain);
            samples[i] = limit ? limiter.limit(sample) : sample;
        }
    }

    private void applySoftwareEqualizer(float[] samples, AudioEffectParameters config) {
        equalizer.process(samples);
        applyOutputLimiter(samples, config.shouldLimitOutput(samples.length));
    }

    private void applyOutputLimiter(float[] samples, boolean enabled) {
        if (!enabled) return;
        float gain = limiter.getGain(getPeak(samples), 1.0f);
        for (int i = 0; i < samples.length; i++) samples[i] = limiter.limit(sanitize(samples[i] * gain));
    }

    private void applyCenterGain(float[] samples, AudioEffectParameters settings) {
        if (settings.hasCenterGain(samples.length)) samples[2] = sanitize(samples[2] * settings.getCenterGainFactor());
    }

    private void applyChannelMode(float[] samples, int mode) {
        switch (AudioChannelMode.resolve(mode, samples.length)) {
            case AudioChannelMode.STEREO: applyStereo(samples); break;
            case AudioChannelMode.MONO: applyMono(samples); break;
            case AudioChannelMode.REVERSE: applyReverse(samples); break;
            default: break;
        }
    }

    private void applyStereo(float[] samples) {
        setStereo(samples, AudioChannelMix.mixStereoLeft(samples), AudioChannelMix.mixStereoRight(samples));
    }

    private void setStereo(float[] samples, float left, float right) {
        samples[0] = sanitize(left);
        samples[1] = sanitize(right);
        clearExtraChannels(samples);
    }

    private void applyMono(float[] samples) {
        float mono = sanitize(AudioChannelMix.mixMono(samples));
        samples[0] = mono;
        samples[1] = mono;
        clearExtraChannels(samples);
    }

    private void applyReverse(float[] samples) {
        float left = AudioChannelMix.mixStereoLeft(samples);
        float right = AudioChannelMix.mixStereoRight(samples);
        setStereo(samples, right, left);
    }

    private void clearExtraChannels(float[] samples) {
        for (int i = 2; i < samples.length; i++) samples[i] = 0.0f;
    }

    private void applyBalance(float[] samples, float balance, int mode) {
        if (balance == 0 || !AudioChannelMode.isAvailable(mode, samples.length)) return;
        samples[0] *= balance > 0 ? 1.0f - balance : 1.0f;
        samples[1] *= balance < 0 ? 1.0f + balance : 1.0f;
    }

    private void resetState() {
        limiter.reset();
        loudness.reset();
        stabilizer.reset();
        equalizer.reset();
    }

    private static final class ProcessorSettings {
        final AudioEffectParameters config;
        final boolean softwareEqualizer;

        ProcessorSettings(AudioEffectParameters config, boolean softwareEqualizer) {
            this.config = config;
            this.softwareEqualizer = softwareEqualizer;
        }

        private boolean isActive(int channelCount) {
            return config.hasProcessorEffect(channelCount) || softwareEqualizer;
        }
    }
}
