package androidx.media3.ui;

import android.graphics.Color;
import android.view.Gravity;
import android.view.MotionEvent;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.DiscMenuState;
import android.view.SurfaceView;
import android.view.TextureView;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.TextView;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.common.VideoSize;
import androidx.media3.common.VideoTransform;

/**
 * The three Leanback layouts deliberately inflate PlayerView with surface_type=none.
 * Supply one replaceable video layer below its shutter, preserving subtitles, overlays and controls.
 */
public final class TvPlayerOutput extends FrameLayout implements DiscMenuController.Listener, TvSurfaceBinding.Link<Player, View> {
    private final PlayerView host;
    private final AspectRatioFrameLayout frame;
    private final TvSurfaceBinding<Player, View> binding = new TvSurfaceBinding<>(this);
    private final Runnable refresh = this::refresh;
    private Player player, backend;
    private View surface;
    private boolean ownsMpvTexture, renewMpvAfterItem, changingSurface;
    private Object textureItem;
    private TextView debug;
    private DiscMenuController disc;
    private DiscMenuController.Listener activity;
    private TextView picker;
    private int first, rows;

    public void discMenu(DiscMenuController value, DiscMenuController.Listener owner) {
        if (disc != null) {
            disc.detach(this);
            disc.detach(activity);
        }
        disc = value;
        activity = value == null ? null : owner;
        if (disc != null) {
            disc.observe(this);
            disc.observe(owner);
        }
        onDiscMenuStateChanged(value == null ? DiscMenuState.EMPTY : value.state());
    }

