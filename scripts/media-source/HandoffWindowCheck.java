package androidx.media3.common;

public final class HandoffWindowCheck {
    private static int take(HandoffWindow handoff, int mask) {
        return handoff.take((mask & 1) != 0, (mask & 2) != 0, (mask & 4) != 0, (mask & 8) != 0, (mask & 16) != 0);
    }

    public static void main(String[] args) {
        int count = 0;
        for (int valid : new int[]{31, 23}) for (int a = 0; a <= 31; a++) for (int b = 0; b <= 31; b++) {
            var state = new HandoffWindow(valid == 31);
            if (take(state, a) != (valid & a) || take(state, a) != 0
                    || take(state, b) != (valid & b & ~a) || state.done() != (((a | b) & valid) == valid)
                    || take(state, 31) != (valid & ~(a | b)) || !state.done() || take(state, 31) != 0)
                throw new AssertionError("repeated playback command");
            count++;
        }
        System.out.println("OPEN_TV_TRANSFER " + count + " delayed command availability paths");
    }
}
