package androidx.media3.ui;

import android.graphics.Color;
import android.view.Gravity;
import android.view.SurfaceView;
import android.view.TextureView;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.TextView;
import androidx.media3.common.Player;
import androidx.media3.common.VideoSize;
import androidx.media3.common.VideoTransform;

/**
 * The three Leanback layouts deliberately inflate PlayerView with surface_type=none.
 * Supply one replaceable video layer below its shutter, preserving subtitles, overlays and controls.
 */
public final class TvPlayerOutput extends FrameLayout implements Player.Listener, TvSurfaceBinding.Link<Player, View> {
    private final PlayerView host;
    private final AspectRatioFrameLayout frame;
    private final TvSurfaceBinding<Player, View> binding = new TvSurfaceBinding<>(this);
    private final Runnable refresh = this::refresh;
    private Player player, backend;
    private View surface;
    private TextView debug;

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
        if (player != next) {
            if (player != null) player.removeListener(this);
            binding.bind(null, null, false);
            backend = null;
            player = next;
            host.setPlayer(next);
            if (next != null) next.addListener(this);
        }
        if (surface == null || texture != (surface instanceof TextureView)) {
            if (surface != null) {
                binding.bind(player, null, false);
                removeView(surface);
            }
            surface = texture ? new TextureView(getContext()) : new SurfaceView(getContext());
            surface.setClickable(false);
            surface.setFocusable(false);
            addView(surface, new FrameLayout.LayoutParams(-1, -1));
        }
        sync();
    }

    public void unbind() {
        if (player != null) player.removeListener(this);
        binding.bind(null, null, false);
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

    @Override public void onEvents(Player source, Player.Events events) {
        if (source == player && events.containsAny(Player.EVENT_AVAILABLE_COMMANDS_CHANGED,
                Player.EVENT_VIDEO_SIZE_CHANGED, Player.EVENT_MEDIA_ITEM_TRANSITION, Player.EVENT_PLAYBACK_STATE_CHANGED)) sync();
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
