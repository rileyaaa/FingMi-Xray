package androidx.media3.ui;

import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import androidx.media3.common.text.Cue;
import java.util.List;
import java.util.Objects;
import java.util.function.Consumer;

/** A separate cue layer: translation never erases the native subtitle renderer's cues. */
public final class SubtitleViewOverlay {
    private final Consumer<SubtitleView> initialize;
    private PlayerView owner;
    private SubtitleView subtitle;
    private List<Cue> cues = List.of();
    public SubtitleViewOverlay(Consumer<SubtitleView> initialize) { this.initialize = Objects.requireNonNull(initialize); }
    public SubtitleView getSubtitleView() { return subtitle; }
    public void bind(PlayerView next) {
        if (owner == next) return;
        if (owner != null) unbind(owner);
        if (next == null) return;
        owner = next;
        subtitle = new SubtitleView(next.getContext());
        subtitle.setFocusable(false);
        subtitle.setClickable(false);
        subtitle.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        initialize.accept(subtitle);
        FrameLayout overlay = next.getOverlayFrameLayout();
        ViewGroup parent = overlay == null ? next : overlay;
        parent.addView(subtitle, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        subtitle.setCues(cues);
    }
    public void unbind(PlayerView expected) {
        if (owner != expected) return;
        if (subtitle != null && subtitle.getParent() instanceof ViewGroup parent) parent.removeView(subtitle);
        owner = null; subtitle = null;
    }
    public void setCues(List<Cue> values) {
        cues = List.copyOf(values);
        if (subtitle != null) subtitle.setCues(cues);
    }
}
