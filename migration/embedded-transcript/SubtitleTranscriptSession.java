// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.common.Timeline;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleContentLoader;
import androidx.media3.common.util.UnstableApi;
import java.util.HashSet;
import java.util.Objects;
import java.util.Set;

/** Owns the actual TV content-panel loader, scoped to the active player/source generation. */
@UnstableApi
public final class SubtitleTranscriptSession implements AutoCloseable {
  private final TranscriptLoads loads = new TranscriptLoads();
  private final TranscriptOwners<MediaItem, SubtitleTranscript> owners =
      new TranscriptOwners<>(SubtitleTranscript::sameMedia, SubtitleTranscript::new);
  private final Player.Listener listener = new Player.Listener() {
    @Override public void onEvents(Player source, Player.Events events) {
      synchronized (SubtitleTranscriptSession.this) {
        if (!closed && source == player) syncPlayer();
      }
    }
  };
  private final EmbeddedSubtitleCapture embedded = new EmbeddedSubtitleCapture();
  private Player player;
  private SubtitleContentLoader loader;
  private boolean playingSource, closed;

  public synchronized void setPlayer(Player next) {
    if (closed) throw new IllegalStateException("Transcript session closed");
    checkThread();
    if (next != null && Looper.myLooper() != next.getApplicationLooper()) {
      throw new IllegalStateException("Transcript player application thread required");
    }
    if (player == next) return;
    if (player != null) player.removeListener(listener);
    loads.activate(null);
    owners.clear();
    player = next;
    embedded.setPlayer(next);
    if (next != null) next.addListener(listener);
    syncPlayer();
  }

  public synchronized void setLoader(SubtitleContentLoader next) {
    if (closed) throw new IllegalStateException("Transcript session closed");
    checkThread();
    if (loader == next) return;
    loads.activate(null);
    loader = next;
    syncPlayer();
  }

  // Called by real source factory, including preloader threads. Never read Player here.
  public synchronized SubtitleTranscript forMediaItem(MediaItem item) {
    Objects.requireNonNull(item);
    if (closed) return new SubtitleTranscript(item);
    SubtitleTranscript source = owners.source(item);
    loads.activate(playingSource ? owners.current() : null);
    return source;
  }

  public synchronized void setPreloadMediaItem(MediaItem item) {
    if (closed) return;
    checkThread();
    // Player may have already promoted this item, before onEvents is dispatched.
    syncPlayer();
    owners.preload(item);
  }

  public synchronized void setContentEnabled(boolean enabled) {
    if (closed) return;
    checkThread();
    embedded.enable(enabled);
    syncPlayer();
    loads.setEnabled(enabled);
  }

  public synchronized SubtitleContent getContent(Format format, long offsetMs) {
    if (closed) return SubtitleContent.UNSUPPORTED;
    checkThread();
    syncPlayer();
    SubtitleTranscript source = playingSource ? owners.current() : null;
    if (!isSelected(format)) return SubtitleContent.UNSUPPORTED;
    SubtitleContent captured = embedded.content(format, offsetMs);
    if (captured != SubtitleContent.UNSUPPORTED) return captured;
    if (source == null || loader == null) return SubtitleContent.UNSUPPORTED;
    MediaItem.SubtitleConfiguration config = source.external(format);
    if (config == null) return SubtitleContent.UNSUPPORTED;
    SubtitleContentLoader selectedLoader = loader;
    // Capture immutable owner/config/loader. The worker does not read the player.
    return loads.get(source, config.id, offsetMs,
        () -> selectedLoader.load(source.item, config.uri, format));
  }

  public synchronized boolean canRetryContent(Format format) {
    if (closed) return false;
    checkThread();
    syncPlayer();
    SubtitleTranscript source = playingSource ? owners.current() : null;
    MediaItem.SubtitleConfiguration config = source == null || !isSelected(format) ? null : source.external(format);
    return config != null && loads.canRetry(source, config.id);
  }

  public synchronized void retryContent(Format format) {
    if (closed) return;
    checkThread();
    syncPlayer();
    SubtitleTranscript source = playingSource ? owners.current() : null;
    MediaItem.SubtitleConfiguration config = source == null || !isSelected(format) ? null : source.external(format);
    if (config != null) loads.retry(source, config.id);
  }

  private void checkThread() {
    if (player != null && Looper.myLooper() != player.getApplicationLooper()) {
      throw new IllegalStateException("Transcript player application thread required");
    }
  }

  private boolean isSelected(Format format) {
    if (player == null || format == null) return false;
    for (Tracks.Group group : player.getCurrentTracks().getGroups()) {
      if (group.getType() != C.TRACK_TYPE_TEXT) continue;
      for (int i = 0; i < group.length; i++) {
        if (group.isTrackSelected(i) && format.equals(group.getTrackFormat(i))) return true;
      }
    }
    return false;
  }

  private void syncPlayer() {
    embedded.sync();
    MediaItem item = player == null ? null : player.getCurrentMediaItem();
    SubtitleTranscript source = owners.activate(item);
    playingSource = item != null && player.getPlaybackState() != Player.STATE_IDLE
        && hasWholeFileTimeBase(player);
    loads.activate(playingSource ? source : null);
    if (playingSource) {
      Set<String> selected = new HashSet<>();
      for (Tracks.Group group : player.getCurrentTracks().getGroups()) {
        if (group.getType() != C.TRACK_TYPE_TEXT) continue;
        for (int i = 0; i < group.length; i++) {
          if (!group.isTrackSelected(i)) continue;
          MediaItem.SubtitleConfiguration config = source.external(group.getTrackFormat(i));
          if (config != null) selected.add(config.id);
        }
      }
      loads.retain(source, selected);
    }
  }

  private static boolean hasWholeFileTimeBase(Player player) {
    Timeline timeline = player.getCurrentTimeline();
    int index = player.getCurrentMediaItemIndex();
    if (index < 0 || index >= timeline.getWindowCount()) return false;
    Timeline.Window window = timeline.getWindow(index, new Timeline.Window());
    // Do not label a source file's timestamps as window timestamps for live,
    // concatenated periods, placeholders or a shifted/clipped window origin.
    return !window.isPlaceholder && !window.isDynamic && !window.isLive()
        && window.firstPeriodIndex == window.lastPeriodIndex && window.positionInFirstPeriodUs == 0;
  }

  @Override public synchronized void close() {
    if (closed) return;
    checkThread();
    closed = true;
    if (player != null) player.removeListener(listener);
    embedded.enable(false);
    embedded.setPlayer(null);
    player = null;
    loader = null;
    playingSource = false;
    owners.clear();
    loads.close();
  }
}
