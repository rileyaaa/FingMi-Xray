package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvAndroidOptions;

/** Ordinary TV output availability: device features are not backend capabilities. */
public final class TvMpvOutputCapability {

    private TvMpvOutputCapability() {}

    public static boolean supportsVulkan(boolean hardwareSupportsVulkan) {
        return hardwareSupportsVulkan
                && !new MpvAndroidOptions.Builder().setVulkanEnabled(true).build().needsVulkanFallback();
    }
}
