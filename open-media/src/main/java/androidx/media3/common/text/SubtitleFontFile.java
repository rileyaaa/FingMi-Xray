package androidx.media3.common.text;

import java.io.File;
import java.util.Objects;

/** A path alone is insufficient for a TrueType/OpenType collection. */
public final class SubtitleFontFile {
    public final File file;
    public final int faceIndex;

    public SubtitleFontFile(File file, int faceIndex) {
        if (faceIndex < 0) throw new IllegalArgumentException("Invalid font face");
        this.file = Objects.requireNonNull(file).getAbsoluteFile();
        this.faceIndex = faceIndex;
    }

    @Override public boolean equals(Object other) {
        return other instanceof SubtitleFontFile value && faceIndex == value.faceIndex && file.equals(value.file);
    }

    @Override public int hashCode() { return 31 * file.hashCode() + faceIndex; }
}
