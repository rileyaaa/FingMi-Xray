// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.trackselection;

import android.net.Uri;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.text.TranscriptLoads;
import androidx.media3.mpvplayer.MpvSubtitleContentLoader;
import androidx.media3.mpvplayer.nativebridge.MpvPropertyAccessor;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;

/** Application-looper state for the actual MPV text slots and host-approved external files. */
final class MpvSubtitleSession implements AutoCloseable {
  private static final AtomicLong NEXT_GENERATION = new AtomicLong(1);
  private static final int DEFAULT = 0, MANUAL = 1, AUTO = 2;
  private final MpvPropertyAccessor properties;
  private final TranscriptLoads loads = new TranscriptLoads();
  private final List<MediaItem.SubtitleConfiguration> added = new ArrayList<>();
  private MediaItem item;
  private MpvSubtitleContentLoader loader;
  private Object owner;
  private long generation;
  private long entry;
  private int mode = DEFAULT;
  private String nativeDefault;
  private boolean loaded, managed, closed, explicitOff, textDisabled, restoreAfterPrimary, contentEnabled;
  private TrackSelectionOverride requested;
  private TrackSelectionOverride promoted;

  MpvSubtitleSession(MpvPropertyAccessor properties) { this.properties = properties; }

  static String nativeGroupId(long entry, int id, @Nullable String externalFilename) {
    return "mpv-text@" + entry + ":" + id + ":" + fingerprint(externalFilename);
  }

