// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import java.util.function.IntConsumer;

/**
 * One menu per playback engine. Each title load receives its own ticket;
 * input completions from an earlier volume must not mutate another's UI.
 * Selection compares identity, not just the same index on a different disc.
 */
public class DiscMenuController {
    public interface Listener extends Player.Listener {
        default void onDiscMenuStateChanged(DiscMenuState state) {}
        default void onMediaEditionsChanged(List<MediaEdition> editions) {}
    }
    public enum OpenResult { OPENED, RUNTIME_MISSING, UNAVAILABLE, TIMED_OUT }
    private final ArrayList<Listener> listeners = new ArrayList<>();
    private DiscMenuState state = DiscMenuState.EMPTY;
    private List<MediaEdition> editions = List.of();
    private volatile Object owner;
    private IntConsumer pick;

    public final void observe(Player.Listener listener) {
        if (listener instanceof Listener ui && !listeners.contains(ui)) listeners.add(ui);
    }
    public final void detach(Listener listener) { listeners.remove(listener); }
    public final DiscMenuState state() { return state; }
    public final List<MediaEdition> editions() { return editions; }
    public final boolean isActive() { return state.phase == DiscMenuState.PHASE_ACTIVE; }
    public final boolean supportsPointer() { return isActive(); }
    public final boolean isNavigationPlayback() { return state.navigationPlaybackOngoing; }
    public final boolean isStarted() { return owner != null; }

    protected final Object begin(IntConsumer request) {
        owner = new Object();
        pick = request;
        editions = List.of();
        Object ticket = owner;
        announce(DiscMenuState.EMPTY, true);
        return ticket;
    }

    protected final boolean current(Object ticket) { return ticket != null && ticket == owner; }

    protected final void retire() {
        if (owner == null) return;
        owner = null;
        pick = null;
        editions = List.of();
        announce(DiscMenuState.EMPTY, true);
    }

    protected final void publish(Object ticket, List<MediaEdition> choices) {
        if (!current(ticket) || choices.isEmpty() || !editions.isEmpty()) return;
        int selected = -1;
        for (int i = 0; i < choices.size(); i++) {
            if (choices.get(i).selected) {
                if (selected >= 0) throw new IllegalArgumentException("Multiple selected editions");
                selected = i;
            }
        }
        if (selected == -1) throw new IllegalArgumentException("Missing selected edition");
        editions = List.copyOf(choices);
        announce(new DiscMenuState(true, DiscMenuState.PHASE_IDLE, selected), true);
    }

    private void announce(DiscMenuState next, boolean options) {
        state = next;
        for (Listener observer : new ArrayList<>(listeners)) {
            if (state != next) break;
            if (!listeners.contains(observer)) continue;
            observer.onDiscMenuStateChanged(next);
            if (options && state == next && listeners.contains(observer)) observer.onMediaEditionsChanged(editions);
        }
    }

    public final boolean open(String intent, Consumer<OpenResult> done) {
        if (editions.isEmpty() || !("menu".equals(intent) || "title-menu".equals(intent) || "popup".equals(intent)))
            return false;
        Object ticket = owner;
        DiscMenuState opening = new DiscMenuState(true, DiscMenuState.PHASE_OPENING, state.cursor);
        announce(opening, false);
        if (current(ticket) && state == opening)
            announce(new DiscMenuState(true, DiscMenuState.PHASE_ACTIVE, opening.cursor), false);
        done.accept(current(ticket) && isActive() ? OpenResult.OPENED : OpenResult.UNAVAILABLE);
        return true;
    }

    public final boolean selectEdition(MediaEdition edition) {
        if (edition == null || !editions.contains(edition)) return false;
        Object ticket = owner;
        dismiss();
        if (current(ticket) && !edition.selected) pick.accept(edition.index);
        return true;
    }

    private void dismiss() {
        if (!state.navigationPlaybackOngoing) return;
        for (int i = 0; i < editions.size(); i++) if (editions.get(i).selected) {
            announce(new DiscMenuState(true, DiscMenuState.PHASE_IDLE, i), false);
            return;
        }
    }

    public final boolean position(int row) {
        if (!isActive() || row < 0 || row >= editions.size()) return false;
        if (row != state.cursor) announce(new DiscMenuState(true, DiscMenuState.PHASE_ACTIVE, row), false);
        return true;
    }

    public final boolean sendAction(String action) {
        if (!isActive()) return false;
        return switch (action) {
            case "left", "up" -> position((state.cursor + editions.size() - 1) % editions.size());
            case "right", "down" -> position((state.cursor + 1) % editions.size());
            case "prev" -> { dismiss(); yield true; }
            case "select" -> selectEdition(editions.get(state.cursor));
            default -> false;
        };
    }
}
