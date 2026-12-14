package androidx.media3.extractor.mkv;

import androidx.media3.extractor.SeekMap;
import java.util.List;
import java.util.Map;

public final class CueMapCacheCheck {
    private record Index(boolean isSeekable, long getDurationUs, boolean isEstimated) implements SeekMap {
        @Override public SeekPoints getSeekPoints(long timeUs) { throw new AssertionError("Should not seek"); }
    }
    private static int assertions;
    private static void require(boolean ok) {
        if (!ok) throw new AssertionError("Wrong MKV cue ownership");
        assertions++;
    }

    public static void main(String[] args) {
        String strong = CueMapCache.strongTag(Map.of("eTag", List.of("  \"a,b\" ")));
        require("\"a,b\"".equals(strong));
        require(CueMapCache.strongTag(Map.of("etag", List.of(strong, strong))) == null);
        require(CueMapCache.strongTag(Map.of("etag", List.of(strong), "ETag", List.of(strong))) == null);
        for (String s : List.of("a", "W/\"a\"", "\"\"", "\"a\" , \"b\"", "\"a b\"", "\"a\tb\""))
            require(CueMapCache.strongTag(Map.of("ETag", List.of(s))) == null);
        CueMapCache cache = new CueMapCache();
        for (int i = 1; i <= 512; i++) {
            Index valid = new Index(true, i, false);
            Index no = new Index(false, i, false);
            CueMapCache.Snapshot initial = cache.open(strong);
            require(initial.cached == null);
            require(initial.observe(new Index(true, i, true)).isEstimated());
            require(cache.open(strong).cached == null);
            require(initial.observe(valid) == valid);
            CueMapCache.Snapshot replay = cache.open(strong);
            require(replay.cached == valid);
            require(replay.observe(no) == valid);
            Index drift = new Index(false, i + 1L, false);
            require(replay.observe(drift) == drift);
            require(cache.open(strong).cached == null);
            require(cache.open("\"new\"").cached == null);
            require(cache.open(strong).cached == null);
            initial.observe(valid);
            require(cache.open(strong).cached == null);
            cache.open(null).observe(valid);
            require(cache.open(null).cached == null);
        }
        System.out.println("OPEN_MKV_CUES " + assertions + " strong validators, stale owners and duration changes");
    }
}
