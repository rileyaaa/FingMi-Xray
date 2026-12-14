package androidx.media3.exoplayer.source;

import java.util.Locale;
import java.util.List;

/** No network, playback, licenses or user input. Test ownership boundaries, not DRM availability. */
public final class TvMediaPolicyCheck {
    private static int count;
    private static void check(boolean pass) {
        if (!pass) throw new AssertionError("case " + (count + 1));
        count++;
    }

    public static void main(String[] args) {
        Locale prior = Locale.getDefault();
        try {
            for (var locale : List.of(Locale.US, Locale.forLanguageTag("tr-TR"), Locale.TAIWAN)) {
                Locale.setDefault(locale);
                for (var scheme : List.of("http", "https", "HTTPS", "file", "content")) {
                    boolean network = scheme.toLowerCase(Locale.ROOT).startsWith("http");
                    for (String file : List.of("name.mkv", "V.MP4", "a.TS", "cover.iso", "Clip.M2TS", "song.aac")) {
                        check(!TvMediaPolicy.manifest(scheme, file, null));
                        check(!TvMediaPolicy.manifest(scheme, file, "video/mp4"));
                        check(TvMediaPolicy.manifest(scheme, file, "APPLICATION/X-MPEGURL; charset=utf-8"));
                        check(TvMediaPolicy.manifest(scheme, file, "application/dash+xml"));
                    }
                    for (String file : List.of("stream.m3u8", "movie.M3U8", "main.mpd", "match.IsMl"))
                        check(TvMediaPolicy.manifest(scheme, file, null));
                    check(TvMediaPolicy.manifest(scheme, null, null) == network);
                    check(TvMediaPolicy.manifest(scheme, "stream", "application/octet-stream") == network);
                    check(TvMediaPolicy.manifest(scheme, "direct", "video/mp4") == false);
                    check(TvMediaPolicy.manifest(scheme, "direct", "application/vnd.apple.mpegurl"));
                }
                for (String invalid : List.of("", "data:", "data:application/json,", "https://example.invalid/",
                        "data:text/plain,placeholder", "data:application/json;base64,test#fragment",
                        "data:application/json," + "x".repeat(96 * 1024))) check(!TvMediaPolicy.jsonResponse(invalid));
                check(TvMediaPolicy.jsonResponse("data:application/json,%7B%7D"));
                check(TvMediaPolicy.jsonResponse("data:application/json;base64,e30="));
            }
        } finally {
            Locale.setDefault(prior);
        }
        System.out.println("OPEN_TV_MEDIA_POLICY " + count + " localized owner/manifest and envelope cases");
    }
}
