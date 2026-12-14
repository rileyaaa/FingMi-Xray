// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

public final class DiscMenuCheck extends DiscMenuController {
    private int decisions;

    private void expect(boolean value) {
        if (!value) throw new AssertionError("case " + decisions);
        decisions++;
    }

    private static List<MediaEdition> choices(int count) {
        return java.util.stream.IntStream.range(0, count)
                .mapToObj(i -> new MediaEdition(i, "Test " + i, i == count - 1, C.TIME_UNSET)).toList();
    }

    private void run() {
        AtomicInteger chosen = new AtomicInteger(-1);
        var stale = choices(2);
        Object previous = begin(chosen::set);
        publish(previous, stale);
        expect(selectEdition(stale.get(0)) && chosen.get() == 0);
        Object current = begin(chosen::set);
        publish(previous, stale);
        expect(editions().isEmpty());
        var valid = choices(140);
        publish(current, valid);
        expect(!selectEdition(stale.get(1)));
        expect(open("popup", r -> expect(r == OpenResult.OPENED)));
        for (int k = 0; k < 1500; k++) {
            expect(sendAction("right") && state().cursor == k % valid.size());
            expect(sendAction("up") && state().cursor == (k + valid.size() - 1) % valid.size());
            expect(sendAction("down"));
        }
        expect(position(111));
        expect(!position(-1) && !position(140));
        expect(sendAction("select") && chosen.get() == 111 && !isActive());
        expect(open("title-menu", r -> expect(r == OpenResult.OPENED)));
        expect(sendAction("prev") && !isActive() && chosen.get() == 111);
        Listener cancel = new Listener() {
            @Override public void onDiscMenuStateChanged(DiscMenuState state) {
                if (state.phase == DiscMenuState.PHASE_OPENING) retire();
            }
        };
        observe(cancel);
        expect(open("menu", r -> expect(r == OpenResult.UNAVAILABLE)));
        expect(!isStarted() && !isActive() && editions().isEmpty() && !sendAction("select"));
        detach(cancel);
        publish(current, valid);
        expect(editions().isEmpty() && !selectEdition(valid.get(111)));
        System.out.println("OPEN_DISC_MENU " + decisions + " stale selections, cursor, back and cancellation");
    }

    public static void main(String[] args) { new DiscMenuCheck().run(); }
}
