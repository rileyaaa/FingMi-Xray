/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;

public final class LibassMediaStateContract {
  private static int checks;
  private static final int W = 640, H = 360;
  private static final long T = 1000000;

  private static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    checks++;
  }

  private static void rejects(Runnable action, String label) {
    try {
      action.run();
    } catch (IllegalArgumentException expected) {
      checks++;
      return;
    }
    throw new AssertionError(label);
  }

  private static byte[] bytes(String text) {
    return text.getBytes(StandardCharsets.UTF_8);
  }

  private static String header() {
    return "[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n"
        + "[V4+ Styles]\n"
        + "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        + "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        + "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "Style: Default,DejaVu Sans,36,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        + "0,0,0,0,100,100,0,0,1,0,0,2,0,0,20,1\n"
        + "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n";
  }

  private static void sample(LibassMediaState state, int id, int order, String text) {
    byte[] packet = bytes(order + ",0,Default,,0,0,0,," + text);
    state.processSample(id, 0, 2000000, packet, 0, packet.length);
    // The extractor reuses packet buffers. Native processing must have
    // synchronously consumed them, not retained caller-owned mutable storage.
    Arrays.fill(packet, (byte) 0);
  }

  private static void external(LibassMediaState state) {
    byte[] data = bytes(header()
        + "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,External subtitle\n");
    state.addExternalTrack("external-fixture", data, 0, data.length);
  }

  private static long pixels(LibassFrame frame) {
    long count = 0;
    for (LibassImage image : frame.images) {
      if ((image.color & 255) != 255)
        for (byte b : image.getBitmap()) if (b != 0) count++;
    }
    return count;
  }

  private static boolean sameRaster(LibassFrame a, LibassFrame b, int dy) {
    int i = 0;
    for (LibassImage x : a.images) {
      int y = x.y + dy;
      if (y + x.height <= 0 || y >= H) continue;
      if (i >= b.images.size()) return false;
      LibassImage z = b.images.get(i++);
      if (x.x != z.x || y != z.y || x.width != z.width || x.height != z.height
          || x.color != z.color || x.type != z.type
          || !Arrays.equals(x.getBitmap(), z.getBitmap())) return false;
    }
    return i == b.images.size();
  }


  private static void verifySeekRepublish(LibassConfiguration settings) {
    int before = checks;
    try (LibassMediaState state = new LibassMediaState(settings)) {
      state.setFrameSize(W, H, W, H);
      state.setActiveTracks("7", LibassMediaState.externalKey("external-fixture"));
      state.addTrack(7, bytes(header()));
      sample(state, 7, 0, "Identical subtitle after seek");
      external(state);
      LibassFrame original = state.renderFrame(0, T), ext = state.renderFrame(1, T);
      check(original.changed && pixels(original) > 0 && ext.changed && pixels(ext) > 0,
          "seek fixture both real rasters");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed,
          "seek fixture unchanged");
      state.flushEmbeddedEvents();
      LibassFrame clear = state.renderFrame(0, T);
      check(clear.changed && clear.images.isEmpty() && !state.renderFrame(1, T).changed,
          "seek clears only embedded");
      check(state.renderFrame(0, T).images.isEmpty() && !state.renderFrame(1, T).changed,
          "empty render does not consume republish obligation");
      sample(state, 7, 1, "Identical subtitle after seek");
      LibassFrame restored = state.renderFrame(0, T);
      check(restored.changed && sameRaster(original, restored, 0),
          "identical cached raster after intervening empty render");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed,
          "identical publication settles");
      state.flushEmbeddedEvents();
      sample(state, 7, 2, "Identical subtitle after seek");
      LibassFrame immediate = state.renderFrame(0, T);
      check(immediate.changed && sameRaster(original, immediate, 0),
          "identical cached raster without intervening empty render");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed,
          "immediate publication settles");
      state.flushEmbeddedEvents();
      state.flushEmbeddedEvents();
      sample(state, 7, 0, "Different payload");
      LibassFrame different = state.renderFrame(0, T);
      check(different.changed && pixels(different) > 0 && !sameRaster(original, different, 0),
          "consecutive flush preserves new raster");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed,
          "different publication settles and external untouched");
    }
    System.out.println("PASS_LIBASS_SEEK_REPUBLISH_REAL_JNI " + (checks - before));
  }

  public static void main(String[] args) throws Exception {
    Path jar = Path.of(args[0]).toRealPath();
    for (Class<?> type : List.of(LibassMediaState.class, LibassTrack.class, LibassFrame.class,
        LibassImage.class, LibassNative.class, LibassConfiguration.class, LibassFontConfig.class)) {
      check(Path.of(type.getProtectionDomain().getCodeSource().getLocation().toURI())
          .toRealPath().equals(jar), "actual state AAR " + type.getName());
    }
    System.load(Path.of(args[1]).toRealPath().toString());
    Path folder = Path.of(args[2]), font = Path.of(args[3]);
    Path fonts = Files.createDirectory(folder.resolve("fonts"));
    Files.copy(font, fonts.resolve(font.getFileName()));
    File config = folder.resolve("fonts.conf").toFile();
    LibassFontConfig.write(config, folder.resolve("cache").toFile(), List.of(fonts.toFile()));
    LibassConfiguration settings = new LibassConfiguration.Builder()
        .setFontConfig(config.getAbsolutePath()).setFontsDirectory(fonts.toString())
        .setDefaultFontFamily("DejaVu Sans").setMaximumRenderPixels(1920 * 1080)
        .setMaximumGlyphCount(4096).setMaximumBitmapCacheSizeMb(48).build();
    try (LibassMediaState state = new LibassMediaState(settings);
         LibassMediaState next = new LibassMediaState(settings)) {
      state.setActiveTracks("7", "9");
      state.setBottomPositionFraction(1, .25f);
      check(state.renderFrame(0, T).changed && state.renderFrame(0, T).images.isEmpty(), "pending track clear");
      check(!state.renderFrame(0, T).changed, "pending clear only once");
      check(state.shouldReadAttachment("font.ttf", "font/ttf", 123), "font attachment allowed");
      check(!state.shouldReadAttachment("cover.jpg", "image/jpeg", 123), "non-font rejected");
      check(!state.shouldReadAttachment("font.ttf", "font/ttf", 32 * 1024 * 1024 + 1), "font bound");
      state.setFrameSize(W, H, W, H);
      state.addTrack(7, bytes(header()));
      state.addTrack(9, bytes(header()));
      sample(state, 7, 0, "First embedded");
      sample(state, 9, 0, "Second embedded longer");
      external(state);
      LibassFrame first = state.renderFrame(0, T), second = state.renderFrame(1, T);
      check(first.changed && pixels(first) > 0, "real embedded first raster");
      check(second.changed && pixels(second) > 0 && pixels(first) != pixels(second), "real embedded second raster");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed, "same-time no update");
      state.setActiveTracks("9", "7");
      LibassFrame swappedA = state.renderFrame(0, T), swappedB = state.renderFrame(1, T);
      check(swappedA.changed && sameRaster(second, swappedA, 90), "swap secondary to primary");
      check(swappedB.changed && sameRaster(first, swappedB, -90), "swap primary to secondary");
      state.setActiveTracks("7", "9");
      check(sameRaster(first, state.renderFrame(0, T), 0), "swap restore primary");
      check(sameRaster(second, state.renderFrame(1, T), 0), "swap restore secondary");
      state.setActiveTracks(null, "9");
      LibassFrame clear = state.renderFrame(0, T);
      check(clear.changed && clear.images.isEmpty(), "disabled slot clears");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed, "no unrelated redraw");
      state.setActiveTracks("7", "9");
      check(sameRaster(first, state.renderFrame(0, T), 0), "reselect cached track");
      rejects(() -> state.setActiveTracks("7", "7"), "duplicate track");
      rejects(() -> state.setBottomPositionFraction(1, Float.NaN), "NaN position");
      rejects(() -> state.setFrameSize(1921, 1080, W, H), "pixel bound");
      check(!state.renderFrame(0, T).changed && !state.renderFrame(1, T).changed, "rejections preserve selection");
      state.setTextOffsetUs(1, -2000000);
      check(state.renderFrame(1, T).images.isEmpty(), "independent offset expires secondary");
      check(!state.renderFrame(0, T).changed, "offset doesn't change primary");
      state.setTextOffsetUs(1, 0);
      check(sameRaster(second, state.renderFrame(1, T), 0), "offset restore");
      state.setActiveTracks("7", LibassMediaState.externalKey("external-fixture"));
      LibassFrame ext = state.renderFrame(1, T);
      check(pixels(ext) > 0, "external actual raster");
      state.flushEmbeddedEvents();
      check(state.renderFrame(0, T).images.isEmpty(), "seek flush embedded");
      check(!state.renderFrame(1, T).changed, "seek preserves external");
      sample(state, 7, 1, "First after seek");
      check(pixels(state.renderFrame(0, T)) > 0, "new actual packet after seek");
      state.addTrack(7, bytes(header()));
      check(state.renderFrame(0, T).images.isEmpty(), "same-ID replacement clears");
      sample(state, 7, 2, "Replacement");
      check(pixels(state.renderFrame(0, T)) > 0, "replacement packet");
      next.setFrameSize(W, H, W, H);
      next.setActiveTracks("7", null);
      next.addTrack(7, bytes(header()));
      sample(next, 7, 0, "New media");
      LibassFrame nextFrame = next.renderFrame(0, T);
      check(pixels(nextFrame) > 0, "next media real track");
      state.close();
      LibassFrame closed = state.renderFrame(0, T);
      check(closed.changed && closed.images.isEmpty(), "closed media clear");
      check(!state.shouldReadAttachment("font.ttf", "font/ttf", 123), "late attachment ignored");
      sample(state, 7, 3, "Late obsolete packet");
      state.addTrack(7, bytes(header()));
      check(state.renderFrame(0, T).images.isEmpty(), "late source callbacks cannot resurrect");
      check(!next.renderFrame(0, T).changed, "old media close cannot affect next");
      System.out.println("LIBASS_MEDIA_STATE_REAL_RASTER embedded=" + pixels(first)
          + " secondary=" + pixels(second) + " external=" + pixels(ext) + " next=" + pixels(nextFrame));
    }
    System.out.println("PASS_LIBASS_MEDIA_STATE_CONTRACT " + checks);
    verifySeekRepublish(settings);
  }
}
