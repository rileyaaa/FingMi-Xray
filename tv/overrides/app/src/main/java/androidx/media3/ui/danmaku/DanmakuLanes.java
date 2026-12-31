package androidx.media3.ui.danmaku;

import java.util.ArrayList;
import java.util.List;

/** Deterministic collision checks in the playback clock, not wall time. */
final class DanmakuLanes {
    record Row(Danmaku comment, long start, long end, int lane, int span, float width, float size) {
        boolean moving() {
            return comment.type == Danmaku.TYPE_SCROLL || comment.type == Danmaku.TYPE_REVERSE;
        }
        float x(int viewport, long ms) {
            if (!moving()) return (viewport - width) / 2;
            float travel = (viewport + width) * ((float) (ms - start) / (end - start));
            return comment.type == Danmaku.TYPE_REVERSE ? travel - width : viewport - travel;
        }
    }

    private final ArrayList<Row> active = new ArrayList<>();

    static long clock(long position, long offset) {
        if (position < 0 || position > Long.MAX_VALUE / 1000 || offset > position ||
                offset < position - Long.MAX_VALUE / 1000) return -1;
        return position - offset;
    }

    static int lowerBound(List<Danmaku> rows, long start) {
        int lo = 0, hi = rows.size();
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (rows.get(mid).timeMs < start) lo = mid + 1;
            else hi = mid;
        }
        return lo;
    }

    void clear() { active.clear(); }
    List<Row> rows() { return active; }
    void advance(long ms) { active.removeIf(row -> row.end <= ms); }

    boolean add(Danmaku item, long at, long duration, int viewport, float width, float size,
                int totalLines, int allowedLines, int max, float spacing, float rowHeight) {
        if (at < 0 || duration <= 0 || at > Long.MAX_VALUE - duration || viewport <= 0 ||
                !(width > 0 && Float.isFinite(width)) || !(size > 0 && Float.isFinite(size)) ||
                active.size() >= max || totalLines <= 0 || !(rowHeight > 0)) return false;
        int span = Math.min(totalLines, Math.max(1, (int) Math.ceil(size * 1.12f / rowHeight)));
        int lines = Math.min(totalLines - span + 1, allowedLines);
        boolean bottom = item.type == Danmaku.TYPE_BOTTOM || item.type == Danmaku.TYPE_SUBTITLE;
        for (int i = 0; i < lines; i++) {
            int lane = bottom ? totalLines - i - span : i;
            Row proposed = new Row(item, at, at + duration, lane, span, width, size);
            if (!fits(proposed, viewport, spacing)) continue;
            active.add(proposed);
            return true;
        }
        return false;
    }

    private boolean fits(Row next, int viewport, float gap) {
        for (Row prior : active) {
            if (prior.lane + prior.span <= next.lane || next.lane + next.span <= prior.lane || prior.end <= next.start) continue;
            if (!prior.moving() || next.comment.type != prior.comment.type || prior.start > next.start) return false;
            // Motion is linear. Enough separation at both ends implies enough along the interval.
            long until = Math.min(next.end, prior.end);
            if (distance(prior, next, viewport, next.start) < gap || distance(prior, next, viewport, until) < gap) return false;
        }
        return true;
    }

    private static float distance(Row prior, Row next, int viewport, long when) {
        if (next.comment.type == Danmaku.TYPE_REVERSE) return prior.x(viewport, when) - next.x(viewport, when) - next.width;
        return next.x(viewport, when) - prior.x(viewport, when) - prior.width;
    }
}
