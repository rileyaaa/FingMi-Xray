// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer;

import android.net.Uri;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleContentLoader;
import java.io.IOException;

/** Host-supplied whole-file subtitle content loader, independent of native rendering. */
public interface MpvSubtitleContentLoader extends SubtitleContentLoader {
  @Override SubtitleContent load(MediaItem item, Uri uri, Format format) throws IOException;
}
