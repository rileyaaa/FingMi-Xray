/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Read actual OpenType/TrueType face names without allocating a whole font or loading JNI.
 * TTC table offsets are absolute file offsets, not relative to the face directory.
 * Android Typeface and native fontconfig still perform their own font validation.
 */
public final class LibassFontFile {
  private static final int TTC = 0x74746366;
  private static final int NAME = 0x6e616d65;
  private static final int MAX_FACES = 256;
  private static final int MAX_TABLES = 4096;
  private static final int MAX_NAMES = 4096;
  private static final long MAX_NAME_TABLE = 16L * 1024 * 1024;

  private LibassFontFile() {}

  public static String getFamilyName(File file) throws IOException {
    return listFaces(file).get(0).familyName;
  }

  public static List<Face> listFaces(File file) throws IOException {
    try (RandomAccessFile in = new RandomAccessFile(file, "r")) {
      long limit = in.length();
      bounds(0, 4, limit);
      int magic = in.readInt();
      long[] offsets;
      boolean collection = magic == TTC;
      if (collection) {
        bounds(0, 12, limit);
        int version = in.readInt();
        if (version != 0x00010000 && version != 0x00020000)
          throw invalid("Unsupported TTC version");
        long count = unsignedInt(in);
        if (count == 0 || count > MAX_FACES) throw invalid("Invalid TTC face count");
        bounds(12, count * 4 + (version == 0x00020000 ? 12 : 0), limit);
        offsets = new long[(int) count];
        for (int i = 0; i < offsets.length; i++) offsets[i] = unsignedInt(in);
        long headerEnd = 12 + count * 4 + (version == 0x00020000 ? 12 : 0);
        if (version == 0x00020000) {
          int dsig = in.readInt();
          long length = unsignedInt(in), start = unsignedInt(in);
          if (dsig != 0 && dsig != 0x44534947) throw invalid("Invalid TTC DSIG tag");
          if (dsig == 0 && (length != 0 || start != 0)) throw invalid("Invalid TTC DSIG");
          if (dsig != 0) bounds(start, length, limit);
        }
        for (long offset : offsets) if (offset < headerEnd) throw invalid("TTC face overlaps header");
      } else {
        offsets = new long[] {0};
      }
      List<Face> faces = new ArrayList<>(offsets.length);
      for (int i = 0; i < offsets.length; i++)
        faces.add(readFace(in, limit, offsets[i], i, collection));
      if (in.length() != limit) throw invalid("Font changed while reading");
      return Collections.unmodifiableList(faces);
    }
  }

