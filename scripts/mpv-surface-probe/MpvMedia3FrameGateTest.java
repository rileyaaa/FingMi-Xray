package com.fongmi.android.tv.probe;

public final class MpvMedia3FrameGateTest {
    public static void main(String[] args) {
        MpvMedia3FrameGate gate = new MpvMedia3FrameGate();
        assert !gate.offer(0, 0) && !gate.take();
        gate.reset(1, 2);
        assert !gate.offer(0, 2) && !gate.offer(1, 1) && !gate.take();
        assert gate.offer(1, 2);
        assert !gate.offer(1, 2) && gate.take() && !gate.take();
        assert !gate.offer(1, 2); // A retained or repeated picture does not reopen the same edge.
        gate.reset(3, 2); // Same media, new actual surface.
        assert !gate.offer(1, 2) && gate.offer(3, 2);
        gate.reset(3, 4); // New media before the previous event reached Media3.
        assert !gate.take() && !gate.offer(3, 2) && gate.offer(3, 4) && gate.take();
        gate.reset(0, 4); // No visible output.
        assert !gate.offer(3, 4) && !gate.take();
        gate.reset(5, 4);
        assert gate.offer(5, 4);
        gate.reset(0, 0); // Closure flushes a posted but not published application event.
        assert !gate.take() && !gate.offer(5, 4);
        System.out.println("PASS: Media3 first-frame edge only once for current media/current output");
    }
}