  private static String fingerprint(@Nullable String filename) {
    if (filename == null || filename.isEmpty()) return "-";
    try {
      byte[] digest = MessageDigest.getInstance("SHA-256").digest(filename.getBytes(StandardCharsets.UTF_8));
      StringBuilder out = new StringBuilder(digest.length * 2);
      for (byte b : digest) {
        out.append(Character.forDigit((b >>> 4) & 15, 16));
        out.append(Character.forDigit(b & 15, 16));
      }
      return out.toString();
    } catch (NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
  }

  void begin(MediaItem next) {
    end();
    if (closed) return;
    long id = NEXT_GENERATION.getAndUpdate(n -> n == Long.MAX_VALUE ? n : n + 1);
    if (id == Long.MAX_VALUE) return;
    generation = id;
    item = next;
    owner = new Object();
    loads.activate(owner);
  }

  void end() {
    loads.activate(null);
    owner = null;
    item = null;
    generation = entry = 0;
    added.clear();
    loaded = managed = explicitOff = textDisabled = restoreAfterPrimary = false;
    nativeDefault = null;
    requested = promoted = null;
  }

  @Override public void close() {
    end();
    closed = true;
    loader = null;
    loads.close();
  }

  void setLoader(@Nullable MpvSubtitleContentLoader next) {
    if (loader == next || closed) return;
    loader = next;
    // A changed implementation is a separate publication boundary even in the same file.
    if (owner != null) {
      owner = new Object();
      loads.activate(owner);
    }
  }

  void setEnabled(boolean enabled) {
    contentEnabled = enabled;
    loads.setEnabled(enabled);
  }

  void onTracksUpdated(Tracks tracks) {
    if (contentEnabled) state(tracks);
  }

  void add(MediaItem.SubtitleConfiguration subtitle) {
    if (item != null && !closed && added.size() < 512 && !added.contains(subtitle)) added.add(subtitle);
  }

  void suspend() {
    if (owner != null) {
      owner = new Object();
      loads.activate(owner);
    }
    entry = 0;
    loaded = managed = explicitOff = restoreAfterPrimary = false;
    nativeDefault = null;
    requested = promoted = null;
  }

  void onLoaded(boolean disabled) {
    if (item == null || closed) return;
    long current = properties.ownedPlayingEntry();
    if (current <= 0) return;
    if (loaded && entry == current) return;
    if (loaded) suspend();
    entry = current;
    loaded = true;
    textDisabled = disabled;
    // Read the real per-file configuration before the first host-managed write.
    String baseline = properties.getString("options/secondary-sid");
    if ("-1".equals(baseline)) baseline = "auto";
    if ("-2".equals(baseline)) baseline = "no";
    nativeDefault = validOption(baseline) ? baseline : null;
    if (ownsEntry() && (mode != DEFAULT || disabled)) applyMode();
  }

  private static boolean validOption(@Nullable String value) {
    if ("auto".equals(value) || "no".equals(value)) return true;
    try { return value != null && Integer.parseInt(value) >= 0; }
    catch (NumberFormatException bad) { return false; }
  }

  private boolean ownsEntry() {
    return !closed && loaded && entry > 0 && properties.ownedPlayingEntry() == entry;
  }

  private String prefix() { return "mpv-owner@" + generation + "/mpv-text@" + entry + ":"; }

  Tracks decorate(Tracks snapshot, Tracks previous) {
    if (!ownsEntry()) return snapshot;
    String nativePrefix = "mpv-text@" + entry + ":";
    List<Tracks.Group> groups = new ArrayList<>();
    for (Tracks.Group group : snapshot.getGroups()) {
      if (group.getType() == C.TRACK_TYPE_TEXT && group.length == 1
          && group.getMediaTrackGroup().id.startsWith(nativePrefix)) {
        group = group.copyWithId("mpv-owner@" + generation + "/" + group.getMediaTrackGroup().id);
        // Keep actual Format identity stable for retry even when the selected flags change.
        for (Tracks.Group old : previous.getGroups()) {
          if (old.getMediaTrackGroup().equals(group.getMediaTrackGroup())) {
            group = group.copyWithMediaTrackGroup(old.getMediaTrackGroup());
            break;
          }
        }
      }
      groups.add(group);
    }
    return groups.isEmpty() ? Tracks.EMPTY : new Tracks(groups);
  }

  private boolean belongs(Tracks.Group group) {
    return group.getType() == C.TRACK_TYPE_TEXT && group.length == 1
        && group.getMediaTrackGroup().id.startsWith(prefix());
  }

  private static int id(@Nullable TrackSelectionOverride choice) {
    if (choice == null) return C.INDEX_UNSET;
    try { return Integer.parseInt(choice.mediaTrackGroup.getFormat(0).id); }
    catch (NumberFormatException bad) { return C.INDEX_UNSET; }
  }

  SubtitleSelectionState state(Tracks tracks) {
    if (!ownsEntry()) {
      if (owner != null) loads.retain(owner, java.util.Collections.emptySet());
      return SubtitleSelectionState.EMPTY;
    }
    Integer sid = properties.getInt("sid");
    Integer secondary = properties.getInt("secondary-sid");
    if (sid == null || secondary == null || !sid.equals(properties.getInt("sid"))
        || !secondary.equals(properties.getInt("secondary-sid")) || !ownsEntry()) {
      loads.retain(owner, java.util.Collections.emptySet());
      return SubtitleSelectionState.EMPTY;
    }
    TrackSelectionOverride primary = null, active = null;
    List<TrackSelectionOverride> candidates = new ArrayList<>();
    Set<Integer> ids = new HashSet<>();
    for (Tracks.Group group : tracks.getGroups()) {
      if (!belongs(group) || !group.isTrackSupported(0)) continue;
      TrackSelectionOverride choice = new TrackSelectionOverride(group.getMediaTrackGroup(), 0);
      int id = id(choice);
      if (id < 0) continue;
      if (!ids.add(id)) {
        loads.retain(owner, java.util.Collections.emptySet());
        return SubtitleSelectionState.EMPTY;
      }
      if (id == sid) primary = choice;
      else {
        candidates.add(choice);
        if (id == secondary) active = choice;
      }
    }
    if ((sid >= 0 && (primary == null || !matchesSlot(primary, 0)))
        || (secondary >= 0 && (active == null || !matchesSlot(active, 1)))
        || !sid.equals(properties.getInt("sid")) || !secondary.equals(properties.getInt("secondary-sid"))
        || !ownsEntry()) {
      loads.retain(owner, java.util.Collections.emptySet());
      return SubtitleSelectionState.EMPTY;
    }
    if (requested != null && !candidates.contains(requested)) requested = null;
    boolean didPromote = promoted != null && promoted.equals(primary) && active == null && requested == null;
    SubtitleSelectionState value = new SubtitleSelectionState(primary, active, requested, candidates, didPromote);
    Set<String> keys = new HashSet<>();
    if (primary != null) keys.add(primary.mediaTrackGroup.id);
    if (active != null) keys.add(active.mediaTrackGroup.id);
    loads.retain(owner, keys);
    return value;
  }

  void resetMode() {
    mode = DEFAULT;
    requested = promoted = null;
    explicitOff = false;
    applyMode();
  }

  void setAuto(boolean enabled) {
    int next = enabled ? AUTO : MANUAL;
    if (mode == next) return;
    mode = next;
    requested = promoted = null;
    explicitOff = false;
    applyMode();
  }

  void select(Tracks tracks, @Nullable TrackSelectionOverride selection) {
    if (!ownsEntry() || mode == DEFAULT || textDisabled || nativeDefault == null) return;
    SubtitleSelectionState state = state(tracks);
    if (selection != null && (!state.secondaryCandidates.contains(selection) || !matchesNative(selection))) return;
    TrackSelectionOverride oldRequest = requested;
    boolean oldOff = explicitOff;
    requested = selection;
    explicitOff = selection == null;
    if (applyMode()) promoted = null;
    else { requested = oldRequest; explicitOff = oldOff; }
  }

  private boolean writeSecondary(String value) {
    if (!ownsEntry() || nativeDefault == null || !properties.setOwnedSecondary(entry, value)) return false;
    managed = true;
    return true;
  }

  private boolean applyMode() {
    if (!ownsEntry()) return false;
    if (textDisabled || explicitOff) return writeSecondary("no");
    if (mode == DEFAULT) {
      if (!managed) return true;
      if (nativeDefault == null || !writeSecondary(nativeDefault)) return false;
      managed = false;
      return true;
    }
    if (requested != null) return writeSecondary(Integer.toString(id(requested)));
    return writeSecondary(mode == AUTO ? "auto" : "no");
  }

  TrackSelectionParameters preparePrimaryChange(TrackSelectionParameters before,
      TrackSelectionParameters next, Tracks tracks) {
    if (!ownsEntry()) return next;
    boolean disabled = next.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT);
    int old = MpvTrackSelectionApplier.getExplicitTrackSelection(C.TRACK_TYPE_TEXT, before, tracks);
    int wanted = MpvTrackSelectionApplier.getExplicitTrackSelection(C.TRACK_TYPE_TEXT, next, tracks);
    if (disabled != textDisabled) {
      textDisabled = disabled;
      if (disabled) { requested = promoted = null; explicitOff = true; applyMode(); }
      else restoreAfterPrimary = true;
    }
    if (disabled || old == wanted) return next;
    SubtitleSelectionState state = state(tracks);
    TrackSelectionOverride secondary = state.activeSecondarySelection;
    promoted = null;
    if (secondary != null && (wanted == id(secondary) || (wanted == C.INDEX_UNSET && state.primarySelection != null))) {
      // MPV rejects selecting a track already held by the other slot. The existing
      // Android request FIFO queues this clear before the original primary writer.
      if (!writeSecondary("no")) return next;
      requested = null;
      explicitOff = true;
      if (wanted == C.INDEX_UNSET) {
        promoted = secondary;
        return next.buildUpon().setOverrideForType(secondary).build();
      }
    } else if (requested != null && wanted == id(requested) && writeSecondary("no")) {
      requested = null;
      explicitOff = true;
    }
    return next;
  }

