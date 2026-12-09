package com.fongmi.android.tv.probe;

import android.graphics.SurfaceTexture;
import android.os.Handler;
import android.os.Looper;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.TextureView;
import java.util.Collections;
import java.util.Set;
import java.util.WeakHashMap;

/** PlayerView output ownership slice, not installed in the Activity. */
public final class MpvMedia3Views implements AutoCloseable {
    private final MpvMedia3Output output;
    private final Handler main;
    private Binding current;
    private boolean closed;

    public MpvMedia3Views(MpvMedia3Output output, Handler main) {
        if (main.getLooper() != Looper.getMainLooper())
            throw new IllegalArgumentException("PlayerView uses the main application looper");
        this.output = output;
        this.main = main;
        verifyThread();
    }

    /** Receives the four shapes of Media3 handleSetVideoOutput, in the app's UI actor. */
    public void setVideoOutput(Object target) {
        verifyThread();
        if (closed) throw new IllegalStateException("video outputs closed");
        if (target == null) throw new NullPointerException("video output");
        if (current != null && current.key == target) return;

        final Binding next;
        if (target instanceof SurfaceView) {
            next = new HolderBinding(target, ((SurfaceView) target).getHolder());
        } else if (target instanceof SurfaceHolder) {
            next = new HolderBinding(target, (SurfaceHolder) target);
        } else if (target instanceof TextureView) {
            TextureView view = (TextureView) target;
            // Preserve any independently installed owner. Acquiring or deferring
            // a SurfaceTexture with two listeners would have ambiguous lifetime.
            if (view.getSurfaceTextureListener() != null)
                throw new IllegalStateException("TextureView already has a SurfaceTexture owner");
            next = new TextureBinding(view);
        } else if (target instanceof Surface) {
            next = new RawBinding((Surface) target);
        } else {
            throw new IllegalArgumentException("unsupported Media3 video output type");
        }
        retireCurrent();
        current = next;
        try {
            next.install();
        } catch (RuntimeException | Error failure) {
            current = null;
            try {
                next.uninstall();
            } catch (RuntimeException | Error cleanup) {
                failure.addSuppressed(cleanup);
            }
            throw failure;
        }
    }

    /** Null is explicit unconditional clear; a stale object cannot detach a new owner. */
    public void clearVideoOutput(Object expected) {
        verifyThread();
        if (current != null && (expected == null || current.key == expected)) retireCurrent();
    }

    private void retireCurrent() {
        Binding old = current;
        current = null;
        if (old != null) old.uninstall();
    }

    @Override public void close() {
        verifyThread();
        if (closed) return;
        closed = true;
        retireCurrent();
        output.close();
    }

    private void verifyThread() {
        if (Looper.myLooper() != main.getLooper())
            throw new IllegalStateException("view output requires the application looper");
    }

    private abstract class Binding {
        final Object key;
        Surface surface;
        MpvSurfaceProbe.SurfaceUse use;

        Binding(Object key) { this.key = key; }
        abstract void install();
        abstract void uninstall();

        void attach(Surface value) {
            use = output.attachTrackedSurface(value);
            surface = value;
        }

        MpvSurfaceProbe.SurfaceUse detach() {
            final MpvSurfaceProbe.SurfaceUse token = use;
            if (token == null) return null;
            output.clearVideoSurface(surface);
            use = null;
            surface = null;
            return token;
        }

        void retireBorrowedSurface() {
            MpvSurfaceProbe.SurfaceUse token = detach();
            // This does not hold a Java monitor; JNI can post a last frame while
            // the worker retires. A timeout would not meet SurfaceHolder's contract.
            if (token != null) token.awaitRetired();
        }
    }

    private final class RawBinding extends Binding {
        private final Surface raw;
        RawBinding(Surface raw) { super(raw); this.raw = raw; }
        @Override void install() { attach(raw); }
        @Override void uninstall() { retireBorrowedSurface(); }
    }

    private final class HolderBinding extends Binding implements SurfaceHolder.Callback {
        private final SurfaceHolder holder;
        HolderBinding(Object key, SurfaceHolder holder) { super(key); this.holder = holder; }

        @Override void install() {
            holder.addCallback(this);
            connectCurrentSurface();
        }

        private void connectCurrentSurface() {
            verifyThread();
            if (current != this) return;
            final Surface candidate = holder.getSurface();
            if (candidate != null && candidate.isValid() && candidate != surface) {
                retireBorrowedSurface();
                attach(candidate);
            }
        }

        @Override public void surfaceCreated(SurfaceHolder callbackHolder) {
            if (callbackHolder == holder) connectCurrentSurface();
        }

        @Override public void surfaceChanged(SurfaceHolder callbackHolder, int format, int width, int height) {
            if (callbackHolder == holder) connectCurrentSurface();
        }

        @Override public void surfaceDestroyed(SurfaceHolder callbackHolder) {
            verifyThread();
            if (callbackHolder == holder && current == this) retireBorrowedSurface();
        }

        @Override void uninstall() {
            retireBorrowedSurface();
            holder.removeCallback(this);
        }
    }

    private final class TextureBinding extends Binding implements TextureView.SurfaceTextureListener {
        private final TextureView view;
        // An already adopted texture never goes back to framework ownership, even
        // for a late duplicate callback. Weak entries do not pin released textures.
        private final Set<SurfaceTexture> adopted = Collections.newSetFromMap(new WeakHashMap<>());
        private SurfaceTexture texture;

        TextureBinding(TextureView view) { super(view); this.view = view; }

        @Override void install() {
            view.setSurfaceTextureListener(this);
            final SurfaceTexture connected = view.getSurfaceTexture();
            if (view.isAvailable() && connected != null) onSurfaceTextureAvailable(connected,
                    view.getWidth(), view.getHeight());
        }

        @Override public void onSurfaceTextureAvailable(SurfaceTexture value, int width, int height) {
            verifyThread();
            if (current != this || texture == value || adopted.contains(value)) return;
            retireViewOwnedTexture();
            final Surface wrapper = new Surface(value);
            boolean installed = false;
            try {
                attach(wrapper);
                texture = value;
                installed = true;
            } finally {
                if (!installed) wrapper.release();
            }
        }

        @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture value) {
            verifyThread();
            if (adopted.contains(value)) return false;
            if (current != this || value != texture || use == null) return true;
            final Surface wrapper = surface;
            final MpvSurfaceProbe.SurfaceUse token = detach();
            texture = null;
            adopted.add(value);
            // Return false to take client ownership. When the native fence has
            // closed, post after this callback so the view has received that choice.
            token.whenRetired(() -> {
                Runnable release = () -> {
                    try {
                        wrapper.release();
                    } finally {
                        value.release();
                    }
                };
                if (!main.post(release)) release.run(); // Main looper is shutting down.
            });
            return false;
        }

        @Override public void onSurfaceTextureSizeChanged(SurfaceTexture value, int width, int height) {}
        @Override public void onSurfaceTextureUpdated(SurfaceTexture value) {}

        private void retireViewOwnedTexture() {
            final Surface wrapper = surface;
            retireBorrowedSurface();
            texture = null;
            if (wrapper != null) wrapper.release();
            // The view still owns its SurfaceTexture on ordinary clear/replacement.
        }

        @Override void uninstall() {
            retireViewOwnedTexture();
            if (view.getSurfaceTextureListener() == this) view.setSurfaceTextureListener(null);
        }
    }
}
