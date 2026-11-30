package com.fongmi.android.tv.ui.activity;

final class DiscMenuUiOwnershipContract {
    private static int count;
    private static void check(boolean condition) {
        if (!condition) throw new AssertionError("check " + (count + 1));
        count++;
    }

    public static void main(String[] args) {
        DiscMenuUiOwnership state = new DiscMenuUiOwnership();
        Object a = new String("same"), b = new String("same");
        Object surface = new Object(), replacement = new Object();
        Object first = state.beginOpen(a);
        check(!state.finishOpen(first, b));
        check(state.finishOpen(first, a));
        check(!state.finishOpen(first, a));
        Object old = state.beginOpen(a);
        Object latest = state.beginOpen(a);
        check(!state.finishOpen(old, a));
        check(state.finishOpen(latest, a));
        old = state.beginOpen(a);
        state.invalidate();
        latest = state.beginOpen(a);
        check(!state.finishOpen(old, a));
        check(state.finishOpen(latest, a));
        check(!state.finishOpen(null, a));
        check(!state.ownsPointer(a, surface, 100));
        state.beginPointer(a, surface, 100);
        check(state.ownsPointer(a, surface, 100));
        check(!state.ownsPointer(b, surface, 100));
        check(!state.ownsPointer(a, replacement, 100));
        check(!state.ownsPointer(a, surface, 101));
        state.cancelPointer();
        check(!state.ownsPointer(a, surface, 100));
        state.beginPointer(a, surface, 200);
        state.invalidate();
        check(!state.ownsPointer(a, surface, 200));
        state.beginPointer(a, surface, 300);
        check(!state.ownsPointer(a, surface, 200));
        check(state.ownsPointer(a, surface, 300));
        latest = state.beginOpen(a);
        state.cancelPointer();
        check(state.finishOpen(latest, a));
        check(!state.ownsPointer(a, surface, 300));
        System.out.println("DISC_MENU_HOST_OWNERSHIP_PASS " + count);
    }
}
