package com.fongmi.android.tv.probe;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;

/** JVM decodes the actual generated libmpv snapshot, not a mock codec. */
public final class MpvTrackSnapshotTest {
    public static void main(String... files) throws Exception {
        byte[] bytes = Files.readAllBytes(Paths.get(files[0]));
        MpvTrackSnapshot picked = MpvTrackSnapshot.decode(bytes);
        assert picked != null && picked.media == 15 && picked.tracks.size() == 5;
        boolean found = false;
        for (MpvTrackSnapshot.Track track : picked.tracks) {
            if (track.type == MpvTrackSnapshot.AUDIO && track.id == 2) {
                found = true;
                assert "音軌 日本語".equals(track.title);
                assert "jpn".equals(track.language) && "pcm_s16le".equals(track.codec);
                assert track.sampleRate == 44100 && track.channels == 1 && (track.flags & 1) != 0;
            }
        }
        assert found;
        assert MpvTrackSnapshot.decode(Arrays.copyOf(bytes, bytes.length - 1)) == null;
        assert MpvTrackSnapshot.decode(Arrays.copyOf(bytes, bytes.length + 1)) == null;
        byte[] badVersion = bytes.clone();
        badVersion[0]++;
        assert MpvTrackSnapshot.decode(badVersion) == null;
        byte[] badCount = bytes.clone();
        badCount[17] = (byte)255;
        assert MpvTrackSnapshot.decode(badCount) == null;
        byte[] badText = bytes.clone();
        byte[] title = "音軌 日本語".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        for (int i = 0; i <= badText.length - title.length; i++) {
            boolean same = true;
            for (int j = 0; j < title.length; j++) if (title[j] != badText[i + j]) same = false;
            if (same) { badText[i] = (byte)0xff; break; }
        }
        assert MpvTrackSnapshot.decode(badText) == null;
        System.out.println("PASS: JVM decoded actual native tracks; malformed size/version/count/UTF-8 rejected");
    }
}
