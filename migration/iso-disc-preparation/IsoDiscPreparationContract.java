/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source.iso;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.FileTypes;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;

/** Pure routing contract, also callable from the actual Android test. */
public final class IsoDiscPreparationContract {
  private static int checks;
  private static void check(boolean value, String label) {
    if (!value) throw new AssertionError(label);
    checks++;
  }
  // The exact decision from fixed DefaultMediaSourceFactory, before extraction.
  private static boolean original(MediaItem item) {
    if (item.localConfiguration == null) return false;
    String scheme = item.localConfiguration.uri.getScheme();
    if (scheme != null && scheme.equals(C.SSAI_SCHEME)) return false;
    if (MimeTypes.APPLICATION_EXTERNALLY_LOADED_IMAGE.equals(item.localConfiguration.mimeType)) return false;
    int fileType = FileTypes.inferFileTypeFromUri(item.localConfiguration.uri);
    return fileType == FileTypes.ISO || MimeTypes.VIDEO_ISO.equals(item.localConfiguration.mimeType);
  }
  static int run() {
    checks = 0;
    String iso = MimeTypes.VIDEO_ISO;
    String image = MimeTypes.APPLICATION_EXTERNALLY_LOADED_IMAGE;
    String[][] cases = {
      {"file:///disc.iso", null, "true"},
      {"https://host/Disc.ISO?token=123#edition=2", null, "true"},
      {"https://host/Disc%2EISO#edition=1", null, "true"},
      {"content://local/Disc.iso", null, "true"},
      {"https://host/resource", iso, "true"},
      {"https://host/clip.mp4", iso, "true"},
      {"https://host/disc.iso", "video/mp4", "true"},
      {"https://host/disc.iso", image, "false"},
      {"ssai://host/disc.iso", iso, "false"},
      {"https://host/clip.mp4?name=disc.iso", null, "false"},
      {"https://host/clip.mp4#disc.iso", null, "false"},
      {"https://host/disc.iso.bak", null, "false"},
      {"https://host/disc.iso/clip.m2ts", null, "false"},
      {"https://host/VIDEO_TS.IFO", null, "false"},
      {"https://host/index.bdmv", null, "false"},
      {"https://host/disc.iso/", null, "true"},
      {"https://host/", null, "false"},
      {"https://host/", iso, "true"},
      // Fixed MediaItem.LocalConfiguration normalizes ASCII MIME case before routing.
      {"https://host/stream", "VIDEO/X-ISO", "true"},
      {"https://host/stream", "video/x-iso; charset=utf-8", "false"},
      {"https://host/track.dsf", null, "false"},
      {"https://host/stream.m3u8", null, "false"},
      {"https://host/stream.mpd", null, "false"},
      {"rtsp://host/disc.iso", null, "true"}
    };
    for (String[] row : cases) {
      MediaItem item = new MediaItem.Builder().setUri(Uri.parse(row[0])).setMimeType(row[1]).build();
      boolean expected = Boolean.parseBoolean(row[2]);
      check(IsoDiscPreparation.isIso(item) == expected, "route " + row[0] + " " + row[1]);
      check(IsoDiscPreparation.isIso(item) == original(item), "fixed producer equivalence " + row[0]);
    }
    MediaItem noUri = new MediaItem.Builder().setMediaId("remote-only").build();
    check(!IsoDiscPreparation.isIso(noUri), "missing local configuration");
    MediaItem ordinary = new MediaItem.Builder().setUri("https://host/clip.mp4").build();
    MediaItem disc = new MediaItem.Builder().setUri("https://host/disc.iso").build();
    check(IsoDiscPreparation.isIso(disc) && !IsoDiscPreparation.isIso(ordinary)
        && IsoDiscPreparation.isIso(disc), "no sticky route across media changes");
    return checks;
  }
  public static void main(String[] args) {
    System.out.println("PASS_ISO_DISC_PREPARATION_ROUTE " + run());
  }
}
