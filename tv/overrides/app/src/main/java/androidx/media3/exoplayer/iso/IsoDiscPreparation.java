// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.iso;

import android.net.Uri;
import androidx.media3.common.MediaItem;
import java.util.Locale;

public final class IsoDiscPreparation {
    private IsoDiscPreparation() {}

    public static boolean isIso(MediaItem item) {
        if (item == null || item.localConfiguration == null) return false;
        if (isoPath(item.localConfiguration.uri) || isoPath(item.requestMetadata.mediaUri)) return true;
        String mime = item.localConfiguration.mimeType;
        if (mime == null) return false;
        String type = mime.split(";", 2)[0].trim().toLowerCase(Locale.ROOT);
        return type.equals("application/x-iso9660-image") || type.equals("application/x-cd-image") ||
                type.equals("application/x-iso-image");
    }

    private static boolean isoPath(Uri value) {
        String path = value != null && !value.isOpaque() ? value.getPath() : null;
        return path != null && path.toLowerCase(Locale.ROOT).endsWith(".iso");
    }
}
