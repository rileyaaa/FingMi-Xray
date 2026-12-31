package androidx.media3.common;

import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;

/** The TV menu persists these positions: device, prefer DV, prefer base layer. */
public final class DolbyVisionOutputPolicy {
    public static final int AUTO = 0, ASSUME_SUPPORTED = 1, ASSUME_UNSUPPORTED = 2;
    @Retention(RetentionPolicy.SOURCE)
    public @interface Mode {}

    public static @Mode int require(int policy) {
        if (policy < AUTO || policy > ASSUME_UNSUPPORTED) throw new IllegalArgumentException("Unknown output policy");
        return policy;
    }

    private DolbyVisionOutputPolicy() {}
}
