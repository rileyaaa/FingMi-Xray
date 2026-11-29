/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common.util;

import static org.junit.Assert.*;

import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Actual Media3 track/override types and SimpleBasePlayer command boundary.
 * Synthetic track metadata, no native decoder or playback claim. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
@LooperMode(LooperMode.Mode.PAUSED)
public final class HostTrackSelectionTest {
  private static final int AUDIO = C.TRACK_TYPE_AUDIO;
  private static final int VIDEO = C.TRACK_TYPE_VIDEO;

  private static Format audio(String id) {
    return new Format.Builder().setId(id).setSampleMimeType(MimeTypes.AUDIO_AAC).build();
  }

  private static final TrackGroup FIRST = new TrackGroup("audio1", audio("2"), audio("4"));
  private static final TrackGroup SECOND = new TrackGroup("audio2", audio("3"), audio("bad"));
  private static final TrackGroup PICTURE = new TrackGroup("video",
      new Format.Builder().setId("2").setSampleMimeType(MimeTypes.VIDEO_H264).build());
  private static final TrackSelectionOverride VIDEO_OVERRIDE = new TrackSelectionOverride(PICTURE, 0);
  private static final TrackSelectionParameters PARAMS = new TrackSelectionParameters.Builder()
      .setPreferredAudioLanguage("jpn").setMaxVideoBitrate(123456)
      .setOverrideForType(VIDEO_OVERRIDE).build();

  private static Tracks.Group group(TrackGroup group, int[] support, boolean[] selected) {
    return new Tracks.Group(group, false, support, selected);
  }

  private static Tracks tracks(boolean ambiguous) {
    List<Tracks.Group> groups = new java.util.ArrayList<>(Arrays.asList(
        group(FIRST, new int[]{C.FORMAT_HANDLED, C.FORMAT_HANDLED}, new boolean[]{true, false}),
        group(SECOND, new int[]{C.FORMAT_HANDLED, C.FORMAT_EXCEEDS_CAPABILITIES}, new boolean[]{false, false}),
        group(PICTURE, new int[]{C.FORMAT_HANDLED}, new boolean[]{true})));
    if (ambiguous) groups.add(group(new TrackGroup("ambiguous", audio("4")),
        new int[]{C.FORMAT_HANDLED}, new boolean[]{false}));
    return new Tracks(groups);
  }

  private static final class Boundary extends SimpleBasePlayer {
    State state;
    int writes;
    Boundary(Tracks tracks, boolean canRead, boolean canWrite) {
      super(Looper.getMainLooper());
      Player.Commands.Builder commands = new Player.Commands.Builder();
      if (canRead) commands.add(Player.COMMAND_GET_TRACKS);
      if (canWrite) commands.add(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS);
      state = new State.Builder().setAvailableCommands(commands.build())
          .setTrackSelectionParameters(PARAMS).setPlaylist(Collections.singletonList(
              new MediaItemData.Builder("uid").setMediaItem(MediaItem.fromUri("https://example.invalid/media"))
                  .setTracks(tracks).build())).setCurrentMediaItemIndex(0).build();
    }
    @Override protected State getState() { return state; }
    @Override protected ListenableFuture<?> handleSetTrackSelectionParameters(TrackSelectionParameters value) {
      writes++;
      state = state.buildUpon().setTrackSelectionParameters(value).build();
      return Futures.immediateVoidFuture();
    }
  }

  private static void chosen(Boundary player, TrackGroup group, int index) {
    TrackSelectionParameters params = player.getTrackSelectionParameters();
    assertFalse(params.disabledTrackTypes.contains(AUDIO));
    assertEquals(new TrackSelectionOverride(group, index), params.overrides.get(group));
    assertEquals(VIDEO_OVERRIDE, params.overrides.get(PICTURE));
    assertEquals(PARAMS.preferredAudioLanguages, params.preferredAudioLanguages);
    assertEquals(PARAMS.maxVideoBitrate, params.maxVideoBitrate);
  }

