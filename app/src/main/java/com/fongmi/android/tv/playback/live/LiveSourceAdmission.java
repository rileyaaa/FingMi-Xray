package com.fongmi.android.tv.playback.live;

import java.util.Locale;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;

/** Instance-owned admission for Live URL extraction, before the inherited extractor can open a request. */
public final class LiveSourceAdmission {
    private LiveSourceAdmission() {}

    public static final class Owner {
        private volatile Ticket current;

        public Ticket replace(boolean protectRemotePointer) {
            Ticket ticket = new Ticket(this,protectRemotePointer);
            current=ticket;
            return ticket;
        }

        public Ticket current() { return current; }
        public void retire() { current=null; }
    }

    public static final class Ticket {
        private final Owner owner;
        private final boolean protectRemotePointer;

        private Ticket(Owner owner,boolean protectRemotePointer) {
            this.owner=owner;
            this.protectRemotePointer=protectRemotePointer;
        }

        public boolean isCurrent() { return owner.current==this; }
        public boolean protectsRemotePointer() { return protectRemotePointer; }
    }

    // Strm.match and the early LiveApi gate evaluate the same Android URI scheme
    // and decoded last path segment; do not infer from query string or title.
    public static boolean isRemoteStrm(String scheme,String lastPathSegment) {
        return ("https".equalsIgnoreCase(scheme) || "http".equalsIgnoreCase(scheme))
                && lastPathSegment!=null && lastPathSegment.trim().toLowerCase(Locale.ROOT).endsWith(".strm");
    }

    public static <T> T resolve(Ticket ticket,boolean remotePointer,Callable<T> ordinary,Callable<T> held) throws Exception {
        requireCurrent(ticket);
        // No fallthrough from this branch, even if a held callback fails or the owner changes.
        T result=(remotePointer && ticket!=null && ticket.protectsRemotePointer() ? held : ordinary).call();
        requireCurrent(ticket);
        return result;
    }

    private static void requireCurrent(Ticket ticket) {
        if (Thread.currentThread().isInterrupted() || (ticket!=null && !ticket.isCurrent())) {
            throw new CancellationException("Live source owner retired");
        }
    }
}
