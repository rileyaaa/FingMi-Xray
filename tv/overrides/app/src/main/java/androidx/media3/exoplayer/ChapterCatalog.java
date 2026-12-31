package androidx.media3.exoplayer;

import androidx.media3.common.MediaChapter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** Clip-relative, source-scoped chapter rows for TV selection and previous/next commands. */
final class ChapterCatalog {
    private static final int MAX_ENTRIES = 4096;
    private final long startUs;
    private final long endUs;
    private final TreeMap<Long, String> titles = new TreeMap<>();
    private long leftAnchor = -1;
    private long leftEnd = -1;
    private String leftTitle;
    private final Object token = new Object();
    private List<MediaChapter> rows;

    ChapterCatalog(long startUs, long endUs) {
        this.startUs = Math.max(0, startUs);
        this.endUs = endUs < 0 ? Long.MAX_VALUE : endUs;
    }

    void add(long ms, long untilMs, boolean hidden, String title) {
        if (hidden || ms < 0 || ms > (Long.MAX_VALUE - 999) / 1000 || endUs <= startUs) return;
        long timestamp = ms * 1000;
        if (timestamp >= endUs) return;
        if (title != null && title.length() > 16384) title = null;
        if (timestamp < startUs) {
            if (timestamp > leftAnchor) {
                leftAnchor = timestamp;
                leftEnd = untilMs < 0 || untilMs > Long.MAX_VALUE / 1000 ? Long.MAX_VALUE : untilMs * 1000;
                leftTitle = title;
            }
            return;
        }
        long timeUs = timestamp - startUs;
        if (!titles.containsKey(timeUs) || titles.get(timeUs) == null) titles.put(timeUs, title);
        if (titles.size() > MAX_ENTRIES) titles.pollLastEntry();
    }

    List<MediaChapter> at(long positionMs) {
        if (rows == null) {
            if (leftAnchor >= 0 && leftEnd > startUs && !titles.containsKey(0L)) {
                titles.put(0L, leftTitle);
                if (titles.size() > MAX_ENTRIES) titles.pollLastEntry();
            }
            rows = new ArrayList<>(titles.size());
            for (Map.Entry<Long, String> e : titles.entrySet()) {
                rows.add(new MediaChapter(token, rows.size(), e.getValue(), e.getKey(), false));
            }
            titles.clear();
        }
        int lo = 0, hi = rows.size();
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if ((rows.get(mid).timeUs + 999) / 1000 <= positionMs) lo = mid + 1;
            else hi = mid;
        }
        if (lo == 0) return Collections.unmodifiableList(rows);
        List<MediaChapter> result = new ArrayList<>(rows);
        result.set(lo - 1, result.get(lo - 1).withSelection(true));
        return Collections.unmodifiableList(result);
    }

    long seekMs(MediaChapter row) {
        if (row == null || rows == null || row.index >= rows.size() || !rows.get(row.index).sameEntry(row)) return -1;
        return (row.timeUs + 999) / 1000;
    }
}
