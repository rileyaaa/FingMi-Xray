/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.trackselection;

import static org.junit.Assert.*;

import android.content.Context;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.SinglePeriodTimeline;
import androidx.media3.exoplayer.source.TrackGroupArray;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.text.TextRenderer;
import androidx.media3.exoplayer.upstream.DefaultBandwidthMeter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

/** Real fixed DecodeTrackSelector + real TextRenderer capabilities; no mocked Media3 classes. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class SecondaryTextTrackSelectorTest {
  private SecondaryTextTrackSelector selector;
  private DecodeTrackSelector delegate;
  private SecondaryTextOutput output;
  private RendererCapabilities[] renderers;
  private TrackGroup a, b, c;
  private MediaItem item, next;
  private TrackGroupArray groups;

  @Before public void setup() {
    Context context = RuntimeEnvironment.getApplication();
    delegate = new DecodeTrackSelector(context);
    output = new SecondaryTextOutput();
    selector = (SecondaryTextTrackSelector) new SecondaryTextTrackSelector.Factory(
        ignored -> delegate).createTrackSelector(context);
    renderers = new RendererCapabilities[]{
        new TextRenderer(cues -> {}, Looper.getMainLooper()).getCapabilities(),
        new TextRenderer(output, Looper.getMainLooper()).getCapabilities()
    };
    a = group("a", "eng");
    b = group("b", "zho");
    c = group("c", "jpn");
    groups = new TrackGroupArray(a, b, c);
    item = media();
    next = media(); // same URI and metadata values; new request metadata identity.
    delegate.setParameters(delegate.buildUponParameters().setOverrideForType(choice(a)));
    selector.init(parameters -> {}, DefaultBandwidthMeter.getSingletonInstance(context));
  }

  @After public void release() {
    selector.release();
  }

  private static TrackGroup group(String id, String language) {
    return new TrackGroup(id, new Format.Builder().setId(id).setLanguage(language)
        .setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
        .setCueReplacementBehavior(Format.CUE_REPLACEMENT_BEHAVIOR_REPLACE).build());
  }

  private static MediaItem media() {
    return new MediaItem.Builder().setMediaId("same-id").setUri("https://example.invalid/same.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build();
  }

  private static TrackSelectionOverride choice(TrackGroup group) {
    return new TrackSelectionOverride(group, 0);
  }

  private TrackSelectorResult choose(MediaItem media, RendererCapabilities[] capabilities) throws Exception {
    SinglePeriodTimeline timeline = new SinglePeriodTimeline(10_000_000, true, false, false, null, media);
    return selector.selectTracks(capabilities, groups, new MediaPeriodId(timeline.getUidOfPeriod(0)), timeline);
  }

  private TrackSelectorResult activate(MediaItem media) throws Exception {
    TrackSelectorResult result = choose(media, renderers);
    selector.onSelectionActivated(result.info);
    return result;
  }

  private static boolean selected(Tracks tracks, TrackGroup group) {
    for (Tracks.Group candidate : tracks.getGroups())
      if (candidate.getMediaTrackGroup().equals(group)) return candidate.isTrackSelected(0);
    throw new AssertionError("track group missing");
  }

  @Test public void manualAndActualActivation() throws Exception {
    assertNull(selector.getSubtitleSelectionState().primarySelection);
    selector.setSecondaryTextTrackSelectionOverride(item, choice(c));
    TrackSelectorResult pending = choose(item, renderers);
    assertEquals(SubtitleSelectionState.EMPTY, selector.getSubtitleSelectionState());
    assertEquals(a, pending.selections[0].getTrackGroup());
    assertEquals(c, pending.selections[1].getTrackGroup());
    assertTrue(selected(pending.tracks, a));
    assertFalse(selected(pending.tracks, b));
    assertTrue(selected(pending.tracks, c));
    selector.onSelectionActivated(pending.info);
    SubtitleSelectionState state = selector.getSubtitleSelectionState();
    assertEquals(choice(a), state.primarySelection);
    assertEquals(choice(c), state.activeSecondarySelection);
    assertEquals(choice(c), state.requestedSecondarySelection);
    assertEquals(java.util.Arrays.asList(choice(b), choice(c)), state.secondaryCandidates);
    assertEquals(state, new SubtitleSelectionState(choice(a), choice(c), choice(c),
        java.util.Arrays.asList(choice(b), choice(c)), false));
  }

  @Test public void autoAndInvalidRequestDoNotDuplicatePrimary() throws Exception {
    selector.setSecondaryTextTrackAutoSelectionEnabled(true);
    assertEquals(b, activate(item).selections[1].getTrackGroup());
    selector.setSecondaryTextTrackSelectionOverride(item, choice(a));
    assertNull(activate(item).selections[1]);
    selector.setSecondaryTextTrackSelectionOverride(item, null);
    assertEquals(b, activate(item).selections[1].getTrackGroup());
  }

  @Test public void mediaGenerationAndPreloadSelectionDoNotActivate() throws Exception {
    selector.setSecondaryTextTrackSelectionOverride(item, choice(c));
    activate(item);
    TrackSelectorResult future = choose(next, renderers);
    assertNull(future.selections[1]);
    assertEquals(choice(c), selector.getSubtitleSelectionState().activeSecondarySelection);
    selector.onSelectionActivated(future.info);
    assertNull(selector.getSubtitleSelectionState().requestedSecondarySelection);
    assertNull(selector.getSubtitleSelectionState().activeSecondarySelection);
  }

  @Test public void primaryClearPromotesActualSecondaryOnlyForSameMedia() throws Exception {
    selector.setSecondaryTextTrackSelectionOverride(item, choice(b));
    activate(item);
    selector.setParameters(delegate.buildUponParameters()
        .setOverrideForType(new TrackSelectionOverride(a, Collections.emptyList())).build());
    selector.onParametersActivated(selector.getParameters());
    TrackSelectorResult promoted = activate(item);
    assertEquals(b, promoted.selections[0].getTrackGroup());
    assertNull(promoted.selections[1]);
    assertTrue(selector.getSubtitleSelectionState().secondaryPromotedToPrimary);
    assertEquals(b, activate(item).selections[0].getTrackGroup());
    assertNull(activate(next).selections[0]);
    assertFalse(selector.getSubtitleSelectionState().secondaryPromotedToPrimary);
  }

  @Test public void disabledAndMissingRendererRespectOriginalDelegate() throws Exception {
    selector.setSecondaryTextTrackAutoSelectionEnabled(true);
    TrackSelectorResult only = choose(item, new RendererCapabilities[]{renderers[0]});
    assertEquals(a, only.selections[0].getTrackGroup());
    assertEquals(1, only.length);
    selector.setParameters(delegate.buildUponParameters().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build());
    selector.onParametersActivated(selector.getParameters());
    TrackSelectorResult disabled = activate(item);
    assertNull(disabled.selections[0]);
    assertNull(disabled.selections[1]);
  }

  @Test public void realSecondaryOutputAndDetach() {
    List<CueGroup> delivered = new ArrayList<>();
    SecondaryTextOutput.Listener listener = delivered::add;
    output.addListener(listener);
    CueGroup cues = new CueGroup(Collections.singletonList(new Cue.Builder().setText("secondary").build()), 10);
    output.onCues(cues);
    assertSame(cues, output.getCurrentCues());
    assertEquals(2, delivered.size());
    assertSame(cues, delivered.get(1));
    output.removeListener(listener);
    output.clear();
    assertSame(CueGroup.EMPTY_TIME_ZERO, output.getCurrentCues());
    assertEquals(2, delivered.size());
  }
}
