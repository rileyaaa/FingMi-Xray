package androidx.media3.common.util;

import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import java.util.List;
import androidx.media3.common.C;
import androidx.media3.common.Tracks;

/** Public Media3 equivalent of the audio commands accepted by the TV command parser. */
public final class TrackSelectionUtil {
    private TrackSelectionUtil() { }

    private static TrackRing<TrackSelectionOverride> choices(Player player, int type) {
        var entries = new TrackRing<TrackSelectionOverride>();
        if (!player.isCommandAvailable(Player.COMMAND_GET_TRACKS)) return entries;
        for (var group : player.getCurrentTracks().getGroups()) {
            if (group.getType() != type) continue;
            for (int i = 0; i < group.length; i++) {
                boolean selected = group.isTrackSelected(i);
                var value = group.isTrackSupported(i) || selected
                        ? new TrackSelectionOverride(group.getMediaTrackGroup(), i) : null;
                entries.add(group.getTrackFormat(i).id, value, selected);
            }
        }
        return entries;
    }

    public static boolean selectTrack(Player player, int type, String id) {
        var track = choices(player, type).select(id);
        return track != null && apply(player, type, false, track);
    }

    public static boolean cycleTrack(Player player, int type, boolean forward, boolean disable) {
        return cycleTrack(player, type, null, forward, disable);
    }

    public static boolean cycleTrack(Player player, int type, List<String> ids, boolean forward, boolean disable) {
        var option = choices(player, type).cycle(ids, forward, disable);
        return !option.isEmpty() && apply(player, type, option.get(0) == null, option.get(0));
    }

    public static boolean resetTrackSelection(Player player, int type) {
        return apply(player, type, false, null);
    }

    public static boolean setTrackTypeDisabled(Player player, int type, boolean disabled) {
        return apply(player, type, disabled, null);
    }

    public static TrackSelectionOverride getFirstSelectedTrack(Tracks tracks, int type) {
        for (var group : tracks.getGroups()) {
            if (group.getType() != type) continue;
            for (int index = 0; index < group.length; index++)
                if (group.isTrackSelected(index)) return new TrackSelectionOverride(group.getMediaTrackGroup(), index);
        }
        return null;
    }

    public static boolean setTrackSelectionOverride(Player player, TrackSelectionOverride choice) {
        return choice != null && apply(player, choice.getType(), choice.trackIndices.isEmpty(), choice);
    }

    public static boolean resetTrackSelections(Player player) {
        if (!player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS)) return false;
        var builder = player.getTrackSelectionParameters().buildUpon().clearOverrides();
        for (int type : new int[] {C.TRACK_TYPE_AUDIO, C.TRACK_TYPE_VIDEO, C.TRACK_TYPE_TEXT})
            builder.setTrackTypeDisabled(type, false);
        player.setTrackSelectionParameters(builder.build());
        return true;
    }

    private static boolean apply(Player player, int type, boolean disabled, TrackSelectionOverride choice) {
        if (!player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS)) return false;
        var builder = player.getTrackSelectionParameters().buildUpon()
                .clearOverridesOfType(type).setTrackTypeDisabled(type, disabled);
        if (choice != null) builder.setOverrideForType(choice);
        player.setTrackSelectionParameters(builder.build());
        return true;
    }
}
