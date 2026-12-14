package androidx.media3.mpvplayer;

import androidx.media3.datasource.DataSource;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

public final class MpvConfigCheck {
    private static int count;

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Config check " + count);
        count++;
    }
    private static void reject(Runnable task) {
        try { task.run(); } catch (IllegalArgumentException e) { count++; return; }
        throw new AssertionError("Invalid profile accepted");
    }

    public static void main(String[] args) {
        var folder = new File(args[0]).getAbsoluteFile();
        var names = new ArrayList<>(List.of("sub-pos", "sub-scale"));
        DataSource.Factory input = () -> { throw new AssertionError("Opened during configuration"); };
        var style = new MpvSubtitleOptions.Builder().setPosition(83).build();
        var b = new MpvPlayerConfig.Builder().setDataSourceFactory(input)
                .setSecondarySubtitleAutoSelectionExclusion(subtitle -> subtitle == null)
                .setSubtitleLayoutDefaults(names, 37, 11).setSubtitleOptions(style)
                .setDefaultFontDirectories(folder, folder).addConfigDirectory(folder);
        names.clear();
        for (int mode = 0; mode < 3; mode++) {
            for (int mask = 0; mask < 8; mask++) {
                var out = new MpvAndroidOptions.Builder().setDolbyVisionOutputPolicy(mode)
                        .setShaderCacheDirectory(folder).setGpuNextEnabled((mask & 1) != 0)
                        .setVulkanEnabled((mask & 2) != 0).setAudioPassthroughEnabled((mask & 4) != 0).build();
                var toggle = out.buildUpon().setAudioPassthroughEnabled(!out.audioPassthroughEnabled).build();
                check(out.audioPassthroughEnabled != toggle.audioPassthroughEnabled &&
                        toggle.dolbyVisionOutputPolicy == mode && out.gpuNextEnabled == toggle.gpuNextEnabled &&
                        out.vulkanEnabled == toggle.vulkanEnabled && folder.equals(toggle.shaderCacheDirectory));
                for (int target : new int[]{0, 60, 120}) {
                    for (int sec = 20; sec <= 120; sec += 10) {
                        var a = b.addAndroidDefaults(out).addDiskCacheOptions(folder, sec)
                                .setMotionInterpolationFps(target).setAllowMotionInterpolationOutputChange(true).build();
                        b.addAndroidDefaults(toggle).addDiskCacheOptions(folder, 20).setMotionInterpolationFps(0);
                        check(a.output == out && a.input == input && a.captions == style && a.motionFps == target);
                        check(a.allowOutputChange && a.preloadSeconds == sec && a.cache.equals(folder));
                        check(a.config.equals(folder) && a.fonts.equals(folder) && a.secondaryFonts.equals(folder));
                        check(a.layout.size() == 2 && a.textSize == 37 && a.margin == 11 &&
                                a.excludeSecondary.test(null));
                    }
                }
            }
        }
        for (int value : new int[]{-1, 1, 30, 90, 121}) reject(() -> b.setMotionInterpolationFps(value));
        for (int value : new int[]{0, 19, 21, 51, 119, 130}) reject(() -> b.addDiskCacheOptions(folder, value));
        reject(() -> b.setSubtitleLayoutDefaults(List.of(), Double.NaN, 0));
        reject(() -> b.addConfigDirectory(new File("relative")));
        System.out.println("OPEN_MPV_CONFIG " + count + " profile, output toggle, layout and preload assertions; no I/O");
    }
}
