package androidx.media3.common.util;

import com.fongmi.android.tv.probe.MpvTrackSnapshot;

import java.util.Objects;

public final class TrackChoiceCheck {
    private static int checks;
    private static void check(Object expected, Object actual) {
        if (!Objects.equals(expected, actual)) throw new AssertionError(expected + " vs " + actual);
        checks++;
    }

    public static int restoredAudio(MpvTrackSnapshot initial) {
        var saved = new TrackChoice<Integer>(0, " 音軌二 ", null, "pcm_s16le");
        int i = 0;
        for (var t : initial.tracks)
            if (t.type == MpvTrackSnapshot.AUDIO) saved.offer(i++, t.title, t.language, t.codec, false, t.id);
        check(2, saved.result());
        return saved.result();
    }

    public static void main(String[] args) {
        for (int n = 1; n <= 16; n++) {
            for (int saved = 0; saved < n; saved++) {
                for (int moved = 0; moved < n; moved++) {
                    var match = new TrackChoice<Integer>(saved, "  commentary  ", "ZH_hant", "text/vtt");
                    for (int row = 0; row < n; row++)
                        match.offer(row, "Commentary", row == moved ? "zh-Hant" : "zh-Hans", "text/vtt", false, row);
                    check(moved, match.result());
                }
            }
        }
        var match = new TrackChoice<Integer>(-1, "caption", "ja", "text/vtt");
        match.offer(0, "Caption", "ja", "application/x-subrip", false, 0);
        check(0, match.result());
        match.offer(1, "Caption", "ja", "application/x-subrip", false, 1);
        check(null, match.result());
        match.offer(2, "Caption", "ja", "text/vtt", false, 2);
        check(2, match.result());
        match.offer(3, "Caption", "ja", "text/vtt", true, 3);
        check(3, match.result());
        var unnamed = new TrackChoice<Integer>(3, null, "und", "audio/opus");
        unnamed.offer(0, null, null, "audio/opus", false, 0);
        unnamed.offer(3, null, null, "audio/flac", false, 3);
        check(null, unnamed.result());
        unnamed.offer(3, null, "und", "audio/opus", false, 3);
        check(3, unnamed.result());
        var duplicate = new TrackChoice<Integer>(1, "Original", "en", null);
        duplicate.offer(0, "Original", "en", null, true, 0);
        duplicate.offer(1, "Original", "en", null, true, 1);
        check(1, duplicate.result());
        var stale = new TrackChoice<Integer>(0, "Original", "en", "audio/aac");
        stale.offer(0, "Commentary", "en", "audio/aac", false, 0);
        check(null, stale.result());
        Object player = new Object(), item = new String("episode");
        var queue = new TrackRestoreQueue<String>(player, item);
        queue.put(1, false, "audio");
        queue.put(3, false, "primary");
        queue.put(3, true, "secondary");
        queue.put(3, true, "new secondary");
        check(true, queue.owns(player, item));
        check(false, queue.owns(player, new String("episode")));
        check(false, queue.owns(new Object(), item));
        var before = queue.snapshot();
        check(3, before.size());
        check("new secondary", before.get(2));
        queue.cancel(3, false);
        check(3, before.size());
        check(2, queue.snapshot().size());
        check("new secondary", queue.snapshot().get(1));
        queue.cancel(3, true);
        check("audio", queue.snapshot().get(0));
        queue.cancel(1, false);
        check(true, queue.isEmpty());
        System.out.println("OPEN_SAVED_TRACK " + checks + " checks: moved rows, language, label, exact and tie");
    }
}
