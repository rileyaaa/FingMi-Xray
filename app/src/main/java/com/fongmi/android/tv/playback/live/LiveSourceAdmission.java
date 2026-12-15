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
            return replace(protectRemotePointer, null);
        }

        public Ticket replace(boolean protectRemotePointer, String localSource) {
            Ticket ticket = new Ticket(this, protectRemotePointer, localSource);
            current=ticket;
            return ticket;
        }

        public Ticket current() { return current; }
        public void retire() { current=null; }
    }

    public static final class Ticket {
        private final Owner owner;
        private final boolean protectRemotePointer;

        private final String localSource;

        private Ticket(Owner owner,boolean protectRemotePointer,String localSource) {
            this.localSource = localSource;
            this.owner=owner;
            this.protectRemotePointer=protectRemotePointer;
        }

        public boolean isCurrent() { return owner.current==this; }

        // An explicit LAN source is not permission for an extractor to
        // substitute a remote address or a pointer from another line.
        public boolean acceptsSource(String address) {
            return localSource == null || localSource.equals(address);
        }
        public boolean protectsRemotePointer() { return protectRemotePointer; }
    }

    /** Only explicit local media. No DNS resolution, ambiguous IPv4, pointer or reserved-range inference. */
    public static boolean knownLocalMedia(String address) {
        if (address == null) return false;
        try {
            java.net.URI uri = java.net.URI.create(address);
            String scheme = uri.getScheme();
            if (!("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)
                    || "rtsp".equalsIgnoreCase(scheme) || "rtspt".equalsIgnoreCase(scheme))) return false;
            String host = uri.getHost();
            if (host == null || uri.getUserInfo() != null || uri.getPort() == 0 || uri.getPort() > 65535
                    || uri.getRawAuthority().endsWith(":")) return false;
            String path = uri.getPath().trim().toLowerCase(Locale.ROOT);
            int end = path.length();
            while (end > 0 && path.charAt(end - 1) == '/') end--;
            path = path.substring(0, end).trim();
            if (path.endsWith(".strm") || path.endsWith(".torrent")) return false;

            host = host.toLowerCase(Locale.ROOT);
            if (host.startsWith("[") && host.endsWith("]")) {
                String literal = host.substring(1, host.length() - 1);
                if (literal.indexOf(':') < 0 || !literal.matches("[0-9a-f:]+")) return false;
                java.net.InetAddress ip = java.net.InetAddress.getByName(literal);
                return ip instanceof java.net.Inet6Address && (ip.isLoopbackAddress() || ip.isLinkLocalAddress()
                        || (ip.getAddress()[0] & 0xfe) == 0xfc);
            }
            if (host.endsWith(".")) host = host.substring(0, host.length() - 1);
            if (host.equals("localhost") || host.endsWith(".localhost") || host.endsWith(".local")) return true;
            String[] parts = host.split("\\.", -1);
            if (parts.length != 4) return false;
            int[] ip = new int[4];
            for (int i = 0; i < 4; i++) {
                if (!parts[i].matches("0|[1-9][0-9]{0,2}")) return false;
                ip[i] = Integer.parseInt(parts[i]);
                if (ip[i] > 255) return false;
            }
            return ip[0] == 10 || ip[0] == 127 || ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31
                    || ip[0] == 192 && ip[1] == 168 || ip[0] == 169 && ip[1] == 254;
        } catch (IllegalArgumentException | java.net.UnknownHostException invalid) {
            return false;
        }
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
