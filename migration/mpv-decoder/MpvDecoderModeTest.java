// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer;

import androidx.media3.common.DecoderMode;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class MpvDecoderModeTest {
  private static int assertions;

  private static void equal(Object expected, Object actual) {
    assertions++;
    if (!expected.equals(actual)) throw new AssertionError(expected + " != " + actual);
  }

  private static void reject(DecoderMode mode, Class<? extends RuntimeException> type) {
    assertions++;
    try {
      MpvDecoderMode.fromCommonDecoderMode(mode);
    } catch (RuntimeException error) {
      if (type.isInstance(error)) return;
      throw error;
    }
    throw new AssertionError("accepted unsupported mode");
  }

  private static void writes(MpvDecoderMode mode, String configured, String output, String... expected) {
    List<String> actual = new ArrayList<>();
    mode.apply(configured, output, (name, value) -> actual.add(name + "=" + value));
    equal(Arrays.asList(expected), actual);
  }

  public static void main(String[] args) {
    equal(Arrays.asList("AUTO", "HARDWARE", "SOFTWARE", "FFMPEG"),
        Arrays.asList(DecoderMode.values()[0].name(), DecoderMode.values()[1].name(),
            DecoderMode.values()[2].name(), DecoderMode.values()[3].name()));
    equal(4, DecoderMode.values().length);
    equal(3, MpvDecoderMode.values().length);
    for (MpvDecoderMode mode : MpvDecoderMode.values()) {
      equal(mode, MpvDecoderMode.fromCommonDecoderMode(mode.toCommonDecoderMode()));
      equal(mode.name(), mode.toCommonDecoderMode().name());
    }
    reject(DecoderMode.SOFTWARE, IllegalArgumentException.class);
    reject(null, NullPointerException.class);
    String android = "mediacodec,mediacodec-copy";
    equal(android, MpvDecoderMode.AUTO.hardwareDecode(null));
    equal(android, MpvDecoderMode.AUTO.hardwareDecode(""));
    equal("no", MpvDecoderMode.AUTO.hardwareDecode("no"));
    equal("mediacodec-copy", MpvDecoderMode.AUTO.hardwareDecode("mediacodec-copy"));
    equal("auto-safe", MpvDecoderMode.AUTO.hardwareDecode("auto-safe"));
    for (String configured : new String[] {null, "", "no", "mediacodec-copy", "auto-safe"}) {
      equal(android, MpvDecoderMode.HARDWARE.hardwareDecode(configured));
      equal("no", MpvDecoderMode.FFMPEG.hardwareDecode(configured));
    }
    equal("3", MpvDecoderMode.AUTO.softwareFallback());
    equal("no", MpvDecoderMode.HARDWARE.softwareFallback());
    equal("3", MpvDecoderMode.FFMPEG.softwareFallback());
    writes(MpvDecoderMode.AUTO, "mediacodec-copy", "configured",
        "android-dolby-vision-output=configured", "hwdec-software-fallback=3", "hwdec=mediacodec-copy");
    writes(MpvDecoderMode.HARDWARE, "no", "direct",
        "hwdec=" + android, "hwdec-software-fallback=no", "android-dolby-vision-output=direct");
    writes(MpvDecoderMode.FFMPEG, android, "configured",
        "android-dolby-vision-output=configured", "hwdec-software-fallback=3", "hwdec=no");
    writes(MpvDecoderMode.AUTO, "no", null, "hwdec-software-fallback=3", "hwdec=no");
    writes(MpvDecoderMode.AUTO, "no", "", "hwdec-software-fallback=3", "hwdec=no");
    writes(MpvDecoderMode.HARDWARE, null, null, "hwdec=" + android, "hwdec-software-fallback=no");
    writes(MpvDecoderMode.FFMPEG, "mediacodec-copy", null, "hwdec-software-fallback=3", "hwdec=no");
    // The same original configured value survives explicit mode switches.
    String configured = "mediacodec-copy";
    writes(MpvDecoderMode.AUTO, configured, null, "hwdec-software-fallback=3", "hwdec=mediacodec-copy");
    writes(MpvDecoderMode.HARDWARE, configured, null, "hwdec=" + android, "hwdec-software-fallback=no");
    writes(MpvDecoderMode.FFMPEG, configured, null, "hwdec-software-fallback=3", "hwdec=no");
    writes(MpvDecoderMode.AUTO, configured, null, "hwdec-software-fallback=3", "hwdec=mediacodec-copy");
    System.out.println("PASS_MPV_DECODER_MODE_JVM " + assertions + " POLICY_ONLY_NOT_NATIVE_OR_HOST");
  }
}
