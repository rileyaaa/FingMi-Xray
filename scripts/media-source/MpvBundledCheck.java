package androidx.media3.mpvplayer;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;

public final class MpvBundledCheck {
    public static void main(String[] args) throws Exception {
        boolean expected = switch (args[0]) {
            case "present" -> true;
            case "absent" -> false;
            default -> throw new IllegalArgumentException("Expected present or absent");
        };
        CountDownLatch start = new CountDownLatch(1);
        List<FutureTask<Void>> results = new ArrayList<>();
        for (int i = 0; i < 8; i++) {
            FutureTask<Void> task = new FutureTask<>(() -> {
                start.await();
                for (int j = 0; j < 64; j++) {
                    if (MpvLibrary.isAvailable() != expected) throw new AssertionError("Inconsistent MPV availability");
                    try {
                        MpvLibrary.requireBundled();
                        if (!expected) throw new AssertionError("Accepted missing player");
                    } catch (IllegalStateException e) {
                        if (expected || !(e.getCause() instanceof UnsatisfiedLinkError)) throw e;
                    }
                }
                return null;
            });
            results.add(task);
            new Thread(task).start();
        }
        start.countDown();
        for (FutureTask<Void> task : results) task.get();
        System.out.println("OPEN_MPV_BUNDLE " + args[0] + ": 512 availability and load pairs");
    }
}
