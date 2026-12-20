package com.fingmi593.tv;

import android.graphics.SurfaceTexture;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.TextureView;

import java.util.ArrayDeque;
import java.util.Objects;
import java.util.function.Consumer;

/** Media3 video targets. Borrow framework surfaces; own only wrappers for textures. */
final class MpvTvOutput {
    private final MpvPlaybackSlot slot;
    private final Consumer<Surface> change;
    private final Consumer<Surface> frame;
    private final ArrayDeque<Owned> retirements = new ArrayDeque<>();
    private Object target;
    private Registration active;
    private Surface current;

    private record Owned(Surface wrapper, SurfaceTexture texture) { }

    MpvTvOutput(MpvPlaybackSlot slot, Consumer<Surface> change, Consumer<Surface> frame) {
        this.slot = slot;
        this.change = change;
        this.frame = frame;
    }

    void attach(Object output) {
        Objects.requireNonNull(output);
        if (output == target) return;
        SurfaceHolder holder = null;
        if (output instanceof SurfaceView view) holder = view.getHolder();
        else if (output instanceof SurfaceHolder direct) holder = direct;
        else if (output instanceof TextureView view) {
            if (view.getSurfaceTextureListener() != null)
                throw new IllegalStateException("Texture already has a renderer");
        } else if (!(output instanceof Surface)) throw new IllegalArgumentException("Unknown video target");
        clear(null);
        target = output;
        active = new Registration();
        if (holder != null) {
            active.holder = holder;
            holder.addCallback(active);
            active.surfaceCreated(holder);
        } else if (output instanceof TextureView view) {
            view.setSurfaceTextureListener(active);
            if (view.isAvailable() && view.getSurfaceTexture() != null)
                active.onSurfaceTextureAvailable(view.getSurfaceTexture(), view.getWidth(), view.getHeight());
        } else active.publish((Surface) output);
    }

    void clear(Object expected) {
        if (active == null || (expected != null && target != expected)) return;
        Registration old = active;
        Object prior = target;
        target = null;
        active = null;
        if (old.holder != null) old.holder.removeCallback(old);
        if (prior instanceof TextureView view && view.getSurfaceTextureListener() == old)
            view.setSurfaceTextureListener(null);
        if (current != null) {
            var previous = current;
            current = null;
            change.accept(null);
            if (old.texture != null) retirements.addLast(new Owned(previous, null));
        }
        drain();
    }

    boolean drain() {
        for (var iterator = retirements.iterator(); iterator.hasNext();) {
            var item = iterator.next();
            if (!slot.retaining(item.wrapper)) {
                iterator.remove();
                item.wrapper.release();
                if (item.texture != null) item.texture.release();
            }
        }
        return retirements.isEmpty();
    }

    /** An initially empty texture may witness only its original movie/occurrence. UI thread only. */
    static final class FirstFrame<S> {
        private S surface;
        private Object item;
        private boolean qualified, pending, emitted;

        void surface(S next) {
            if (surface == next) return;
            surface = next;
            qualified = next != null;
            pending = emitted = false;
        }

        void item(Object next) {
            if (item == next) return;
            if (surface != null && item != null) qualified = false;
            item = next;
            pending = emitted = false;
        }

        void discard() {
            qualified = pending = emitted = false;
        }

        boolean frame(S observed, Object owner) {
            if (observed == null || observed != surface || owner == null || owner != item ||
                    !qualified || pending || emitted) return false;
            pending = true;
            return true;
        }

        boolean take(Object owner, boolean readyVideo) {
            if (!readyVideo || owner == null || owner != item || !qualified || !pending || emitted) return false;
            pending = false;
            emitted = true;
            return true;
        }
    }

    private final class Registration implements SurfaceHolder.Callback, TextureView.SurfaceTextureListener {
        private SurfaceHolder holder;
        private SurfaceTexture texture;
        private boolean freshTexture, reportedFrame;

        void publish(Surface surface) {
            if (this != active) return;
            if (surface != null && !surface.isValid()) surface = null;
            if (current == surface) return;
            current = surface;
            change.accept(surface);
        }

        @Override public void surfaceCreated(SurfaceHolder owner) {
            if (owner == holder) publish(owner.getSurface());
        }
        @Override public void surfaceChanged(SurfaceHolder owner, int format, int width, int height) {
            surfaceCreated(owner);
        }
        @Override public void surfaceDestroyed(SurfaceHolder owner) {
            if (owner == holder) publish(null);
        }
        @Override public void onSurfaceTextureAvailable(SurfaceTexture source, int width, int height) {
            if (this != active || texture == source) return;
            if (current != null) {
                Surface old = current;
                publish(null);
                retirements.addLast(new Owned(old, null));
            }
            var next = new Surface(source);
            if (next.isValid()) {
                texture = source;
                freshTexture = source.getTimestamp() == 0;
                reportedFrame = false;
                publish(next);
            } else next.release();
        }
        @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture source) {
            if (this != active || source != texture) return true;
            var previous = current;
            texture = null;
            publish(null);
            if (previous == null) return true;
            // Returning false transfers release to this owner; the UI thread
            // must not block while the decoder tears down its native window.
            retirements.addLast(new Owned(previous, source));
            drain();
            return false;
        }
        @Override public void onSurfaceTextureSizeChanged(SurfaceTexture source, int width, int height) { }
        @Override public void onSurfaceTextureUpdated(SurfaceTexture source) {
            if (this != active || source != texture || !freshTexture || reportedFrame ||
                    current == null || !current.isValid() || source.getTimestamp() <= 0) return;
            // TextureView may refresh on window re-layout before any buffer has arrived.
            // Only a current, initially empty texture with an actual timestamp is evidence.
            reportedFrame = true;
            frame.accept(current);
        }
    }
}
