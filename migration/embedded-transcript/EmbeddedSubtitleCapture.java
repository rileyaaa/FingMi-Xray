// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.TranscriptPlaybackAccess;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.extractor.text.CuesWithTiming;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;

/** Actual selected TextRenderer samples, never a second subtitle decoder or preload reader. */
final class EmbeddedSubtitleCapture {
  private final EmbeddedTranscriptStore<MediaPeriodId, MediaItem, Format> store =
      new EmbeddedTranscriptStore<>(20000, 1000000);
  private final List<TextRenderer> renderers = new ArrayList<>();
  @Nullable private ExoPlayer player;

  // Application thread only. Invalidate old publication tickets before asking
  // the playback thread to detach; that message need not be delivered yet.
  void setPlayer(@Nullable Player next) {
    store.attach(null);
    if (player != null) {
      for (TextRenderer renderer : renderers)
        player.createMessage((type, payload) -> renderer.setEmbeddedSubtitleListener(null)).send();
    }
    renderers.clear(); player = null;
    if (!(next instanceof ExoPlayer) || !TranscriptPlaybackAccess.supports(next)) return;
    player = (ExoPlayer) next;
    for (int i = 0; i < player.getRendererCount(); i++) {
      Renderer renderer = player.getRenderer(i);
      if (renderer instanceof TextRenderer) renderers.add((TextRenderer) renderer);
    }
    if (renderers.isEmpty()) return;
    Object token = new Object();
    store.attach(token);
    for (TextRenderer renderer : renderers)
      player.createMessage((type, payload) -> renderer.setEmbeddedSubtitleListener(
          (timeline, id, format, offset) -> begin(store, token, timeline, id, format, offset))).send();
  }

  void enable(boolean enabled) { store.enable(enabled); }

  void sync() {
    if (player == null || renderers.isEmpty() || player.getPlaybackState() == Player.STATE_IDLE
        || player.isPlayingAd()) { store.clear(); return; }
    MediaPeriodId id = TranscriptPlaybackAccess.currentPeriod(player);
    Timeline timeline = player.getCurrentTimeline();
    MediaItem item = player.getCurrentMediaItem();
    if (id == null || id.isAd() || item == null || item.requestMetadata == MediaItem.RequestMetadata.EMPTY) {
      store.clear(); return;
    }
    int index = timeline.getIndexOfPeriod(id.periodUid);
    if (index == C.INDEX_UNSET || index != player.getCurrentPeriodIndex()) { store.clear(); return; }
    Timeline.Period period = timeline.getPeriod(index, new Timeline.Period());
    Timeline.Window window = timeline.getWindow(period.windowIndex, new Timeline.Window());
    if (period.windowIndex != player.getCurrentMediaItemIndex() || window.isPlaceholder
        || window.isDynamic || window.isLive() || window.firstPeriodIndex != window.lastPeriodIndex
        || !SubtitleTranscript.sameMedia(item, window.mediaItem)) { store.clear(); return; }
    store.update(id, item, item.requestMetadata, period.positionInWindowUs, window.durationUs,
        selectedFormats(player.getCurrentTracks()));
  }

  // Compare the actual selected Format object by value, including the merged
  // child prefix and codec/container fields. Duplicate equal Formats cannot
  // be disambiguated through TV's Format-only consumer and are rejected.
  static Set<Format> selectedFormats(Tracks tracks) {
    Map<Format, Integer> counts = new HashMap<>();
    Set<Format> selected = new HashSet<>();
    for (Tracks.Group group : tracks.getGroups()) {
      if (group.getType() != C.TRACK_TYPE_TEXT) continue;
      for (int i = 0; i < group.length; i++) {
        Format format = group.getTrackFormat(i);
        if (!eligible(format)) continue;
        counts.merge(format, 1, Integer::sum);
        if (group.isTrackSelected(i)) selected.add(format);
      }
    }
    selected.removeIf(format -> counts.get(format) != 1);
    return selected;
  }

  static boolean eligible(Format format) {
    return format != null && format.id != null && MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType)
        && format.cueReplacementBehavior == Format.CUE_REPLACEMENT_BEHAVIOR_MERGE
        && (MimeTypes.VIDEO_MATROSKA.equals(format.containerMimeType) || MimeTypes.VIDEO_WEBM.equals(format.containerMimeType))
        && (MimeTypes.TEXT_SSA.equals(format.codecs) || MimeTypes.APPLICATION_SUBRIP.equals(format.codecs)
            || MimeTypes.TEXT_VTT.equals(format.codecs));
  }

  // Playback thread only; all player access remains on the application thread.
  @Nullable static Consumer<CuesWithTiming> begin(
      EmbeddedTranscriptStore<MediaPeriodId, MediaItem, Format> store, Object token, Timeline timeline,
      MediaPeriodId id, Format format, long streamOffsetUs) {
    if (!eligible(format) || id.isAd()) return null;
    int index = timeline.getIndexOfPeriod(id.periodUid);
    if (index == C.INDEX_UNSET) return null;
    Timeline.Period period = timeline.getPeriod(index, new Timeline.Period());
    MediaItem item = timeline.getWindow(period.windowIndex, new Timeline.Window()).mediaItem;
    EmbeddedTranscriptStore.Ticket<Format> ticket = store.begin(token, id, item, item.requestMetadata, format);
    if (ticket == null) return null;
    return sample -> {
      if (sample.durationUs == C.TIME_UNSET) return; // merge-format samples must have known duration
      for (Cue cue : sample.cues) {
        if (cue.text != null && cue.bitmap == null)
          store.append(ticket, sample.startTimeUs, streamOffsetUs, sample.durationUs, cue.text);
      }
    };
  }

  SubtitleContent content(Format format, long offsetMs) { return store.content(format, offsetMs); }
}
