package androidx.media3.exoplayer.source;

import androidx.media3.common.C;
import java.lang.reflect.Proxy;

public final class PlaybackBoundsCheck {
    private static int count;
    private static void require(boolean condition) {
        count++;
        if (!condition) throw new AssertionError("Bounds #" + count);
    }
    public static void main(String[] args) {
        long[] buffered = {0};
        MediaPeriod child = (MediaPeriod) Proxy.newProxyInstance(PlaybackBoundsCheck.class.getClassLoader(),
                new Class<?>[]{MediaPeriod.class}, (object, method, argv) -> switch (method.getName()) {
                    case "getBufferedPositionUs", "getNextLoadPositionUs" -> buffered[0];
                    default -> throw new UnsupportedOperationException(method.getName());
                });
        var period = new ClippingMediaPeriod(child, false, 0, C.TIME_END_OF_SOURCE);
        for (long offset : new long[]{0, 37_000, 796_231_431}) {
            for (long duration : new long[]{1_235_321, 60_000_000, 43_200_000_000L}) {
                for (long trim : new long[]{1, 37, 115, 1_200}) {
                    long remaining = duration - trim * 1_000;
                    long end = offset + remaining;
                    var clip = new PlaybackBounds(duration, offset, trim, 20);
                    require(clip.originalUs == duration && clip.windowUs == remaining && clip.periodEndUs == end);
                    require(clip.active() && clip.defaultUs == 20_000 && clip.position(0) == 20_000);
                    period.updateClipping(0, clip.periodEndUs);
                    for (long distance : new long[]{-1, 0, 1}) {
                        buffered[0] = end + distance;
                        long expected = distance < 0 ? buffered[0] : C.TIME_END_OF_SOURCE;
                        require(period.getBufferedPositionUs() == expected);
                        require(period.getNextLoadPositionUs() == expected);
                    }
                    var reset = new PlaybackBounds(duration, offset, 0, C.TIME_UNSET);
                    period.updateClipping(0, reset.periodEndUs);
                    require(!reset.active() && reset.position(123_456) == 123_456);
                    require(period.getBufferedPositionUs() == buffered[0]);
                    require(new PlaybackBounds(duration, offset, trim, duration / 1000 + 1).position(1) == 0);
                    require(new PlaybackBounds(duration, offset, trim, C.TIME_UNSET).position(remaining) == 0);
                }
            }
        }
        for (long duration : new long[]{-1, C.TIME_UNSET, C.TIME_END_OF_SOURCE, 0, 1, 1000}) {
            require(!new PlaybackBounds(duration, 0, 1, 0).active());
        }
        require(!new PlaybackBounds(2000, Long.MAX_VALUE, 1, 0).active());
        require(!new PlaybackBounds(2000, 0, Long.MAX_VALUE, 0).active());
        require(!new PlaybackBounds(2000, -1, 1, 0).active());
        require(!new PlaybackBounds(2000, 0, -1, 0).active());
        System.out.println("OPEN_TV_END_TRIM Media3 ClippingMediaPeriod " + count + " checks");
    }
}
