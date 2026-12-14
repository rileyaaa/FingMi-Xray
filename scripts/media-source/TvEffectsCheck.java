package androidx.media3.effect;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import com.fongmi.android.tv.player.effect.video.VideoEffectProfile;
import com.fongmi.android.tv.player.effect.video.VideoEffectPreset;

public final class TvEffectsCheck {
    public static void main(String[] args) throws Exception {
        Path out = Files.createDirectory(Path.of(args[0]));
        Files.writeString(out.resolve("vertex.glsl"), VideoAdjustment.VERTEX, StandardOpenOption.CREATE_NEW);
        Files.writeString(out.resolve("fragment.glsl"), VideoAdjustment.FRAGMENT, StandardOpenOption.CREATE_NEW);
        var values = new StringBuilder();
        for (int i = 0; i <= VideoEffectPreset.CUSTOM; i++) {
            var profile = i == VideoEffectPreset.CUSTOM
                    ? VideoEffectProfile.custom(.72f, 1.02f, .03f, .4f, .05f, 1.5f, 50, -40)
                    : VideoEffectProfile.of(i);
            var setting = profile.toAdjustment();
            if (setting.neutral() != (i == 0)) throw new AssertionError("Unexpected neutral preset " + i);
            for (float[] vector : new float[][]{setting.tone(), setting.tint(), setting.edge()})
                for (float value : vector) values.append(value).append(' ');
            values.append('\n');
        }
        Files.writeString(out.resolve("controls.txt"), values, StandardOpenOption.CREATE_NEW);
        for (float sample : new float[]{0, -1, Float.NaN, Float.NEGATIVE_INFINITY}) {
            try {
                new VideoAdjustment.Builder().setGamma(sample).build();
                throw new AssertionError("Invalid gamma accepted");
            } catch (IllegalArgumentException expected) {
                // Required.
            }
        }
        System.out.println("OPEN_TV_EFFECTS App preset 0-12 plus custom; four invalid settings rejected");
    }
}
