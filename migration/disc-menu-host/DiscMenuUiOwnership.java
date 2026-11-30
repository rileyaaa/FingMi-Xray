package com.fongmi.android.tv.ui.activity;

/** Activity-thread ownership for menu requests and pointer sequences. */
final class DiscMenuUiOwnership {
    private Object openTicket;
    private Object openOwner;
    private Object pointerOwner;
    private Object pointerSurface;
    private long pointerDownTime;

    Object beginOpen(Object owner) {
        openOwner = owner;
        return openTicket = new Object();
    }

    boolean finishOpen(Object ticket, Object owner) {
        if (ticket == null || ticket != openTicket || owner != openOwner) return false;
        openTicket = null;
        openOwner = null;
        return true;
    }

    void beginPointer(Object owner, Object surface, long downTime) {
        pointerOwner = owner;
        pointerSurface = surface;
        pointerDownTime = downTime;
    }

    boolean ownsPointer(Object owner, Object surface, long downTime) {
        return pointerOwner != null && pointerOwner == owner && pointerSurface == surface && pointerDownTime == downTime;
    }

    void cancelPointer() {
        pointerOwner = null;
        pointerSurface = null;
    }

    void invalidate() {
        openTicket = null;
        openOwner = null;
        cancelPointer();
    }
}
