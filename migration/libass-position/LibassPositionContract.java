/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;

public final class LibassPositionContract {
  private static int checks;
  private static final int W = 640, H = 360;
  private static final long T = 1000000;

  private static void check(boolean value, String label) {
    if (!value) throw new AssertionError(label);
    checks++;
  }

  private static void rejects(Runnable action, String label) {
    try {
      action.run();
    } catch (IllegalArgumentException | IllegalStateException expected) {
      checks++;
      return;
    }
    throw new AssertionError(label);
  }

  private static byte[] script(String text, String family) {
    return ("[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n"
        + "[V4+ Styles]\n"
        + "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        + "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        + "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "Style: Default," + family + ",36,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        + "0,0,0,0,100,100,0,0,1,0,0,2,0,0,20,1\n"
        + "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,," + text + "\n")
        .getBytes(StandardCharsets.UTF_8);
  }

  private static void load(LibassTrack track, String text, String family) {
    track.setStorageSize(W, H);
    track.setFrameSize(W, H);
    byte[] data = script(text, family);
    track.processData(data, 0, data.length);
  }

  private static long pixels(LibassFrame frame) {
    long result = 0;
    for (LibassImage image : frame.images) {
      byte[] bitmap = image.getBitmap();
      if ((image.color & 255) == 255) continue;
      for (byte b : bitmap) if (b != 0) result++;
    }
    return result;
  }

  private static void shifted(LibassFrame base, LibassFrame result, int dy, String label) {
    check(result.changed, label + " changed");
    int i = 0;
    for (LibassImage a : base.images) {
      long y = (long) a.y + dy;
      if (y + a.height <= 0 || y >= H) continue;
      if (i >= result.images.size()) throw new AssertionError(label + " missing image");
      LibassImage b = result.images.get(i++);
      if (a.x != b.x || y != b.y || a.width != b.width || a.height != b.height
          || a.color != b.color || a.type != b.type
          || !Arrays.equals(a.getBitmap(), b.getBitmap()))
        throw new AssertionError(label + " raster bytes/position");
    }
    check(i == result.images.size(), label + " exact images");
  }

