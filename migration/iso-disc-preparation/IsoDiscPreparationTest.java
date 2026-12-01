/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source.iso;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.datasource.DataSource;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.source.iso.IsoMediaSource;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class IsoDiscPreparationTest {
  @Test public void androidUriAndMediaItemRouteContract() {
    assertEquals(50, IsoDiscPreparationContract.run());
  }

  @Test public void actualFactoryUsesSameIsoRouteWithoutOpeningMedia() {
    DataSource.Factory unopened = () -> { throw new AssertionError("unexpected I/O"); };
    DefaultMediaSourceFactory factory = new DefaultMediaSourceFactory(unopened);
    MediaItem extension = new MediaItem.Builder().setUri("https://host/disc.ISO#edition=2").build();
    MediaItem mime = new MediaItem.Builder().setUri("https://host/resource")
        .setMimeType(MimeTypes.VIDEO_ISO).build();
    MediaItem other = new MediaItem.Builder().setUri("https://host/clip.mp4?name=disc.iso").build();
    assertTrue(factory.createMediaSource(extension) instanceof IsoMediaSource);
    assertTrue(factory.createMediaSource(mime) instanceof IsoMediaSource);
    MediaItem upperMime = new MediaItem.Builder().setUri("https://host/resource")
        .setMimeType("VIDEO/X-ISO").build();
    MediaItem parameterizedMime = new MediaItem.Builder().setUri("https://host/resource")
        .setMimeType("video/x-iso; charset=utf-8").build();
    assertEquals(MimeTypes.VIDEO_ISO, upperMime.localConfiguration.mimeType);
    assertTrue(IsoDiscPreparation.isIso(upperMime));
    assertTrue(factory.createMediaSource(upperMime) instanceof IsoMediaSource);
    assertFalse(IsoDiscPreparation.isIso(parameterizedMime));
    assertFalse(factory.createMediaSource(other) instanceof IsoMediaSource);
  }
}
