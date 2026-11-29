/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/video/DetailAdjustEffect.java (Git blob 8b44ab24e13b2e3fb6e5620b679dae3ba8f91e5a).
 * Original GPL-3.0 text: repository LICENSE.md.
 * Fixed TV 5.9 host contract; not the unavailable original 5.9 producer.
 */
package androidx.media3.effect;

import android.content.Context;

import androidx.annotation.NonNull;
import androidx.media3.common.VideoFrameProcessingException;
import androidx.media3.effect.GlEffect;
import androidx.media3.effect.GlShaderProgram;

public final class DetailAdjustEffect implements GlEffect {

    private volatile VideoAdjustment profile;

    public DetailAdjustEffect() {
        setAdjustment(VideoAdjustment.DEFAULT);
    }

    public void setAdjustment(VideoAdjustment profile) {
        if (profile == null) throw new NullPointerException("adjustment");
        this.profile = profile;
    }

    VideoAdjustment getAdjustment() {
        return profile;
    }

    @NonNull
    @Override
    public GlShaderProgram toGlShaderProgram(@NonNull Context context, boolean useHdr) throws VideoFrameProcessingException {
        return new DetailAdjustShaderProgram(useHdr, this);
    }

    @Override
    public boolean isNoOp(int inputWidth, int inputHeight) {
        // A live graph may receive non-neutral detail settings later.
        return false;
    }
}
