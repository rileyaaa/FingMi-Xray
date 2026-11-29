/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package androidx.media3.exoplayer.libass;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Per-media owner adapted from FongMi/media@9dae39e9 LibassMediaState.
 * Both slots consume the same real extracted track map, never a second decoder
 * or parallel subtitle database. Slot changes republish the selected frame.
 */
final class LibassMediaState implements AutoCloseable {
  private final LibassConfiguration configuration;
  private final Map<String, Entry> tracks = new HashMap<>();
  private final List<FontAttachment> fonts = new ArrayList<>();
  private final Slot[] slots = {new Slot(), new Slot()};
  private int width, height, storageWidth, storageHeight;
  private float fontScale = 1f;
  private long totalFontBytes;
  private boolean closed;

  LibassMediaState(LibassConfiguration configuration) {
    if (configuration == null) throw new NullPointerException("configuration");
    this.configuration = configuration;
  }

  synchronized boolean isOpen() {
    return !closed;
  }

  static String embeddedKey(int trackNumber) {
    return Integer.toString(trackNumber);
  }

  static String externalKey(String formatId) {
    if (formatId == null || formatId.isEmpty())
      throw new IllegalArgumentException("External subtitle needs a stable format ID");
    return "external:" + formatId;
  }

  synchronized void setActiveTracks(String primary, String secondary) {
    if (closed) return;
    if (primary != null && primary.equals(secondary))
      throw new IllegalArgumentException("One subtitle track cannot occupy both slots");
    select(slots[0], primary);
    select(slots[1], secondary);
  }

  private static void select(Slot slot, String key) {
    if (!java.util.Objects.equals(slot.key, key)) {
      slot.key = key;
      slot.dirty = true;
    }
  }

  synchronized void setBottomPositionFraction(int slot, float value) {
    if (!Float.isFinite(value) || value < -1f || value > 1f)
      throw new IllegalArgumentException("Invalid signed subtitle position");
    Slot target = slot(slot);
    if (closed || target.position == value) return;
    target.position = value;
    target.dirty = true;
  }

  synchronized void setTextOffsetUs(int slot, long value) {
    Slot target = slot(slot);
    if (closed || target.offsetUs == value) return;
    target.offsetUs = value;
    target.dirty = true;
  }

  synchronized void setFrameSize(int width, int height, int storageWidth, int storageHeight) {
    if (width <= 0 || height <= 0 || storageWidth <= 0 || storageHeight <= 0
        || (long) width * height > configuration.maximumRenderPixels)
      throw new IllegalArgumentException("Invalid subtitle frame/storage size");
    if (closed || (this.width == width && this.height == height
        && this.storageWidth == storageWidth && this.storageHeight == storageHeight)) return;
    this.width = width;
    this.height = height;
    this.storageWidth = storageWidth;
    this.storageHeight = storageHeight;
    for (Entry entry : tracks.values()) configureSize(entry.track);
    invalidateSlots();
  }

  synchronized void setFontScale(float scale) {
    if (!Float.isFinite(scale) || scale <= 0)
      throw new IllegalArgumentException("Invalid subtitle scale");
    if (closed || scale == fontScale) return;
    for (Entry entry : tracks.values()) entry.track.setFontScale(scale);
    fontScale = scale;
    invalidateSlots();
  }

  synchronized boolean shouldReadAttachment(String fileName, String mimeType, int size) {
    return !closed && size > 0 && size <= LibassTrack.MAX_FONT_BYTES
        && totalFontBytes + size <= LibassTrack.MAX_TOTAL_FONT_BYTES
        && (fileName == null || mimeType == null || isFontAttachment(fileName, mimeType));
  }

  synchronized void addAttachment(String fileName, String mimeType, byte[] data) {
    if (closed || !isFontAttachment(fileName, mimeType) || data.length == 0
        || data.length > LibassTrack.MAX_FONT_BYTES
        || totalFontBytes + data.length > LibassTrack.MAX_TOTAL_FONT_BYTES) return;
    String name = fileName == null || fileName.isEmpty() ? "attachment-" + fonts.size() : fileName;
    for (FontAttachment font : fonts)
      if (font.name.equals(name) && Arrays.equals(font.data, data)) return;
    FontAttachment font = new FontAttachment(name, data.clone());
    for (Entry entry : tracks.values()) entry.track.addFont(font.name, font.data);
    fonts.add(font);
    totalFontBytes += data.length;
  }

  synchronized void addTrack(int trackNumber, byte[] codecPrivate) {
    if (closed) return;
    if (trackNumber <= 0) throw new IllegalArgumentException("Invalid Matroska track number");
    LibassTrack track = createTrack();
    try {
      track.processCodecPrivate(codecPrivate, 0, codecPrivate.length);
      replace(embeddedKey(trackNumber), new Entry(track, true));
    } catch (RuntimeException | Error e) {
      track.close();
      throw e;
    }
  }

