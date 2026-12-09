package com.fongmi.android.tv.probe;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.Tracks;
import java.util.ArrayList;
import java.util.List;

/** Read-only stock Media3 projection plus explicit, single-fixture track selection. */
final class MpvMedia3Tracks {
    private long media;
    private MpvTrackSnapshot accepted;
    private Tracks projected = Tracks.EMPTY;

    void selectMedia(long generation) {
        media = generation;
        accepted = null;
        projected = Tracks.EMPTY;
    }

    void accept(MpvTrackSnapshot incoming) {
        if (incoming == null || media == 0 || incoming.media != media ||
                (accepted != null && incoming.revision <= accepted.revision)) return;
        accepted = incoming;
        final List<Tracks.Group> groups = new ArrayList<>();
        for (MpvTrackSnapshot.Track track : incoming.tracks) {
            final String mime = testedMime(track);
            final Format.Builder f = new Format.Builder().setId(key(track))
                    .setSampleMimeType(mime == null ? unknownMime(track.type) : mime);
            if (!track.language.isEmpty()) f.setLanguage(track.language);
            if (!track.title.isEmpty()) f.setLabel(track.title);
            f.setSelectionFlags(((track.flags & 2) != 0 ? C.SELECTION_FLAG_DEFAULT : 0)
                    | ((track.flags & 4) != 0 ? C.SELECTION_FLAG_FORCED : 0));
            if (track.type == MpvTrackSnapshot.AUDIO) {
                f.setChannelCount(track.channels).setSampleRate(track.sampleRate);
                if (MimeTypes.AUDIO_RAW.equals(mime)) f.setPcmEncoding(C.ENCODING_PCM_16BIT);
            } else if (track.type == MpvTrackSnapshot.VIDEO) {
                f.setWidth(track.width).setHeight(track.height);
            }
            groups.add(new Tracks.Group(new TrackGroup(key(track), f.build()), false,
                    new int[] {mime == null ? C.FORMAT_UNSUPPORTED_SUBTYPE : C.FORMAT_HANDLED},
                    new boolean[] {(track.flags & 1) != 0}));
        }
        projected = new Tracks(groups);
    }

    Tracks get() { return projected; }

    int selectedAudio() {
        int selected = 0;
        if (accepted != null) for (MpvTrackSnapshot.Track track : accepted.tracks) {
            if (track.type != MpvTrackSnapshot.AUDIO || (track.flags & 1) == 0) continue;
            if (selected != 0) return 0;
            selected = track.id;
        }
        return selected;
    }

    MpvTrackSnapshot.Track resolve(TrackGroup group) {
        if (group == null || accepted == null) return null;
        for (MpvTrackSnapshot.Track track : accepted.tracks)
            if (track.type != MpvTrackSnapshot.VIDEO && testedMime(track) != null && key(track).equals(group.id))
                return track;
        return null;
    }

    private String key(MpvTrackSnapshot.Track track) {
        return "mpv:" + media + ":" + track.type + ":" + track.id;
    }

    private static String testedMime(MpvTrackSnapshot.Track track) {
        if (track.type == MpvTrackSnapshot.AUDIO && "pcm_s16le".equals(track.codec)) return MimeTypes.AUDIO_RAW;
        if (track.type == MpvTrackSnapshot.VIDEO && "mpeg4".equals(track.codec)) return MimeTypes.VIDEO_MP4V;
        if (track.type == MpvTrackSnapshot.SUBTITLE && "ass".equals(track.codec)) return MimeTypes.TEXT_SSA;
        if (track.type == MpvTrackSnapshot.SUBTITLE && "subrip".equals(track.codec)) return MimeTypes.APPLICATION_SUBRIP;
        return null;
    }

    private static String unknownMime(int type) {
        if (type == MpvTrackSnapshot.AUDIO) return "audio/x-unknown";
        if (type == MpvTrackSnapshot.VIDEO) return "video/x-unknown";
        return "text/x-unknown";
    }
}
