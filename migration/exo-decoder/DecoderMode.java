// SPDX-License-Identifier: Apache-2.0
package androidx.media3.exoplayer;

import androidx.media3.common.util.UnstableApi;
import java.util.Objects;

/** Decoder policy; the names match the fixed TV's persisted common enum. */
@UnstableApi
public enum DecoderMode {
  AUTO, HARDWARE, SOFTWARE, FFMPEG;

  public static DecoderMode fromCommonDecoderMode(androidx.media3.common.DecoderMode mode) {
    return valueOf(Objects.requireNonNull(mode).name());
  }

  public androidx.media3.common.DecoderMode toCommonDecoderMode() {
    return androidx.media3.common.DecoderMode.valueOf(name());
  }

  public boolean allowsRenderer(boolean platform, boolean ffmpeg) {
    return this == AUTO || (this == FFMPEG ? ffmpeg : platform);
  }

  public boolean allowsCodec(boolean hardwareAccelerated, boolean softwareOnly) {
    return this == AUTO
        || (this == HARDWARE && hardwareAccelerated && !softwareOnly)
        || (this == SOFTWARE && softwareOnly && !hardwareAccelerated);
  }
}