  synchronized void addExternalTrack(String formatId, byte[] data, int offset, int length) {
    if (closed) return;
    String key = externalKey(formatId);
    LibassTrack track = createTrack();
    try {
      track.processData(data, offset, length);
      replace(key, new Entry(track, false));
    } catch (RuntimeException | Error e) {
      track.close();
      throw e;
    }
  }

  private void replace(String key, Entry entry) {
    Entry previous = tracks.put(key, entry);
    if (previous != null) previous.track.close();
    for (Slot slot : slots) if (key.equals(slot.key)) slot.dirty = true;
  }

  synchronized void processSample(int trackNumber, long timeUs, long durationUs,
      byte[] data, int offset, int length) {
    if (closed) return;
    Entry entry = tracks.get(embeddedKey(trackNumber));
    if (entry != null && entry.embedded)
      entry.track.processChunk(data, offset, length, timeUs, durationUs);
  }

  synchronized void flushEmbeddedEvents() {
    if (closed) return;
    for (Entry entry : tracks.values()) {
      if (!entry.embedded) continue;
      entry.track.flushEvents();
      entry.last = new LibassFrame(1, null);
    }
    for (Slot slot : slots) {
      Entry entry = tracks.get(slot.key);
      if (entry != null && entry.embedded) slot.dirty = true;
    }
  }

  /** Returns a real render delta for the selected slot, including clear/switch. */
  synchronized LibassFrame renderFrame(int index, long mediaPositionUs) {
    Slot slot = slot(index);
    Entry entry = closed || width == 0 ? null : tracks.get(slot.key);
    if (entry == null) {
      boolean dirty = slot.dirty;
      slot.dirty = false;
      return new LibassFrame(dirty ? 1 : 0, null);
    }
    entry.track.setBottomPositionFraction(slot.position);
    long timeUs = subtractClamped(mediaPositionUs, slot.offsetUs);
    LibassFrame frame = entry.track.renderFrame(timeUs);
    if (frame.changed) entry.last = frame;
    if (slot.dirty) {
      slot.dirty = false;
      return entry.last;
    }
    return frame;
  }

  private static long subtractClamped(long position, long offset) {
    if (position < 0) position = 0;
    if (offset < 0 && position > Long.MAX_VALUE + offset) return Long.MAX_VALUE;
    if (offset >= position) return 0;
    return position - offset;
  }

  private Slot slot(int index) {
    if (index < 0 || index >= slots.length) throw new IllegalArgumentException("Subtitle slot");
    return slots[index];
  }

  private void invalidateSlots() {
    for (Slot slot : slots) slot.dirty = true;
  }

  private LibassTrack createTrack() {
    LibassTrack track = new LibassTrack(configuration, true);
    try {
      for (FontAttachment font : fonts) track.addFont(font.name, font.data);
      track.setFontScale(fontScale);
      if (width != 0) configureSize(track);
      return track;
    } catch (RuntimeException | Error e) {
      track.close();
      throw e;
    }
  }

  private void configureSize(LibassTrack track) {
    track.setStorageSize(storageWidth, storageHeight);
    track.setFrameSize(width, height);
  }

  static boolean isFontAttachment(String fileName, String mimeType) {
    String mime = mimeType == null ? "" : mimeType.toLowerCase(Locale.US);
    if (mime.startsWith("font/") || mime.equals("application/font-sfnt")
        || mime.equals("application/vnd.ms-opentype") || mime.equals("application/x-font-ttf")
        || mime.equals("application/x-font-otf") || mime.equals("application/x-truetype-font"))
      return true;
    String name = fileName == null ? "" : fileName.toLowerCase(Locale.US);
    return name.endsWith(".ttf") || name.endsWith(".otf") || name.endsWith(".ttc") || name.endsWith(".otc");
  }

  @Override
  public synchronized void close() {
    if (closed) return;
    closed = true;
    for (Entry entry : tracks.values()) entry.track.close();
    tracks.clear();
    fonts.clear();
    totalFontBytes = 0;
    for (Slot slot : slots) {
      slot.key = null;
      slot.dirty = true;
    }
  }

  private static final class Entry {
    final LibassTrack track;
    final boolean embedded;
    LibassFrame last = new LibassFrame(1, null);

    Entry(LibassTrack track, boolean embedded) {
      this.track = track;
      this.embedded = embedded;
    }
  }

  private static final class Slot {
    String key;
    float position;
    long offsetUs;
    boolean dirty = true;
  }

  private static final class FontAttachment {
    final String name;
    final byte[] data;

    FontAttachment(String name, byte[] data) {
      this.name = name;
      this.data = data;
    }
  }
}
