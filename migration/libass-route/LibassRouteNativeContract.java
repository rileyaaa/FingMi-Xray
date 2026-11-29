/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;

/** Actual final AAR classes and the already verified, unchanged Linux product JNI. */
public final class LibassRouteNativeContract {
  private static int checks;
  private static void check(boolean ok, String why) {
    if (!ok) throw new AssertionError(why);
    checks++;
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

  private static long pixels(LibassFrame frame) {
    long count = 0;
    for (LibassImage image : frame.images) {
      if ((image.color & 255) != 255)
        for (byte b : image.getBitmap()) if (b != 0) count++;
    }
    return count;
  }


  private static void sample(LibassMediaState state, int id, String text, int order) {
    byte[] packet = bytes(order + ",0,Default,,0,0,0,," + text);
    state.processSample(id, 2000000, 1000000, packet, 0, packet.length);
    Arrays.fill(packet, (byte) 0);
  }
  private static LibassFrame render(LibassNativeRender<LibassMediaState> renderer,
      LibassRouteIndex.Route<LibassMediaState> route, Object playing, long us, long delay, int slot,
      LibassNativeOwner owner) {
    return renderer.render(route, playing, us, delay, slot, 640, 360, 640, 360,
        1f, 0f, state -> state, owner::retire);
  }
  public static void main(String[] args) throws Exception {
    Path jar = Path.of(args[0]).toRealPath();
    for (Class<?> clazz : List.of(LibassRouteIndex.class, LibassNativeRender.class, LibassNativeOwner.class,
        LibassMediaState.class, LibassTrack.class, LibassNative.class, LibassFrame.class, LibassImage.class))
      check(Path.of(clazz.getProtectionDomain().getCodeSource().getLocation().toURI()).toRealPath().equals(jar),
          "actual final AAR " + clazz.getName());
    System.load(Path.of(args[1]).toRealPath().toString());
    Path folder = Path.of(args[2]), font = Path.of(args[3]);
    Path fonts = Files.createDirectory(folder.resolve("fonts"));
    Files.copy(font, fonts.resolve(font.getFileName()));
    File config = folder.resolve("fonts.conf").toFile();
    LibassFontConfig.write(config, folder.resolve("cache").toFile(), List.of(fonts.toFile()));
    LibassConfiguration settings = new LibassConfiguration.Builder()
        .setFontConfig(config.getAbsolutePath()).setFontsDirectory(fonts.toString())
        .setDefaultFontFamily("DejaVu Sans").build();
    try (LibassNativeOwner owner = new LibassNativeOwner(settings)) {
      LibassMediaState old = owner.newState(), next = owner.newState(), external = owner.newState();
      check(owner.open(old) && owner.open(next) && owner.open(external), "three actual sources");
      old.addTrack(7, bytes(header())); old.addTrack(9, bytes(header())); next.addTrack(7, bytes(header()));
      sample(old, 7, "Old", 0); sample(old, 9, "Other subtitle", 0); sample(next, 7, "New different subtitle", 0);
      byte[] ext = bytes(header() + "Dialogue: 0,0:00:02.00,0:00:03.00,Default,,0,0,0,,External\n");
      external.addExternalTrack("external:fixed", ext, 0, ext.length);
      LibassRouteIndex<Object, LibassMediaState> index = new LibassRouteIndex<>();
      LibassRouteIndex.Period<LibassMediaState> a = new LibassRouteIndex.Period<>(old),
          b = new LibassRouteIndex.Period<>(next), e = new LibassRouteIndex.Period<>(external);
      Object ar = new Object(), br = new Object(), sr = new Object(), er = new Object(),
          ag = new Object(), bg = new Object(), sg = new Object(), eg = new Object();
      index.register(ar, a, "7", true); index.register(br, b, "7", true);
      index.register(sr, a, "9", true); index.register(er, e, "external:fixed", false);
      index.alias(ag, ar, 1000000); index.alias(bg, br, 1000000);
      index.alias(sg, sr, -500000); index.alias(eg, er, 1000000);
      var ra = index.lookup(ag); var rb = index.lookup(bg);
      var rs = index.lookup(sg); var re = index.lookup(eg);
      LibassNativeRender<LibassMediaState> first = new LibassNativeRender<>(), second = new LibassNativeRender<>();
      check(render(first, ra, "playing-a", 3249000, 250000, 0, owner).images.isEmpty(), "before delayed start");
      LibassFrame aFrame = render(first, ra, "playing-a", 3250000, 250000, 0, owner);
      check(aFrame.changed && pixels(aFrame) > 0, "actual selected child offset and delay");
      long aPixels = pixels(aFrame);
      LibassFrame secondFrame = render(second, rs, "playing-a", 1500000, 0, 1, owner);
      check(secondFrame.changed && pixels(secondFrame) > 0 && pixels(secondFrame) != aPixels, "independent second selected track");
      check(render(first, ra, "playing-a", 4250000, 250000, 0, owner).images.isEmpty(), "forward seek after end");
      check(pixels(render(first, ra, "playing-a", 3250000, 250000, 0, owner)) == aPixels, "backward seek exact interval");
      check(render(first, ra, "playing-a", 0, 250000, 0, owner).images.isEmpty(), "negative child clock clears");
      check(pixels(render(first, ra, "playing-a", 3250000, 250000, 0, owner)) == aPixels, "negative clock recovery");
      LibassFrame n = render(first, rb, "playing-b", 3250000, 250000, 0, owner);
      check(n.changed && pixels(n) > 0 && pixels(n) != aPixels, "same number new actual owner");
      index.retire(a); owner.retire(old); sample(old, 7, "late old packet", 1);
      check(render(first, ra, "playing-a", 3250000, 250000, 0, owner) == null, "old selected group rejected");
      check(render(second, rs, "playing-a", 1500000, 0, 1, owner) == null, "all old child aliases retired");
      check(pixels(render(first, rb, "playing-b", 3250000, 250000, 0, owner)) == pixels(n), "old release cannot change new raster");
      check(render(first, rb, "promoted-b", 3250000, 250000, 0, owner).changed, "same actual retained source, new period sequence redraw");
      LibassFrame externalFrame = render(second, re, "playing-b", 3000000, 0, 1, owner);
      check(externalFrame.changed && pixels(externalFrame) > 0, "real external route");
      next.flushEmbeddedEvents();
      check(render(first, rb, "playing-b", 3250000, 250000, 0, owner).images.isEmpty(), "seek flush real embedded state");
      check(!render(second, re, "playing-b", 3000000, 0, 1, owner).changed, "external untouched by embedded seek");
      sample(next, 7, "New different subtitle", 1);
      check(pixels(render(first, rb, "playing-b", 3250000, 250000, 0, owner)) == pixels(n), "new packet after seek");
      check(render(first, null, "playing-b", 3250000, 250000, 0, owner) == null, "ordinary subtitle fallback");
      owner.close();
      check(render(second, re, "playing-b", 3000000, 0, 1, owner) == null, "closed owner cannot render");
    }
    System.out.println("PASS_LIBASS_ROUTE_REAL_AAR_JNI " + checks + " LINUX_NOT_ANDROID");
  }
}
