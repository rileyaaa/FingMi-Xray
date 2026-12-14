package com.fingmi593.tv;

import androidx.media3.common.DecoderMode;
import androidx.media3.mpvplayer.MpvDecoderMode;

public final class DecoderModeCheck {
    public static void main(String[] args) {
        int code = 0;
        for (String saved : new String[]{"AUTO", "HARDWARE", "FFMPEG"}) {
            var common = DecoderMode.valueOf(saved);
            var mode = MpvDecoderMode.fromCommonDecoderMode(common);
            if (mode.toCommonDecoderMode() != common || mode.nativeCode() != code++) throw new AssertionError(saved);
            // Native preparation queries back options/hwdec from the initialized MPV.
            try (var session = MpvOpenSession.open(new Object(), true, mode)) {
                if (session.player() == null) throw new AssertionError(saved);
            }
        }
        try {
            MpvDecoderMode.fromCommonDecoderMode(DecoderMode.SOFTWARE);
            throw new AssertionError("Accepted Exo-only choice");
        } catch (IllegalArgumentException expected) {
            System.out.println("OPEN_DECODER MPV 3 persisted names to initialized hwdec options; Exo-only rejected");
        }
    }
}
