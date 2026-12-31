package androidx.media3.mpvplayer;

import androidx.media3.common.DolbyVisionOutputPolicy;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.Objects;

/** Immutable, per-output request. No user option names or shell-style argument strings. */
public final class MpvAndroidOptions {
    public static final MpvAndroidOptions DEFAULT = new Builder().build();
    public final File shaderCacheDirectory;
    public final boolean audioPassthroughEnabled, gpuNextEnabled, vulkanEnabled;
    public final @DolbyVisionOutputPolicy.Mode int dolbyVisionOutputPolicy;

    private MpvAndroidOptions(Builder request) {
        shaderCacheDirectory = request.directory;
        audioPassthroughEnabled = request.audio;
        gpuNextEnabled = request.next;
        vulkanEnabled = request.vulkan;
        dolbyVisionOutputPolicy = request.dolby;
    }

    // gpu-next/libplacebo can render DV metadata; this is not direct display passthrough.
    public boolean useGpuNext() {
        return gpuNextEnabled || dolbyVisionOutputPolicy == DolbyVisionOutputPolicy.ASSUME_SUPPORTED;
    }

    public boolean needsVulkanFallback() {
        // This producer currently builds only the Android EGL backend.
        return vulkanEnabled;
    }

    public byte[] shaderDirectoryUtf8() {
        return shaderCacheDirectory == null ? new byte[0]
                : shaderCacheDirectory.getPath().getBytes(StandardCharsets.UTF_8);
    }

    public Builder buildUpon() {
        var state = new Builder().setGpuNextEnabled(gpuNextEnabled).setVulkanEnabled(vulkanEnabled)
                .setAudioPassthroughEnabled(audioPassthroughEnabled)
                .setDolbyVisionOutputPolicy(dolbyVisionOutputPolicy);
        if (shaderCacheDirectory != null) state.setShaderCacheDirectory(shaderCacheDirectory);
        return state;
    }

    public static final class Builder {
        private File directory;
        private boolean audio, next, vulkan;
        private int dolby = DolbyVisionOutputPolicy.AUTO;

        public Builder setShaderCacheDirectory(File value) {
            String path = Objects.requireNonNull(value).getPath();
            byte[] bytes = path.getBytes(StandardCharsets.UTF_8);
            if (!value.isAbsolute() || bytes.length < 2 || bytes.length >= 4096 ||
                    path.indexOf('\0') >= 0 || !path.equals(new String(bytes, StandardCharsets.UTF_8)))
                throw new IllegalArgumentException("Expected an absolute shader cache directory");
            directory = new File(path);
            return this;
        }
        public Builder setAudioPassthroughEnabled(boolean value) { audio = value; return this; }
        public Builder setDolbyVisionOutputPolicy(@DolbyVisionOutputPolicy.Mode int value) {
            dolby = DolbyVisionOutputPolicy.require(value);
            return this;
        }
        public Builder setGpuNextEnabled(boolean value) { next = value; return this; }
        public Builder setVulkanEnabled(boolean value) { vulkan = value; return this; }
        public MpvAndroidOptions build() { return new MpvAndroidOptions(this); }
    }
}
