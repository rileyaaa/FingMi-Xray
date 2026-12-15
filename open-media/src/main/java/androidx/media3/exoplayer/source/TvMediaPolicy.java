package androidx.media3.exoplayer.source;

import java.util.Locale;

/** No native file/network fallback: MPV owns progressive bytes, Exo owns manifests. */
public final class TvMediaPolicy {
    private TvMediaPolicy() {}

    private static String suffix(String name) {
        int dot = name == null ? -1 : name.lastIndexOf('.');
        return dot < 0 ? "" : name.substring(dot + 1).toLowerCase(Locale.ROOT);
    }

    private static String contentType(String mime) {
        if (mime == null) return "";
        int separator = mime.indexOf(';');
        return (separator < 0 ? mime : mime.substring(0, separator)).trim().toLowerCase(Locale.ROOT);
    }

    static boolean probe(String scheme, String name, String mime) {
        if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) return false;
        String type = contentType(mime);
        if (!type.isEmpty() && !type.equals("application/octet-stream")) return false;
        return switch (suffix(name)) {
            case "mp4", "m4v", "mkv", "webm", "flac", "aac", "m4a", "mp3", "mov", "avi", "wav",
                 "flv", "ogg", "opus", "iso", "m2ts", "ts", "mpeg", "mpg" -> false;
            default -> true;
        };
    }

    /** RTSP/RTSPT need Media3 and its owner-scoped TCP source, not native MPV. */
    public static boolean rtsp(String scheme) {
        return "rtsp".equalsIgnoreCase(scheme) || "rtspt".equalsIgnoreCase(scheme);
    }

    /** Use the same ownership rule for selecting the engine and deciding on speculative preloading. */
    public static boolean manifest(String scheme, String name, String mime) {
        if (probe(scheme, name, mime)) return true;
        String type = contentType(mime);
        if (switch (type) {
            case "application/x-mpegurl", "application/vnd.apple.mpegurl", "application/mpegurl",
                 "audio/mpegurl", "audio/x-mpegurl", "application/dash+xml",
                 "application/vnd.ms-sstr+xml" -> true;
            default -> false;
        }) return true;
        return switch (suffix(name)) {
            case "m3u8", "mpd", "ism", "isml" -> true;
            default -> false;
        };
    }

    // A declared local response is opaque. Do not infer protection from credentials,
    // parse key material, or redirect an unrecognized local response onto the network.
    static boolean jsonResponse(String uri) {
        if (uri == null || uri.length() > 96 * 1024) return false;
        int comma = uri.indexOf(',');
        if (comma <= 0 || comma > 64 || comma == uri.length() - 1 || uri.indexOf('#') >= 0) return false;
        String head = uri.substring(0, comma);
        return head.equals("data:application/json;base64") || head.equals("data:application/json") ||
                head.equals("data:application/json;charset=utf-8") ||
                head.equals("data:application/json;charset=utf-8;base64");
    }
}
