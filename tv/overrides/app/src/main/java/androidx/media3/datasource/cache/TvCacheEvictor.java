/*
 * Copyright (C) 2016 The Android Open Source Project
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
// TV adaptation of official AndroidX 1.11.1: runtime limit under the cache monitor.
package androidx.media3.datasource.cache;

import androidx.media3.common.C;
import androidx.media3.common.util.UnstableApi;
import java.util.TreeSet;

/** Evicts least recently used cache files first. */
@UnstableApi
public final class TvCacheEvictor implements CacheEvictor {

  private volatile long maxBytes;
  private volatile Cache owner;
  private final TreeSet<CacheSpan> leastRecentlyUsed;

  private long currentSize;

  public TvCacheEvictor(long maxBytes) {
    if (maxBytes < 0) throw new IllegalArgumentException("Negative cache limit");
    this.maxBytes = maxBytes;
    this.leastRecentlyUsed = new TreeSet<>(TvCacheEvictor::compare);
  }

  /** Re-evaluate limits under the same monitor used by SimpleCache callbacks. */
  public void setMaxBytes(long next) {
    if(next<0)throw new IllegalArgumentException("Negative cache limit");
    maxBytes=next;
    Cache cache=owner;
    if(cache!=null)synchronized(cache){evictCache(cache,0);}
  }

  @Override
  public boolean requiresCacheSpanTouches() {
    return true;
  }

  @Override
  public void onCacheInitialized() {
    // Do nothing.
  }

  @Override
  public void onStartFile(Cache cache, String key, long position, long length) {
    owner=cache;
    if (length != C.LENGTH_UNSET) {
      evictCache(cache, length);
    }
  }

  @Override
  public void onSpanAdded(Cache cache, CacheSpan span) {
    owner=cache;
    leastRecentlyUsed.add(span);
    currentSize += span.length;
    evictCache(cache, 0);
  }

  @Override
  public void onSpanRemoved(Cache cache, CacheSpan span) {
    owner=cache;
    leastRecentlyUsed.remove(span);
    currentSize -= span.length;
  }

  @Override
  public void onSpanTouched(Cache cache, CacheSpan oldSpan, CacheSpan newSpan) {
    onSpanRemoved(cache, oldSpan);
    onSpanAdded(cache, newSpan);
  }

  private void evictCache(Cache cache, long requiredSpace) {
    while (requiredSpace > maxBytes - currentSize && !leastRecentlyUsed.isEmpty()) {
      cache.removeSpan(leastRecentlyUsed.first());
    }
  }

  private static int compare(CacheSpan lhs, CacheSpan rhs) {
    long lastTouchTimestampDelta = lhs.lastTouchTimestamp - rhs.lastTouchTimestamp;
    if (lastTouchTimestampDelta == 0) {
      // Use the standard compareTo method as a tie-break.
      return lhs.compareTo(rhs);
    }
    return lhs.lastTouchTimestamp < rhs.lastTouchTimestamp ? -1 : 1;
  }
}
