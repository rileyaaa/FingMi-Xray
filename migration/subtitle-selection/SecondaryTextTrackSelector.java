/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.trackselection;

import android.content.Context;
import androidx.annotation.Nullable;
import androidx.media3.common.AudioAttributes;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Timeline;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlaybackException;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.RendererConfiguration;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.TrackGroupArray;
import androidx.media3.exoplayer.upstream.BandwidthMeter;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/**
 * Preserves the real Decode/DefaultTrackSelector result, adding a separate
 * fixed text selection for the second TextRenderer already created by TV.
 * The preloader and playback selector own separate instances. Requested
 * choices never cross a MediaItem/request-metadata generation.
 */
@UnstableApi
public final class SecondaryTextTrackSelector extends TrackSelector {
  private final TrackSelector delegate;
  private TrackSelectionParameters playbackParameters;
  private volatile Request request = new Request(false, null, null);
  @Nullable private volatile Activation active;

  public static final class Factory implements TrackSelector.Factory {
    private final TrackSelector.Factory delegateFactory;

    public Factory(TrackSelector.Factory delegateFactory) {
      this.delegateFactory = Objects.requireNonNull(delegateFactory);
    }

    @Override public TrackSelector createTrackSelector(Context context) {
      return new SecondaryTextTrackSelector(delegateFactory.createTrackSelector(context));
    }
  }

  public SecondaryTextTrackSelector(TrackSelector delegate) {
    this.delegate = Objects.requireNonNull(delegate);
    playbackParameters = delegate.getParameters();
    if (delegate instanceof SecondaryTextTrackSelector)
      throw new IllegalArgumentException("Secondary selector must not wrap itself");
  }

  @Override public void init(InvalidationListener listener, BandwidthMeter bandwidthMeter) {
    super.init(listener, bandwidthMeter);
    try {
      delegate.init(listener, bandwidthMeter);
      playbackParameters = delegate.getParameters();
    } catch (RuntimeException | Error error) {
      super.release();
      throw error;
    }
  }

  @Override public void release() {
    active = null;
    request = new Request(false, null, null);
    try {
      delegate.release();
    } finally {
      super.release();
    }
  }

  @Override public TrackSelectionParameters getParameters() {
    return delegate.getParameters();
  }

  @Override public void setParameters(TrackSelectionParameters parameters) {
    delegate.setParameters(parameters);
  }

  @Override public boolean isSetParametersSupported() {
    return delegate.isSetParametersSupported();
  }

  @Override public void onParametersActivated(@Nullable TrackSelectionParameters parameters) {
    delegate.onParametersActivated(parameters);
    if (parameters != null) {
      if (playbackParameters instanceof DefaultTrackSelector.Parameters
          && !(parameters instanceof DefaultTrackSelector.Parameters)) {
        playbackParameters = ((DefaultTrackSelector.Parameters) playbackParameters)
            .buildUpon().set(parameters).build();
      } else {
        playbackParameters = parameters;
      }
    }
  }

  @Override public void setAudioAttributes(AudioAttributes attributes) {
    delegate.setAudioAttributes(attributes);
  }

  @Override @Nullable public RendererCapabilities.Listener getRendererCapabilitiesListener() {
    return delegate.getRendererCapabilitiesListener();
  }

  public SubtitleSelectionState getSubtitleSelectionState() {
    Activation value = active;
    return value == null ? SubtitleSelectionState.EMPTY : value.state;
  }

  /** Called on the player's application thread, not from a preloader. */
  public void setSecondaryTextTrackAutoSelectionEnabled(boolean enabled) {
    Request old = request;
    if (old.automatic == enabled) return;
    request = new Request(enabled, old.mediaItem, old.selection);
    invalidate(null);
  }

  /** A manual selection is scoped to the exact current media generation. */
  public void setSecondaryTextTrackSelectionOverride(@Nullable MediaItem mediaItem,
      @Nullable TrackSelectionOverride selection) {
    if (selection != null && (mediaItem == null || selection.getType() != C.TRACK_TYPE_TEXT
        || selection.trackIndices.size() != 1))
      throw new IllegalArgumentException("Expected a single current-media text selection");
    Request old = request;
    if (Objects.equals(old.selection, selection)
        && (selection == null || sameMedia(old.mediaItem, mediaItem))) return;
    request = new Request(old.automatic, selection == null ? null : mediaItem, selection);
    invalidate(null);
  }

