package androidx.media3.exoplayer.libass;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Reads only sfnt name metadata, including the absolute table offsets of TTC/OTC files. */
public final class LibassFontFile {
    private static final int TTC = 0x74746366, NAME = 0x6e616d65;
    private static final int TRUE_TYPE = 0x00010000, TRUE = 0x74727565, OTTO = 0x4f54544f;
    private static final int MAX_BYTES = 32 * 1024 * 1024;

    public static final class Face {
        public final String familyName, styleName;
        public final int index;
        public final boolean inCollection;

        private Face(int index, boolean collection, String family, String style) {
            this.index = index;
            inCollection = collection;
            familyName = family;
            styleName = style;
        }
    }

    private LibassFontFile() {}

    public static String getFamilyName(File file) throws IOException {
        return listFaces(file).get(0).familyName;
    }

    private static long uint(RandomAccessFile in) throws IOException { return in.readInt() & 0xffffffffL; }

    private static void require(boolean value) throws IOException {
        if (!value) throw new IOException("Missing or incomplete font metadata");
    }

    public static List<Face> listFaces(File file) throws IOException {
        try (var in = new RandomAccessFile(file, "r")) {
            require(in.length() >= 12 && in.length() <= MAX_BYTES);
            if (in.readInt() != TTC) return Collections.singletonList(read(in, 0, false, 0));
            int version = in.readInt();
            require(version == 0x00010000 || version == 0x00020000);
            long size = uint(in);
            require(size > 0 && size <= 256 && 12 + size * 4 <= in.length());
            List<Face> entries = new ArrayList<>((int) size);
            for (int i = 0; i < size; ++i) {
                in.seek(12 + i * 4L);
                entries.add(read(in, i, true, uint(in)));
            }
            return Collections.unmodifiableList(entries);
        }
    }

    private static Face read(RandomAccessFile in, int index, boolean collection, long address) throws IOException {
        require(address + 12 <= in.length());
        in.seek(address);
        int shape = in.readInt();
        require(shape == TRUE_TYPE || shape == OTTO || shape == TRUE);
        int tables = in.readUnsignedShort();
        require(tables <= 1024 && address + 12 + 16L * tables <= in.length());
        for (int i = 0; i < tables; ++i) {
            in.seek(address + 12 + 16L * i);
            if (in.readInt() != NAME) continue;
            in.skipBytes(4);
            long base = uint(in), bytes = uint(in);
            require(bytes >= 6 && base + bytes <= in.length());
            in.seek(base);
            require(in.readUnsignedShort() <= 1);
            int count = in.readUnsignedShort(), storage = in.readUnsignedShort();
            require(count <= 4096 && storage >= 6 + 12 * count && storage <= bytes);
            String[] names = new String[2];
            int[] scores = {-1, -1};
            for (int n = 0; n < count; n++) {
                in.seek(base + 6 + 12L * n);
                int platform = in.readUnsignedShort(), encoding = in.readUnsignedShort();
                int language = in.readUnsignedShort(), id = in.readUnsignedShort();
                int length = in.readUnsignedShort(), offset = in.readUnsignedShort();
                if (id != 1 && id != 2 && id != 16 && id != 17) continue;
                boolean unicode = platform == 0 || (platform == 3 && (encoding == 0 || encoding == 1 || encoding == 10));
                if (!unicode && !(platform == 1 && encoding == 0)) continue;
                if (length < 1 || length > 4096 || (unicode && (length & 1) != 0)
                        || storage + (long)offset + length > bytes) continue;
                int kind = id == 1 || id == 16 ? 0 : 1;
                int score = (unicode ? 8 : 0) + (id >= 16 ? 4 : 0)
                        + (language == 0x0409 ? 2 : language == 0 ? 1 : 0);
                if (score <= scores[kind]) continue;
                byte[] raw = new byte[length];
                in.seek(base + storage + offset);
                in.readFully(raw);
                // Legacy Macintosh fallback is deliberately limited to ASCII.
                String name = new String(raw, unicode ? StandardCharsets.UTF_16BE : StandardCharsets.US_ASCII).trim();
                if (name.isEmpty() || name.indexOf(0xfffd) >= 0 || name.chars().anyMatch(Character::isISOControl))
                    continue;
                names[kind] = name;
                scores[kind] = score;
            }
            require(names[0] != null);
            return new Face(index, collection, names[0], names[1]);
        }
        throw new IOException("Font family is unknown");
    }
}
