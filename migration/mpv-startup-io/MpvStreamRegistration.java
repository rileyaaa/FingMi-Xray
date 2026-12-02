// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.media;
import android.net.Uri;

/** Owned registration; native callbacks own each cursor and its close. */
public interface MpvStreamRegistration extends AutoCloseable {
  /** Optional thread-safe request cancellation; close remains with the cursor I/O owner. */
  interface CancellableSource extends androidx.media3.datasource.DataSource {
    void cancelRequest();
  }
  Uri uri();
  @Override void close();
}
