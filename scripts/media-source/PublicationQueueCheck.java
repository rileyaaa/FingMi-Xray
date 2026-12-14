package androidx.media3.exoplayer.text;

import java.util.ArrayList;
import java.util.List;

public final class PublicationQueueCheck {
    private record Sub(String id, String uri, String language) {}
    private static int count;
    private static void check(boolean value) {
        count++;
        if (!value) throw new AssertionError("Publication #" + count);
    }
    private static List<Sub> merge(List<Sub> before, Sub after, boolean manual) {
        return PublicationQueue.merge(before, after, manual, Sub::id, Sub::uri);
    }

    public static void main(String[] args) {
        var original = new Sub("external:1", "fixture:1", "zh");
        var label = new Sub("external:1", "fixture:1", "zh-Hant");
        var generated = new Sub("translated:2", "fixture:2", "en");
        var input = List.of(original, generated);
        check(merge(input, label, true).equals(List.of(label, generated)));
        check(merge(input, label, false) == null);
        check(merge(input, original, false).equals(input));
        check(merge(input, new Sub("external:1", "fixture:other", ""), true) == null);
        check(merge(List.of(original, original), label, true) == null);
        check(merge(input, new Sub(" ", "fixture:x", ""), false) == null);
        check(merge(List.of(original), generated, false).equals(input));
        check(input.get(0) == original);
        var requests = new PublicationQueue<Sub, String>();
        var calls = new ArrayList<String>();
        check(requests.add(original, true, calls::add));
        var old = requests.current();
        check(requests.add(generated, false, calls::add));
        requests.cancel(true);
        check(calls.isEmpty() && requests.current().input() == generated);
        check(!requests.complete(old, "stale"));
        var current = requests.current();
        check(requests.add(label, true, calls::add));
        check(!requests.complete(null, "stale"));
        check(requests.complete(current, "translated"));
        check(!requests.complete(current, "duplicate"));
        check(requests.complete(requests.current(), "manual"));
        check(calls.equals(List.of("translated", "manual")));
        calls.clear();
        check(requests.add(generated, false, value -> {
            calls.add(value);
            requests.add(original, true, calls::add);
        }));
        var stale = requests.current();
        requests.cancel(false);
        check(calls.size() == 1 && calls.get(0) == null);
        check(!requests.complete(stale, "obsolete"));
        check(requests.complete(requests.current(), "new"));
        check(calls.get(1).equals("new"));
        calls.clear();
        for (int i = 0; i < 16; i++) check(requests.add(generated, i % 2 == 0, calls::add));
        check(!requests.add(label, false, calls::add));
        requests.cancel(false);
        check(calls.size() == 8 && calls.stream().allMatch(value -> value == null));
        check(requests.current() == null);
        System.out.println("OPEN_TV_SIDECAR_PUBLICATION " + count + " checks");
    }
}
