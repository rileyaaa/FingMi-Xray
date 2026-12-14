package com.fongmi.android.tv.probe;

import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Decoder for the bounded native fixture snapshot. No Android classes needed. */
public final class MpvTrackSnapshot {
    public static final int VIDEO = 1, AUDIO = 2, SUBTITLE = 3;
    public final long media, revision;
    public final List<Track> tracks;

    private MpvTrackSnapshot(long media, long revision, List<Track> tracks) {
        this.media = media;
        this.revision = revision;
        this.tracks = Collections.unmodifiableList(tracks);
    }

    static MpvTrackSnapshot decode(byte[] bytes) {
        return decode(bytes, 1);
    }

    public static MpvTrackSnapshot decodeDual(byte[] bytes) {
        return decode(bytes, 2);
    }

    private static MpvTrackSnapshot decode(byte[] bytes, int version) {
        if (bytes == null || bytes.length < 18 || bytes.length > 16384) return null;
        try (DataInputStream in = new DataInputStream(new ByteArrayInputStream(bytes))) {
            if (in.readUnsignedByte() != version) return null;
            final long media = in.readLong(), revision = in.readLong();
            final int count = in.readUnsignedByte();
            if (media < 0 || revision < 0 || count > 48 || (media == 0 && count != 0)) return null;
            List<Track> rows = new ArrayList<>(count);
            Set<Long> ids = new HashSet<>();
            for (int i = 0; i < count; i++) {
                final int type = in.readUnsignedByte(), id = in.readInt(), flags = in.readUnsignedByte();
                if (type < VIDEO || type > SUBTITLE || id <= 0 || flags > 15 ||
                        ((flags & 8) != 0 && (version == 1 || type != SUBTITLE || (flags & 1) != 0)) ||
                        !ids.add(((long)type << 32) | id)) return null;
                final int channels = in.readInt(), rate = in.readInt(), width = in.readInt(), height = in.readInt();
                if (channels < -1 || rate < -1 || width < -1 || height < -1) return null;
                rows.add(new Track(type, id, flags, channels, rate, width, height,
                        readString(in), readString(in), readString(in)));
            }
            return in.read() == -1 ? new MpvTrackSnapshot(media, revision, rows) : null;
        } catch (IOException badSnapshot) {
            return null;
        }
    }

    private static String readString(DataInputStream in) throws IOException {
        final int length = in.readUnsignedByte();
        if (length > 96) throw new IOException("track field too large");
        final byte[] bytes = new byte[length];
        in.readFully(bytes);
        return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
    }

    public static final class Track {
        public final int type, id, flags, channels, sampleRate, width, height;
        public final String codec, language, title;
        private Track(int type, int id, int flags, int channels, int sampleRate,
                      int width, int height, String codec, String language, String title) {
            this.type = type;
            this.id = id;
            this.flags = flags;
            this.channels = channels;
            this.sampleRate = sampleRate;
            this.width = width;
            this.height = height;
            this.codec = codec;
            this.language = language;
            this.title = title;
        }
    }
}
