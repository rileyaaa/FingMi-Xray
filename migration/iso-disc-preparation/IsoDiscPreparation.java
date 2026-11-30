/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source.iso;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.FileTypes;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.UnstableApi;

/** The fixed Exo source routing decision, not a disc probe or menu capability test. */
@UnstableApi
public final class IsoDiscPreparation {
  private IsoDiscPreparation() {}

  public static boolean isIso(MediaItem item) {
    @Nullable MediaItem.LocalConfiguration config = item.localConfiguration;
    if (config == null) return false;
    // Keep the factory's two higher-priority branches ahead of ISO routing.
    if (C.SSAI_SCHEME.equals(config.uri.getScheme())
        || MimeTypes.APPLICATION_EXTERNALLY_LOADED_IMAGE.equals(config.mimeType)) {
      return false;
    }
    return FileTypes.inferFileTypeFromUri(config.uri) == FileTypes.ISO
        || MimeTypes.VIDEO_ISO.equals(config.mimeType);
  }
}
