package com.fingmi.tvrecovery;

import java.net.URI;
import java.util.Locale;

/** Admission to an actual Home request, never a success/Internet receipt. No DNS. */
public final class HomeRecoveryConnectivity {
    private HomeRecoveryConnectivity() {}

    public enum Kind { OFFLINE, LAN, PUBLIC, OPAQUE }

    public static Kind classify(String source, boolean spider, boolean noSite) {
        if (noSite) return Kind.OFFLINE;
        try {
            URI uri = URI.create(source == null ? "" : source);
            String scheme = uri.getScheme();
            if (scheme != null && (scheme.equalsIgnoreCase("file") || scheme.equalsIgnoreCase("content")
                    || scheme.equalsIgnoreCase("assets"))) return spider ? Kind.OPAQUE : Kind.OFFLINE;
            String host = uri.getHost();
            if (host != null && ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))) {
                host = host.toLowerCase(Locale.ROOT);
                while (host.endsWith(".")) host = host.substring(0, host.length() - 1);
                if (host.startsWith("[") && host.endsWith("]")) host = host.substring(1, host.length() - 1);
                if (host.equals("localhost") || host.endsWith(".localhost") || host.equals("::1")
                        || host.matches("(?:0+:){7}0*1") || ipv4Loopback(host)) return Kind.OFFLINE;
                if (host.endsWith(".local") || ipv4Lan(host)
                        || (host.indexOf(':') >= 0 && (host.startsWith("fc") || host.startsWith("fd")
                        || host.matches("fe[89ab][0-9a-f]:.*")))) return Kind.LAN;
                return Kind.PUBLIC;
            }
        } catch (IllegalArgumentException ignored) {
        }
        return spider ? Kind.OPAQUE : Kind.PUBLIC;
    }

    public static boolean mayAttempt(Kind kind, boolean active, boolean internet, boolean validated) {
        if (kind == Kind.OFFLINE) return true;
        if (!active) return false;
        // Captive/unvalidated Internet is only permission to try the actual
        // source. The generation is not consumed without its own success.
        return kind == Kind.LAN || kind == Kind.OPAQUE || internet || validated;
    }

    private static int[] ipv4(String host) {
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) return null;
        int[] octets = new int[4];
        for (int i = 0; i < 4; i++) {
            if (!parts[i].matches("[0-9]{1,3}")) return null;
            octets[i] = Integer.parseInt(parts[i]);
            if (octets[i] > 255) return null;
        }
        return octets;
    }
    private static boolean ipv4Loopback(String host) {
        int[] ip = ipv4(host);
        return ip != null && ip[0] == 127;
    }
    private static boolean ipv4Lan(String host) {
        int[] ip = ipv4(host);
        if (ip == null) return false;
        return ip[0] == 10 || (ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31)
                || (ip[0] == 192 && ip[1] == 168) || (ip[0] == 169 && ip[1] == 254);
    }
}