  private static Face readFace(RandomAccessFile in, long limit, long offset,
      int index, boolean collection) throws IOException {
    bounds(offset, 12, limit);
    in.seek(offset);
    int version = in.readInt();
    if (version != 0x00010000 && version != 0x4f54544f && version != 0x74727565)
      throw invalid("Unsupported sfnt signature");
    int count = in.readUnsignedShort();
    if (count == 0 || count > MAX_TABLES) throw invalid("Invalid sfnt table count");
    bounds(offset + 12, count * 16L, limit);
    in.seek(offset + 12);
    long nameStart = -1, nameLength = 0;
    for (int i = 0; i < count; i++) {
      int tag = in.readInt();
      in.readInt(); // checksum belongs to the font engine, not a name lookup.
      long start = unsignedInt(in), length = unsignedInt(in);
      bounds(start, length, limit);
      if (tag == NAME) {
        if (nameStart >= 0) throw invalid("Duplicate name table");
        nameStart = start;
        nameLength = length;
      }
    }
    if (nameStart < 0 || nameLength < 6 || nameLength > MAX_NAME_TABLE)
      throw invalid("Missing or oversized name table");
    in.seek(nameStart);
    int format = in.readUnsignedShort(), records = in.readUnsignedShort();
    int storage = in.readUnsignedShort();
    if ((format != 0 && format != 1) || records == 0 || records > MAX_NAMES)
      throw invalid("Unsupported or invalid name records");
    long recordEnd = 6L + 12L * records;
    bounds(0, recordEnd, nameLength);
    if (format == 1) {
      bounds(recordEnd, 2, nameLength);
      in.seek(nameStart + recordEnd);
      int tags = in.readUnsignedShort();
      if (tags > MAX_NAMES) throw invalid("Oversized language tag table");
      recordEnd += 2L + 4L * tags;
      bounds(0, recordEnd, nameLength);
      if (storage < recordEnd || storage > nameLength) throw invalid("Invalid name storage");
      for (int i = 0; i < tags; i++) {
        int length = in.readUnsignedShort(), start = in.readUnsignedShort();
        bounds(storage + (long) start, length, nameLength);
      }
    }
    if (storage < recordEnd || storage > nameLength) throw invalid("Invalid name storage");
    NameValue[] best = new NameValue[18];
    for (int i = 0; i < records; i++) {
      in.seek(nameStart + 6L + i * 12L);
      int platform = in.readUnsignedShort(), encoding = in.readUnsignedShort();
      int language = in.readUnsignedShort(), id = in.readUnsignedShort();
      int length = in.readUnsignedShort(), start = in.readUnsignedShort();
      bounds(storage + (long) start, length, nameLength);
      if (id != 1 && id != 2 && id != 16 && id != 17) continue;
      Charset charset = charset(platform, encoding);
      if (charset == null || length == 0) continue;
      if (charset.equals(StandardCharsets.UTF_16BE) && (length & 1) != 0) continue;
      byte[] data = new byte[length];
      in.seek(nameStart + storage + start);
      in.readFully(data);
      String value;
      try {
        value = charset.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(data)).toString().trim();
      } catch (CharacterCodingException error) {
        continue;
      }
      if (value.isEmpty() || hasControl(value)) continue;
      int rank = platform == 3 && language == 0x0409 ? 50
          : platform == 0 ? 40 : platform == 3 ? 30 : language == 0 ? 20 : 10;
      if (best[id] == null || rank > best[id].rank) best[id] = new NameValue(value, rank);
    }
    NameValue family = best[16] != null ? best[16] : best[1];
    NameValue style = best[16] != null && best[17] != null ? best[17] : best[2];
    if (family == null) throw invalid("Font family name is missing");
    return new Face(index, collection, family.value, style == null ? null : style.value);
  }

  private static Charset charset(int platform, int encoding) {
    if (platform == 0 || (platform == 3 && (encoding == 0 || encoding == 1 || encoding == 10)))
      return StandardCharsets.UTF_16BE;
    if (platform == 1 && encoding == 0) {
      for (String name : new String[] {"x-MacRoman", "macintosh"})
        if (Charset.isSupported(name)) return Charset.forName(name);
    }
    return null;
  }

  private static boolean hasControl(String value) {
    for (int i = 0; i < value.length(); i++)
      if (Character.isISOControl(value.charAt(i))) return true;
    return false;
  }

  private static long unsignedInt(RandomAccessFile in) throws IOException {
    return in.readInt() & 0xffffffffL;
  }

  private static void bounds(long start, long length, long limit) throws IOException {
    if (start < 0 || length < 0 || start > limit || length > limit - start)
      throw invalid("Font table or record outside file");
  }

  private static IOException invalid(String reason) { return new IOException(reason); }

  static final class NameValue {
    final String value;
    final int rank;
    NameValue(String value, int rank) { this.value = value; this.rank = rank; }
  }

  public static final class Face {
    public final int index;
    public final boolean inCollection;
    public final String familyName;
    public final String styleName;
    Face(int index, boolean inCollection, String familyName, String styleName) {
      this.index = index;
      this.inCollection = inCollection;
      this.familyName = familyName;
      this.styleName = styleName;
    }
  }
}
