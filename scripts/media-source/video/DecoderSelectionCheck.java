package androidx.media3.exoplayer;

import androidx.media3.common.DolbyVisionOutputPolicy;

public final class DecoderSelectionCheck {
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }

    public static void main(String[] args) {
        for (int choice = 0; choice < 3; ++choice) check(DolbyVisionOutputPolicy.require(choice) == choice);
        try { DolbyVisionOutputPolicy.require(3); throw new AssertionError(); }
        catch (IllegalArgumentException expected) { check(DolbyVisionOutputPolicy.AUTO == 0); }
        int checks = 0;
        for (DecoderMode sound : DecoderMode.values()) for (DecoderMode picture : DecoderMode.values()) {
            var state = new DecoderSelection(sound, picture, () -> { throw new AssertionError(); });
            check(DecoderMode.fromCommonDecoderMode(picture.toCommonDecoderMode()) == picture);
            for (int i = 0; i < 16; ++i) {
                boolean video = (i & 1) != 0, secure = (i & 2) != 0;
                boolean mci = (i & 4) != 0, ff = (i & 8) != 0;
                DecoderMode requested = video ? picture : sound;
                DecoderMode expected = secure ? DecoderMode.AUTO :
                        (mci && video && ff) ? DecoderMode.FFMPEG :
                        (!ff && requested == DecoderMode.FFMPEG) ? DecoderMode.AUTO : requested;
                check(state.choice(video, secure, mci, ff) == expected);
                checks++;
            }
        }
        int[] refresh = {0};
        var a = new DecoderSelection(DecoderMode.AUTO, DecoderMode.FFMPEG, () -> refresh[0]++);
        var b = new DecoderSelection(DecoderMode.HARDWARE, DecoderMode.SOFTWARE, () -> {
            throw new IllegalStateException();
        });
        a.select(false, DecoderMode.SOFTWARE);
        a.select(false, DecoderMode.SOFTWARE);
        a.select(true, DecoderMode.AUTO);
        check(refresh[0] == 2 && a.audio() == DecoderMode.SOFTWARE && a.video() == DecoderMode.AUTO);
        try { b.select(true, DecoderMode.HARDWARE); throw new AssertionError(); }
        catch (IllegalStateException expected) {
            check(b.audio() == DecoderMode.HARDWARE && b.video() == DecoderMode.SOFTWARE);
        }
        check(DecoderSelection.codec(DecoderMode.HARDWARE, true, false));
        check(!DecoderSelection.codec(DecoderMode.SOFTWARE, true, false));
        check(DecoderSelection.codec(DecoderMode.SOFTWARE, false, true));
        check(!DecoderSelection.codec(DecoderMode.HARDWARE, false, true));
        check(DecoderSelection.codec(DecoderMode.AUTO, false, false));
        check(!DecoderSelection.codec(DecoderMode.FFMPEG, false, true));
        System.out.println("OPEN_DECODER_SELECTION " + checks + " owner, fallback and protected-content cases");
    }
}