    @Override public void onDiscMenuStateChanged(DiscMenuState state) {
        if (disc == null || state.phase != DiscMenuState.PHASE_ACTIVE) {
            if (picker != null) picker.setVisibility(GONE);
            return;
        }
        if (picker == null) {
            picker = new TextView(getContext());
            picker.setTextColor(Color.WHITE);
            picker.setBackgroundColor(0xdb101010);
            picker.setTextSize(19);
            picker.setGravity(Gravity.CENTER);
            picker.setIncludeFontPadding(false);
            host.addView(picker, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        }
        var entries = disc.editions();
        rows = Math.min(9, entries.size());
        first = Math.min(entries.size() - rows, Math.max(0, state.cursor - rows / 2));
        StringBuilder lines = new StringBuilder();
        for (int i = first; i < first + rows; i++) {
            if (i != first) lines.append('\n');
            var row = entries.get(i);
            lines.append(i == state.cursor ? "  ▶ " : "     ").append(row.label)
                    .append(row.selected ? "  ✓  " : "     ");
        }
        picker.setText(lines);
        picker.bringToFront();
        picker.setVisibility(VISIBLE);
    }

    public void discTouch(MotionEvent event) {
        if (picker == null || !picker.isShown() || disc == null || !disc.isActive() || picker.getHeight() <= 0) return;
        int[] origin = new int[2];
        picker.getLocationOnScreen(origin);
        float x = event.getRawX() - origin[0], y = event.getRawY() - origin[1];
        if (x < 0 || x >= picker.getWidth() || y < 0 || y >= picker.getHeight()) return;
        DiscMenuController active = disc;
        if (active.position(first + (int) (y * rows / picker.getHeight())) && active == disc &&
                event.getActionMasked() == MotionEvent.ACTION_UP) active.sendAction("select");
    }

    private TvPlayerOutput(PlayerView host, AspectRatioFrameLayout frame) {
        super(host.getContext());
        this.host = host;
        this.frame = frame;
        setFocusable(false);
        setClickable(false);
    }

    public static TvPlayerOutput of(PlayerView host) {
        int id = host.getResources().getIdentifier("exo_content_frame", "id", host.getContext().getPackageName());
        View content = id == 0 ? null : host.findViewById(id);
        if (!(content instanceof AspectRatioFrameLayout frame) || host.getVideoSurfaceView() != null)
            throw new IllegalStateException("Expected a TV PlayerView without a built-in surface");
        if (frame.getChildAt(0) instanceof TvPlayerOutput found) return found;
        TvPlayerOutput next = new TvPlayerOutput(host, frame);
        frame.addView(next, 0, new FrameLayout.LayoutParams(-1, -1));
        return next;
    }

    /** Translation follows the same aspect frame, independently of primary/secondary selection. */
    public void addSubtitleView(SubtitleView extra) {
        if (extra == host.getSubtitleView() || extra.getParent() != null)
            throw new IllegalArgumentException("Subtitle layer already attached");
        extra.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        frame.addView(extra, new FrameLayout.LayoutParams(-1, -1));
    }

    public void removeSubtitleView(SubtitleView extra) {
        if (extra.getParent() == frame && extra != host.getSubtitleView()) frame.removeView(extra);
    }

    public void bind(Player next, boolean texture) {
        bind(next, texture, false);
    }

    public void bind(Player next, boolean texture, boolean ownsMpvVodTexture) {
        bind(next, texture, ownsMpvVodTexture, ownsMpvVodTexture);
    }

    public void bind(Player next, boolean texture, boolean mpvOwner, boolean vodItemRenewal) {
        texture = TvOutputMode.useTexture(texture, mpvOwner);
        final boolean owned = next != null && texture && mpvOwner;
        final boolean renew = owned && vodItemRenewal;
        if (player != next) {
            Player previousPlayer = player;
            if (previousPlayer != null) previousPlayer.removeListener(this);
            if (ownsMpvTexture) {
                replaceSurface(null);
                if (player != previousPlayer) return; // A nested detach ended this presentation.
            }
            binding.bind(null, null, false);
            backend = null;
            player = next;
            textureItem = null;
            host.setPlayer(next);
            if (next != null) next.addListener(this);
        }
        // MPV needs a genuinely empty TextureView, not just a new Surface
        // wrapper around a view that still contains the previous owner's frame.
        if (surface == null || texture != (surface instanceof TextureView) || owned != ownsMpvTexture) {
            replaceSurface(texture);
            textureItem = null;
        }
        ownsMpvTexture = owned;
        renewMpvAfterItem = renew;
        if (renew && textureItem == null) textureItem = textureItem(next);
        sync();
    }

    private void replaceSurface(Boolean texture) {
        if (changingSurface) return;
        changingSurface = true;
        Player expectedPlayer = player;
        try {
            var previous = surface;
            surface = null;
            // Keep the old MPV listener attached while the platform detaches
            // its view, so an in-use native window is retired by its owner.
            if (previous != null && ownsMpvTexture) removeView(previous);
            binding.bind(player, null, false);
            if (previous != null && previous.getParent() == this) removeView(previous);
            if (texture != null && player == expectedPlayer) {
                surface = texture ? new TextureView(getContext()) : new SurfaceView(getContext());
                surface.setClickable(false);
                surface.setFocusable(false);
                addView(surface, new FrameLayout.LayoutParams(-1, -1));
            }
        } finally {
            changingSurface = false;
        }
    }

    public void unbind() {
        discMenu(null, null);
        if (player != null) player.removeListener(this);
        if (ownsMpvTexture) replaceSurface(null);
        binding.bind(null, null, false);
        ownsMpvTexture = false;
        renewMpvAfterItem = false;
        textureItem = null;
        backend = null;
        player = null;
        host.setPlayer(null);
        if (surface != null) removeView(surface);
        surface = null;
        refresh();
    }

    @Override public void attach(Player owner, View target) {
        if (target instanceof TextureView texture) owner.setVideoTextureView(texture);
        else owner.setVideoSurfaceView((SurfaceView) target);
    }

    @Override public void clear(Player owner, View target) {
        if (!owner.isCommandAvailable(Player.COMMAND_SET_VIDEO_SURFACE)) return;
        if (target instanceof TextureView texture) owner.clearVideoTextureView(texture);
        else owner.clearVideoSurfaceView((SurfaceView) target);
    }

    private Object textureItem(Player source) {
        if (!source.isCommandAvailable(Player.COMMAND_GET_TIMELINE)) return null;
        Timeline timeline = source.getCurrentTimeline();
        int row = source.getCurrentMediaItemIndex();
        if (row < 0 || row >= timeline.getWindowCount()) return null;
        return timeline.getWindow(row, new Timeline.Window()).uid;
    }

    @Override public void onEvents(Player source, Player.Events events) {
        if (source != player || changingSurface) return;
        if (renewMpvAfterItem && events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION)) {
            Object currentItem = textureItem(source);
            if (currentItem != null) {
                // Real timeline occurrence, not title/metadata, a repeat of
                // the same window UID, or a transient empty playlist.
                if (textureItem != null && !textureItem.equals(currentItem)) {
                    replaceSurface(true);
                    if (source != player || !renewMpvAfterItem) return;
                }
                textureItem = currentItem;
            }
        }
        if (events.containsAny(Player.EVENT_AVAILABLE_COMMANDS_CHANGED, Player.EVENT_VIDEO_SIZE_CHANGED,
                Player.EVENT_MEDIA_ITEM_TRANSITION, Player.EVENT_PLAYBACK_STATE_CHANGED)) sync();
    }

