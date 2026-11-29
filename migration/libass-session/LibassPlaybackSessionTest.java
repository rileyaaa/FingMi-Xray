/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import static org.junit.Assert.*;

import android.content.Context;
import android.net.Uri;
import android.os.Looper;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.SinglePeriodTimeline;
import androidx.media3.exoplayer.source.TrackGroupArray;
import androidx.media3.exoplayer.text.TextRenderer;
import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;
import androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector;
import androidx.media3.exoplayer.trackselection.TrackSelectorResult;
import androidx.media3.exoplayer.upstream.DefaultBandwidthMeter;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import java.util.Collections;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

/** Actual MediaItem/selector/parser APIs; these tests deliberately do not decode JNI on Android. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class LibassPlaybackSessionTest {
  private static MediaItem media() {
    MediaItem.SubtitleConfiguration sub = new MediaItem.SubtitleConfiguration.Builder(
        Uri.parse("https://example.invalid/external.ass")).setId("external:fixed")
        .setMimeType(MimeTypes.TEXT_SSA).build();
    return new MediaItem.Builder().setMediaId("same-id").setUri("https://example.invalid/same.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build())
        .setSubtitleConfigurations(Collections.singletonList(sub)).build();
  }

  private static LibassPlaybackSession owner() {
    // No tracks or packets are created; only source ownership is tested here.
    return new LibassPlaybackSession(new LibassConfiguration.Builder().build(), true);
  }

  private static LibassPlaybackSession.MediaComponents source(LibassPlaybackSession owner, MediaItem item) {
    return owner.createMediaComponents(item, new DefaultExtractorsFactory());
  }

  @Test public void generationReplacementAndClose() {
    MediaItem a = media(), b = media(), c = media();
    assertEquals(a, b);
    assertNotSame(a.requestMetadata, b.requestMetadata);
    try (LibassPlaybackSession owner = owner()) {
      LibassMediaState sa = source(owner, a).state;
      owner.activate(a, SubtitleSelectionState.EMPTY, 0);
      LibassMediaState replaced = source(owner, a).state;
      assertFalse(sa.isOpen());
      assertTrue(replaced.isOpen());
      LibassMediaState sb = source(owner, b).state;
      assertNotSame(replaced, sb);
      owner.activate(b, SubtitleSelectionState.EMPTY, 0);
      assertTrue(replaced.isOpen());
      LibassMediaState sc = source(owner, c).state;
      owner.activate(c, SubtitleSelectionState.EMPTY, 0);
      assertFalse(replaced.isOpen());
      assertTrue(sb.isOpen());
      owner.close();
      assertFalse(sb.isOpen());
      assertFalse(sc.isOpen());
      assertFalse(owner.isAvailable());
    }
  }

  @Test public void preloadPromotionAndCancellation() {
    MediaItem a = media(), b = media(), c = media();
    try (LibassPlaybackSession owner = owner()) {
      LibassMediaState sa = source(owner, a).state;
      owner.activate(a, SubtitleSelectionState.EMPTY, 0);
      owner.setPreloadMediaItem(b);
      LibassMediaState sb = source(owner, b).state;
      owner.activate(b, SubtitleSelectionState.EMPTY, 0);
      owner.setPreloadMediaItem(null);
      assertTrue(sb.isOpen());
      assertTrue(sa.isOpen());
      owner.setPreloadMediaItem(c);
      LibassMediaState sc = source(owner, c).state;
      owner.setPreloadMediaItem(null);
      assertFalse(sc.isOpen());
      assertTrue(sb.isOpen());
    }
  }

  @Test public void disabledUsesOriginalParserAndExtractor() {
    try (LibassPlaybackSession owner = new LibassPlaybackSession(
        new LibassConfiguration.Builder().build(), false)) {
      DefaultExtractorsFactory extractors = new DefaultExtractorsFactory();
      DefaultSubtitleParserFactory parser = new DefaultSubtitleParserFactory();
      LibassPlaybackSession.MediaComponents result = owner.createMediaComponents(media(), extractors, parser);
      assertSame(extractors, result.extractorsFactory);
      assertSame(parser, result.subtitleParserFactory);
      assertNull(result.state);
      assertFalse(owner.isAvailable());
    }
  }

  private static TrackSelectionOverride choice(String id, String sample, String container, String codecs) {
    return new TrackSelectionOverride(new TrackGroup("group", new Format.Builder()
        .setId(id).setSampleMimeType(sample).setContainerMimeType(container).setCodecs(codecs).build()), 0);
  }

  @Test public void actualTrackIdentity() {
    MediaItem item = media();
    assertEquals("7", LibassPlaybackSession.trackKey(item,
        choice("7", MimeTypes.TEXT_SSA, MimeTypes.VIDEO_MATROSKA, null)));
    assertEquals("7", LibassPlaybackSession.trackKey(item,
        choice("7", MimeTypes.APPLICATION_MEDIA3_CUES, MimeTypes.VIDEO_MATROSKA, MimeTypes.TEXT_SSA)));
    assertEquals("external:external:fixed", LibassPlaybackSession.trackKey(item,
        choice("external:fixed", MimeTypes.APPLICATION_MEDIA3_CUES, null, MimeTypes.TEXT_SSA)));
    assertNull(LibassPlaybackSession.trackKey(item, choice("external:wrong", MimeTypes.TEXT_SSA, null, null)));
    assertNull(LibassPlaybackSession.trackKey(item, choice("07", MimeTypes.TEXT_SSA, MimeTypes.VIDEO_MATROSKA, null)));
    assertNull(LibassPlaybackSession.trackKey(item, choice("7", MimeTypes.TEXT_VTT, MimeTypes.VIDEO_MATROSKA, null)));
  }

  @Test public void activatedSelectionBelongsToExactGeneration() throws Exception {
    Context context = RuntimeEnvironment.getApplication();
    DecodeTrackSelector delegate = new DecodeTrackSelector(context);
    SecondaryTextTrackSelector selector = new SecondaryTextTrackSelector(delegate);
    selector.init(parameters -> {}, DefaultBandwidthMeter.getSingletonInstance(context));
    try {
      MediaItem a = media(), b = media();
      TrackGroup group = new TrackGroup("a", new Format.Builder().setId("a")
          .setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES).build());
      TrackSelectionOverride override = new TrackSelectionOverride(group, 0);
      delegate.setParameters(delegate.buildUponParameters().setOverrideForType(override));
      RendererCapabilities[] caps = {new TextRenderer(cues -> {}, Looper.getMainLooper()).getCapabilities()};
      SinglePeriodTimeline timeline = new SinglePeriodTimeline(10_000_000, true, false, false, null, a);
      TrackSelectorResult result = selector.selectTracks(caps, new TrackGroupArray(group),
          new MediaPeriodId(timeline.getUidOfPeriod(0)), timeline);
      selector.onSelectionActivated(result.info);
      assertEquals(override, selector.getSubtitleSelectionStateForMediaItem(a).primarySelection);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(b));
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(null));
    } finally { selector.release(); }
  }
}
