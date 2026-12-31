package androidx.media3.extractor.mkv;

import androidx.media3.extractor.SeekMap;
import java.util.List;
import java.util.Map;

/** A per-item, single-version seek map. Weak, unknown or ambiguous validators never hit. */
final class CueMapCache {
    private String tag;
    private SeekMap map;
    private long revision;

    static String strongTag(Map<String, List<String>> headers) {
        String found = null;
        for (Map.Entry<String, List<String>> row : headers.entrySet()) {
            if (!"ETag".equalsIgnoreCase(row.getKey())) continue;
            if (found != null || row.getValue() == null || row.getValue().size() != 1) return null;
            String value = row.getValue().get(0);
            if (value == null) return null;
            value = value.trim();
            if (value.length() < 3 || value.charAt(0) != '"' || value.charAt(value.length() - 1) != '"')
                return null;
            for (int i = 1; i < value.length() - 1; i++) {
                char c = value.charAt(i);
                if (c < 0x21 || c == '"' || c == 0x7f || c > 0xff) return null;
            }
            found = value;
        }
        return found;
    }

    synchronized Snapshot open(String version) {
        if (version == null || !version.equals(tag)) {
            revision++;
            map = null;
            tag = version;
        }
        return new Snapshot(revision, map);
    }

    final class Snapshot {
        final SeekMap cached;
        private final long owner;

        Snapshot(long owner, SeekMap cached) {
            this.owner = owner;
            this.cached = cached;
        }

        SeekMap observe(SeekMap actual) {
            if (!actual.isSeekable()) {
                if (cached != null) {
                    if (cached.getDurationUs() == actual.getDurationUs()) return cached;
                    synchronized (CueMapCache.this) {
                        if (owner == revision && map == cached) {
                            revision++;
                            map = null;
                        }
                    }
                }
                return actual;
            }
            synchronized (CueMapCache.this) {
                if (owner == revision && tag != null && !actual.isEstimated() && actual.getDurationUs() > 0)
                    map = actual;
            }
            return actual;
        }
    }
}