  @Test public void exactIdNotOrdinalAndIndependentType() {
    Boundary p = new Boundary(tracks(false), true, true);
    assertTrue(TrackSelectionUtil.selectTrack(p, AUDIO, "4"));
    chosen(p, FIRST, 1);
    assertFalse(TrackSelectionUtil.selectTrack(p, AUDIO, "1"));
    assertFalse(TrackSelectionUtil.selectTrack(p, AUDIO, "bad"));
    assertEquals(1, p.writes);
  }

  @Test public void explicitListRejectsInvalidAtomically() {
    Boundary p = new Boundary(tracks(false), true, true);
    for (List<String> ids : Arrays.asList(Arrays.asList("2", "4", "missing"),
        Arrays.asList("2", "2"), Arrays.asList("2", "bad"), Arrays.asList("2", "no"),
        Arrays.asList("2", "auto"))) {
      assertFalse(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, true, false));
    }
    Boundary q = new Boundary(tracks(true), true, true);
    assertFalse(TrackSelectionUtil.selectTrack(q, AUDIO, "4"));
    assertFalse(TrackSelectionUtil.cycleTrack(q, AUDIO, Arrays.asList("2", "4"), true, false));
    assertEquals(0, p.writes);
    assertEquals(0, q.writes);
  }

  @Test public void explicitListOrderAndImmediateRepeatedReverse() {
    Boundary p = new Boundary(tracks(false), true, true);
    List<String> ids = Arrays.asList("2", "3", "4");
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, true, false));
    chosen(p, SECOND, 0);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, true, false));
    chosen(p, FIRST, 1);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, false, false));
    chosen(p, SECOND, 0);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, false, false));
    chosen(p, FIRST, 0);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, ids, false, false));
    chosen(p, FIRST, 1);
  }

  @Test public void normalCycleIncludesOffBothDirections() {
    Boundary p = new Boundary(tracks(false), true, true);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, false, true));
    assertTrue(p.getTrackSelectionParameters().disabledTrackTypes.contains(AUDIO));
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, false, true));
    chosen(p, SECOND, 0);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, true, true));
    assertTrue(p.getTrackSelectionParameters().disabledTrackTypes.contains(AUDIO));
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, true, true));
    chosen(p, FIRST, 0);
    assertTrue(TrackSelectionUtil.cycleTrack(p, AUDIO, true, true));
    chosen(p, FIRST, 1);
  }

  @Test public void autoRestoresPolicyAndSelectionReenablesAudio() {
    Boundary p = new Boundary(tracks(false), true, true);
    assertTrue(TrackSelectionUtil.selectTrack(p, AUDIO, "4"));
    assertTrue(TrackSelectionUtil.setTrackTypeDisabled(p, AUDIO, true));
    assertTrue(TrackSelectionUtil.selectTrack(p, AUDIO, "3"));
    chosen(p, SECOND, 0);
    assertTrue(TrackSelectionUtil.setTrackTypeDisabled(p, AUDIO, true));
    assertTrue(TrackSelectionUtil.resetTrackSelection(p, AUDIO));
    assertEquals(PARAMS, p.getTrackSelectionParameters());
  }

  @Test public void unavailableCommandsOrNoPlayableTrackDoNotWrite() {
    Boundary p = new Boundary(tracks(false), false, true);
    Boundary q = new Boundary(tracks(false), true, false);
    Boundary empty = new Boundary(Tracks.EMPTY, true, true);
    assertFalse(TrackSelectionUtil.selectTrack(p, AUDIO, "2"));
    assertFalse(TrackSelectionUtil.cycleTrack(p, AUDIO, true, true));
    assertFalse(TrackSelectionUtil.selectTrack(q, AUDIO, "2"));
    assertFalse(TrackSelectionUtil.resetTrackSelection(q, AUDIO));
    assertFalse(TrackSelectionUtil.setTrackTypeDisabled(q, AUDIO, true));
    assertFalse(TrackSelectionUtil.cycleTrack(empty, AUDIO, true, true));
    assertEquals(0, p.writes);
    assertEquals(0, q.writes);
    assertEquals(0, empty.writes);
  }
}
