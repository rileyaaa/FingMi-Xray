/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import static org.junit.Assert.*;

import android.content.Context;
import android.net.Uri;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Timeline;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.SinglePeriodTimeline;
import androidx.media3.exoplayer.source.TrackGroupArray;
import androidx.media3.exoplayer.source.BundledExtractorsAdapter;
import androidx.media3.exoplayer.source.LibassMergeFixture;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.text.SubtitleParser;
import androidx.media3.exoplayer.text.TextRenderer;
import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;
import androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector;
import androidx.media3.exoplayer.trackselection.TrackSelectorResult;
import androidx.media3.exoplayer.upstream.DefaultBandwidthMeter;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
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

  @Test public void actualMergedFormatsUseExactChildGroups() {
    TrackGroup raw = group("7", MimeTypes.TEXT_SSA, MimeTypes.VIDEO_MATROSKA);
    TrackGroup ext = group("external:fixed", MimeTypes.TEXT_SSA, null);
    TrackGroup ordinary = group("9", MimeTypes.TEXT_VTT, MimeTypes.VIDEO_MATROSKA);
    BundledExtractorsAdapter a = new BundledExtractorsAdapter(new DefaultExtractorsFactory());
    BundledExtractorsAdapter b = new BundledExtractorsAdapter(new DefaultExtractorsFactory());
    try (LibassTrackRegistry.Period one = LibassTrackRegistry.register(new TrackGroupArray(raw, ordinary), a);
         LibassTrackRegistry.Period two = LibassTrackRegistry.register(new TrackGroupArray(ext), b)) {
      assertNotNull(one); assertNotNull(two);
      TrackGroupArray merged = LibassMergeFixture.merge(new TrackGroupArray(raw, ordinary),
          new TrackGroupArray(ext), 1000123, -500123);
      assertEquals("0:7", merged.get(0).getFormat(0).id);
      assertEquals("1:external:fixed", merged.get(2).getFormat(0).id);
      LibassRouteIndex.Route<BundledExtractorsAdapter> primary = LibassTrackRegistry.route(merged.get(0));
      LibassRouteIndex.Route<BundledExtractorsAdapter> external = LibassTrackRegistry.route(merged.get(2));
      assertNotNull(primary); assertNotNull(external);
      assertEquals("7", primary.rawId); assertTrue(primary.embedded);
      assertEquals("external:fixed", external.rawId); assertFalse(external.embedded);
      assertEquals(1000123, primary.childOffsetUs); assertEquals(-500123, external.childOffsetUs);
      assertSame(a, primary.use(x -> x)); assertSame(b, external.use(x -> x));
      assertNull(LibassTrackRegistry.route(merged.get(1)));
      TrackGroup equal = new TrackGroup(merged.get(0).id, merged.get(0).getFormat(0));
      assertEquals(merged.get(0), equal); assertNull(LibassTrackRegistry.route(equal));
      one.close();
      assertNull(primary.use(x -> x)); assertNull(LibassTrackRegistry.route(merged.get(0)));
      assertSame(b, external.use(x -> x));
    }
  }

  private static TrackGroup group(String id, String mime, String container) {
    return new TrackGroup(id, new Format.Builder().setId(id).setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
        .setCodecs(mime).setContainerMimeType(container).build());
  }

  @Test public void selectedExtractorInstancesOwnIndependentNativeStates() throws Exception {
    try (LibassPlaybackSession session = owner()) {
      LibassPlaybackSession.MediaComponents first = source(session, media()), second = source(session, media());
      LibassNativeExtractor a = findNative(first.extractorsFactory.createExtractors());
      LibassNativeExtractor b = findNative(second.extractorsFactory.createExtractors());
      BundledExtractorsAdapter one = new BundledExtractorsAdapter(() -> new Extractor[] {a});
      BundledExtractorsAdapter two = new BundledExtractorsAdapter(() -> new Extractor[] {b});
      Uri uri = Uri.parse("https://example.invalid/same.mkv");
      try {
        one.init((data, offset, length) -> -1, uri, Collections.emptyMap(), 0, 0, ExtractorOutput.PLACEHOLDER);
        two.init((data, offset, length) -> -1, uri, Collections.emptyMap(), 0, 0, ExtractorOutput.PLACEHOLDER);
        assertSame(a, one.getNativeAssExtractor()); assertSame(b, two.getNativeAssExtractor());
        assertNotSame(a.state, b.state); assertTrue(a.isOpen()); assertTrue(b.isOpen());
        one.release();
        assertNull(one.getNativeAssExtractor()); assertFalse(a.isOpen()); assertTrue(b.isOpen());
        session.close(); assertFalse(b.isOpen());
      } finally { one.release(); two.release(); }
    }
  }

  private static LibassNativeExtractor findNative(Extractor[] extractors) {
    for (Extractor e : extractors) if (e instanceof LibassNativeExtractor) return (LibassNativeExtractor) e;
    throw new AssertionError("configured Matroska wrapper absent");
  }

  @Test public void ordinaryAndDisabledParserPathsArePreserved() {
    DefaultExtractorsFactory extractors = new DefaultExtractorsFactory();
    DefaultSubtitleParserFactory parser = new DefaultSubtitleParserFactory();
    try (LibassPlaybackSession disabled = new LibassPlaybackSession(new LibassConfiguration.Builder().build(), false)) {
      LibassPlaybackSession.MediaComponents result = disabled.createMediaComponents(media(), extractors, parser);
      assertSame(extractors, result.extractorsFactory); assertSame(parser, result.subtitleParserFactory);
    }
    try (LibassPlaybackSession enabled = owner()) {
      LibassPlaybackSession.MediaComponents result = enabled.createMediaComponents(media(), extractors, parser);
      Format ordinary = new Format.Builder().setId("other").setSampleMimeType(MimeTypes.APPLICATION_SUBRIP).build();
      SubtitleParser ordinaryParser = result.subtitleParserFactory.create(ordinary);
      assertEquals(parser.create(ordinary).getClass(), ordinaryParser.getClass());
      assertFalse(LibassNativeExtractor.createSubtitleExtractor(ordinaryParser, null, ordinary.sampleMimeType) instanceof LibassNativeExtractor);
      Format external = new Format.Builder().setId("external:fixed").setSampleMimeType(MimeTypes.TEXT_SSA).build();
      SubtitleParser externalParser = result.subtitleParserFactory.create(external);
      assertTrue(externalParser instanceof LibassSessionParserFactory.ExternalAssParser);
      assertTrue(LibassNativeExtractor.createSubtitleExtractor(externalParser, null, external.sampleMimeType) instanceof LibassNativeExtractor);
      assertFalse(result.subtitleParserFactory.create(external.buildUpon().setId("1:external:fixed").build()) instanceof LibassSessionParserFactory.ExternalAssParser);
    }
  }

  @Test public void activatedSelectionBelongsToExactGeneration() throws Exception {
    Context context = RuntimeEnvironment.getApplication();
    DecodeTrackSelector delegate = new DecodeTrackSelector(context);
    SecondaryTextTrackSelector selector = new SecondaryTextTrackSelector(delegate);
    List<TrackSelectionParameters> invalidations = new ArrayList<>();
    selector.init(invalidations::add, DefaultBandwidthMeter.getSingletonInstance(context));
    try {
      MediaItem a = media(), b = media();
      assertEquals(a, b);
      assertNotSame(a.requestMetadata, b.requestMetadata);
      TrackGroup group = new TrackGroup("a", new Format.Builder().setId("a")
          .setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES).build());
      TrackSelectionOverride override = new TrackSelectionOverride(group, 0);
      RendererCapabilities[] caps = {new TextRenderer(cues -> {}, Looper.getMainLooper()).getCapabilities()};
      assertEquals(C.FORMAT_HANDLED,
          RendererCapabilities.getFormatSupport(caps[0].supportsFormat(group.getFormat(0))));
      SinglePeriodTimeline timeline = new SinglePeriodTimeline(10_000_000, true, false, false, null, a);
      assertSame(a, timeline.getWindow(0, new Timeline.Window()).mediaItem);
      MediaPeriodId period = new MediaPeriodId(timeline.getUidOfPeriod(0));
      TrackGroupArray groups = new TrackGroupArray(group);
      TrackSelectionParameters parameters = delegate.buildUponParameters()
          .setOverrideForType(override).build();
      assertTrue(invalidations.isEmpty());
      selector.setParameters(parameters);
      assertEquals(parameters, selector.getParameters());
      assertEquals(1, invalidations.size());
      assertEquals(parameters, invalidations.get(0));

      // Application parameters are not playback parameters. Reproduce the
      // former fixture's omitted MSG_TRACK_SELECTION_INVALIDATED dispatch.
      TrackSelectorResult notActivated = selector.selectTracks(caps, groups, period, timeline);
      assertNull(notActivated.selections[0]);
      selector.onSelectionActivated(notActivated.info);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(a));

      // The real ExoPlayerImplInternal handler activates the notification
      // payload before reselecting. Do not bypass the real delegate result.
      selector.onParametersActivated(invalidations.get(0));
      TrackSelectorResult result = selector.selectTracks(caps, groups, period, timeline);
      assertNotNull(result.selections[0]);
      assertEquals(group, result.selections[0].getTrackGroup());
      assertEquals(0, result.selections[0].getSelectedIndexInTrackGroup());
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(a));
      selector.onSelectionActivated(result.info);
      assertEquals(override, selector.getSubtitleSelectionStateForMediaItem(a).primarySelection);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(b));
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(null));

      SinglePeriodTimeline next = new SinglePeriodTimeline(10_000_000, true, false, false, null, b);
      assertSame(b, next.getWindow(0, new Timeline.Window()).mediaItem);
      TrackSelectorResult future = selector.selectTracks(caps, groups,
          new MediaPeriodId(next.getUidOfPeriod(0)), next);
      assertNotNull(future.selections[0]);
      assertEquals(group, future.selections[0].getTrackGroup());
      assertEquals(0, future.selections[0].getSelectedIndexInTrackGroup());
      // Merely selecting a preload must not publish its state.
      assertEquals(override, selector.getSubtitleSelectionStateForMediaItem(a).primarySelection);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(b));
      selector.onSelectionActivated(future.info);
      assertEquals(override, selector.getSubtitleSelectionStateForMediaItem(b).primarySelection);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(a));
      // Even if an older activation arrives, its state is not the new
      // generation's state. Do not weaken this to equality of media values.
      selector.onSelectionActivated(result.info);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(b));
      selector.onSelectionActivated(future.info);
      assertEquals(override, selector.getSubtitleSelectionStateForMediaItem(b).primarySelection);
      selector.onSelectionActivated(null);
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(a));
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(b));
      assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionStateForMediaItem(null));
    } finally { selector.release(); }
  }
}
