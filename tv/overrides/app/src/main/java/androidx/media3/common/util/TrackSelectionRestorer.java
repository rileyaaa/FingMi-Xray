package androidx.media3.common.util;

import androidx.media3.common.C;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;

import java.util.List;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.Predicate;
import java.util.Collections;

/**
 * Restore the preferences PlayerManager read for this item. Batch primary
 * overrides, and let the engine own secondary output. Never register a second
 * player listener: the TV manager already forwards track updates.
 */
public final class TrackSelectionRestorer {
    public record Selection(int type, boolean secondary, boolean selected,
                            Function<Tracks,TrackSelectionOverride> resolve) { }

    private TrackRestoreQueue<Selection> pending;
    private TrackSelectionOverride pendingMain, pendingAudio;

    public void clear() {
        pending = null;
        pendingMain = null;
        pendingAudio = null;
    }

    public void cancel(int type, boolean secondary) {
        if (pending == null) return;
        pending.cancel(type, secondary);
        if (!secondary && type == C.TRACK_TYPE_TEXT) pendingMain = null;
        if (!secondary && type == C.TRACK_TYPE_AUDIO) pendingAudio = null;
        if (pending.isEmpty()) clear();
    }

    public static TrackSelectionOverride resolvePrimaryOverride(Tracks tracks, int type,
            boolean selected, TrackSelectionOverride match) {
        if (selected) return match != null && match.getType() == type ? match : null;
        for (var group : tracks.getGroups())
            if (group.getType() == type) return new TrackSelectionOverride(group.getMediaTrackGroup(), Collections.emptyList());
        return null;
    }

    public void restore(Player player, List<Selection> saved, Consumer<TrackSelectionOverride> secondary) {
        restore(player, saved, secondary, ignored -> true);
    }

    public void restore(Player player, List<Selection> saved, Consumer<TrackSelectionOverride> secondary,
                        Predicate<TrackSelectionOverride> accepted) {
        clear();
        var item = player.getCurrentMediaItem();
        if (item == null || saved.isEmpty()) return;
        pending = new TrackRestoreQueue<>(player, item);
        for (var choice : saved) {
            if (choice.secondary() && choice.type() != C.TRACK_TYPE_TEXT) continue;
            pending.put(choice.type(), choice.secondary(), choice);
        }
        onTracksChanged(player, player.getCurrentTracks(), secondary, accepted);
    }

    private static boolean selected(Tracks tracks, TrackSelectionOverride match) {
        if (match == null || match.trackIndices.isEmpty()) return true;
        for (var group : tracks.getGroups())
            if (group.getMediaTrackGroup().equals(match.mediaTrackGroup))
                return group.isTrackSelected(match.trackIndices.get(0));
        return false;
    }

    public void onTracksChanged(Player player, Tracks tracks, Consumer<TrackSelectionOverride> secondary) {
        onTracksChanged(player, tracks, secondary, ignored -> true);
    }

    public void onTracksChanged(Player player, Tracks tracks, Consumer<TrackSelectionOverride> secondary,
                                Predicate<TrackSelectionOverride> accepted) {
        var queue = pending;
        if (queue == null || !queue.owns(player, player.getCurrentMediaItem()) || tracks.isEmpty() ||
                !player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS) ||
                !tracks.equals(player.getCurrentTracks())) return;
        var params = player.getTrackSelectionParameters();
        var builder = params.buildUpon();
        boolean mainWaiting = false;
        Selection second = null;
        for (var choice : queue.snapshot()) {
            if (choice.secondary()) {
                second = choice;
                continue;
            }
            var pick = choice.resolve().apply(tracks);
            if (pick == null || pick.getType() != choice.type()) {
                if (choice.type() == C.TRACK_TYPE_TEXT) mainWaiting = true;
                continue;
            }
            builder.setOverrideForType(pick);
            builder.setTrackTypeDisabled(choice.type(), pick.trackIndices.isEmpty());
            if (choice.type() == C.TRACK_TYPE_TEXT) pendingMain = pick;
            if (choice.type() == C.TRACK_TYPE_AUDIO) pendingAudio = pick;
            queue.cancel(choice.type(), false);
        }
        var next = builder.build();
        if (!params.equals(next)) {
            if (pending != queue || !queue.owns(player, player.getCurrentMediaItem())) return;
            // This callback may synchronously consume a secondary, clear the queue
            // or even start a new episode. Never apply this frame's old selection.
            player.setTrackSelectionParameters(next);
            if (pending != queue || !queue.owns(player, player.getCurrentMediaItem())) return;
            if (queue.isEmpty()) { clear(); return; }
            var latest = player.getCurrentTracks();
            if (!latest.equals(tracks)) { onTracksChanged(player, latest, secondary, accepted); return; }
        }
        if (queue.isEmpty()) { clear(); return; }
        if (second == null || mainWaiting || !selected(tracks, pendingMain) || !selected(tracks, pendingAudio) ||
                !queue.snapshot().contains(second)) return;
        var value = second.selected() ? second.resolve().apply(tracks) : null;
        if (second.selected() && (value == null || value.getType() != C.TRACK_TYPE_TEXT ||
                value.trackIndices.isEmpty())) return;
        if (pending != queue || !queue.owns(player, player.getCurrentMediaItem())) return;
        if (value != null && value.equals(pendingMain)) value = null;
        // Remove before invoking a possibly reentrant engine callback. Put back only if
        // this exact playback still owns the queue and the engine rejected the request.
        queue.cancel(second.type(), true);
        secondary.accept(value);
        if (pending != queue || !queue.owns(player, player.getCurrentMediaItem())) return;
        if (!accepted.test(value)) queue.put(second.type(), true, second);
        if (queue.isEmpty()) clear();
    }
}
