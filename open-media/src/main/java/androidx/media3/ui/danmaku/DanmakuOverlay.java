package androidx.media3.ui.danmaku;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.view.View;
import androidx.media3.common.Player;
import androidx.media3.ui.PlayerView;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.WeakHashMap;

/** TV overlay. Positions and expiry follow the player, including pausing and backward seeks. */
final class DanmakuOverlay extends View {
    private static final int[] PALETTE = {0xffffdb79, 0xff8ff1ff, 0xffbfffb7, 0xffff97c9, 0xffdfafff};
    private final PlayerView owner;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final DanmakuLanes lanes = new DanmakuLanes();
    private final WeakHashMap<DanmakuLanes.Row, Shader> gradients = new WeakHashMap<>();
    private DanmakuConfig config;
    private List<Danmaku> entries = List.of(), live = List.of();
    private int cursor, nextLive;
    private long last = -1;
    private float rowHeight, scale;

    DanmakuOverlay(PlayerView owner) {
        super(owner.getContext());
        this.owner = owner;
        setFocusable(false);
        setClickable(false);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    void setConfig(DanmakuConfig value) {
        config = value;
        paint.setTypeface(value.typeface);
        paint.setFakeBoldText(value.textBold);
        reset();
    }

    void setVisible(boolean enabled) {
        setVisibility(enabled ? VISIBLE : GONE);
        reset();
    }

    void replace(List<Danmaku> source, List<Danmaku> posts) {
        boolean append = entries == source && posts.size() == live.size() + 1 &&
                (live.isEmpty() || posts.get(posts.size() - 2) == live.get(live.size() - 1)
                        && posts.get(posts.size() - 1).timeMs >= live.get(live.size() - 1).timeMs);
        entries = source;
        live = new ArrayList<>(posts);
        if (append) invalidate();
        else {
            live.sort(Comparator.comparingLong(it -> it.timeMs));
            reset();
        }
    }

    @Override protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        reset();
    }

    private void reset() {
        last = -1;
        lanes.clear();
        gradients.clear();
        invalidate();
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (getWidth() <= 0 || getHeight() <= 0 || config == null || entries.isEmpty() && live.isEmpty()) return;
        Player player = owner.getPlayer();
        if (player == null || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) {
            postInvalidateDelayed(300);
            return;
        }
        long now = DanmakuLanes.clock(player.getContentPosition(), config.timeOffsetMs);
        if (now >= 0) {
            scale = getHeight() / 720f * config.textScale;
            rowHeight = Math.max(1f, 25f * scale * config.lineSpacing);
            if (last < 0 || now < last || now - last > 1000) {
                lanes.clear();
                long from = now - Math.max(config.durationMs, config.fixedDurationMs);
                cursor = DanmakuLanes.lowerBound(entries, from);
                nextLive = DanmakuLanes.lowerBound(live, from);
            }
            lanes.advance(now);
            cursor = consume(entries, cursor, now);
            nextLive = consume(live, nextLive, now);
            for (DanmakuLanes.Row row : lanes.rows()) render(canvas, row, now);
        } else lanes.clear();
        last = now;
        if (player.isPlaying() && !lanes.rows().isEmpty()) postInvalidateOnAnimation();
        else postInvalidateDelayed(player.isPlaying() ? 90 : 300);
    }