  void afterPrimaryChange() {
    if (!restoreAfterPrimary) return;
    restoreAfterPrimary = false;
    explicitOff = false;
    applyMode();
  }

  private boolean selected(SubtitleSelectionState state, TrackSelectionOverride choice) {
    return choice != null && (choice.equals(state.primarySelection) || choice.equals(state.activeSecondarySelection));
  }

  private static boolean supported(Uri uri) {
    String scheme = uri.getScheme();
    return "file".equals(scheme) || "content".equals(scheme) || "http".equals(scheme) || "https".equals(scheme);
  }

  private boolean matchesNative(TrackSelectionOverride choice) {
    if (!ownsEntry() || choice == null || id(choice) < 0) return false;
    Integer count = properties.getInt("track-list/count");
    if (count == null || count < 0 || count > 512) return false;
    int found = 0;
    for (int i = 0; i < count; i++) {
      String base = "track-list/" + i + "/";
      Integer nativeId = properties.getInt(base + "id");
      if (nativeId == null || nativeId != id(choice) || !"sub".equals(properties.getString(base + "type"))) continue;
      String external = Boolean.TRUE.equals(properties.getBoolean(base + "external"))
          ? properties.getString(base + "external-filename") : null;
      String stamp = "mpv-owner@" + generation + "/" + nativeGroupId(entry, nativeId, external);
      if (!stamp.equals(choice.mediaTrackGroup.id) || !nativeId.equals(properties.getInt(base + "id"))
          || !"sub".equals(properties.getString(base + "type"))) return false;
      found++;
    }
    return found == 1 && count.equals(properties.getInt("track-list/count")) && ownsEntry();
  }

