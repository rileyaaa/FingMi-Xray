package androidx.media3.exoplayer.audio;

import androidx.media3.common.C;

/** Real 1.11.1 sink configs, including its use of new objects on late release. */
public final class TvAudioOutputCheck {
    private static int checks;

    private static void check(boolean value) {
        if (!value) throw new AssertionError(checks);
        checks++;
    }

    private static AudioSink.AudioTrackConfig track(int encoding, int size) {
        return new AudioSink.AudioTrackConfig(encoding, 48000, 12, false, false, size);
    }

    public static void main(String[] args) {
        var output = new TvAudioOutput();
        var other = new TvAudioOutput();
        check(output.processing() == TvAudioOutput.UNAVAILABLE);
        output.initialized(track(C.ENCODING_PCM_16BIT, 1200));
        check(output.processing() == TvAudioOutput.PCM && output.supportsSkipSilence());
        output.initialized(track(C.ENCODING_AC3, 4096));
        output.released(track(C.ENCODING_PCM_16BIT, 1200));
        check(output.processing() == TvAudioOutput.PASSTHROUGH && !output.supportsSkipSilence());
        output.released(track(C.ENCODING_AC3, 1024));
        check(output.processing() == TvAudioOutput.PASSTHROUGH);
        output.initialized(track(C.ENCODING_AC3, 4096));
        output.released(track(C.ENCODING_AC3, 4096));
        check(output.processing() == TvAudioOutput.PASSTHROUGH);
        output.released(track(C.ENCODING_AC3, 4096));
        check(output.processing() == TvAudioOutput.UNAVAILABLE);
        for (boolean tunneled : new boolean[]{false, true})
            for (boolean offload : new boolean[]{false, true})
                for (int encoding : new int[]{C.ENCODING_PCM_16BIT, C.ENCODING_PCM_FLOAT, C.ENCODING_PCM_DOUBLE}) {
                    var config = new AudioSink.AudioTrackConfig(encoding, 44100, 252, tunneled, offload, 65536);
                    output.initialized(config);
                    boolean ready = encoding == C.ENCODING_PCM_16BIT && !tunneled && !offload;
                    check(output.processing() == (ready ? TvAudioOutput.PCM : TvAudioOutput.OTHER));
                    check(output.supportsSkipSilence() == ready);
                    check(other.processing() == TvAudioOutput.UNAVAILABLE);
                    output.released(config);
                    check(output.processing() == TvAudioOutput.UNAVAILABLE);
                }
        for (int t = -10000; t <= 10000; t++) {
            output.setAudioOffsetMs(t);
            check(output.getAudioOffsetMs() == t && other.getAudioOffsetMs() == 0);
            check(output.shifted(AudioSink.CURRENT_POSITION_NOT_SET) == AudioSink.CURRENT_POSITION_NOT_SET);
            check(output.shifted(C.TIME_UNSET) == C.TIME_UNSET);
            check(output.shifted(37111991) == 37111991 + t * 1000L);
            check(output.shifted(777) == Math.max(0, 777 + t * 1000L));
            check(output.shifted(Long.MAX_VALUE) == Long.MAX_VALUE + Math.min(0, t * 1000L));
        }
        for (long bad : new long[]{-10001,10001,Long.MIN_VALUE,Long.MAX_VALUE}) {
            try {
                output.setAudioOffsetMs(bad);
                throw new AssertionError("Out of range offset");
            } catch (IllegalArgumentException expected) {
                check(output.getAudioOffsetMs() == 10000);
            }
        }
        System.out.println("OPEN_EXO_OUTPUT " + checks + " real sink config/late release + per-player clock checks");
    }
}
