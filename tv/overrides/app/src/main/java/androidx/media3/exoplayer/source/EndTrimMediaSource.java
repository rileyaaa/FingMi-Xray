package androidx.media3.exoplayer.source;

import android.os.Handler;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Timeline;
import androidx.media3.exoplayer.upstream.Allocator;
import java.util.ArrayList;
import java.util.Objects;

/** Dynamic end trim for a single, seekable on-demand period. Multi-window, live,
 * ad-supported and dynamic sources keep the TV controller's existing fallback. */
public final class EndTrimMediaSource extends WrappingMediaSource {
    private final ArrayList<ClippingMediaPeriod> periods = new ArrayList<>();
    private volatile Handler handler;
    private volatile long trimMs;
    private volatile long resumeMs = C.TIME_UNSET;
    private volatile PlaybackBounds bounds;
    private Timeline source;
    private int unwrapped;

    public EndTrimMediaSource(MediaSource child, long trimMs) {
        super(child);
        this.trimMs = Math.max(0, trimMs);
    }

    public long getEndTrimDurationMs() { return trimMs; }

    public long getOriginalDurationMs() {
        var state = bounds;
        return state == null ? C.TIME_UNSET : state.originalUs / 1000;
    }

    public boolean isEndTrimActive() {
        var state = bounds;
        return state != null && state.active();
    }

    public void setEndTrimDurationMs(long value) {
        value = Math.max(0, value);
        if (trimMs == value) return;
        trimMs = value;
        update();
    }

    public void setDefaultPositionMs(long value) {
        if (value < 0) value = C.TIME_UNSET;
        if (resumeMs == value) return;
        resumeMs = value;
        update();
    }

    private void update() {
        Handler target = handler;
        if (target != null) target.post(() -> {
            if (target == handler && source != null) publish(source);
        });
    }

    @Override protected void prepareSourceInternal() {
        handler = new Handler(Objects.requireNonNull(Looper.myLooper()));
        super.prepareSourceInternal();
    }

    @Override public Timeline getInitialTimeline() {
        Timeline initial = super.getInitialTimeline();
        if (initial == null) return null;
        var state = describe(initial);
        return state == null ? initial : new BoundedTimeline(initial, state);
    }

    @Override protected void onChildSourceInfoRefreshed(Timeline timeline) {
        source = timeline;
        publish(timeline);
    }

    private PlaybackBounds describe(Timeline timeline) {
        if (timeline.getWindowCount() != 1 || timeline.getPeriodCount() != 1) return null;
        var window = timeline.getWindow(0, new Timeline.Window());
        if (window.isPlaceholder || window.isLive() || window.isDynamic || !window.isSeekable ||
                window.durationUs <= 0 || window.positionInFirstPeriodUs < 0) return null;
        var period = timeline.getPeriod(0, new Timeline.Period());
        if (period.isPlaceholder || period.getAdGroupCount() != 0) return null;
        return new PlaybackBounds(window.durationUs, window.positionInFirstPeriodUs, trimMs, resumeMs);
    }

    private void publish(Timeline timeline) {
        var state = unwrapped == 0 ? describe(timeline) : null;
        for (var period : periods) period.updateClipping(0, state == null ? C.TIME_END_OF_SOURCE : state.periodEndUs);
        bounds = state;
        refreshSourceInfo(state == null ? timeline : new BoundedTimeline(timeline, state));
    }

    @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long positionUs) {
        MediaPeriod child = super.createPeriod(id, allocator, positionUs);
        var state = bounds;
        if (state == null || id.isAd()) {
            unwrapped++;
            return child;
        }
        var clipped = new ClippingMediaPeriod(child, false, 0, state.periodEndUs);
        periods.add(clipped);
        return clipped;
    }

    @Override public void releasePeriod(MediaPeriod period) {
        if (periods.remove(period)) {
            super.releasePeriod(((ClippingMediaPeriod) period).mediaPeriod);
        } else {
            unwrapped--;
            super.releasePeriod(period);
        }
    }

    @Override protected void releaseSourceInternal() {
        handler = null;
        bounds = null;
        periods.clear();
        source = null;
        unwrapped = 0;
        super.releaseSourceInternal();
    }

    private static final class BoundedTimeline extends ForwardingTimeline {
        private final PlaybackBounds state;
        BoundedTimeline(Timeline source, PlaybackBounds state) {
            super(source);
            this.state = state;
        }

        @Override public Window getWindow(int index, Window target, long projectionUs) {
            super.getWindow(index, target, projectionUs);
            target.durationUs = state.windowUs;
            target.defaultPositionUs = state.position(target.defaultPositionUs);
            return target;
        }

        @Override public Period getPeriod(int index, Period target, boolean ids) {
            super.getPeriod(index, target, ids);
            if (state.active()) target.durationUs = state.periodEndUs;
            return target;
        }
    }
}