    private int consume(List<Danmaku> rows, int first, long now) {
        int after = DanmakuLanes.lowerBound(rows, now + 1);
        // Bound work for dense feeds and seek jumps; never re-scan the entire document per draw.
        first = Math.max(first, after - 2 * config.maxOnScreen);
        int total = Math.max(1, (int) (getHeight() / rowHeight));
        for (int i = first; i < after && lanes.rows().size() < config.maxOnScreen; i++) {
            Danmaku d = rows.get(i);
            if (!visible(d.type)) continue;
            boolean scroll = d.type == Danmaku.TYPE_SCROLL || d.type == Danmaku.TYPE_REVERSE;
            long duration = scroll ? config.durationMs : config.fixedDurationMs;
            if (now - d.timeMs >= duration) continue;
            int requested = scroll ? config.maxScrollLines :
                    d.type == Danmaku.TYPE_BOTTOM || d.type == Danmaku.TYPE_SUBTITLE ? config.maxBottomLines : config.maxTopLines;
            int lines = requested == 0 ? total : requested;
            if (scroll) lines = Math.min(lines, Math.max(1, (int) (total * config.scrollAreaRatio)));
            float size = (d.size > 0 ? d.size : 25f) * scale;
            paint.setTextSize(size);
            float width = paint.measureText(d.text);
            lanes.add(d, d.timeMs, duration, getWidth(), width, size, total, lines,
                    config.maxOnScreen, config.scrollGapRatio * size, rowHeight);
        }
        return after;
    }

    private boolean visible(int type) {
        return switch (type) {
            case Danmaku.TYPE_TOP -> config.showTop;
            case Danmaku.TYPE_BOTTOM -> config.showBottom;
            case Danmaku.TYPE_REVERSE -> config.showReverse;
            case Danmaku.TYPE_POSITIONED -> config.showPositioned;
            case Danmaku.TYPE_SUBTITLE -> config.showSubtitle;
            case Danmaku.TYPE_SPECIAL -> config.showSpecial;
            default -> config.showScroll;
        };
    }

    private void render(Canvas canvas, DanmakuLanes.Row row, long now) {
        Danmaku d = row.comment();
        float size = row.size();
        paint.setTextSize(size);
        float x = row.x(getWidth(), now);
        float y = row.lane() * rowHeight;
        if (Float.isFinite(d.x)) {
            x = d.x * Math.max(0, getWidth() - row.width());
            y = d.y * Math.max(0, getHeight() - size);
        }
        if (x + row.width() <= 0 || x >= getWidth()) return;
        canvas.save();
        canvas.translate(x, y - paint.ascent());
        int alpha = Math.round(255 * (1 - config.transparency));
        paint.setShader(null);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(Color.BLACK);
        paint.setAlpha(alpha);
        if (config.styleMode == DanmakuConfig.STYLE_STROKE) {
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(config.strokeWidthMultiplier * size);
            canvas.drawText(d.text, 0, 0, paint);
        } else if (config.styleMode == DanmakuConfig.STYLE_PROJECTION) {
            paint.setAlpha(Math.round(alpha * (1 - config.projectionTransparency)));
            canvas.drawText(d.text, size * config.projectionOffsetXMultiplier, size * config.projectionOffsetYMultiplier, paint);
        } else if (config.styleMode == DanmakuConfig.STYLE_SHADOW) {
            paint.setShadowLayer(size * .1f, 0, 0, Math.round(alpha * (1 - config.shadowTransparency)) << 24);
        }
        paint.setStyle(Paint.Style.FILL);
        int seed = (d.text.hashCode() & Integer.MAX_VALUE) % PALETTE.length;
        paint.setColor(config.colorMode == DanmakuConfig.COLOR_MODE_COLORFUL ? PALETTE[seed] : d.color);
        paint.setAlpha(alpha);
        if (config.colorMode != DanmakuConfig.COLOR_MODE_COLORFUL) {
            Shader shader = gradients.get(row);
            if (shader == null && !gradients.containsKey(row)) {
                int[] colors = config.colorMode == DanmakuConfig.COLOR_MODE_GRADIENT
                        ? new int[]{PALETTE[seed], PALETTE[(seed + 2) % PALETTE.length]} : d.gradient();
                if (colors != null) shader = new LinearGradient(0, 0, row.width(), 0, colors, null, Shader.TileMode.CLAMP);
                gradients.put(row, shader);
            }
            paint.setShader(shader);
        }
        canvas.drawText(d.text, 0, 0, paint);
        paint.clearShadowLayer();
        canvas.restore();
    }
}
