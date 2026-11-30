// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import androidx.media3.common.C;
import androidx.media3.common.Timeline;
import androidx.media3.exoplayer.source.ForwardingTimeline;

/** Retain the logical window but distinguish periods of independently prepared editions. */
final class IsoEditionTimeline extends ForwardingTimeline {
  private final IsoEditionOwnership.Child<?> child;
  IsoEditionTimeline(IsoEditionOwnership.Child<?> child, Timeline timeline) {
    super(timeline);
    this.child = child;
  }
  @Override public Period getPeriod(int index, Period period, boolean setIds) {
    timeline.getPeriod(index, period, setIds);
    if (setIds) period.uid = child.wrap(timeline.getUidOfPeriod(index));
    return period;
  }
  @Override public int getIndexOfPeriod(Object uid) {
    Object raw = child.unwrap(uid);
    return raw == null ? C.INDEX_UNSET : timeline.getIndexOfPeriod(raw);
  }
  @Override public Object getUidOfPeriod(int index) { return child.wrap(timeline.getUidOfPeriod(index)); }
}
