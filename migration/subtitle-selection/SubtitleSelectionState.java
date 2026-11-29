/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common.text;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.util.UnstableApi;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/** The actually activated primary and secondary text selections and the available secondary choices. */
@UnstableApi
public final class SubtitleSelectionState {
  public static final SubtitleSelectionState EMPTY =
      new SubtitleSelectionState(null, null, null, Collections.emptyList(), false);

  @Nullable public final TrackSelectionOverride primarySelection;
  @Nullable public final TrackSelectionOverride activeSecondarySelection;
  @Nullable public final TrackSelectionOverride requestedSecondarySelection;
  public final List<TrackSelectionOverride> secondaryCandidates;
  public final boolean secondaryPromotedToPrimary;

  public SubtitleSelectionState(@Nullable TrackSelectionOverride primarySelection,
      @Nullable TrackSelectionOverride activeSecondarySelection,
      @Nullable TrackSelectionOverride requestedSecondarySelection,
      List<TrackSelectionOverride> secondaryCandidates, boolean secondaryPromotedToPrimary) {
    checkSingle(primarySelection);
    checkSingle(activeSecondarySelection);
    checkSingle(requestedSecondarySelection);
    ArrayList<TrackSelectionOverride> candidates = new ArrayList<>(secondaryCandidates.size());
    for (TrackSelectionOverride choice : secondaryCandidates) {
      if (choice == null) throw new NullPointerException("secondary candidate");
      checkSingle(choice);
      if (choice.equals(primarySelection) || candidates.contains(choice))
        throw new IllegalArgumentException("Duplicate/primary secondary candidate");
      candidates.add(choice);
    }
    if (activeSecondarySelection != null && !candidates.contains(activeSecondarySelection))
      throw new IllegalArgumentException("Active secondary must be an eligible candidate");
    if (requestedSecondarySelection != null && !candidates.contains(requestedSecondarySelection))
      throw new IllegalArgumentException("Requested secondary must be an eligible candidate");
    if (secondaryPromotedToPrimary && (primarySelection == null || activeSecondarySelection != null
        || requestedSecondarySelection != null))
      throw new IllegalArgumentException("Invalid promoted primary state");
    this.primarySelection = primarySelection;
    this.activeSecondarySelection = activeSecondarySelection;
    this.requestedSecondarySelection = requestedSecondarySelection;
    this.secondaryCandidates = Collections.unmodifiableList(candidates);
    this.secondaryPromotedToPrimary = secondaryPromotedToPrimary;
  }

  private static void checkSingle(@Nullable TrackSelectionOverride selection) {
    if (selection != null && (selection.getType() != C.TRACK_TYPE_TEXT
        || selection.trackIndices.size() != 1))
      throw new IllegalArgumentException("Expected one text track");
  }

  public boolean isPrimary(@Nullable TrackSelectionOverride selection) {
    return selection != null && selection.equals(primarySelection);
  }

  public boolean isActiveSecondary(@Nullable TrackSelectionOverride selection) {
    return selection != null && selection.equals(activeSecondarySelection);
  }

  @Override public boolean equals(@Nullable Object other) {
    if (this == other) return true;
    if (!(other instanceof SubtitleSelectionState)) return false;
    SubtitleSelectionState state = (SubtitleSelectionState) other;
    return secondaryPromotedToPrimary == state.secondaryPromotedToPrimary
        && Objects.equals(primarySelection, state.primarySelection)
        && Objects.equals(activeSecondarySelection, state.activeSecondarySelection)
        && Objects.equals(requestedSecondarySelection, state.requestedSecondarySelection)
        && secondaryCandidates.equals(state.secondaryCandidates);
  }

  @Override public int hashCode() {
    return Objects.hash(primarySelection, activeSecondarySelection,
        requestedSecondarySelection, secondaryCandidates, secondaryPromotedToPrimary);
  }
}
