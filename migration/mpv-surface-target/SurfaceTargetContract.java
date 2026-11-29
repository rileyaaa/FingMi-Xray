// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.video;

import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.TextureView;
import androidx.media3.common.util.Size;
import java.util.ArrayDeque;

/** Exact production target, deterministic platform/looper boundary only. */
public final class SurfaceTargetContract {
  private static final class Holder implements SurfaceHolder {
    final Surface surface = new Surface();
    final Rect frame = new Rect(640, 360);
    Callback callback;
    boolean reenterOnRemove;
    public Surface getSurface() { return surface; }
    public Rect getSurfaceFrame() { return frame; }
    public void addCallback(Callback c) { callback = c; }
    public void removeCallback(Callback c) {
      check(callback == c, "wrong callback removed");
      if (reenterOnRemove) c.surfaceChanged(this, 0, 19, 23);
      callback = null;
    }
  }

  private static final class Host implements MpvSurfaceTarget.Host {
    final ArrayDeque<Runnable> queued = new ArrayDeque<>();
    Surface surface;
    Size size = Size.UNKNOWN;
    int changes, sizes, waits;
    boolean reject;
    Runnable beforeWait;
    public void runOnPlayerLooper(Runnable task) { queued.add(task); }
    public void runOnPlayerLooperAndWait(Runnable task) {
      waits++;
      if (beforeWait != null) {
        Runnable hook = beforeWait;
        beforeWait = null;
        hook.run();
      }
      task.run();
    }
    public boolean onSurfaceChanged(Surface next) {
      changes++;
      if (reject || surface == next) return false;
      surface = next;
      return true;
    }
    public void onSurfaceSizeChanged(Size next) { sizes++; size = next; }
    void drain() { while (!queued.isEmpty()) queued.remove().run(); }
  }

  private static void check(boolean ok, String message) {
    if (!ok) throw new AssertionError(message);
  }

  private static void sameSize(Host h, int w, int height, String reason) {
    check(h.size.getWidth() == w && h.size.getHeight() == height, reason);
  }

  private static void unchanged(Host h, Surface surface, int sizes, int changes) {
    check(h.surface == surface && h.sizes == sizes && h.changes == changes,
        "stale registration mutated output or size");
  }

