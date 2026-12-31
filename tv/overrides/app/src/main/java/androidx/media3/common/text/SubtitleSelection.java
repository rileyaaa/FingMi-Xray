package androidx.media3.common.text;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.util.TrackSelectionUtil;
import java.util.Objects;
import java.util.function.Consumer;

/** Atomic primary/secondary intent, preserving the surviving secondary when primary is switched off. */
public final class SubtitleSelection {
    private SubtitleSelection() {}
    public static final class PrimaryResult {
        public final boolean applied;
        public final TrackSelectionOverride promotedSelection;
        public PrimaryResult(boolean applied, TrackSelectionOverride promotion) {
            this.applied = applied; promotedSelection = applied ? promotion : null;
        }
    }
    public static PrimaryResult applyPrimary(Player player, SubtitleSelectionState state,
            TrackSelectionOverride requested, Consumer<TrackSelectionOverride> secondary) {
        if (requested == null || requested.getType() != C.TRACK_TYPE_TEXT ||
                !player.isCommandAvailable(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS) ||
                !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return new PrimaryResult(false,null);
        MediaItem item = player.getCurrentMediaItem();
        int index = player.getCurrentMediaItemIndex();
        if (item == null) return new PrimaryResult(false,null);
        TrackSelectionOverride promotion = null;
        TrackSelectionOverride next = requested;
        if (state.activeSecondarySelection != null &&
                (requested.trackIndices.isEmpty() || requested.equals(state.activeSecondarySelection))) {
            promotion = state.activeSecondarySelection;
            next = promotion;
            secondary.accept(null);
        }
        if (player.getCurrentMediaItem() != item || player.getCurrentMediaItemIndex() != index)
            return new PrimaryResult(false,null);
        boolean applied = TrackSelectionUtil.setTrackSelectionOverride(player,next);
        return new PrimaryResult(applied && player.getCurrentMediaItem() == item && player.getCurrentMediaItemIndex() == index,promotion);
    }
}
