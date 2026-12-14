package androidx.media3.common.text;

import androidx.media3.common.C;
import androidx.media3.common.TrackSelectionOverride;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/** One immutable readback, not the UI's pending request. No hidden auto-selection here. */
public final class SubtitleSelectionState {
    public static final SubtitleSelectionState EMPTY =
            new SubtitleSelectionState(null, null, null, Collections.emptyList());

    public final TrackSelectionOverride primarySelection;
    public final TrackSelectionOverride requestedSecondarySelection;
    public final TrackSelectionOverride activeSecondarySelection;
    public final List<TrackSelectionOverride> secondaryCandidates;
    public final boolean secondaryPromotedToPrimary;

    public SubtitleSelectionState(TrackSelectionOverride primary, TrackSelectionOverride requested,
                                  TrackSelectionOverride active, List<TrackSelectionOverride> candidates) {
        if (primary != null) requireText(primary);
        if (requested != null) requireText(requested);
        if (active != null) requireText(active);
        if (active != null && active.equals(primary)) throw new IllegalArgumentException("Duplicate subtitle");
        primarySelection = primary;
        requestedSecondarySelection = requested;
        activeSecondarySelection = active;
        secondaryPromotedToPrimary = requested != null && requested.equals(primary) && active == null;
        var choices = new ArrayList<TrackSelectionOverride>();
        for (var candidate : candidates) {
            requireText(candidate);
            if (!candidate.equals(primary) && !choices.contains(candidate)) choices.add(candidate);
        }
        secondaryCandidates = Collections.unmodifiableList(choices);
    }

    private static void requireText(TrackSelectionOverride selection) {
        if (selection.getType() != C.TRACK_TYPE_TEXT || selection.trackIndices.size() != 1)
            throw new IllegalArgumentException("Expected one subtitle track");
    }

    public boolean isPrimary(TrackSelectionOverride selection) {
        return selection != null && selection.equals(primarySelection);
    }

    public boolean isActiveSecondary(TrackSelectionOverride selection) {
        return selection != null && selection.equals(activeSecondarySelection);
    }

    @Override public boolean equals(Object other) {
        return other instanceof SubtitleSelectionState state &&
                Objects.equals(primarySelection, state.primarySelection) &&
                Objects.equals(requestedSecondarySelection, state.requestedSecondarySelection) &&
                Objects.equals(activeSecondarySelection, state.activeSecondarySelection) &&
                secondaryCandidates.equals(state.secondaryCandidates);
    }

    @Override public int hashCode() {
        return Objects.hash(primarySelection, requestedSecondarySelection, activeSecondarySelection, secondaryCandidates);
    }
}
