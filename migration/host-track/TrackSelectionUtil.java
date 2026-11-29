/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common.util;

import androidx.annotation.Nullable;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;

/** Player command selection using actual Format IDs, not list positions. */
@UnstableApi
public final class TrackSelectionUtil {
  private TrackSelectionUtil() {}

  public static boolean selectTrack(Player player, int type, String id) {
    if (!canReadAndWrite(player)) return false;
    TrackSelectionOverride target = findUnique(player.getCurrentTracks(), type, id);
    if (target == null) return false;
    apply(player, type, target);
    return true;
  }

  public static boolean setTrackTypeDisabled(Player player, int type, boolean disabled) {
    if (!player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS)) return false;
    player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
        .setTrackTypeDisabled(type, disabled).build());
    return true;
  }

  public static boolean resetTrackSelection(Player player, int type) {
    if (!player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS)) return false;
    player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
        .clearOverridesOfType(type).setTrackTypeDisabled(type, false).build());
    return true;
  }

  public static boolean cycleTrack(Player player, int type, boolean forward, boolean includeDisabled) {
    if (!canReadAndWrite(player)) return false;
    Tracks tracks = player.getCurrentTracks();
    List<TrackSelectionOverride> choices = new ArrayList<>();
    for (Tracks.Group group : tracks.getGroups()) {
      if (group.getType() != type) continue;
      for (int i = 0; i < group.length; i++) {
        if (group.isTrackSupported(i)) {
          TrackSelectionOverride candidate = new TrackSelectionOverride(group.getMediaTrackGroup(), i);
          if (!choices.contains(candidate)) choices.add(candidate);
        }
      }
    }
    return cycle(player, type, tracks, choices, forward, includeDisabled);
  }

  public static boolean cycleTrack(Player player, int type, List<String> ids,
      boolean forward, boolean includeDisabled) {
    if (!canReadAndWrite(player) || ids == null || ids.isEmpty()) return false;
    Tracks tracks = player.getCurrentTracks();
    List<TrackSelectionOverride> choices = new ArrayList<>();
    HashSet<String> unique = new HashSet<>();
    // Validate the whole list before changing the player.
    for (String id : ids) {
      if (!unique.add(id)) return false;
      TrackSelectionOverride target = findUnique(tracks, type, id);
      if (target == null || choices.contains(target)) return false;
      choices.add(target);
    }
    return cycle(player, type, tracks, choices, forward, includeDisabled);
  }

  private static boolean canReadAndWrite(Player player) {
    return player.isCommandAvailable(Player.COMMAND_GET_TRACKS)
        && player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS);
  }

  @Nullable private static TrackSelectionOverride findUnique(Tracks tracks, int type, String id) {
    if (id == null || id.isEmpty() || id.equals("no") || id.equals("auto")) return null;
    TrackSelectionOverride result = null;
    for (Tracks.Group group : tracks.getGroups()) {
      if (group.getType() != type) continue;
      for (int i = 0; i < group.length; i++) {
        if (!Objects.equals(id, group.getTrackFormat(i).id)) continue;
        if (result != null || !group.isTrackSupported(i)) return null;
        result = new TrackSelectionOverride(group.getMediaTrackGroup(), i);
      }
    }
    return result;
  }

  private static boolean cycle(Player player, int type, Tracks tracks,
      List<TrackSelectionOverride> choices, boolean forward, boolean includeDisabled) {
    if (choices.isEmpty()) return false;
    TrackSelectionParameters params = player.getTrackSelectionParameters();
    int current = -1;
    if (params.disabledTrackTypes.contains(type)) {
      if (includeDisabled) current = choices.size();
    } else {
      // Prefer an applicable explicit selection: a rapid repeat command must
      // not wait for the renderer's asynchronous selected-track update.
      boolean manual = false;
      for (TrackSelectionOverride override : params.overrides.values()) {
        if (override.getType() != type) continue;
        for (Tracks.Group group : tracks.getGroups()) {
          if (group.getMediaTrackGroup().equals(override.mediaTrackGroup)) {
            if (manual) return false; // Conflicting applicable overrides.
            manual = true;
            if (override.trackIndices.isEmpty() && includeDisabled) current = choices.size();
            else {
              for (int index : override.trackIndices) {
                int found = choices.indexOf(new TrackSelectionOverride(override.mediaTrackGroup, index));
                if (found >= 0 && (current < 0 || found < current)) current = found;
              }
            }
            break;
          }
        }
      }
      if (!manual) {
        outer: for (int i = 0; i < choices.size(); i++) {
          TrackSelectionOverride candidate = choices.get(i);
          for (Tracks.Group group : tracks.getGroups()) {
            if (group.getMediaTrackGroup().equals(candidate.mediaTrackGroup)
                && group.isTrackSelected(candidate.trackIndices.get(0))) {
              current = i;
              break outer;
            }
          }
        }
      }
    }
    int count = choices.size() + (includeDisabled ? 1 : 0);
    int next = current < 0 ? (forward ? 0 : choices.size() - 1)
        : (current + (forward ? 1 : count - 1)) % count;
    if (next == choices.size()) return setTrackTypeDisabled(player, type, true);
    apply(player, type, choices.get(next));
    return true;
  }

  private static void apply(Player player, int type, TrackSelectionOverride target) {
    player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
        .setOverrideForType(target).setTrackTypeDisabled(type, false).build());
  }
}
