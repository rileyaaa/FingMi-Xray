package androidx.media3.ui.danmaku;

import android.graphics.Typeface;

/** Immutable settings applied to one TV overlay. Mirrors DanmakuSetting's persisted defaults. */
public final class DanmakuConfig {
    public static final int STYLE_NONE = 0, STYLE_STROKE = 1, STYLE_SHADOW = 2, STYLE_PROJECTION = 3;
    public static final int COLOR_MODE_DEFAULT = 0, COLOR_MODE_COLORFUL = 1, COLOR_MODE_GRADIENT = 2;
    public static final DanmakuConfig DEFAULT = new Builder().build();

    public final float textScale;
    public final float transparency;
    public final boolean textBold;
    public final Typeface typeface;
    public final int styleMode;
    public final float shadowTransparency;
    public final float strokeWidthMultiplier;
    public final float projectionOffsetXMultiplier;
    public final float projectionOffsetYMultiplier;
    public final float projectionTransparency;
    public final int colorMode;
    public final long timeOffsetMs;
    public final long durationMs;
    public final long fixedDurationMs;
    public final int maxOnScreen;
    public final float scrollAreaRatio;
    public final float scrollGapRatio;
    public final float lineSpacing;
    public final int maxScrollLines;
    public final int maxTopLines;
    public final int maxBottomLines;
    public final boolean showScroll;
    public final boolean showTop;
    public final boolean showBottom;
    public final boolean showReverse;
    public final boolean showPositioned;
    public final boolean showSubtitle;
    public final boolean showSpecial;

    private DanmakuConfig(Builder b) {
        textScale = b.textScale;
        transparency = b.transparency;
        textBold = b.textBold;
        typeface = b.typeface;
        styleMode = b.styleMode;
        shadowTransparency = b.shadowTransparency;
        strokeWidthMultiplier = b.strokeWidthMultiplier;
        projectionOffsetXMultiplier = b.projectionOffsetXMultiplier;
        projectionOffsetYMultiplier = b.projectionOffsetYMultiplier;
        projectionTransparency = b.projectionTransparency;
        colorMode = b.colorMode;
        timeOffsetMs = b.timeOffsetMs;
        durationMs = b.durationMs;
        fixedDurationMs = b.fixedDurationMs;
        maxOnScreen = b.maxOnScreen;
        scrollAreaRatio = b.scrollAreaRatio;
        scrollGapRatio = b.scrollGapRatio;
        lineSpacing = b.lineSpacing;
        maxScrollLines = b.maxScrollLines;
        maxTopLines = b.maxTopLines;
        maxBottomLines = b.maxBottomLines;
        showScroll = b.showScroll;
        showTop = b.showTop;
        showBottom = b.showBottom;
        showReverse = b.showReverse;
        showPositioned = b.showPositioned;
        showSubtitle = b.showSubtitle;
        showSpecial = b.showSpecial;
    }

    public Builder buildUpon() { return new Builder(this); }

    public static final class Builder {
        private float textScale = 1f;
        private float transparency = 0f;
        private boolean textBold = false;
        private Typeface typeface = null;
        private int styleMode = STYLE_STROKE;
        private float shadowTransparency = 0.1f;
        private float strokeWidthMultiplier = 0.12f;
        private float projectionOffsetXMultiplier = 0.08f;
        private float projectionOffsetYMultiplier = 0.08f;
        private float projectionTransparency = 0.2f;
        private int colorMode = COLOR_MODE_DEFAULT;
        private long timeOffsetMs = 0;
        private long durationMs = 8000;
        private long fixedDurationMs = 5000;
        private int maxOnScreen = 150;
        private float scrollAreaRatio = 0.5f;
        private float scrollGapRatio = 0f;
        private float lineSpacing = 1.4f;
        private int maxScrollLines = 0;
        private int maxTopLines = 0;
        private int maxBottomLines = 0;
        private boolean showScroll = true;
        private boolean showTop = true;
        private boolean showBottom = true;
        private boolean showReverse = true;
        private boolean showPositioned = true;
        private boolean showSubtitle = true;
        private boolean showSpecial = true;

