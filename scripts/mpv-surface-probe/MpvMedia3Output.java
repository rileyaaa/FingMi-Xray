package com.fongmi.android.tv.probe;

import android.os.Handler;
import android.os.Looper;
import android.view.Surface;
import androidx.media3.common.SimpleBasePlayer;
import java.io.File;
import java.io.IOException;

/**
 * 593 Media3 player's native-output slice. Only a caller-owned Surface is supported here.
 * A future PlayerView host must retain SurfaceHolder/TextureView retirement ownership.
 * This is not a Player implementation and is not wired into the Activity yet.
 */
public final class MpvMedia3Output implements AutoCloseable {
    private final MpvSurfaceProbe probe;
    private final Handler application;
    private final Runnable invalidatePlayerState;
    private Surface surface;
    private long surfaceGeneration, mediaGeneration;
    private final MpvMedia3FrameGate firstFrame = new MpvMedia3FrameGate();
    private boolean closed;

    public MpvMedia3Output(MpvSurfaceProbe probe, Handler application, Runnable invalidatePlayerState) {
        this.probe = probe;
        this.application = application;
        this.invalidatePlayerState = invalidatePlayerState;
        verifyApplicationThread();
        probe.setFirstFrameListener(application, this::received);
    }

    public void setVideoSurface(Surface surface) {
        verifyApplicationThread();
        if (closed || this.surface == surface) return;
        final long generation = probe.replace(surface);
        this.surface = surface;
        this.surfaceGeneration = generation;
        firstFrame.reset(surface == null ? 0 : surfaceGeneration, mediaGeneration);
    }

    MpvSurfaceProbe.SurfaceUse attachTrackedSurface(Surface surface) {
        verifyApplicationThread();
        if (closed || surface == null || this.surface != null)
            throw new IllegalStateException("retire old video output before tracked attachment");
        final MpvSurfaceProbe.SurfaceUse use = probe.replaceTracked(surface);
        this.surface = surface;
        this.surfaceGeneration = use.generation;
        firstFrame.reset(use.generation, mediaGeneration);
        return use;
    }

    public void clearVideoSurface(Surface owner) {
        verifyApplicationThread();
        if (!closed && (owner == null || owner == surface)) setVideoSurface(null);
    }

    public void loadFixture(File file) throws IOException {
        verifyApplicationThread();
        if (closed) throw new IllegalStateException("native output closed");
        mediaGeneration = probe.loadFixtureSession(file);
        firstFrame.reset(surface == null ? 0 : surfaceGeneration, mediaGeneration);
    }

    long mediaGenerationForFixture() { return mediaGeneration; }

    private void received(long nativeSurface, long nativeMedia) {
        verifyApplicationThread();
        if (!closed && firstFrame.offer(nativeSurface, nativeMedia)) invalidatePlayerState.run();
    }

    /** Use only for the next actual state publication by the owning Media3 player. */
    public void applyToPublishedState(SimpleBasePlayer.State.Builder builder) {
        verifyApplicationThread();
        builder.setNewlyRenderedFirstFrame(!closed && firstFrame.take());
    }

    @Override public void close() {
        verifyApplicationThread();
        if (closed) return;
        closed = true;
        firstFrame.reset(0, 0);
        surface = null;
        probe.close();
    }

    private void verifyApplicationThread() {
        if (Looper.myLooper() != application.getLooper())
            throw new IllegalStateException("MPV output must run on the owning Media3 application looper");
    }
}
