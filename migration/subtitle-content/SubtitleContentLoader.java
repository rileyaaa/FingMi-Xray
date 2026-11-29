// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common.text;

import android.net.Uri;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import java.io.IOException;

/** Host-supplied subtitle loader shared by both playback engines. */
public interface SubtitleContentLoader {
  SubtitleContent load(MediaItem item, Uri uri, Format format) throws IOException;
}
