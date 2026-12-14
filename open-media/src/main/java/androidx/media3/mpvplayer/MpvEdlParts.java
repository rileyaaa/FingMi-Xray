package androidx.media3.mpvplayer;

/** Exact encoded URI spelling matters for expiring query parameters, fragments and Unicode. */
final class MpvEdlParts {
    private final StringBuilder data = new StringBuilder();
    private long total;
    private int count;

    void add(String uri, long durationMs) {
        // This is the TV application's concatenation envelope. Preserve encoded
        // delimiters and literal pipes, but an unescaped *** is not representable.
        if (uri.isEmpty() || !uri.trim().equals(uri) || uri.contains("***")
                || durationMs <= 0 || durationMs > Long.MAX_VALUE / 1000 - total)
            throw new IllegalArgumentException("Invalid timeline segment");
        if (count++ != 0) data.append("***");
        data.append(uri).append("|||").append(durationMs);
        total += durationMs;
    }

    String encode() {
        if (count < 2) throw new IllegalArgumentException("Not a concatenated item");
        return data.toString();
    }
}
