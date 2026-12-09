package com.fongmi.android.tv.probe;

import com.fongmi.android.tv.player.audio.AudioSubtitleCaptureScope;
import com.fongmi.android.tv.player.audio.AudioSubtitlePcmInput;

/** Maps the verified MPV fixture API into the real App-owned subtitle input contract. */
final class MpvSubtitlePcmBinding {
    private final AudioSubtitlePcmInput input;

    MpvSubtitlePcmBinding(AudioSubtitlePcmInput input) { this.input = input; }

    boolean offer(MpvFixturePcmSample sample, Object livePeriod, AudioSubtitleCaptureScope.Mode output) {
        final MpvPcmReader.Packet p = sample.packet;
        return input.offer(new AudioSubtitlePcmInput.Frame(p.media, p.playlistEntry, p.completedSeek, p.epoch,
                p.audioTrack, p.format, p.channels, p.sampleRate, p.frames, p.startUs, p.endUs, p.samples()),
                livePeriod, output, sample.discontinuity, sample::isCurrent);
    }

    boolean finish(AudioSubtitleCaptureScope.Drain drain, MpvFixturePcmSample.End end,
                   Object livePeriod, AudioSubtitleCaptureScope.Mode output) {
        return input.finish(drain, end.media, end.playlistEntry, end.completedSeek, end.audioTrack, end.epoch,
                end.lastPublishedEndUs, livePeriod, output, end::isCurrent);
    }
}