  private static void holderNormal() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h); Holder a = new Holder();
    target.setSurfaceView(new SurfaceView(a));
    check(h.surface == a.surface, "holder attach"); sameSize(h, 640, 360, "holder size");
    a.callback.surfaceChanged(a, 0, 800, 450); h.drain(); sameSize(h, 800, 450, "current resize");
    a.callback.surfaceDestroyed(a); check(h.surface == null && h.waits == 1, "synchronous detach");
    sameSize(h, 0, 0, "destroy size");
    a.callback.surfaceCreated(a); h.drain(); check(h.surface == a.surface, "same registration recreated");
    target.clear(); check(a.callback == null && h.surface == null, "clear");
    check(a.surface.releases == 0, "holder is not owned");
  }

  private static void holderQueued() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    Holder a = new Holder(), b = new Holder(); target.setSurfaceHolder(a);
    a.callback.surfaceChanged(a, 0, 10, 20);
    target.setSurfaceHolder(b); target.setSurfaceHolder(a);
    int sizes = h.sizes, changes = h.changes;
    h.drain(); unchanged(h, a.surface, sizes, changes);
    a.callback.surfaceChanged(a, 0, 800, 450); h.drain(); sameSize(h, 800, 450, "new holder callback");
  }

  private static void holderLate() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    Holder a = new Holder(); target.setSurfaceHolder(a);
    SurfaceHolder.Callback old = a.callback; target.setSurfaceHolder(a);
    int sizes = h.sizes, changes = h.changes;
    old.surfaceCreated(a); old.surfaceChanged(a, 0, 11, 21); old.surfaceDestroyed(a); h.drain();
    unchanged(h, a.surface, sizes, changes); check(h.waits == 0, "stale destroy waited");
  }

  private static void holderWait() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    Holder a = new Holder(); target.setSurfaceHolder(a); SurfaceHolder.Callback old = a.callback;
    h.beforeWait = () -> target.setSurfaceHolder(a);
    old.surfaceDestroyed(a);
    check(h.surface == a.surface, "stale synchronous destroy detached new registration");
    sameSize(h, 640, 360, "stale destroy zeroed new registration");
  }

  private static void holderRemoveReentrant() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h); Holder a = new Holder();
    target.setSurfaceHolder(a); a.reenterOnRemove = true; target.setSurfaceHolder(a);
    int sizes = h.sizes, changes = h.changes;
    h.drain(); unchanged(h, a.surface, sizes, changes);
  }

  private static void textureNormal() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    SurfaceTexture tex = new SurfaceTexture(); TextureView view = new TextureView(tex);
    target.setTextureView(view); Surface first = h.surface; check(first != null, "texture attach");
    view.getSurfaceTextureListener().onSurfaceTextureSizeChanged(tex, 900, 500); h.drain();
    sameSize(h, 900, 500, "texture resize");
    check(view.getSurfaceTextureListener().onSurfaceTextureDestroyed(tex), "platform owns texture");
    check(h.surface == null && first.releases == 1 && h.waits == 1, "owned detach/release");
    view.getSurfaceTextureListener().onSurfaceTextureAvailable(tex, 640, 360); h.drain();
    Surface next = h.surface; check(next != null && next != first, "texture recreation");
    target.clear(); check(next.releases == 1 && view.getSurfaceTextureListener() == null, "texture clear");
  }

  private static void textureQueued() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    SurfaceTexture tex = new SurfaceTexture(); TextureView view = new TextureView(tex);
    target.setTextureView(view); Surface first = h.surface;
    view.getSurfaceTextureListener().onSurfaceTextureSizeChanged(tex, 11, 21);
    target.setTextureView(view); Surface next = h.surface;
    check(first.releases == 1 && next != first, "replacement ownership");
    int sizes = h.sizes, changes = h.changes;
    h.drain(); unchanged(h, next, sizes, changes); check(next.releases == 0, "stale released current");
  }

  private static void textureLate() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    SurfaceTexture tex = new SurfaceTexture(); TextureView view = new TextureView(tex);
    target.setTextureView(view); TextureView.SurfaceTextureListener old = view.getSurfaceTextureListener();
    target.setTextureView(view); Surface next = h.surface; int sizes = h.sizes, changes = h.changes;
    old.onSurfaceTextureAvailable(tex, 1, 2); old.onSurfaceTextureSizeChanged(tex, 3, 4);
    old.onSurfaceTextureDestroyed(tex); h.drain(); unchanged(h, next, sizes, changes);
    check(next.releases == 0 && h.waits == 0, "stale texture destroy");
  }

  private static void textureWait() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    SurfaceTexture tex = new SurfaceTexture(); TextureView view = new TextureView(tex);
    target.setTextureView(view); TextureView.SurfaceTextureListener old = view.getSurfaceTextureListener();
    h.beforeWait = () -> target.setTextureView(view);
    old.onSurfaceTextureDestroyed(tex);
    check(h.surface != null && h.surface.releases == 0, "stale texture destroy detached new registration");
    sameSize(h, 640, 360, "stale texture destroy zeroed size");
  }

  private static void release() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    SurfaceTexture tex = new SurfaceTexture(); TextureView view = new TextureView(tex);
    target.setTextureView(view); Surface owned = h.surface;
    TextureView.SurfaceTextureListener old = view.getSurfaceTextureListener();
    old.onSurfaceTextureSizeChanged(tex, 1, 2); target.prepareForRelease();
    check(view.getSurfaceTextureListener() == null && owned.releases == 0, "release waits for native");
    int sizes = h.sizes, changes = h.changes; h.drain();
    old.onSurfaceTextureDestroyed(tex); unchanged(h, owned, sizes, changes);
    target.onNativeSessionEnded(); check(owned.releases == 1, "session ends owned surface");
    target.onNativeSessionEnded(); check(owned.releases == 1, "double release");
  }

  private static void failedReplace() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    TextureView a = new TextureView(new SurfaceTexture()), b = new TextureView(new SurfaceTexture());
    target.setTextureView(a); Surface old = h.surface; h.reject = true;
    target.setTextureView(b); Surface rejected = Surface.lastConstructed;
    check(h.surface == old && old.releases == 0 && rejected.releases == 1, "failed attach ownership");
    h.reject = false; target.clear(); check(old.releases == 1, "old released on successful detach");
  }

  private static void independent() {
    Host video = new Host(), osd = new Host();
    MpvSurfaceTarget v = new MpvSurfaceTarget(video), o = new MpvSurfaceTarget(osd);
    Holder a = new Holder(), b = new Holder(); v.setSurfaceHolder(a); o.setSurfaceHolder(b);
    int changes = video.changes, sizes = video.sizes;
    b.callback.surfaceDestroyed(b); unchanged(video, a.surface, sizes, changes);
    check(osd.surface == null, "osd detaches independently");
    Surface raw = new Surface(); v.setSurface(raw); check(video.surface == raw, "raw surface");
    sameSize(video, -1, -1, "raw unknown size"); v.clear(); check(raw.releases == 0, "raw not owned");
  }

  private static void foreignListener() {
    Host h = new Host(); MpvSurfaceTarget target = new MpvSurfaceTarget(h);
    TextureView a = new TextureView(new SurfaceTexture()); target.setTextureView(a);
    TextureView.SurfaceTextureListener other = new TextureView.SurfaceTextureListener() {
      public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int height) {}
      public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int height) {}
      public boolean onSurfaceTextureDestroyed(SurfaceTexture t) { return true; }
      public void onSurfaceTextureUpdated(SurfaceTexture t) {}
    };
    a.setSurfaceTextureListener(other); target.clear();
    check(a.getSurfaceTextureListener() == other, "foreign listener removed");
  }

  public static void main(String[] args) {
    switch (args[0]) {
      case "holder-normal": holderNormal(); break;
      case "holder-queued": holderQueued(); break;
      case "holder-late": holderLate(); break;
      case "holder-wait": holderWait(); break;
      case "holder-remove-reentrant": holderRemoveReentrant(); break;
      case "texture-normal": textureNormal(); break;
      case "texture-queued": textureQueued(); break;
      case "texture-late": textureLate(); break;
      case "texture-wait": textureWait(); break;
      case "release": release(); break;
      case "failed-replace": failedReplace(); break;
      case "independent": independent(); break;
      case "foreign-listener": foreignListener(); break;
      default: throw new AssertionError("unknown case");
    }
    System.out.println("PASS_SURFACE_TARGET " + args[0]);
  }
}
