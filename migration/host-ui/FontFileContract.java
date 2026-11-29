/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;
import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;

public final class FontFileContract {
  private static int checks;
  private static void check(boolean ok, String message) {
    if (!ok) throw new AssertionError(message);
    checks++;
  }

  private static byte[] names(String family, String style, String preferred, boolean format1) {
    String[] values = preferred == null ? new String[] {family, style}
        : new String[] {family, style, preferred, "Regular"};
    int[] ids = {1, 2, 16, 17};
    byte[][] raw = new byte[values.length][];
    int start = 6 + values.length * 12 + (format1 ? 6 : 0);
    int total = start;
    for (int i = 0; i < values.length; i++) {
      raw[i] = values[i].getBytes(StandardCharsets.UTF_16BE);
      total += raw[i].length;
    }
    ByteBuffer out = ByteBuffer.allocate(total + (format1 ? 4 : 0));
    out.putShort((short) (format1 ? 1 : 0)).putShort((short) values.length).putShort((short) start);
    int offset = 0;
    for (int i = 0; i < raw.length; i++) {
      out.putShort((short) 3).putShort((short) 1).putShort((short) 0x409)
          .putShort((short) ids[i]).putShort((short) raw[i].length).putShort((short) offset);
      offset += raw[i].length;
    }
    if (format1) out.putShort((short) 1).putShort((short) 4).putShort((short) offset);
    for (byte[] bytes : raw) out.put(bytes);
    if (format1) out.put("en".getBytes(StandardCharsets.UTF_16BE));
    return out.array();
  }

  private static void face(ByteBuffer buffer, int offset, int table, byte[] names, int magic) {
    buffer.position(offset);
    buffer.putInt(magic).putShort((short) 1).putShort((short) 16).putShort((short) 0)
        .putShort((short) 0).putInt(0x6e616d65).putInt(0).putInt(table).putInt(names.length);
    buffer.position(table);
    buffer.put(names);
  }

  private static byte[] single(byte[] names) {
    ByteBuffer buffer = ByteBuffer.allocate(28 + names.length);
    face(buffer, 0, 28, names, 0x00010000);
    return buffer.array();
  }

  private static byte[] collection() {
    byte[] first = names("Family One", "Book", null, false);
    byte[] second = names("Legacy", "Old", "第二字體", true);
    int a = 32, b = 60, t1 = 88, t2 = t1 + first.length;
    ByteBuffer buffer = ByteBuffer.allocate(t2 + second.length);
    buffer.putInt(0x74746366).putInt(0x00020000).putInt(2).putInt(a).putInt(b)
        .putInt(0).putInt(0).putInt(0);
    face(buffer, a, t1, first, 0x00010000);
    face(buffer, b, t2, second, 0x4f54544f);
    return buffer.array();
  }

  private static File write(Path dir, String name, byte[] bytes) throws IOException {
    return Files.write(dir.resolve(name), bytes).toFile();
  }

  private static void reject(Path dir, byte[] bytes, String reason) throws IOException {
    File file = write(dir, "invalid", bytes);
    try {
      LibassFontFile.listFaces(file);
      throw new AssertionError("Malformed font accepted: " + reason);
    } catch (IOException expected) { checks++; }
  }

  public static void main(String[] args) throws Exception {
    if (args.length != 3) throw new IllegalArgumentException("common jar, exoplayer jar, real font");
    check(SubtitleFontFile.class.getProtectionDomain().getCodeSource().getLocation().toURI()
        .equals(new File(args[0]).toURI()), "common must be actual AAR class");
    check(LibassFontFile.class.getProtectionDomain().getCodeSource().getLocation().toURI()
        .equals(new File(args[1]).toURI()), "exo must be actual AAR class");
    File real = new File(args[2]);
    List<LibassFontFile.Face> faces = LibassFontFile.listFaces(real);
    check(faces.size() == 1, "real face count");
    check(faces.get(0).familyName.equals("DejaVu Sans"), "real family");
    check(faces.get(0).styleName.equals("Book"), "real style");
    check(!faces.get(0).inCollection && faces.get(0).index == 0, "real index");
    check(LibassFontFile.getFamilyName(real).equals("DejaVu Sans"), "real primary family");
    Path dir = Files.createTempDirectory("font-contract-");
    try {
      File coll = write(dir, "字体 collection.otc", collection());
      List<LibassFontFile.Face> list = LibassFontFile.listFaces(coll);
      check(list.size() == 2, "two actual directory entries");
      check(list.get(0).index == 0 && list.get(1).index == 1, "zero-based indices");
      check(list.get(0).inCollection && list.get(1).inCollection, "collection flags");
      check(list.get(0).familyName.equals("Family One") && list.get(0).styleName.equals("Book"), "legacy names");
      check(list.get(1).familyName.equals("第二字體"), "typographic Unicode names");
      check(list.get(1).styleName.equals("Regular"), "typographic style");
      try { list.clear(); throw new AssertionError("Mutable face list"); }
      catch (UnsupportedOperationException expected) { checks++; }
      SubtitleFontFile font = new SubtitleFontFile(coll, 1);
      check(font.file.equals(coll.getAbsoluteFile()) && font.faceIndex == 1, "file/index");
      check(font.equals(new SubtitleFontFile(coll, 1)), "equal face");
      check(font.hashCode() == new SubtitleFontFile(coll, 1).hashCode(), "equal hash");
      check(!font.equals(new SubtitleFontFile(coll, 0)), "separate faces");
      try { new SubtitleFontFile(coll, -1); throw new AssertionError("negative face"); }
      catch (IllegalArgumentException expected) { checks++; }

      byte[] sfnt = single(names("Family", "Regular", null, false));
      check(LibassFontFile.getFamilyName(write(dir, "single.ttf", sfnt)).equals("Family"), "single family");
      reject(dir, new byte[0], "empty");
      reject(dir, Arrays.copyOf(sfnt, 11), "short header");
      byte[] bad = sfnt.clone(); ByteBuffer.wrap(bad).putInt(0, 0x774f4632); reject(dir, bad, "WOFF2");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putShort(4, (short) 0); reject(dir, bad, "zero tables");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putInt(20, -1); reject(dir, bad, "unsigned table offset");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putInt(24, -1); reject(dir, bad, "unsigned table length");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putInt(12, 0x68656164); reject(dir, bad, "no name table");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putShort(28, (short) 2); reject(dir, bad, "name format");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putShort(32, (short) 0); reject(dir, bad, "overlap records");
      bad = sfnt.clone(); ByteBuffer.wrap(bad).putShort(44, (short) 0x7fff); reject(dir, bad, "name string bounds");
      bad = collection(); ByteBuffer.wrap(bad).putInt(8, -1); reject(dir, bad, "unsigned TTC count");
      bad = collection(); ByteBuffer.wrap(bad).putInt(12, 0); reject(dir, bad, "face in header");
      bad = collection(); ByteBuffer.wrap(bad).putInt(16, -1); reject(dir, bad, "out-of-bounds face");
      bad = collection(); ByteBuffer.wrap(bad).putInt(4, 0x00030000); reject(dir, bad, "unsupported TTC version");
      reject(dir, single(names("", "Regular", null, false)), "empty family");
      reject(dir, single(names("Bad\u0000Name", "Regular", null, false)), "control in family");
    } finally {
      try (java.util.stream.Stream<Path> paths = Files.list(dir)) {
        for (Path p : (Iterable<Path>) paths::iterator) Files.delete(p);
      }
      Files.delete(dir);
    }
    System.out.println("PASS_FONT_FILE_ACTUAL_AAR_CONTRACT " + checks);
  }
}
