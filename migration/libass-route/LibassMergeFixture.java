// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source;

import androidx.media3.common.C;
import androidx.media3.common.TrackGroup;
import androidx.media3.exoplayer.LoadingInfo;
import androidx.media3.exoplayer.SeekParameters;
import androidx.media3.exoplayer.trackselection.ExoTrackSelection;

/** Test children supply real TrackGroups; actual MergingMediaPeriod builds aliases and offsets. */
public final class LibassMergeFixture {
  private LibassMergeFixture() {}
  public static TrackGroupArray merge(TrackGroupArray a, TrackGroupArray b, long offsetA, long offsetB) {
    MergingMediaPeriod merged = new MergingMediaPeriod(new DefaultCompositeSequenceableLoaderFactory(),
        new long[] {offsetA, offsetB}, new Child(a), new Child(b));
    final boolean[] ready = {false};
    merged.prepare(new MediaPeriod.Callback() {
      @Override public void onPrepared(MediaPeriod period) { ready[0] = period == merged; }
      @Override public void onContinueLoadingRequested(MediaPeriod period) {}
    }, 0);
    if (!ready[0]) throw new AssertionError("actual merged period not prepared");
    return merged.getTrackGroups();
  }
  private static final class Child implements MediaPeriod {
    final TrackGroupArray groups;
    Child(TrackGroupArray groups) { this.groups = groups; }
    @Override public void prepare(Callback callback, long us) { callback.onPrepared(this); }
    @Override public void maybeThrowPrepareError() {}
    @Override public TrackGroupArray getTrackGroups() { return groups; }
    @Override public long selectTracks(ExoTrackSelection[] selections, boolean[] retain, SampleStream[] streams,
        boolean[] reset, long positionUs) { throw new AssertionError("fixture does not select samples"); }
    @Override public void discardBuffer(long positionUs, boolean keyframe) {}
    @Override public long readDiscontinuity() { return C.TIME_UNSET; }
    @Override public long seekToUs(long us) { return us; }
    @Override public long getAdjustedSeekPositionUs(long us, SeekParameters params) { return us; }
    @Override public long getBufferedPositionUs() { return C.TIME_END_OF_SOURCE; }
    @Override public long getNextLoadPositionUs() { return C.TIME_END_OF_SOURCE; }
    @Override public boolean continueLoading(LoadingInfo info) { return false; }
    @Override public boolean isLoading() { return false; }
    @Override public void reevaluateBuffer(long positionUs) {}
  }
}
