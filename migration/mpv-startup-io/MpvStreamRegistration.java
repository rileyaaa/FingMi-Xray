// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.media;
import android.net.Uri;

/** Owned registration; native callbacks own each cursor and its close. */
public interface MpvStreamRegistration extends AutoCloseable {
  Uri uri();
  @Override void close();
}
