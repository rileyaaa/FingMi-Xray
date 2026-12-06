package com.fingmi.xray.session;

import com.fingmi.xray.network.PublicPlaybackDestinationInterceptor;

import java.net.URI;
import java.util.Locale;

/** Published-APK playback address policy reconstructed from t11.m9191w(). */
public final class XrayPlaybackAddress {

    private XrayPlaybackAddress() {
    }

    public static boolean supports(String value) {
        if (isBlank(value)) return false;

        try {
            URI uri = URI.create(value.trim());
            String scheme = uri.getScheme();
            String host = uri.getHost();
            if (scheme == null || host == null) return false;

            String normalized = scheme.toLowerCase(Locale.ROOT);
            if (!normalized.equals("http")
                    && !normalized.equals("https")
                    && !normalized.equals("rtsp")
                    && !normalized.equals("rtspt")) {
                return false;
            }

            // URI retains IPv6 brackets; the destination guard expects a bare host.
            if (host.startsWith("[") && host.endsWith("]")) {
                host = host.substring(1, host.length() - 1);
            }
            return !PublicPlaybackDestinationInterceptor
                    .isPrivateOrReserved(host);
        } catch (IllegalArgumentException ignored) {
            return false;
        }
    }

    public static boolean supportsDirectLiveSource(String value) {
        if (!supports(value)) return false;

        try {
            URI uri = URI.create(value.trim());
            String scheme = uri.getScheme() == null
                    ? ""
                    : uri.getScheme().toLowerCase(Locale.ROOT);

            if (!"http".equals(scheme) && !"https".equals(scheme)) {
                return true;
            }

            String path = uri.getPath() == null
                    ? ""
                    : uri.getPath().toLowerCase(Locale.ROOT);
            String host = uri.getHost() == null
                    ? ""
                    : uri.getHost().toLowerCase(Locale.ROOT);

            while (host.endsWith(".")) host = host.substring(0, host.length() - 1);
            return !path.endsWith(".strm")
                    && !domainMatches(host, "youtube.com")
                    && !domainMatches(host, "youtu.be");
        } catch (IllegalArgumentException ignored) {
            return false;
        }
    }

    public static boolean isKnownLocalDirect(String value) {
        try {
            URI uri = URI.create(value);
            String scheme = uri.getScheme(), host = uri.getHost(), path = uri.getPath();
            if (!("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)
                    || "rtsp".equalsIgnoreCase(scheme) || "rtspt".equalsIgnoreCase(scheme)) || host == null) return false;
            if (path != null && (path.toLowerCase(Locale.ROOT).endsWith(".strm")
                    || path.toLowerCase(Locale.ROOT).endsWith(".torrent"))) return false;
            host = host.toLowerCase(Locale.ROOT);
            while (host.endsWith(".")) host = host.substring(0, host.length() - 1);
            if (host.startsWith("[") && host.endsWith("]")) host = host.substring(1, host.length() - 1);
            if (host.equals("localhost") || host.endsWith(".localhost") || host.endsWith(".local")
                    || host.equals("::1") || host.matches("(?:0+:){7}0*1")) return true;
            if (host.indexOf(':') >= 0) return host.startsWith("fc") || host.startsWith("fd") || host.matches("fe[89ab][0-9a-f]:.*");
            String[] parts = host.split("\\.", -1);
            if (parts.length != 4) return false;
            int[] ip = new int[4];
            for (int i = 0; i < 4; i++) {
                if (!parts[i].matches("[0-9]{1,3}")) return false;
                ip[i] = Integer.parseInt(parts[i]);
                if (ip[i] > 255) return false;
            }
            return ip[0] == 10 || ip[0] == 127 || (ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31)
                    || (ip[0] == 192 && ip[1] == 168) || (ip[0] == 169 && ip[1] == 254);
        } catch (RuntimeException invalid) { return false; }
    }

    public static boolean isRemoteStrm(String value) {
        try {
            URI uri = URI.create(value);
            String scheme = uri.getScheme(), path = uri.getPath();
            return ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
                    && path != null && path.toLowerCase(Locale.ROOT).endsWith(".strm");
        } catch (RuntimeException invalid) { return false; }
    }

    private static boolean domainMatches(String host, String domain) {
        return host.equals(domain) || host.endsWith("." + domain);
    }

    private static boolean isBlank(String value) {
        if (value == null) return true;
        for (int offset = 0; offset < value.length();) {
            int codePoint = value.codePointAt(offset);
            if (!Character.isWhitespace(codePoint)) return false;
            offset += Character.charCount(codePoint);
        }
        return true;
    }
}
