package com.fingmi593.tv;

import androidx.media3.common.DecoderMode;
import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;

public final class DecoderModeCheck {
    private static void rejected(Runnable change) {
        try {
            change.run();
            throw new AssertionError("Invalid output override");
        } catch (IllegalArgumentException expected) { }
    }

    private static void androidOptions() {
        var directory = new java.io.File("快取 🖥️ + 593").getAbsoluteFile();
        var request = new MpvAndroidOptions.Builder();
        rejected(() -> request.setDolbyVisionOutputPolicy(3));
        rejected(() -> request.setDolbyVisionOutputPolicy(-1));
        for (String path : new String[]{"relative", "/", "/a\0b", "/\ud800", "/" + "x".repeat(4095)})
            rejected(() -> request.setShaderCacheDirectory(new java.io.File(path)));
        int count = 0;
        for (int dv = 0; dv <= 2; dv++) {
            for (int mask = 0; mask < 8; mask++) {
                boolean next = (mask & 1) != 0, vulkan = (mask & 2) != 0, passthrough = (mask & 4) != 0;
                var settings = request.setGpuNextEnabled(next).setVulkanEnabled(vulkan)
                        .setAudioPassthroughEnabled(passthrough).setShaderCacheDirectory(directory)
                        .setDolbyVisionOutputPolicy(dv).build();
                request.setGpuNextEnabled(!next).setVulkanEnabled(!vulkan)
                        .setAudioPassthroughEnabled(!passthrough).setDolbyVisionOutputPolicy((dv + 1) % 3);
                if (settings.useGpuNext() != (next || dv == 1) || settings.needsVulkanFallback() != vulkan ||
                        settings.audioPassthroughEnabled != passthrough || settings.dolbyVisionOutputPolicy != dv)
                    throw new AssertionError("Cross-output option leakage");
                // JNI compares each post-init libmpv property with this item's request.
                try (var prepared = MpvOpenSession.open(new Object(), true, MpvDecoderMode.AUTO, settings)) {
                    if (prepared.player() == null) throw new AssertionError();
                    ++count;
                }
            }
        }
        System.out.println("OPEN_MPV_OUTPUT " + count + "/24 PCM/IEC61937 preferences, DV filter, UTF-8 shader cache; " +
                "7 bad inputs rejected. Linux libmpv readback only; no Android surface or sink.");
    }

    public static void main(String[] args) {
        androidOptions();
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