  private boolean matchesSlot(TrackSelectionOverride choice, int order) {
    if (!ownsEntry() || choice == null) return false;
    String base = order == 0 ? "current-tracks/sub/" : "current-tracks/sub2/";
    Integer nativeId = properties.getInt(base + "id");
    if (nativeId == null || nativeId != id(choice)
        || !Integer.valueOf(order).equals(properties.getInt(base + "main-selection"))) return false;
    String external = Boolean.TRUE.equals(properties.getBoolean(base + "external"))
        ? properties.getString(base + "external-filename") : null;
    String stamp = "mpv-owner@" + generation + "/" + nativeGroupId(entry, nativeId, external);
    return stamp.equals(choice.mediaTrackGroup.id) && nativeId.equals(properties.getInt(base + "id"))
        && Integer.valueOf(order).equals(properties.getInt(base + "main-selection")) && ownsEntry();
  }

  @Nullable private Uri resolve(Tracks tracks, TrackSelectionOverride choice) {
    if (item == null || choice == null) return null;
    List<MediaItem.SubtitleConfiguration> approved = new ArrayList<>();
    if (item.localConfiguration != null) approved.addAll(item.localConfiguration.subtitleConfigurations);
    approved.addAll(added);
    Uri match = null;
    for (MediaItem.SubtitleConfiguration config : approved) {
      Uri uri = config.uri;
      if (!supported(uri)) continue;
      String expected = "mpv-owner@" + generation + "/" + nativeGroupId(entry, id(choice), uri.toString());
      if (!choice.mediaTrackGroup.id.equals(expected)) continue;
      if (match != null && !match.equals(uri)) return null;
      match = uri;
    }
    if (match == null) return null;
    // Whole-file parsing cannot identify two native text streams in one file.
    // Refuse an ambiguous external-file association instead of returning a
    // different stream's text for the selected native track.
    String suffix = ":" + fingerprint(match.toString());
    int count = 0;
    for (Tracks.Group group : tracks.getGroups()) {
      if (belongs(group) && group.getMediaTrackGroup().id.endsWith(suffix)) count++;
    }
    return count == 1 ? match : null;
  }

  SubtitleContent content(Tracks tracks, TrackSelectionOverride choice, SubtitleOffsets offsets) {
    SubtitleSelectionState state = state(tracks);
    if (loader == null || !selected(state, choice)) return SubtitleContent.UNSUPPORTED;
    Uri uri = resolve(tracks, choice);
    if (uri == null || !matchesSlot(choice, choice.equals(state.primarySelection) ? 0 : 1)) return SubtitleContent.UNSUPPORTED;
    MediaItem source = item;
    MpvSubtitleContentLoader read = loader;
    Format format = choice.mediaTrackGroup.getFormat(0);
    long offset = choice.equals(state.primarySelection) ? offsets.primaryMs : offsets.secondaryMs;
    return loads.get(owner, choice.mediaTrackGroup.id, offset, () -> read.load(source, uri, format));
  }

  @Nullable private TrackSelectionOverride selectionForFormat(Tracks tracks, Format format) {
    SubtitleSelectionState state = state(tracks);
    for (TrackSelectionOverride choice : new TrackSelectionOverride[]{state.primarySelection, state.activeSecondarySelection}) {
      if (choice != null && choice.mediaTrackGroup.getFormat(0) == format) return choice;
    }
    return null;
  }

  boolean canRetry(Tracks tracks, Format format) {
    TrackSelectionOverride choice = selectionForFormat(tracks, format);
    return choice != null && resolve(tracks, choice) != null && loads.canRetry(owner, choice.mediaTrackGroup.id);
  }

  void retry(Tracks tracks, Format format) {
    TrackSelectionOverride choice = selectionForFormat(tracks, format);
    if (choice != null && resolve(tracks, choice) != null) loads.retry(owner, choice.mediaTrackGroup.id);
  }
}
