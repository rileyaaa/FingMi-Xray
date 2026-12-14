package androidx.media3.exoplayer.trackselection;

import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.function.Function;
import java.util.function.Predicate;

/** Run production policy without constructing fake Android or Media3 objects. */
public final class TextSelectionCheck {
    private record Source(Object marker, String id, String uri) {}
    private static void check(boolean value) { if (!value) throw new AssertionError(); }

    private static void preload() throws Exception {
        Object first = new Object();
        var owner = new Source(first, "2", "local:test");
        var copy = new Source(first, "2", "local:test");
        var next = new Source(new Object(), "2", "local:test");
        var slot = new AudioPreloadSlot<Source, String, String>(Source::equals);
        slot.set(owner, String::trim);
        check("Mandarin".equals(slot.resolve(copy, " Mandarin  ")));
        check(!slot.update(next, String::trim) && !slot.clearIfCurrent(next));
        check(slot.resolve(next, "x") == null);
        check(slot.resolve(new Source(first, "1", "local:test"), "x") == null);
        check(slot.resolve(new Source(first, "2", "local:other"), "x") == null);
        for (int reset = 0; reset < 4; ++reset) {
            var start = new CountDownLatch(1);
            var release = new CountDownLatch(1);
            Function<String,String> slow = value -> {
                start.countDown();
                try { check(release.await(3, TimeUnit.SECONDS)); }
                catch (InterruptedException e) { throw new AssertionError(e); }
                return "old";
            };
            slot.set(owner, slow);
            FutureTask<String> result = new FutureTask<>(() -> slot.resolve(copy, "before"));
            new Thread(result).start();
            check(start.await(3, TimeUnit.SECONDS));
            // Reset, replace, mutate, then re-publish exactly the same inputs.
            if (reset == 0) slot.clear();
            if (reset == 1) slot.set(next, String::trim);
            if (reset == 2) check(slot.update(copy, String::trim));
            if (reset == 3) slot.set(owner, slow);
            release.countDown();
            check(result.get(3, TimeUnit.SECONDS) == null);
        }
        check(slot.clearIfCurrent(copy));
        check(slot.resolve(owner, "x") == null);
    }

    public static void main(String[] args) throws Exception {
        preload();
        List<String> all = Arrays.asList("CN", "Translated", "TW");
        Predicate<String> allowed = value -> !value.equals("Translated");
        int scenarios = 0;
        for (int mask = 0; mask < 8; ++mask) {
            var ready = new java.util.ArrayList<String>();
            for (int i = 0; i < 3; ++i) if ((mask & (1 << i)) != 0) ready.add(all.get(i));
            for (String primary : Arrays.asList(null, "CN", "TW"))
                for (String manual : Arrays.asList(null, "TW", "CN", "Translated", "absent"))
                    for (boolean auto : new boolean[]{true,false}) {
                        var choice = new CaptionChoice<>(primary, manual, ready, auto ? allowed : null);
                        if (primary != null) check(primary.equals(choice.primary));
                        if (choice.secondary != null) {
                            check(choice.primary != null && !choice.primary.equals(choice.secondary));
                            check(ready.contains(choice.secondary));
                            if (manual != null) check(manual.equals(choice.secondary));
                            else check(auto && allowed.test(choice.secondary));
                        }
                        if (manual != null && ready.contains(manual)) {
                            if (primary == null || manual.equals(primary))
                                check(manual.equals(choice.primary) && choice.secondary == null);
                            else check(manual.equals(choice.secondary));
                        } else if (manual != null || !auto || primary == null) check(choice.secondary == null);
                        else {
                            String candidate = ready.stream().filter(allowed).filter(v -> !primary.equals(v)).findFirst().orElse(null);
                            check(java.util.Objects.equals(candidate, choice.secondary));
                        }
                        scenarios++;
                    }
        }
        System.out.println("OPEN_TRACK_POLICY " + scenarios + " captions; preload ownership + 4 in-flight replacements");
    }
}