  public static void main(String[] args) throws Exception {
    check(args.length == 4, "args");
    Path jar = Path.of(args[0]).toRealPath();
    for (Class<?> type : List.of(LibassConfiguration.class, LibassConfiguration.Builder.class,
        LibassFontConfig.class, LibassNative.class, LibassTrack.class, LibassFrame.class,
        LibassImage.class)) {
      check(Path.of(type.getProtectionDomain().getCodeSource().getLocation().toURI())
          .toRealPath().equals(jar), "actual AAR class " + type.getName());
    }
    System.load(Path.of(args[1]).toRealPath().toString());
    Path folder = Path.of(args[2]);
    Path fonts = Files.createDirectory(folder.resolve("fixture fonts & native"));
    Path font = Path.of(args[3]);
    Files.copy(font, fonts.resolve(font.getFileName()));
    String family = font.getFileName().toString().equals("DejaVuSans.ttf")
        ? "DejaVu Sans" : "Liberation Sans";
    File config = folder.resolve("fonts.conf").toFile();
    LibassFontConfig.write(config, folder.resolve("cache").toFile(), List.of(fonts.toFile()));
    LibassConfiguration.Builder builder = new LibassConfiguration.Builder()
        .setFontConfig(config.getAbsolutePath()).setFontsDirectory(fonts.toString())
        .setDefaultFontFamily(family).setMaximumRenderPixels(1920 * 1080)
        .setMaximumGlyphCount(4096).setMaximumBitmapCacheSizeMb(48);
    LibassConfiguration settings = builder.build();
    builder.setDefaultFontFamily("not the selected family").setMaximumRenderPixels(1);
    check(settings.fontConfig.equals(config.getAbsolutePath()), "font config identity");
    check(settings.fontsDirectory.equals(fonts.toString()), "font directory identity");
    check(settings.defaultFontFamily.equals(family), "builder snapshot family");
    check(settings.maximumRenderPixels == 1920 * 1080, "builder snapshot limit");
    check(settings.maximumGlyphCount == 4096 && settings.maximumBitmapCacheSizeMb == 48, "cache limits");
    rejects(() -> builder.setMaximumRenderPixels(0), "zero render bound");
    rejects(() -> builder.setMaximumGlyphCount(-1), "negative glyph bound");
    rejects(() -> builder.setMaximumBitmapCacheSizeMb(-1), "negative bitmap bound");
    rejects(() -> new LibassTrack(settings, false), "unavailable native");
    try (LibassTrack a = new LibassTrack(settings, true);
         LibassTrack b = new LibassTrack(settings, true)) {
      load(a, "Primary track", family);
      load(b, "{\\an5\\pos(320,180)}Secondary track", family);
      LibassFrame a0 = a.renderFrame(T), b0 = b.renderFrame(T);
      check(a0.changed && pixels(a0) > 0, "primary actual raster");
      check(b0.changed && pixels(b0) > 0, "secondary actual raster");
      check(!a.renderFrame(T).changed, "primary same time unchanged");
      check(!b.renderFrame(T).changed, "secondary same time unchanged");
      a.setBottomPositionFraction(.25f);
      shifted(a0, a.renderFrame(T), -90, "primary up");
      check(!b.renderFrame(T).changed, "primary does not invalidate secondary");
      b.setBottomPositionFraction(-.125f);
      shifted(b0, b.renderFrame(T), 45, "secondary down");
      check(!a.renderFrame(T).changed, "secondary does not invalidate primary");
      a.setBottomPositionFraction(.25f);
      check(!a.renderFrame(T).changed, "identical position no extra publication");
      a.setBottomPositionFraction(1f);
      check(a.renderFrame(T).images.isEmpty(), "fully clipped primary");
      a.setBottomPositionFraction(0f);
      shifted(a0, a.renderFrame(T), 0, "restore original without re-decoding");
      b.setBottomPositionFraction(.125f);
      shifted(b0, b.renderFrame(T), -45, "explicit ASS placement still moves");
      b.setBottomPositionFraction(0f);
      shifted(b0, b.renderFrame(T), 0, "secondary restore");
      rejects(() -> a.setBottomPositionFraction(Float.NaN), "NaN position");
      rejects(() -> a.setBottomPositionFraction(1.01f), "out-of-range position");
      rejects(() -> a.setFrameSize(1921, 1080), "render cap enforced");
      check(!a.renderFrame(T).changed, "rejected changes retain primary state");
      a.setFontScale(1.3f);
      LibassFrame scaled = a.renderFrame(T);
      check(scaled.changed && pixels(scaled) > 0 && pixels(scaled) != pixels(a0), "actual font scale raster");
      check(!b.renderFrame(T).changed, "scale independent");
      b.flushEvents();
      LibassFrame cleared = b.renderFrame(T);
      check(cleared.changed && cleared.images.isEmpty(), "flush clears secondary");
      check(!a.renderFrame(T).changed, "flush does not clear primary");
      check(a.renderFrame(3000000).images.isEmpty(), "expiry clears primary");
      check(pixels(a.renderFrame(T)) > 0, "seek restores unflushed primary");
      check(b.renderFrame(T).images.isEmpty(), "no stale secondary after seek");
      byte[] defensive = a0.images.get(0).getBitmap();
      byte saved = defensive[0];
      defensive[0] ^= 127;
      check(a0.images.get(0).getBitmap()[0] == saved, "immutable bitmap");
      a.close();
      a.close();
      rejects(() -> a.renderFrame(T), "closed track render");
      rejects(() -> a.setBottomPositionFraction(0), "closed track position");
      check(b.renderFrame(T).images.isEmpty(), "other track remains usable");
      System.out.println("LIBASS_TRACK_POSITION_RASTER primary=" + pixels(a0)
          + " secondary=" + pixels(b0) + " scaled=" + pixels(scaled));
    }
    System.out.println("PASS_LIBASS_JNI_SIGNED_POSITION_CONTRACT " + checks);
  }
}
