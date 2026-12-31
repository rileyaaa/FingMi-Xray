package androidx.media3.mpvplayer;

import androidx.media3.common.MediaItem;
import androidx.media3.datasource.DataSource;

import java.io.File;
import java.util.List;
import java.util.Objects;
import java.util.function.Predicate;

/**
 * Snapshot of one TV engine's preferences, not process-global MPV configuration.
 * Network/CA/proxy ownership stays with the App-selected DataSource, never libmpv.
 * Requested output modes and cache limits are not runtime capability receipts.
 */
public final class MpvPlayerConfig {
    final DataSource.Factory input;
    final MpvAndroidOptions output;
    final MpvSubtitleOptions captions;
    final File fonts, secondaryFonts, config, cache;
    final List<String> layout;
    final double textSize;
    final int margin, motionFps, preloadSeconds;
    final boolean allowOutputChange;
    final Predicate<MediaItem.SubtitleConfiguration> excludeSecondary;

    private MpvPlayerConfig(Builder b) {
        input = Objects.requireNonNull(b.input);
        output = Objects.requireNonNull(b.output);
        captions = Objects.requireNonNull(b.captions);
        fonts = b.fonts;
        secondaryFonts = b.secondaryFonts;
        config = b.config;
        cache = b.cache;
        layout = List.copyOf(b.layout);
        textSize = b.textSize;
        margin = b.margin;
        motionFps = b.motionFps;
        preloadSeconds = b.preloadSeconds;
        allowOutputChange = b.allowOutputChange;
        excludeSecondary = b.excludeSecondary;
    }

    public static final class Builder {
        private DataSource.Factory input;
        private MpvAndroidOptions output = MpvAndroidOptions.DEFAULT;
        private MpvSubtitleOptions captions = new MpvSubtitleOptions.Builder().build();
        private File fonts, secondaryFonts, config, cache;
        private List<String> layout = List.of();
        private double textSize = 720 * .046;
        private int margin = 29, motionFps, preloadSeconds;
        private boolean allowOutputChange;
        private Predicate<MediaItem.SubtitleConfiguration> excludeSecondary = subtitle -> false;

        public Builder setDataSourceFactory(DataSource.Factory value) {
            input = Objects.requireNonNull(value);
            return this;
        }

        public Builder addAndroidDefaults(MpvAndroidOptions value) {
            output = Objects.requireNonNull(value);
            return this;
        }

        public Builder setSubtitleOptions(MpvSubtitleOptions value) {
            captions = Objects.requireNonNull(value);
            return this;
        }

        public Builder setSecondarySubtitleAutoSelectionExclusion(Predicate<MediaItem.SubtitleConfiguration> test) {
            excludeSecondary = Objects.requireNonNull(test);
            return this;
        }

        private static File directory(File value) {
            if (!value.isAbsolute() || value.getPath().indexOf('\0') >= 0)
                throw new IllegalArgumentException("Expected app directory");
            return new File(value.getPath());
        }

        public Builder setDefaultFontDirectories(File primary, File secondary) {
            var first = directory(primary);
            secondaryFonts = directory(secondary);
            fonts = first;
            return this;
        }

        public Builder addConfigDirectory(File value) {
            config = directory(value);
            return this;
        }

        public Builder setSubtitleLayoutDefaults(List<String> names, double height, int pixels) {
            if (!Double.isFinite(height) || height <= 0 || pixels < 0)
                throw new IllegalArgumentException("Invalid subtitle layout");
            layout = List.copyOf(names);
            textSize = height;
            margin = pixels;
            return this;
        }

        public Builder setMotionInterpolationFps(int value) {
            if (value != 0 && value != 60 && value != 120) throw new IllegalArgumentException("Invalid TV fps");
            motionFps = value;
            return this;
        }

        public Builder setAllowMotionInterpolationOutputChange(boolean value) {
            allowOutputChange = value;
            return this;
        }

        public Builder addDiskCacheOptions(File value, int seconds) {
            if (seconds < 20 || seconds > 120 || seconds % 10 != 0)
                throw new IllegalArgumentException("Invalid preload window");
            cache = directory(value);
            preloadSeconds = seconds;
            return this;
        }

        public MpvPlayerConfig build() { return new MpvPlayerConfig(this); }
    }
}
