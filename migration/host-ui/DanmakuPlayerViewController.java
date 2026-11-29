/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.danmaku;

import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import androidx.annotation.MainThread;
import androidx.annotation.Nullable;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.ui.PlayerView;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import okhttp3.OkHttpClient;

/** Controls the sole actual DanmakuController already owned by the bound PlayerView. */
@UnstableApi
@MainThread
public final class DanmakuPlayerViewController
    implements AutoCloseable, Player.Listener, View.OnAttachStateChangeListener {
  private final Handler handler = new Handler(Looper.getMainLooper());
  @Nullable private PlayerView view;
  @Nullable private Player player;
  @Nullable private DanmakuController owner;
  @Nullable private MediaItem media;
  @Nullable private Uri source;
  @Nullable private OkHttpClient client;
  private DanmakuConfig config = DanmakuConfig.DEFAULT;
  private boolean enabled = true;
  private volatile boolean closed;
  private volatile long generation;

  public void bind(@Nullable PlayerView next) {
    main();
    if (closed) return;
    Player nextPlayer = next == null ? null : next.getPlayer();
    if (next == view && nextPlayer == player) {
      syncMedia();
      return;
    }
    unbind();
    if (nextPlayer == null || next.getDanmakuView() == null) return;
    if (nextPlayer.getApplicationLooper() != Looper.getMainLooper())
      throw new IllegalArgumentException("PlayerView needs a main-looper player");
    view = next;
    player = nextPlayer;
    media = nextPlayer.getCurrentMediaItem();
    owner = next.getDanmakuController();
    owner.clearItems();
    owner.setOkHttpClient(client);
    owner.setConfig(config);
    owner.setEnabled(enabled);
    player.addListener(this);
    view.addOnAttachStateChangeListener(this);
  }

  public void setOkHttpClient(@Nullable OkHttpClient client) {
    main();
    if (closed) return;
    this.client = client;
    if (current()) owner.setOkHttpClient(client);
  }

  public void setConfig(DanmakuConfig config) {
    main();
    if (closed) return;
    this.config = Objects.requireNonNull(config);
    if (current()) owner.setConfig(config);
  }

  public void setEnabled(boolean enabled) {
    main();
    if (closed || this.enabled == enabled) return;
    this.enabled = enabled;
    generation++;
    if (current()) owner.setEnabled(enabled);
  }

  public void setDataSource(@Nullable Uri uri) {
    main();
    if (!current()) return;
    syncMedia();
    if (Objects.equals(source, uri)) {
      // The existing owner refreshes a still-current URL, e.g. after the client changes.
      if (uri != null) view.setDanmakuSource(uri);
      return;
    }
    generation++;
    source = uri;
    // Preserve the fixed same-author loader, parsers, cancellation and HTTP client.
    view.setDanmakuSource(uri);
  }

  public List<Danmaku> getItems() {
    main();
    if (!current()) return Collections.emptyList();
    syncMedia();
    // Return the immutable snapshot of actual owner chunks. No parallel list.
    return owner.getItems();
  }

  public void sendNow(String text) {
    main();
    if (enabled && current() && view.isAttachedToWindow()) {
      syncMedia();
      owner.sendNow(Objects.requireNonNull(text));
    }
  }

  /** A live item is immediate, not inserted into the timed VOD timeline. */
  @androidx.annotation.AnyThread
  public void post(Danmaku item) {
    Objects.requireNonNull(item);
    if (closed) return;
    long token = generation;
    if (Looper.myLooper() == Looper.getMainLooper()) deliver(token, item);
    else handler.post(() -> deliver(token, item));
  }

  private void deliver(long token, Danmaku item) {
    if (closed || token != generation || !enabled || !current() || !view.isAttachedToWindow()) return;
    syncMedia();
    if (token == generation) owner.sendNow(item);
  }

  private boolean current() {
    return !closed && owner != null && view != null && view.getPlayer() == player;
  }

  private static boolean sameMedia(@Nullable MediaItem left, @Nullable MediaItem right) {
    return left == right || (left != null && right != null
        && left.requestMetadata == right.requestMetadata && left.equals(right));
  }

  private void syncMedia() {
    if (!current()) return;
    MediaItem item = player.getCurrentMediaItem();
    if (!sameMedia(media, item)) {
      generation++;
      media = item;
      source = null;
      owner.clearItems();
    }
  }

  @Override public void onMediaItemTransition(@Nullable MediaItem item, int reason) {
    syncMedia();
  }

  @Override public void onViewAttachedToWindow(View attached) {
    if (attached == view) syncMedia();
  }

  @Override public void onViewDetachedFromWindow(View detached) {
    if (detached == view) generation++;
  }

  private void unbind() {
    generation++;
    if (player != null) player.removeListener(this);
    if (view != null) view.removeOnAttachStateChangeListener(this);
    if (owner != null && view.getPlayer() == player) owner.clearItems();
    view = null;
    player = null;
    owner = null;
    media = null;
    source = null;
  }

  private static void main() {
    if (Looper.myLooper() != Looper.getMainLooper())
      throw new IllegalStateException("Danmaku view operations require the main looper");
  }

  @Override public void close() {
    main();
    if (closed) return;
    unbind();
    closed = true;
    handler.removeCallbacksAndMessages(null);
  }
}
