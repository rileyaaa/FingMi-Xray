package androidx.media3.ui;

import android.view.KeyEvent;
import androidx.media3.common.DiscMenuController;
import java.util.HashMap;
import java.util.function.Predicate;

/** Pair down/up by controller, key and down-time so held keys cannot activate a replacement disc. */
public final class DiscMenuKeyDispatcher {
    private record Press(DiscMenuController owner, long downTime, boolean accepted) {}
    private final HashMap<Integer, Press> presses = new HashMap<>();
    public void reset() {
        // Keep swallowed releases but retire their controller, rather than leaking an old UP.
        presses.replaceAll((key, press) -> new Press(null, press.downTime(), press.accepted()));
    }
    public boolean dispatch(KeyEvent event, DiscMenuController menu, Predicate<String> open) {
        int key = event.getKeyCode();
        Press press = presses.get(key);
        if (event.getAction() == KeyEvent.ACTION_UP) {
            if (press == null || press.downTime() != event.getDownTime()) return false;
            presses.remove(key);
            return press.accepted();
        }
        if (event.getAction() != KeyEvent.ACTION_DOWN) return false;
        if (event.getRepeatCount() > 0) {
            if (press == null || press.downTime() != event.getDownTime()) return false;
            if (press.owner() == menu && menu != null && menu.isActive()) {
                String direction = direction(key);
                if (direction != null) menu.sendAction(direction);
            }
            return press.accepted();
        }
        presses.remove(key);
        if (menu == null || event.isCanceled()) return false;
        boolean accepted;
        if (key == KeyEvent.KEYCODE_MENU) accepted = open.test("menu");
        else if (!menu.isActive()) return false;
        else {
            String action = direction(key);
            if (action == null) action = switch (key) {
                case KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> "select";
                case KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_ESCAPE -> "prev";
                default -> null;
            };
            accepted = action != null && menu.sendAction(action);
        }
        if (accepted) presses.put(key, new Press(menu, event.getDownTime(), true));
        return accepted;
    }
    private static String direction(int key) {
        return switch (key) {
            case KeyEvent.KEYCODE_DPAD_LEFT -> "left";
            case KeyEvent.KEYCODE_DPAD_RIGHT -> "right";
            case KeyEvent.KEYCODE_DPAD_UP -> "up";
            case KeyEvent.KEYCODE_DPAD_DOWN -> "down";
            default -> null;
        };
    }
}
