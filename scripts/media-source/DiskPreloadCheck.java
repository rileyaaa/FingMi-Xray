package androidx.media3.exoplayer.source.preload;

import androidx.media3.common.C;
import androidx.media3.common.PriorityTaskManager;

public final class DiskPreloadCheck {
    private static int count;
    private static void check(boolean valid) {
        count++;
        if (!valid) throw new AssertionError("Disk preload #" + count);
    }

    public static void main(String[] args) {
        var priorities = new PriorityTaskManager();
        priorities.add(C.PRIORITY_DOWNLOAD);
        check(priorities.proceedNonBlocking(C.PRIORITY_DOWNLOAD));
        priorities.add(C.PRIORITY_PLAYBACK);
        check(!priorities.proceedNonBlocking(C.PRIORITY_DOWNLOAD));
        for (long length = 20_000; length <= 120_000; length += 10_000) {
            long total = length * 30;
            var plan = new DiskPreloadWindow(length);
            check(plan.reserve(0, 0, total, true, priorities.proceedNonBlocking(C.PRIORITY_DOWNLOAD)) == 0);
            check(plan.reserve(0, 0, total, false, true) == 0);
            check(plan.reserve(0, 0, C.TIME_UNSET, true, true) == 0);
            check(plan.reserve(0, 0, total, true, true) == length);
            check(plan.reserve(0, length - 1, total, true, true) == 0);
            plan.complete();
            check(plan.reserve(0, length / 2 - 1, total, true, true) == 0);
            check(plan.reserve(0, length / 2, total, true, true) == length);
            check(plan.reserve(0, total - 37, total, true, true) == 37);
            plan.complete();
            check(plan.reserve(0, total - 1, total, true, true) == 0);
            check(plan.reserve(0, 100, total, true, true) == length);
            plan.reset();
            check(plan.reserve(0, 100, total, true, true) == length);
            plan.fail(37);
            check(plan.reserve(30_036, 100, total, true, true) == 0);
            check(plan.reserve(30_037, 100, total, true, true) == length);
            check(plan.reserve(30_038, Long.MAX_VALUE - 3, Long.MAX_VALUE, true, true) == 3);
        }
        System.out.println("OPEN_TV_DISK_PRELOAD Media3 priority + window " + count + " checks");
    }
}
