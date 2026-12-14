package androidx.media3.mpvplayer;

import com.fongmi.android.tv.player.media.ConcatenatingUrl;

public final class EdlFormatCheck {
    public static String source(int n) {
        return n % 2 == 0 ? "local:第一聲部?x=1%2520%26%2B&y=%2A%2A%2A#測試"
                : "local:second%2Fpart;v=7?x=|||&y=%7C%7C%7C#B";
    }

    public static String timeline(int count) {
        var parts = new MpvEdlParts();
        for (int i = 0; i < count; i++) parts.add(source(i), 600);
        return parts.encode();
    }

    private static void reject(Runnable work) {
        try { work.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Expected rejection");
    }

    public static void main(String[] args) {
        var parts = new MpvEdlParts();
        reject(parts::encode);
        reject(() -> parts.add("a***b", 1));
        reject(() -> parts.add("", 1));
        reject(() -> parts.add("local:zero", 0));
        reject(() -> parts.add("local:unclosed ", 1));
        reject(() -> parts.add("local:negative", -1));
        parts.add(source(0), 7);
        reject(parts::encode);
        parts.add(source(1), Long.MAX_VALUE / 1000 - 7);
        var encoded = parts.encode();
        reject(() -> parts.add("local:too-long", 1));
        if (!encoded.equals(parts.encode()) || ConcatenatingUrl.parse(encoded).get(1).durationMs() != Long.MAX_VALUE / 1000 - 7)
            throw new AssertionError("Timeline mutated");
        int count = 0;
        for (int size = 2; size <= 32; size++) {
            var parsed = ConcatenatingUrl.parse(timeline(size));
            if (parsed.size() != size) throw new AssertionError("Size");
            for (int i = 0; i < size; i++) {
                if (!source(i).equals(parsed.get(i).url()) || parsed.get(i).durationMs() != 600)
                    throw new AssertionError("Boundary or encoded URI changed");
                count++;
            }
        }
        System.out.println("OPEN_TV_EDL " + count + " application segments; encoded URLs, bounds and Unicode");
    }
}
