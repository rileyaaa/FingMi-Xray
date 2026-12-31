package androidx.media3.ui.libass;

import android.graphics.Bitmap;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.ImageView;

import androidx.media3.common.Player;
import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.libass.LibassSubtitleController;
import androidx.media3.ui.CaptionStyleCompat;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;

import java.nio.ByteBuffer;
import java.util.function.Consumer;

/** Install two app-owned layers over, not in place of, the normal PlayerView subtitle output. */
public final class LibassPlayerViewController implements AutoCloseable, View.OnLayoutChangeListener {
    private final Player player;
    private final LibassPlaybackSession session;
    private final LibassSubtitleController captions;
    private FrameLayout overlay;
    private SubtitleView primary, secondary;
    private ImageView first, second;
    private Bitmap a, b;
    private CaptionStyleCompat style;
    private Consumer<SubtitleView> configure;
    private boolean enabled = true, otherEnabled = true, firstImage, secondImage, closed;

    public LibassPlayerViewController(Player player, LibassPlaybackSession session, LibassSubtitleController captions) {
        this.player = player;
        this.session = session;
        this.captions = captions;
    }

    private ImageView plane() {
        var plane = new ImageView(overlay.getContext());
        plane.setScaleType(ImageView.ScaleType.FIT_XY);
        plane.setVisibility(View.INVISIBLE);
        overlay.addView(plane, -1, -1);
        return plane;
    }

    public void bind(PlayerView view) {
        if (closed) return;
        detach();
        if (view == null) return;
        var normal = view.getSubtitleView();
        if (normal == null || !(normal.getParent() instanceof ViewGroup parent)) return;
        if (view.getPlayer() == null) view.setPlayer(player);
        primary = normal;
        overlay = new FrameLayout(view.getContext());
        overlay.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        secondary = new SubtitleView(view.getContext());
        overlay.addView(secondary, -1, -1);
        first = plane();
        second = plane();
        apply();
        visibility();
        captions.bindSecondaryOutput(cues -> secondary.setCues(cues.cues));
        overlay.addOnLayoutChangeListener(this);
        parent.addView(overlay, parent.indexOfChild(primary) + 1, new FrameLayout.LayoutParams(-1, -1));
    }

    @Override public void onLayoutChange(View v, int left, int top, int right, int bottom,
                                         int oldLeft, int oldTop, int oldRight, int oldBottom) {
        if (v == overlay && (right - left != oldRight - oldLeft || bottom - top != oldBottom - oldTop))
            session.setOutput(this::show, right - left, bottom - top);
    }

    private static Bitmap copy(ImageView image, Bitmap target, ByteBuffer data, int width, int height) {
        if (data == null) return target;
        if (target == null || target.getWidth() != width || target.getHeight() != height) {
            target = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            image.setImageBitmap(target);
        }
        target.copyPixelsFromBuffer(data);
        image.invalidate();
        return target;
    }

    private void show(ByteBuffer primaryFrame, ByteBuffer secondaryFrame, int w, int h) {
        if (overlay == null) return;
        a = copy(first, a, primaryFrame, w, h);
        b = copy(second, b, secondaryFrame, w, h);
        firstImage = primaryFrame != null;
        secondImage = secondaryFrame != null;
        visibility();
    }

    private void apply() {
        if (primary == null) return;
        if (style != null) primary.setStyle(style);
        primary.setApplyEmbeddedStyles(style == null);
        if (configure != null) configure.accept(secondary);
    }

    public void setStyleOverride(CaptionStyleCompat next, String family, SubtitleFontFile font) {
        style = next;
        // Forced Android styles deliberately use the normal parser's output for clear text.
        // When available, font is a file and collection index rather than a family-name guess.
        session.setFont(font, next != null);
        apply();
    }

    public void setSecondarySubtitleViewConfigurator(Consumer<SubtitleView> value) {
        configure = value;
        apply();
    }

    public void setSubtitleOutputVisibility(boolean main, boolean other) {
        enabled = main;
        otherEnabled = other;
        session.setVisibility(main, other);
        visibility();
    }

    private void visibility() {
        if (overlay == null) return;
        primary.setVisibility(enabled && !firstImage ? View.VISIBLE : View.INVISIBLE);
        secondary.setVisibility(otherEnabled && !secondImage ? View.VISIBLE : View.INVISIBLE);
        first.setVisibility(enabled && firstImage ? View.VISIBLE : View.INVISIBLE);
        second.setVisibility(otherEnabled && secondImage ? View.VISIBLE : View.INVISIBLE);
    }

    private void detach() {
        if (overlay == null) return;
        session.setOutput(null, 0, 0);
        captions.bindSecondaryOutput(null);
        overlay.removeOnLayoutChangeListener(this);
        if (overlay.getParent() instanceof ViewGroup parent) parent.removeView(overlay);
        primary.setVisibility(View.VISIBLE);
        primary = secondary = null;
        first = second = null;
        a = b = null;
        firstImage = secondImage = false;
        overlay = null;
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        detach();
        configure = null;
    }
}
