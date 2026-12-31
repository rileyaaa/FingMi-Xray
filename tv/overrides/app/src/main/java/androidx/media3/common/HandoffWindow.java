package androidx.media3.common;

/** Destructive bit selection ensures late readiness cannot reapply an older setting. */
final class HandoffWindow {
    static final int SPEED = 1, REPEAT = 2, SHUFFLE = 4, VOLUME = 8, PLAY = 16;
    private int pending;

    HandoffWindow(boolean volumeKnown) {
        pending = SPEED | REPEAT | SHUFFLE | PLAY | (volumeKnown ? VOLUME : 0);
    }

    int take(boolean speed, boolean repeat, boolean shuffle, boolean volume, boolean play) {
        int ready = pending & ((speed ? SPEED : 0) | (repeat ? REPEAT : 0) | (shuffle ? SHUFFLE : 0)
                | (volume ? VOLUME : 0) | (play ? PLAY : 0));
        pending &= ~ready;
        return ready;
    }

    boolean done() { return pending == 0; }
}
