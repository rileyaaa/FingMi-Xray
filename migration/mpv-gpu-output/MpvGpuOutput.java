// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.annotation.Nullable;

/** The explicit, paired Android GPU output settings, not a GPU capability claim. */
public final class MpvGpuOutput {
  public final boolean gpuNext;
  public final boolean vulkan;

  public MpvGpuOutput(boolean gpuNext, boolean vulkan) {
    this.gpuNext = gpuNext;
    this.vulkan = vulkan;
  }

  public static @Nullable MpvGpuOutput fromOptions(
      @Nullable String vo, @Nullable String api, @Nullable String context) {
    if (!"gpu".equals(vo) && !"gpu-next".equals(vo)) return null;
    if ("opengl".equals(api) && "android".equals(context)) {
      return new MpvGpuOutput("gpu-next".equals(vo), false);
    }
    if ("vulkan".equals(api) && "androidvk".equals(context)) {
      return new MpvGpuOutput("gpu-next".equals(vo), true);
    }
    return null;
  }

  public String driver() { return gpuNext ? "gpu-next" : "gpu"; }
  public String api() { return vulkan ? "vulkan" : "opengl"; }
  public String context() { return vulkan ? "androidvk" : "android"; }

  public boolean matches(@Nullable String vo, @Nullable String context) {
    return driver().equals(vo) && context().equals(context);
  }

  public MpvGpuOutput change(boolean gpuNextOption, boolean enabled) {
    return gpuNextOption ? new MpvGpuOutput(enabled, vulkan) : new MpvGpuOutput(gpuNext, enabled);
  }

  public static boolean ownsOption(String name) {
    return "vo".equals(name) || "gpu-api".equals(name) || "gpu-context".equals(name);
  }
}
