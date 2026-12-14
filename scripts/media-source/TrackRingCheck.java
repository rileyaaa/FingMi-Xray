package androidx.media3.common.util;

import java.util.Collections;
import java.util.List;
import java.util.Objects;

public final class TrackRingCheck {
    static int checks;
    static void same(Object actual, Object want) {
        checks++;
        if (!Objects.equals(actual, want)) throw new AssertionError(actual + " vs " + want);
    }

    public static void main(String[] args) {
        TrackRing<String> empty = new TrackRing<>();
        same(empty.cycle(null, true, true), List.of());
        for (int selected : new int[]{-1, 0, 2}) {
            var ring = new TrackRing<String>();
            ring.add("zh", "Chinese", selected == 0);
            ring.add("es", null, false);
            ring.add("en", "English", selected == 2);
            for (var id : new String[]{"es", "2", "0", "018", "-1", "other", "", "2147483648", null})
                same(ring.select(id), null);
            same(ring.select("1"), "Chinese");
            same(ring.select("3"), "English");
            same(ring.select("en"), "English");
            same(ring.cycle(null, true, true), Collections.singletonList(
                    selected == 2 ? null : selected == 0 ? "English" : "Chinese"));
            same(ring.cycle(null, false, true), Collections.singletonList(
                    selected == 0 ? null : selected == 2 ? "Chinese" : "English"));
            same(ring.cycle(List.of("es"), true, true), List.of());
            same(ring.cycle(List.of("en", "en", "zh", "es"), true, false), List.of(
                    selected == 2 ? "Chinese" : "English"));
            same(ring.cycle(List.of("en","zh"), false, false), List.of(
                    selected == 0 ? "English" : "Chinese"));
            same(ring.cycle(null, true, false), List.of(selected == 0 ? "English" : "Chinese"));
        }
        TrackRing<Integer> ids = new TrackRing<>();
        ids.add("2", 1, true);
        ids.add("v", 2, false);
        same(ids.select("2"), 1);
        ids.add("2", 3, false);
        same(ids.select("2"), null);
        same(ids.select("3"), 3);
        System.out.println("OPEN_TV_TRACK_COMMAND " + checks + " exact IDs and supported row moves");
    }
}
