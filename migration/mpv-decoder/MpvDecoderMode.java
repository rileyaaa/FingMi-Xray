// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer;

import androidx.media3.common.DecoderMode;
import java.util.Objects;

/** Explicit video decoder policy for the fixed MPV/MediaCodec producer. */
public enum MpvDecoderMode {
  AUTO(DecoderMode.AUTO),
  HARDWARE(DecoderMode.HARDWARE),
  FFMPEG(DecoderMode.FFMPEG);

  private static final String ANDROID_HWDEC = "mediacodec,mediacodec-copy";
  private final DecoderMode common;

  MpvDecoderMode(DecoderMode common) {
    this.common = common;
  }

  public static MpvDecoderMode fromCommonDecoderMode(DecoderMode mode) {
    Objects.requireNonNull(mode);
    for (MpvDecoderMode candidate : values()) {
      if (candidate.common == mode) return candidate;
    }
    throw new IllegalArgumentException("Unsupported MPV decoder mode: " + mode);
  }

  public DecoderMode toCommonDecoderMode() {
    return common;
  }

  /** AUTO restores the configured choice, never a forced value from a previous mode. */
  public String hardwareDecode(String configured) {
    if (this == FFMPEG) return "no";
    if (this == HARDWARE || configured == null || configured.isEmpty()) return ANDROID_HWDEC;
    return configured;
  }

  /** The pinned native decoder defaults to 3 failed frames; no means no software fallback. */
  public String softwareFallback() {
    return this == HARDWARE ? "no" : "3";
  }

  /** Keep direct Dolby Vision transitions ordered relative to actual hwdec writes. */
  public void apply(String configured, String dolbyVisionOutput, OptionWriter writer) {
    Objects.requireNonNull(writer);
    boolean direct = "direct".equals(dolbyVisionOutput);
    if (!direct && dolbyVisionOutput != null && !dolbyVisionOutput.isEmpty()) {
      writer.set("android-dolby-vision-output", dolbyVisionOutput);
    }
    // Never disable fallback while the previous hwdec=no is still selected.
    if (this == HARDWARE) {
      writer.set("hwdec", hardwareDecode(configured));
      writer.set("hwdec-software-fallback", softwareFallback());
    } else {
      writer.set("hwdec-software-fallback", softwareFallback());
      writer.set("hwdec", hardwareDecode(configured));
    }
    if (direct) writer.set("android-dolby-vision-output", dolbyVisionOutput);
  }

  public interface OptionWriter {
    void set(String name, String value);
  }
}