        public Builder() {}
        private Builder(DanmakuConfig source) {
            textScale = source.textScale;
            transparency = source.transparency;
            textBold = source.textBold;
            typeface = source.typeface;
            styleMode = source.styleMode;
            shadowTransparency = source.shadowTransparency;
            strokeWidthMultiplier = source.strokeWidthMultiplier;
            projectionOffsetXMultiplier = source.projectionOffsetXMultiplier;
            projectionOffsetYMultiplier = source.projectionOffsetYMultiplier;
            projectionTransparency = source.projectionTransparency;
            colorMode = source.colorMode;
            timeOffsetMs = source.timeOffsetMs;
            durationMs = source.durationMs;
            fixedDurationMs = source.fixedDurationMs;
            maxOnScreen = source.maxOnScreen;
            scrollAreaRatio = source.scrollAreaRatio;
            scrollGapRatio = source.scrollGapRatio;
            lineSpacing = source.lineSpacing;
            maxScrollLines = source.maxScrollLines;
            maxTopLines = source.maxTopLines;
            maxBottomLines = source.maxBottomLines;
            showScroll = source.showScroll;
            showTop = source.showTop;
            showBottom = source.showBottom;
            showReverse = source.showReverse;
            showPositioned = source.showPositioned;
            showSubtitle = source.showSubtitle;
            showSpecial = source.showSpecial;
        }

        public Builder setTextScale(float value) { textScale = value; return this; }
        public Builder setTransparency(float value) { transparency = value; return this; }
        public Builder setTextBold(boolean value) { textBold = value; return this; }
        public Builder setTypeface(Typeface value) { typeface = value; return this; }
        public Builder setStyleMode(int value) { styleMode = value; return this; }
        public Builder setShadowTransparency(float value) { shadowTransparency = value; return this; }
        public Builder setStrokeWidthMultiplier(float value) { strokeWidthMultiplier = value; return this; }
        public Builder setProjectionOffsetXMultiplier(float value) { projectionOffsetXMultiplier = value; return this; }
        public Builder setProjectionOffsetYMultiplier(float value) { projectionOffsetYMultiplier = value; return this; }
        public Builder setProjectionTransparency(float value) { projectionTransparency = value; return this; }
        public Builder setColorMode(int value) { colorMode = value; return this; }
        public Builder setTimeOffsetMs(long value) { timeOffsetMs = value; return this; }
        public Builder setDurationMs(long value) { durationMs = value; return this; }
        public Builder setFixedDurationMs(long value) { fixedDurationMs = value; return this; }
        public Builder setMaxOnScreen(int value) { maxOnScreen = value; return this; }
        public Builder setScrollAreaRatio(float value) { scrollAreaRatio = value; return this; }
        public Builder setScrollGapRatio(float value) { scrollGapRatio = value; return this; }
        public Builder setLineSpacing(float value) { lineSpacing = value; return this; }
        public Builder setMaxScrollLines(int value) { maxScrollLines = value; return this; }
        public Builder setMaxTopLines(int value) { maxTopLines = value; return this; }
        public Builder setMaxBottomLines(int value) { maxBottomLines = value; return this; }
        public Builder setShowScroll(boolean value) { showScroll = value; return this; }
        public Builder setShowTop(boolean value) { showTop = value; return this; }
        public Builder setShowBottom(boolean value) { showBottom = value; return this; }
        public Builder setShowReverse(boolean value) { showReverse = value; return this; }
        public Builder setShowPositioned(boolean value) { showPositioned = value; return this; }
        public Builder setShowSubtitle(boolean value) { showSubtitle = value; return this; }
        public Builder setShowSpecial(boolean value) { showSpecial = value; return this; }

        public DanmakuConfig build() {
            if (!(textScale >= 0.5f && textScale <= 3) || durationMs < 3000 || durationMs > 15000
                    || fixedDurationMs < 2000 || fixedDurationMs > 10000 || maxOnScreen < 10 || maxOnScreen > 500
                    || !(scrollAreaRatio > 0 && scrollAreaRatio <= 1) || !(lineSpacing >= 1 && lineSpacing <= 2)
                    || !(scrollGapRatio >= 0 && scrollGapRatio <= 5) || maxScrollLines < 0 || maxTopLines < 0 || maxBottomLines < 0)
                throw new IllegalArgumentException("Invalid TV comment dimensions");
            return new DanmakuConfig(this);
        }
    }
}
