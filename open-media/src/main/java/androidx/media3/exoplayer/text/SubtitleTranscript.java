package androidx.media3.exoplayer.text;

import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.SubtitleContent;

import java.util.HashMap;
import java.util.Objects;

/** One parser history per source; never key by mutable title, language or stream URL. */
public final class SubtitleTranscript {
    private static final int MAX_TRACKS = 16;
    final MediaItem media;
    private final HashMap<String, SubtitleConfiguration> external = new HashMap<>();
    private final HashMap<Object, TranscriptBuffer> tracks = new HashMap<>();
    private final HashMap<String, Integer> matroska = new HashMap<>();
    private final TranscriptBuffer.Budget budget = new TranscriptBuffer.Budget();
    private long revision;

    public SubtitleTranscript(MediaItem item) {
        media = Objects.requireNonNull(item);
        if (item.localConfiguration != null) {
            for (SubtitleConfiguration sub : item.localConfiguration.subtitleConfigurations)
                registerExternalSubtitle(sub);
        }
    }

    public MediaItem mediaItem() { return media; }

    public synchronized void registerExternalSubtitle(SubtitleConfiguration sub) {
        if (sub.id == null || sub.id.isBlank()) return;
        if (!external.containsKey(sub.id)) {
            external.put(sub.id, sub);
            tracks.remove(sub.id);
            revision++;
        } else if (!sub.equals(external.get(sub.id))) {
            external.put(sub.id, null); // Do not guess between colliding IDs.
            tracks.remove(sub.id);
            revision++;
        }
    }

    public synchronized void replaceExternalSubtitle(SubtitleConfiguration before, SubtitleConfiguration after) {
        if (before.id == null || !before.equals(external.get(before.id))) return;
        external.remove(before.id);
        tracks.remove(before.id);
        revision++;
        registerExternalSubtitle(after);
    }

    synchronized long revision() { return revision; }

    public synchronized SubtitleConfiguration getExternalSubtitle(Format format) {
        return format.id == null ? null : external.get(format.id);
    }

    /** Called only with the extractor's TrackNumber, never a group index or ordinal. */
    public synchronized void registerMatroskaTrack(Format format, int number) {
        if (format.id == null || format.id.isBlank() || number <= 0 || external.containsKey(format.id))
            throw new IllegalArgumentException("Missing Matroska track identity");
        matroska.merge(format.id, number, (previous, next) -> previous.equals(next) ? next : -1);
    }

    public synchronized SubtitleTrackInfo information(Format format) {
        SubtitleConfiguration sidecar = getExternalSubtitle(format);
        String mime = originalMime(format, sidecar);
        var live = MimeTypes.APPLICATION_PGS.equals(mime) || MimeTypes.APPLICATION_DVBSUBS.equals(mime)
                || MimeTypes.APPLICATION_VOBSUB.equals(mime) ? SubtitleTrackInfo.LiveOutput.BITMAP
                : MimeTypes.isText(mime) ? SubtitleTrackInfo.LiveOutput.TEXT : SubtitleTrackInfo.LiveOutput.NONE;
        int number = !external.containsKey(format.id) ? matroska.getOrDefault(format.id, -1) : -1;
        if (mime == null || live == SubtitleTrackInfo.LiveOutput.NONE) number = -1;
        return new SubtitleTrackInfo(sidecar == null ? null : sidecar.uri, number, number > 0 ? mime : null, live);
    }

    static String originalMime(Format format, SubtitleConfiguration sidecar) {
        if (sidecar != null && sidecar.mimeType != null) return sidecar.mimeType;
        return MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType) ? format.codecs : format.sampleMimeType;
    }

    private static Object key(Format format) {
        return format.id == null || format.id.isBlank() ? format : format.id;
    }

    synchronized TranscriptBuffer collector(Format format) {
        Object key = key(format);
        if (external.containsKey(key)) return null; // Loaded on explicit panel request.
        if (tracks.size() >= MAX_TRACKS && !tracks.containsKey(key)) return null;
        return tracks.computeIfAbsent(key, ignored -> new TranscriptBuffer(budget));
    }

    synchronized SubtitleContent embedded(Format format) {
        var buffer = tracks.get(key(format));
        return buffer == null ? SubtitleContent.UNSUPPORTED : buffer.snapshot();
    }
}