  @Override public void onSelectionActivated(@Nullable Object info) {
    if (info == null) {
      delegate.onSelectionActivated(null);
      active = null;
      return;
    }
    if (!(info instanceof Activation)) throw new IllegalArgumentException("Foreign selection info");
    Activation next = (Activation) info;
    delegate.onSelectionActivated(next.delegateInfo);
    active = next;
  }

  @Override public TrackSelectorResult selectTracks(RendererCapabilities[] renderers,
      TrackGroupArray groups, MediaPeriodId periodId, Timeline timeline)
      throws ExoPlaybackException {
    TrackSelectorResult original = delegate.selectTracks(renderers, groups, periodId, timeline);
    TrackSelectionParameters parameters = playbackParameters;
    MediaItem media = mediaItem(timeline, periodId);
    int first = C.INDEX_UNSET, second = C.INDEX_UNSET;
    for (int i = 0; i < renderers.length; i++) {
      if (renderers[i].getTrackType() != C.TRACK_TYPE_TEXT) continue;
      if (first == C.INDEX_UNSET) first = i;
      else if (second == C.INDEX_UNSET) second = i;
    }
    TrackSelectionOverride primary = first == C.INDEX_UNSET ? null : selected(original.selections[first]);
    if (first == C.INDEX_UNSET || second == C.INDEX_UNSET
        || original.selections[second] != null) {
      // No spare text renderer (or a different delegate mapping): do not
      // repurpose or overwrite a real selection from that delegate.
      SubtitleSelectionState state = new SubtitleSelectionState(primary, null, null,
          java.util.Collections.emptyList(), false);
      return new TrackSelectorResult(original.rendererConfigurations, original.selections,
          original.tracks, new Activation(original.info, media, state));
    }
    List<TrackSelectionOverride> choices = new ArrayList<>();
    List<Boolean> firstSupport = new ArrayList<>(), secondSupport = new ArrayList<>();
    for (int g = 0; g < groups.length; g++) {
      TrackGroup group = groups.get(g);
      if (group.type != C.TRACK_TYPE_TEXT) continue;
      for (int i = 0; i < group.length; i++) {
        TrackSelectionOverride choice = new TrackSelectionOverride(group, i);
        if (choices.contains(choice)) continue;
        choices.add(choice);
        firstSupport.add(RendererCapabilities.getFormatSupport(renderers[first].supportsFormat(group.getFormat(i)))
            == C.FORMAT_HANDLED);
        secondSupport.add(RendererCapabilities.getFormatSupport(renderers[second].supportsFormat(group.getFormat(i)))
            == C.FORMAT_HANDLED);
      }
    }
    boolean textDisabled = parameters.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT);
    boolean firstDisabled = rendererDisabled(parameters, first);
    boolean secondDisabled = rendererDisabled(parameters, second);
    boolean primaryCleared = false;
    for (TrackSelectionOverride override : parameters.overrides.values()) {
      if (override.getType() == C.TRACK_TYPE_TEXT && override.trackIndices.isEmpty()
          && groups.indexOf(override.mediaTrackGroup) != C.INDEX_UNSET) {
        primaryCleared = true;
      }
    }
    Activation prior = active;
    boolean same = prior != null && sameMedia(prior.mediaItem, media);
    TrackSelectionOverride previousSecond = same
        ? (prior.state.secondaryPromotedToPrimary ? prior.state.primarySelection
            : prior.state.activeSecondarySelection) : null;
    int primaryIndex = primary == null ? SecondaryTextPolicy.NONE : choices.indexOf(primary);
    int promote = SecondaryTextPolicy.promoted(primaryIndex, primaryCleared,
        textDisabled || firstDisabled, same, choices.indexOf(previousSecond), bits(firstSupport));
    boolean promoted = primary == null && promote >= 0;
    if (promoted) {
      primary = choices.get(promote);
      primaryIndex = promote;
    }
    Request wanted = request;
    TrackSelectionOverride requested = sameMedia(wanted.mediaItem, media) ? wanted.selection : null;
    List<TrackSelectionOverride> candidates = new ArrayList<>();
    boolean[] supported = bits(secondSupport);
    // The primary is an existing delegate selection, not a requirement to
    // pass the secondary decoder's capability check.
    if (primaryIndex >= 0) supported[primaryIndex] = true;
    for (int i = 0; i < choices.size(); i++) {
      if (i != primaryIndex && supported[i] && !textDisabled && !secondDisabled)
        candidates.add(choices.get(i));
    }
    int requestIndex = requested == null ? SecondaryTextPolicy.NONE : choices.indexOf(requested);
    if (requested != null && requestIndex < 0) requestIndex = SecondaryTextPolicy.INVALID_REQUEST;
    int secondaryIndex = SecondaryTextPolicy.secondary(primaryIndex, requestIndex, wanted.automatic,
        !promoted && !textDisabled && !secondDisabled && primary != null, supported);
    TrackSelectionOverride secondary = secondaryIndex < 0 ? null : choices.get(secondaryIndex);
    TrackSelectionOverride validRequested = !promoted && candidates.contains(requested) ? requested : null;
    RendererConfiguration[] configurations = original.rendererConfigurations.clone();
    ExoTrackSelection[] selections = original.selections.clone();
    if (promoted) {
      configurations[first] = RendererConfiguration.DEFAULT;
      selections[first] = fixed(primary);
    }
    if (secondary != null) {
      configurations[second] = RendererConfiguration.DEFAULT;
      selections[second] = fixed(secondary);
    }
    SubtitleSelectionState state = new SubtitleSelectionState(primary, secondary, validRequested,
        candidates, promoted);
    Tracks tracks = promoted || secondary != null
        ? withTextSelections(original.tracks, primary, secondary) : original.tracks;
    return new TrackSelectorResult(configurations, selections, tracks,
        new Activation(original.info, media, state));
  }

  private static boolean rendererDisabled(TrackSelectionParameters parameters, int index) {
    return parameters instanceof DefaultTrackSelector.Parameters
        && ((DefaultTrackSelector.Parameters) parameters).getRendererDisabled(index);
  }

  private static boolean[] bits(List<Boolean> values) {
    boolean[] result = new boolean[values.size()];
    for (int i = 0; i < result.length; i++) result[i] = values.get(i);
    return result;
  }

  @Nullable private static TrackSelectionOverride selected(@Nullable ExoTrackSelection selection) {
    return selection == null ? null : new TrackSelectionOverride(
        selection.getTrackGroup(), selection.getSelectedIndexInTrackGroup());
  }

  private static FixedTrackSelection fixed(TrackSelectionOverride selection) {
    return new FixedTrackSelection(selection.mediaTrackGroup, selection.trackIndices.get(0));
  }

  private static Tracks withTextSelections(Tracks original, @Nullable TrackSelectionOverride primary,
      @Nullable TrackSelectionOverride secondary) {
    List<Tracks.Group> result = new ArrayList<>();
    for (Tracks.Group group : original.getGroups()) {
      if (group.getType() != C.TRACK_TYPE_TEXT) {
        result.add(group);
        continue;
      }
      int[] support = new int[group.length];
      boolean[] selected = new boolean[group.length];
      for (int i = 0; i < group.length; i++) {
        support[i] = group.getTrackSupport(i);
        TrackSelectionOverride track = new TrackSelectionOverride(group.getMediaTrackGroup(), i);
        selected[i] = track.equals(primary) || track.equals(secondary);
        if (track.equals(secondary)) support[i] = C.FORMAT_HANDLED;
      }
      result.add(new Tracks.Group(group.getMediaTrackGroup(), group.isAdaptiveSupported(), support, selected));
    }
    return new Tracks(result);
  }

  @Nullable private static MediaItem mediaItem(Timeline timeline, MediaPeriodId periodId) {
    int index = timeline.getIndexOfPeriod(periodId.periodUid);
    if (index == C.INDEX_UNSET) return null;
    int window = timeline.getPeriod(index, new Timeline.Period()).windowIndex;
    return timeline.getWindow(window, new Timeline.Window()).mediaItem;
  }

  private static boolean sameMedia(@Nullable MediaItem left, @Nullable MediaItem right) {
    return left != null && right != null && left.requestMetadata == right.requestMetadata
        && left.equals(right);
  }

  private static final class Request {
    final boolean automatic;
    @Nullable final MediaItem mediaItem;
    @Nullable final TrackSelectionOverride selection;
    Request(boolean automatic, @Nullable MediaItem mediaItem, @Nullable TrackSelectionOverride selection) {
      this.automatic = automatic;
      this.mediaItem = mediaItem;
      this.selection = selection;
    }
  }

  private static final class Activation {
    @Nullable final Object delegateInfo;
    @Nullable final MediaItem mediaItem;
    final SubtitleSelectionState state;
    Activation(@Nullable Object delegateInfo, @Nullable MediaItem mediaItem, SubtitleSelectionState state) {
      this.delegateInfo = delegateInfo;
      this.mediaItem = mediaItem;
      this.state = state;
    }
  }
}
