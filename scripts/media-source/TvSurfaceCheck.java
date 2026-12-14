package androidx.media3.ui;

import androidx.media3.common.VideoTransform;
import java.util.Random;

public final class TvSurfaceCheck implements TvSurfaceBinding.Link<Object, Object> {
    private Object owner, surface;
    private int count;

    public void attach(Object who, Object target) {
        check(who != null && target != null && owner == null && surface == null);
        owner = who;
        surface = target;
    }

    public void clear(Object who, Object target) {
        check(who != null && who == owner && target != null && target == surface);
        owner = surface = null;
    }

    private void check(boolean valid) {
        if (!valid) throw new AssertionError("Output " + count);
        count++;
    }

    private void run() {
        TvSurfaceBinding<Object, Object> tv = new TvSurfaceBinding<>(this);
        Object[] people = {new String("a"), new String("a"), null};
        Object[] targets = {new String("x"), new String("x"), null};
        Random random = new Random(593);
        Object last = null;
        VideoTransform wide = new VideoTransform(1.15f, 1.3f, .5f, -1.25f);
        for (int i = 0; i < 4096; i++) {
            Object next = people[random.nextInt(3)];
            Object target = targets[random.nextInt(3)];
            boolean can = random.nextBoolean();
            boolean active = next != null && target != null && can;
            tv.bind(next, target, can);
            check(owner == (active ? next : null) && surface == (active ? target : null));
            check(next == last || tv.transform() == VideoTransform.DEFAULT && tv.override() == 0);
            int before = count;
            tv.bind(next, target, can);
            check(before == count);
            if (next != null) {
                tv.transform(wide);
                tv.override(16f / 9f);
                check(tv.ratio(720, 576, 1.0666667f) == 16f / 9f);
                tv.override(0);
                check(Math.abs(tv.ratio(720, 576, 1.0666667f) - 4f / 3f) < 0.00001f);
                check(tv.transform() == wide && tv.transform().panY == -1.25f);
            }
            last = next;
        }
        tv.bind(null, null, false);
        check(owner == null && surface == null);
        check(tv.ratio(720, 0, 1) == 0 && tv.ratio(720, 576, Float.NaN) == 0);
        check(new VideoTransform(10000, 1, 0, 0).scaleX == 10000);
        for (float bad : new float[]{0, -1, Float.NaN, Float.POSITIVE_INFINITY, 10001}) {
            try { new VideoTransform(bad, 1, 0, 0); throw new AssertionError("Scale accepted"); }
            catch (IllegalArgumentException expected) { count++; }
        }
        System.out.println("OPEN_TV_OUTPUT checks=" + count + " transitions=4096 replay/owner/resize/scale");
    }

    public static void main(String[] args) {
        new TvSurfaceCheck().run();
    }
}
