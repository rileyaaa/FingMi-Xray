/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import androidx.annotation.Nullable;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector;
import java.util.Objects;

/** Bridges activated selections from the actual playback player, never the preload selector. */
@UnstableApi
public final class LibassSubtitleController implements Player.Listener, AutoCloseable {
  private final ExoPlayer player;
  private final LibassPlaybackSession session;
  private final SecondaryTextTrackSelector selector;
  private final SecondaryTextOutput output;
  private boolean closed;

  public LibassSubtitleController(ExoPlayer player, LibassPlaybackSession session,
      SecondaryTextTrackSelector.Factory factory, SecondaryTextOutput output) {
    this.player = Objects.requireNonNull(player);
    this.session = Objects.requireNonNull(session);
    this.output = Objects.requireNonNull(output);
    Objects.requireNonNull(factory);
    if (!(player.getTrackSelector() instanceof SecondaryTextTrackSelector))
      throw new IllegalArgumentException("Playback player lacks the secondary selector");
    selector = (SecondaryTextTrackSelector) player.getTrackSelector();
    player.addListener(this);
    refresh();
  }

  public SubtitleSelectionState getSubtitleSelectionState() {
    return closed || player.getPlaybackState() == Player.STATE_IDLE ? SubtitleSelectionState.EMPTY
        : selector.getSubtitleSelectionStateForMediaItem(player.getCurrentMediaItem());
  }

  public void setSecondaryTextTrackAutoSelectionEnabled(boolean enabled) {
    if (!closed) selector.setSecondaryTextTrackAutoSelectionEnabled(enabled);
  }

  public void setSecondaryTextTrackSelectionOverride(@Nullable TrackSelectionOverride selection) {
    if (!closed) selector.setSecondaryTextTrackSelectionOverride(player.getCurrentMediaItem(), selection);
  }

  public SecondaryTextOutput getSecondaryTextOutput() { return output; }

  @Override public void onMediaItemTransition(@Nullable MediaItem item, int reason) {
    if (closed) return;
    output.clear();
    refresh();
  }

  @Override public void onEvents(Player player, Player.Events events) {
    if (closed || player != this.player) return;
    refresh();
  }

  private void refresh() {
    MediaItem item = player.getCurrentMediaItem();
    SubtitleSelectionState state = player.getPlaybackState() == Player.STATE_IDLE
        ? SubtitleSelectionState.EMPTY : getSubtitleSelectionState();
    if (player.getPlaybackState() == Player.STATE_IDLE) output.clear();
    long millis = Math.max(0, player.getCurrentPosition());
    session.activate(item, state, millis > Long.MAX_VALUE / 1000 ? Long.MAX_VALUE : millis * 1000);
  }

  @Override public void close() {
    if (closed) return;
    closed = true;
    player.removeListener(this);
    output.clear();
    session.activate(null, SubtitleSelectionState.EMPTY, 0);
  }
}