    private void sync() {
        binding.bind(player, surface, player != null && player.isCommandAvailable(Player.COMMAND_SET_VIDEO_SURFACE));
        applyTransform();
        refresh();
    }

    /** Navigation owns controls, while size and debug details come from the renderer. */
    public void backend(Player value) {
        if (player == null || host.getPlayer() != player) throw new IllegalStateException("Bind TV output first");
        backend = value;
        applyTransform();
        refresh();
    }

    private VideoSize size() {
        Player active = backend == null ? player : backend;
        return active == null ? VideoSize.UNKNOWN : active.getVideoSize();
    }

    public View surface() { return surface; }
    public VideoTransform transform() { return binding.transform(); }
    public void transform(VideoTransform value) {
        binding.transform(value);
        applyTransform();
    }
    public float aspect() { return binding.override(); }
    public void aspect(float value) {
        binding.override(value);
        applyTransform();
    }

    private void applyTransform() {
        if (surface == null) return;
        VideoSize size = size();
        frame.setAspectRatio(binding.ratio(size.width, size.height, size.pixelWidthHeightRatio));
        VideoTransform value = transform();
        surface.setScaleX(value.scaleX);
        surface.setScaleY(value.scaleY);
        surface.setTranslationX(value.panX);
        surface.setTranslationY(value.panY);
    }

    public boolean debugVisible() { return debug != null && debug.getVisibility() == VISIBLE; }

    public void toggleDebug() {
        boolean show = !debugVisible();
        if (debug == null) {
            debug = new TextView(getContext());
            debug.setFocusable(false);
            debug.setClickable(false);
            debug.setTextSize(13);
            debug.setTextColor(Color.WHITE);
            debug.setBackgroundColor(0xb0000000);
            debug.setPadding(12, 8, 12, 8);
            host.addView(debug, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START));
        }
        debug.setVisibility(show ? VISIBLE : GONE);
        refresh();
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        refresh();
    }

    @Override protected void onDetachedFromWindow() {
        removeCallbacks(refresh);
        super.onDetachedFromWindow();
    }

    private void refresh() {
        removeCallbacks(refresh);
        if (!debugVisible()) return;
        if (player == null || !isAttachedToWindow()) {
            debug.setText("");
            return;
        }
        VideoSize size = size();
        String status = switch (player.getPlaybackState()) {
            case Player.STATE_READY -> player.isPlaying() ? "Playing" : "Ready";
            case Player.STATE_ENDED -> "Ended";
            case Player.STATE_BUFFERING -> "Buffering";
            default -> "Idle";
        };
        String time = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                ? "  " + player.getContentPosition() + " ms  ·  " + player.getContentBufferedPosition() + " ms" : "";
        debug.setText(status + "  ·  " + size.width + " × " + size.height + "  ·  "
                + (surface instanceof TextureView ? "TextureView" : "SurfaceView") + time);
        postDelayed(refresh, 1000);
    }
}
