package com.fongmi.android.tv.ui.dialog;

import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.provider.Settings;
import android.view.LayoutInflater;
import android.view.View;

import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.TrackSelectionMatcher;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.ui.CaptionStyleCompat;
import androidx.media3.ui.DefaultTrackNameProvider;
import androidx.media3.ui.SubtitleView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogSubtitleSettingBinding;
import com.fongmi.android.tv.databinding.ViewSettingSliderBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.player.subtitle.ExternalFont;
import com.fongmi.android.tv.setting.SubtitleSetting;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.SliderUtil;
import com.google.android.material.button.MaterialButton;
import com.google.android.material.chip.Chip;
import com.google.android.material.chip.ChipGroup;
import com.google.android.material.slider.Slider;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.IntConsumer;
import java.util.function.IntUnaryOperator;

final class SubtitleSettingPanel implements Player.Listener {

    private static final float STEP_TEXT_SCALE = 0.05f;
    private static final float STEP_BRIGHTNESS = 0.05f;
    private static final float STEP_POSITION_PERCENT = 0.5f;
    private static final float STEP_OPACITY = 0.05f;
    private static final float STEP_EDGE = 0.5f;
    private static final float STEP_SECONDARY_POSITION = 1.0f;
    private static final int SECONDARY_UI_MODE_SELECT = 0;

    private final PlaybackDialog.TrackSelectionGuard secondaryPlayback;
    private final Runnable retireStalePlaybackView;
    @Nullable private final InitialStyleOnly initialStyleOnly;
    @Nullable private View[] fixedResetViews;
    @Nullable private View visibleReset;
    @Nullable private SecondarySubtitleUiState resetState;
    private int resetFocusGeneration;
    private final DialogSubtitleSettingBinding binding;
    private final SubtitleView subtitleView;
    private final PlayerManager player;
    @Nullable private final Player source;
    private final ExternalFontSelector fontSelector;
    private final SubtitleOffsetPanel offsetPanel;

    @Nullable private Object secondaryRows;
    private boolean released;
    private boolean refreshAfterSystemSetting;
    private int currentTab;

    SubtitleSettingPanel(Fragment fragment, DialogSubtitleSettingBinding binding, SubtitleView subtitleView, PlayerManager player, ExternalFontSelector fontSelector, Runnable retireStalePlaybackView) {
        this.secondaryPlayback = PlaybackDialog.captureSubtitleSettings(fragment, player);
        this.retireStalePlaybackView = retireStalePlaybackView;
        this.binding = binding;
        this.subtitleView = subtitleView;
        this.player = player;
        this.source = player.getPlayer();
        this.initialStyleOnly = usesFixedReset() && secondaryPlayback.scope() == null && source != null &&
                source.getCurrentMediaItem() == null
                ? new InitialStyleOnly(source, player.getKey(), player.getPlaybackId(), player.getPlaybackAttempt(),
                        player.getSubtitleSettingsGeneration()) : null;
        this.fontSelector = fontSelector;
        this.offsetPanel = new SubtitleOffsetPanel(binding.offset, player, this::requirePlaybackPanel, this::isTrackSettingsCurrent, secondaryPlayback.tv());
    }

    void bind() {
        if (usesFixedReset()) {
            if (!requireStyleSettings()) return;
            installFixedResetViews();
        }
        bindAppearance();
        bindAdjust();
        offsetPanel.bind();
        bindAdvanced();
        SettingPanelViews.bindTabs(binding.tabGroup, getTabs(), this::showTab);
        showTab(0);
        PlaybackDialogFocus.selectFirstTab(binding.getRoot(), binding.tabGroup, binding.tabAppearance);
        if (source != null) source.addListener(this);
    }

    void onResume() {
        if (!refreshAfterSystemSetting) return;
        refreshAfterSystemSetting = false;
        applySubtitleStyle();
    }

    void release() {
        released = true;
        secondaryRows = null;
        resetState = null;
        resetFocusGeneration++;
        if (fixedResetViews != null) for (View button : fixedResetViews) {
            button.setOnClickListener(null);
            button.setOnLongClickListener(null);
        }
        binding.tabGroup.clearOnButtonCheckedListeners();
        if (source != null) source.removeListener(this);
        offsetPanel.release();
    }

    @Override
    public void onTracksChanged(Tracks tracks) {
        if ((released && secondaryPlayback.tv()) || !isPlayerAvailable() || source != player.getPlayer()) return;
        if (usesFixedReset() && !requireStyleSettings()) return;
        bindAdvanced();
        offsetPanel.bind();
        updateStyleEnabled();
    }

    @Override
    public void onEvents(Player source, Player.Events events) {
        if (source == this.source && usesFixedReset() && events.containsAny(
                Player.EVENT_TIMELINE_CHANGED, Player.EVENT_MEDIA_ITEM_TRANSITION,
                Player.EVENT_TRACKS_CHANGED, Player.EVENT_PLAYBACK_STATE_CHANGED) && requireStyleSettings()) {
            updateFixedResetViews();
        }
    }

    void onFontSelected(@Nullable ExternalFont.Item font) {
        if (!requireStyleSettings()) return;
        SubtitleSetting.putFont(font);
        applySubtitleStyle();
    }

    private void bindAppearance() {
        var appearance = binding.appearance;
        bindSystemSetting();
        bindStyle();
        ExternalFont.Item font = SubtitleSetting.getFont();
        fontSelector.bind(appearance.fontGroup, font);
        if (font == null && SubtitleSetting.hasFontSelection()) Notify.show(R.string.playback_font_load_failed);
        setupChip(appearance.textColorGroup, SubtitleSetting.getTextBaseColor(), this::chipForTextColor, this::textColorForChip, SubtitleSetting::putTextColor);
        setupTransparency(appearance.textOpacity, R.string.subtitle_text_opacity, SubtitleSetting.getTextOpacity(), SubtitleSetting::putTextOpacity);
        setupChip(appearance.edgeGroup, SubtitleSetting.getEdgeType(), this::chipForEdgeType, this::edgeTypeForChip, value -> {
            SubtitleSetting.putEdgeType(value);
            updateEdgeControls();
        });
        setupChip(appearance.edgeColorGroup, SubtitleSetting.getEdgeBaseColor(), this::chipForEdgeColor, this::edgeColorForChip, SubtitleSetting::putEdgeColor);
        setupTransparency(appearance.edgeOpacity, R.string.subtitle_edge_opacity, SubtitleSetting.getEdgeOpacity(), SubtitleSetting::putEdgeOpacity);
        setupSlider(appearance.edgeWidth, R.string.subtitle_edge_width, SubtitleSetting.MIN_EDGE_WIDTH, SubtitleSetting.MAX_EDGE_WIDTH, STEP_EDGE, SubtitleSetting.getEdgeWidth(), this::formatDecimal, SubtitleSetting::putEdgeWidth);
        setupSlider(appearance.shadow, R.string.subtitle_shadow_strength, SubtitleSetting.MIN_SHADOW, SubtitleSetting.MAX_SHADOW, STEP_EDGE, SubtitleSetting.getShadow(), this::formatDecimal, SubtitleSetting::putShadow);
        setupChip(appearance.backgroundGroup, SubtitleSetting.getBackgroundBaseColor(), this::chipForBackgroundColor, this::backgroundColorForChip, value -> {
            SubtitleSetting.putBackgroundColor(value);
            updateBackgroundControls();
        });
        setupTransparency(appearance.backgroundOpacity, R.string.subtitle_background_opacity, SubtitleSetting.getBackgroundOpacity(), SubtitleSetting::putBackgroundOpacity);
        updateStyleEnabled();
    }

    private void bindAdjust() {
        var adjust = binding.adjust;
        setupSlider(adjust.size, R.string.subtitle_size, SubtitleSetting.MIN_SCALE, SubtitleSetting.MAX_SCALE, STEP_TEXT_SCALE, SubtitleSetting.getScale(), this::formatPercent, SubtitleSetting::putScale);
        setupSlider(adjust.brightness, R.string.subtitle_brightness, SubtitleSetting.MIN_BITMAP_BRIGHTNESS, SubtitleSetting.MAX_BITMAP_BRIGHTNESS, STEP_BRIGHTNESS, SubtitleSetting.getBitmapBrightness(), this::formatPercent, SubtitleSetting::putBitmapBrightness);
        setupSlider(adjust.position, R.string.subtitle_position, SubtitleSetting.MIN_POSITION, SubtitleSetting.MAX_POSITION, STEP_POSITION_PERCENT, SubtitleSetting.getPosition(), this::formatPosition, SubtitleSetting::putPosition);
        setupSlider(adjust.secondaryPosition, R.string.subtitle_secondary_position, SubtitleSetting.MIN_SECONDARY_POSITION, SubtitleSetting.MAX_SECONDARY_POSITION, STEP_SECONDARY_POSITION, SubtitleSetting.getSecondaryPosition(), this::formatSecondaryPosition, SubtitleSetting::putSecondaryPosition);
        updatePositionControls();
    }

    private void bindAdvanced() {
        if (released && secondaryPlayback.tv()) return;
        Object rows = secondaryRows = new Object();
        // Do not replace the playback scope on existing static mode/Reset Views.
        // Android can dispatch a deferred click to their newly installed listeners.
        SecondarySubtitleUiState state = getSecondarySubtitleUiState(rows, secondaryPlayback);
        bindSecondaryMode(state);
        bindSecondaryTracks(state);
        bindReset(state);
        updateSecondaryControls(state);
    }

    private void bindSecondaryMode(SecondarySubtitleUiState state) {
        ChipGroup group = binding.advanced.secondaryGroup;
        group.setOnCheckedStateChangeListener(null);
        group.check(chipForSecondaryMode(state.mode()));
        group.setOnCheckedStateChangeListener((source, checkedIds) -> {
            if (!canApplySecondary(state)) return;
            if (checkedIds.isEmpty()) bindSecondaryMode(state);
            else applySecondaryMode(state, secondaryModeForChip(checkedIds.get(0), state.options()));
        });
    }

    private void applySecondaryMode(SecondarySubtitleUiState state, int mode) {
        if (!canApplySecondary(state)) return;
        boolean selectTrack = mode == SECONDARY_UI_MODE_SELECT;
        SecondaryTrackOption selectedOption = selectTrack && !state.options().isEmpty() ? state.options().get(0) : null;
        SubtitleSetting.putSecondaryMode(selectTrack ? SubtitleSetting.SECONDARY_MODE_AUTO : mode);
        SecondarySubtitleUiState next = state.withSelection(mode, selectedOption);
        setSecondarySubtitleSelection(state, selectedOption == null ? null : selectedOption.selection());
        if (canApplySecondary(state)) {
            bindSecondaryTracks(next);
            updateSecondaryControls(next);
        }
    }

    private void bindSecondaryTracks(SecondarySubtitleUiState state) {
        ChipGroup group = binding.advanced.secondaryTrackGroup;
        View focused = group.findFocus();
        Object focusedTag = focused == null ? null : focused.getTag();
        group.setOnCheckedStateChangeListener(null);
        group.removeAllViews();
        for (SecondaryTrackOption option : state.options()) group.addView(createSecondaryTrackChip(option));
        int chip = chipForSecondaryTrack(state.selectedOption());
        if (chip != View.NO_ID) group.check(chip);
        group.setOnCheckedStateChangeListener((source, checkedIds) -> {
            if (!canApplySecondary(state)) return;
            if (checkedIds.isEmpty()) bindSecondaryTracks(state);
            else selectSecondaryTrack(state, secondaryTrackForChip(checkedIds.get(0)));
        });
        if (focused != null) restoreSecondaryFocus(group, state, focusedTag);
    }

    private void restoreSecondaryFocus(ChipGroup group, SecondarySubtitleUiState state, Object focusedTag) {
        if (state.usesSpecificTrack()) {
            for (int i = 0; i < group.getChildCount(); i++) {
                View child = group.getChildAt(i);
                if (child.getTag().equals(focusedTag)) {
                    child.requestFocus();
                    return;
                }
            }
        }
        focusSecondaryMode();
    }

    private void selectSecondaryTrack(SecondarySubtitleUiState state, @Nullable SecondaryTrackOption option) {
        if (!canApplySecondary(state)) return;
        if (option != null) {
            SubtitleSetting.putSecondaryMode(SubtitleSetting.SECONDARY_MODE_AUTO);
            setSecondarySubtitleSelection(state, option.selection());
            if (canApplySecondary(state)) updateSecondaryControls(state.withSelection(SECONDARY_UI_MODE_SELECT, option));
        } else {
            bindSecondaryTracks(state);
        }
    }

    private void bindSystemSetting() {
        binding.appearance.systemSetting.setOnClickListener(this::openSystemCaptionSettings);
        updateSystemSettingVisibility();
    }

    private boolean hasSystemCaptionSettings() {
        Context context = binding.getRoot().getContext();
        return new Intent(Settings.ACTION_CAPTIONING_SETTINGS).resolveActivity(context.getPackageManager()) != null;
    }

    private void openSystemCaptionSettings(View view) {
        refreshAfterSystemSetting = true;
        view.getContext().startActivity(new Intent(Settings.ACTION_CAPTIONING_SETTINGS));
    }

    private void bindStyle() {
        ChipGroup group = binding.appearance.styleGroup;
        group.setOnCheckedStateChangeListener(null);
        group.check(chipForStyle(SubtitleSetting.getStyleMode()));
        group.setOnCheckedStateChangeListener((source, checkedIds) -> {
            if (checkedIds.isEmpty()) bindStyle();
            else setStyle(styleForChip(checkedIds.get(0)));
        });
    }

    private void setStyle(int style) {
        if (!requireStyleSettings()) return;
        SubtitleSetting.putStyleMode(style);
        updateStyleEnabled();
        applySubtitleStyle();
    }

    private boolean usesFixedReset() {
        return secondaryPlayback.tv() && !secondaryPlayback.optical();
    }

    private void installFixedResetViews() {
        View root = binding.getRoot();
        View[] views = {binding.reset, root.findViewWithTag("subtitle-reset-adjust"),
                root.findViewWithTag("subtitle-reset-offset"), root.findViewWithTag("subtitle-reset-advanced")};
        for (View view : views) {
            if (view == null) {
                // A mismatched layout must not fall back to the unsafe shared listener.
                binding.reset.setVisibility(View.GONE);
                return;
            }
        }
        fixedResetViews = views;
        for (int i = 0; i < views.length; i++) {
            int tab = i;
            views[i].setOnClickListener(view -> onFixedReset(view, tab, false));
            views[i].setOnLongClickListener(view -> {
                onFixedReset(view, tab, true);
                return true;
            });
        }
    }

    private void onFixedReset(View view, int tab, boolean all) {
        if (released || fixedResetViews == null || fixedResetViews[tab] != view || visibleReset != view ||
                currentTab != tab || !view.isShown() || !view.isEnabled() || !requireStyleSettings()) return;

        if (!all && tab < 2) {
            if (tab == 0) resetAppearance();
            else resetAdjust();
            return;
        }

        var state = resetState;
        if (state == null || !canApplySecondary(state)) return;
        if (all) resetAll(state);
        else if (tab == 2) offsetPanel.reset();
        else resetAdvanced(state);
    }

    private void updateFixedResetViews() {
        if (fixedResetViews == null || released) return;
        boolean trackSettings = isTrackSettingsCurrent();
        View next = currentTab < 2 || trackSettings ? fixedResetViews[currentTab] : null;
        View previous = visibleReset;
        boolean handOffFocus = previous != null && previous != next && previous.hasFocus();
        if (previous != next) resetFocusGeneration++;
        visibleReset = next;
        MaterialButton tab = getTabs()[currentTab];
        for (View button : fixedResetViews) {
            boolean show = button == next;
            if (show) button.setNextFocusDownId(tab.getId());
            button.setEnabled(show);
            button.setLongClickable(show && trackSettings);
            button.setVisibility(show ? View.VISIBLE : View.GONE);
        }
        if (!handOffFocus) return;
        View root = binding.getRoot();
        View target = next == null ? tab : next;
        int generation = resetFocusGeneration;
        root.post(() -> restoreResetFocus(root, previous, target, generation));
    }

    private void restoreResetFocus(View root, View previous, View target, int generation) {
        if (released || generation != resetFocusGeneration || !isStyleSettingsCurrent() ||
                !target.isShown() || !target.isEnabled() || !target.isFocusable()) return;
        View focused = root.findFocus();
        if (focused == null || focused == previous) target.requestFocus();
    }

    private void bindReset(SecondarySubtitleUiState state) {
        if (usesFixedReset()) {
            resetState = state;
            updateFixedResetViews();
            return;
        }
        binding.reset.setOnClickListener(view -> onReset(state));
        binding.reset.setOnLongClickListener(view -> {
            resetAll(state);
            return true;
        });
    }

    private void onReset(SecondarySubtitleUiState state) {
        if (!canApplySecondary(state)) return;
        switch (currentTab) {
            case 0 -> resetAppearance();
            case 1 -> resetAdjust();
            case 2 -> offsetPanel.reset();
            case 3 -> resetAdvanced(state);
        }
    }

    private void resetAppearance() {
        SubtitleSetting.resetStyle();
        bindAppearance();
        applySubtitleStyle();
    }

    private void resetAdjust() {
        SubtitleSetting.resetAdjust();
        bindAdjust();
        applySubtitleStyle();
    }

    private void resetAdvanced(SecondarySubtitleUiState state) {
        if (!canApplySecondary(state)) return;
        SubtitleSetting.resetAdvanced();
        setSecondarySubtitleSelection(state, null);
        if (!requirePlaybackPanel()) return;
        bindAdvanced();
        applySubtitleStyle();
    }

    private void resetAll(SecondarySubtitleUiState state) {
        if (!canApplySecondary(state)) return;
        SubtitleSetting.reset();
        setSecondarySubtitleSelection(state, null);
        if (!requirePlaybackPanel()) return;
        offsetPanel.resetAll();
        bindAppearance();
        bindAdjust();
        offsetPanel.bind();
        bindAdvanced();
        applySubtitleStyle();
    }

    private void showTab(int index) {
        if (index == 2) offsetPanel.bind();
        View[] roots = {binding.appearance.getRoot(), binding.adjust.getRoot(), binding.offset.getRoot(), binding.advanced.getRoot()};
        MaterialButton[] tabs = getTabs();
        for (int i = 0; i < roots.length; i++) roots[i].setVisibility(index == i ? View.VISIBLE : View.GONE);
        currentTab = index;
        if (usesFixedReset()) updateFixedResetViews();
        else binding.reset.setNextFocusDownId(tabs[index].getId());
    }

    private MaterialButton[] getTabs() {
        return new MaterialButton[]{binding.tabAppearance, binding.tabAdjust, binding.tabOffset, binding.tabAdvanced};
    }

    private void setupSlider(ViewSettingSliderBinding item, int titleRes, float from, float to, float step, float initial, ValueFormatter formatter, Consumer<Float> setter) {
        item.title.setText(titleRes);
        Slider slider = item.slider;
        slider.setContentDescription(item.title.getText());
        float clamped = SliderUtil.snap(initial, from, to, step);
        slider.clearOnChangeListeners();
        slider.setValueFrom(from);
        slider.setValueTo(to);
        slider.setStepSize(step);
        slider.setLabelFormatter(formatter::format);
        SliderUtil.setValue(slider, clamped);
        item.value.setText(formatter.format(clamped));
        slider.addOnChangeListener((source, value, fromUser) -> {
            if (!fromUser || !requireStyleSettings()) return;
            float snapped = SliderUtil.snap(source, value);
            setter.accept(snapped);
            item.value.setText(formatter.format(snapped));
            applySubtitleStyle();
        });
    }

    private void setupTransparency(ViewSettingSliderBinding item, int titleRes, float opacity, Consumer<Float> setter) {
        setupSlider(item, titleRes, SubtitleSetting.MIN_OPACITY, SubtitleSetting.MAX_OPACITY, STEP_OPACITY, toTransparency(opacity), this::formatPercent, value -> setter.accept(toOpacity(value)));
    }

    private void setupChip(ChipGroup group, int initialValue, IntUnaryOperator chipForValue, IntUnaryOperator valueForChip, IntConsumer setter) {
        group.setOnCheckedStateChangeListener(null);
        group.clearCheck();
        int chip = chipForValue.applyAsInt(initialValue);
        if (chip != View.NO_ID) group.check(chip);
        group.setOnCheckedStateChangeListener((source, checkedIds) -> {
            if (checkedIds.isEmpty() || !requireStyleSettings()) return;
            setter.accept(valueForChip.applyAsInt(checkedIds.get(0)));
            applySubtitleStyle();
        });
    }

    private SecondarySubtitleUiState getSecondarySubtitleUiState(Object rows, PlaybackDialog.TrackSelectionGuard guard) {
        SubtitleSelectionState state = getSubtitleSelectionState();
        List<SecondaryTrackOption> options = buildSecondaryTrackOptions(state.secondaryCandidates);
        SecondaryTrackOption selectedOption = findSecondaryTrackOption(options, state.requestedSecondarySelection);
        int mode = state.secondaryPromotedToPrimary ? SubtitleSetting.SECONDARY_MODE_OFF : SubtitleSetting.getSecondaryMode();
        if (selectedOption != null) mode = SECONDARY_UI_MODE_SELECT;
        return new SecondarySubtitleUiState(mode, selectedOption, options, rows, guard);
    }

    private List<SecondaryTrackOption> buildSecondaryTrackOptions(List<TrackSelectionOverride> candidates) {
        List<SecondaryTrackOption> options = new ArrayList<>(candidates.size());
        DefaultTrackNameProvider provider = new DefaultTrackNameProvider(binding.getRoot().getResources());
        for (TrackSelectionOverride selection : candidates) {
            Format format = TrackSelectionMatcher.getFormat(selection);
            if (format != null) options.add(new SecondaryTrackOption(selection, provider.getTrackName(format)));
        }
        return options;
    }

    private Chip createSecondaryTrackChip(SecondaryTrackOption option) {
        Chip chip = (Chip) LayoutInflater.from(binding.getRoot().getContext()).inflate(R.layout.view_filter_chip, binding.advanced.secondaryTrackGroup, false);
        chip.setId(View.generateViewId());
        chip.setTag(option);
        chip.setText(option.name());
        chip.setCheckable(true);
        return chip;
    }

    @Nullable
    private SecondaryTrackOption findSecondaryTrackOption(List<SecondaryTrackOption> options, @Nullable TrackSelectionOverride selection) {
        if (selection == null) return null;
        for (SecondaryTrackOption option : options) if (option.selection().equals(selection)) return option;
        return null;
    }

    private int chipForSecondaryMode(int mode) {
        var advanced = binding.advanced;
        int chip = advanced.secondaryDefault.getId();
        if (mode == SubtitleSetting.SECONDARY_MODE_OFF) chip = advanced.secondaryOff.getId();
        else if (mode == SubtitleSetting.SECONDARY_MODE_AUTO) chip = advanced.secondaryAuto.getId();
        else if (mode == SECONDARY_UI_MODE_SELECT) chip = advanced.secondarySelect.getId();
        return chip;
    }

    private int secondaryModeForChip(int chipId, List<SecondaryTrackOption> options) {
        var advanced = binding.advanced;
        int mode = SubtitleSetting.SECONDARY_MODE_DEFAULT;
        if (chipId == advanced.secondaryOff.getId()) mode = SubtitleSetting.SECONDARY_MODE_OFF;
        else if (chipId == advanced.secondaryAuto.getId()) mode = SubtitleSetting.SECONDARY_MODE_AUTO;
        else if (chipId == advanced.secondarySelect.getId() && !options.isEmpty()) mode = SECONDARY_UI_MODE_SELECT;
        return mode;
    }

    private int chipForSecondaryTrack(@Nullable SecondaryTrackOption selectedOption) {
        var advanced = binding.advanced;
        int chipId = View.NO_ID;
        for (int i = 0; i < advanced.secondaryTrackGroup.getChildCount(); i++) {
            View child = advanced.secondaryTrackGroup.getChildAt(i);
            if (child.getTag() instanceof SecondaryTrackOption option && option.equals(selectedOption)) chipId = child.getId();
        }
        return chipId;
    }

    @Nullable
    private SecondaryTrackOption secondaryTrackForChip(int chipId) {
        View chip = binding.advanced.secondaryTrackGroup.findViewById(chipId);
        Object tag = chip == null ? null : chip.getTag();
        return tag instanceof SecondaryTrackOption option ? option : null;
    }

    private void updateStyleEnabled() {
        boolean textStyle = canApplyTextStyle(getSubtitleSelectionState());
        boolean custom = SubtitleSetting.isCustomStyle();
        updateSystemSettingVisibility();
        binding.appearance.fontHeader.setVisibility(textStyle ? View.VISIBLE : View.GONE);
        binding.appearance.fontContainer.setVisibility(textStyle ? View.VISIBLE : View.GONE);
        binding.appearance.textSection.setVisibility(custom ? View.VISIBLE : View.GONE);
        binding.appearance.edgeStyleSection.setVisibility(custom && textStyle ? View.VISIBLE : View.GONE);
        binding.appearance.backgroundSection.setVisibility(custom && textStyle ? View.VISIBLE : View.GONE);
        updateEdgeControls();
        updateBackgroundControls();
    }

    private void updateEdgeControls() {
        var appearance = binding.appearance;
        boolean custom = canApplyTextStyle(getSubtitleSelectionState()) && SubtitleSetting.isCustomStyle();
        int edgeType = SubtitleSetting.getEdgeType();
        boolean hasEdge = edgeType != CaptionStyleCompat.EDGE_TYPE_NONE;
        appearance.edgeColorSection.setVisibility(custom && hasEdge ? View.VISIBLE : View.GONE);
        appearance.edgeWidth.getRoot().setVisibility(custom && edgeType == CaptionStyleCompat.EDGE_TYPE_OUTLINE ? View.VISIBLE : View.GONE);
        appearance.shadow.getRoot().setVisibility(custom && edgeType == CaptionStyleCompat.EDGE_TYPE_DROP_SHADOW ? View.VISIBLE : View.GONE);
    }

    private void updateBackgroundControls() {
        boolean custom = canApplyTextStyle(getSubtitleSelectionState()) && SubtitleSetting.isCustomStyle();
        int color = SubtitleSetting.getBackgroundBaseColor();
        binding.appearance.backgroundOpacity.getRoot().setVisibility(custom && Color.alpha(color) > 0 ? View.VISIBLE : View.GONE);
    }

    private void updateSecondaryControls(SecondarySubtitleUiState state) {
        var advanced = binding.advanced;
        boolean available = state.hasTracks() && (!usesFixedReset() || isTrackSettingsCurrent());
        binding.tabAdvanced.setVisibility(available ? View.VISIBLE : View.GONE);
        if (!available && currentTab == 3) binding.tabGroup.check(binding.tabAppearance.getId());
        advanced.secondarySection.setVisibility(available ? View.VISIBLE : View.GONE);
        advanced.secondarySelect.setVisibility(available ? View.VISIBLE : View.GONE);
        advanced.secondaryTrackSection.setVisibility(available && state.usesSpecificTrack() ? View.VISIBLE : View.GONE);
        updatePositionControls();
    }

    private void updatePositionControls() {
        var adjust = binding.adjust;
        SubtitleSelectionState state = getSubtitleSelectionState();
        boolean active = state.activeSecondarySelection != null;
        boolean image = hasImageSubtitles(state);
        boolean restoreFocus = (!active && adjust.secondaryPosition.getRoot().hasFocus()) || (!image && adjust.brightness.getRoot().hasFocus());
        adjust.position.title.setText(active ? R.string.subtitle_primary_position : R.string.subtitle_position);
        adjust.position.slider.setContentDescription(adjust.position.title.getText());
        adjust.secondaryPosition.slider.setContentDescription(adjust.secondaryPosition.title.getText());
        adjust.secondaryPosition.getRoot().setVisibility(active ? View.VISIBLE : View.GONE);
        adjust.brightness.getRoot().setVisibility(image ? View.VISIBLE : View.GONE);
        if (restoreFocus) adjust.position.slider.requestFocus();
    }

    private void focusSecondaryMode() {
        ChipGroup group = binding.advanced.secondaryGroup;
        View selected = group.findViewById(group.getCheckedChipId());
        if (selected == null || !selected.requestFocus()) binding.tabAppearance.requestFocus();
    }

    private void updateSystemSettingVisibility() {
        boolean visible = hasSystemCaptionSettings() && SubtitleSetting.isSystemStyle();
        binding.appearance.systemSetting.setVisibility(visible ? View.VISIBLE : View.GONE);
    }

    private void applySubtitleStyle() {
        if (!requireStyleSettings()) return;
        SubtitleSetting.applyStyle(subtitleView);
        // The attach-only window can store global preferences, not preview on an unopened item.
        if (isPlayerAvailable() && (!usesFixedReset() || secondaryPlayback.isSettingsCurrent())) player.applySubtitleStyle();
    }

    static boolean canApplyTextStyle(SubtitleSelectionState state) {
        Format primary = TrackSelectionMatcher.getFormat(state.primarySelection);
        Format secondary = TrackSelectionMatcher.getFormat(state.activeSecondarySelection);
        if (primary == null && secondary == null) return true;
        return (primary != null && !isImageSubtitle(primary)) || (secondary != null && !isImageSubtitle(secondary));
    }

    static boolean hasImageSubtitles(SubtitleSelectionState state) {
        return isImageSubtitle(TrackSelectionMatcher.getFormat(state.primarySelection)) || isImageSubtitle(TrackSelectionMatcher.getFormat(state.activeSecondarySelection));
    }

    private static boolean isImageSubtitle(@Nullable Format format) {
        if (format == null) return false;
        String mime = format.sampleMimeType;
        if (MimeTypes.APPLICATION_MEDIA3_CUES.equals(mime)) mime = format.codecs;
        return MimeTypes.APPLICATION_PGS.equals(mime) || MimeTypes.APPLICATION_DVBSUBS.equals(mime) || MimeTypes.APPLICATION_VOBSUB.equals(mime);
    }

    private int chipForStyle(int style) {
        var appearance = binding.appearance;
        int chip = appearance.styleOriginal.getId();
        if (style == SubtitleSetting.STYLE_SYSTEM) chip = appearance.styleSystem.getId();
        else if (style == SubtitleSetting.STYLE_CUSTOM) chip = appearance.styleCustom.getId();
        return chip;
    }

    private int styleForChip(int chipId) {
        var appearance = binding.appearance;
        int style = SubtitleSetting.STYLE_ORIGINAL;
        if (chipId == appearance.styleSystem.getId()) style = SubtitleSetting.STYLE_SYSTEM;
        else if (chipId == appearance.styleCustom.getId()) style = SubtitleSetting.STYLE_CUSTOM;
        return style;
    }

    private int chipForTextColor(int color) {
        var appearance = binding.appearance;
        int chip = appearance.textWhite.getId();
        if (color == SubtitleSetting.SUBTITLE_COLOR_YELLOW) chip = appearance.textYellow.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_CYAN) chip = appearance.textCyan.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_GREEN) chip = appearance.textGreen.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_ORANGE) chip = appearance.textOrange.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_PINK) chip = appearance.textPink.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_RED) chip = appearance.textRed.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_BLUE) chip = appearance.textBlue.getId();
        return chip;
    }

    private int textColorForChip(int chipId) {
        var appearance = binding.appearance;
        int color = SubtitleSetting.SUBTITLE_COLOR_WHITE;
        if (chipId == appearance.textYellow.getId()) color = SubtitleSetting.SUBTITLE_COLOR_YELLOW;
        else if (chipId == appearance.textCyan.getId()) color = SubtitleSetting.SUBTITLE_COLOR_CYAN;
        else if (chipId == appearance.textGreen.getId()) color = SubtitleSetting.SUBTITLE_COLOR_GREEN;
        else if (chipId == appearance.textOrange.getId()) color = SubtitleSetting.SUBTITLE_COLOR_ORANGE;
        else if (chipId == appearance.textPink.getId()) color = SubtitleSetting.SUBTITLE_COLOR_PINK;
        else if (chipId == appearance.textRed.getId()) color = SubtitleSetting.SUBTITLE_COLOR_RED;
        else if (chipId == appearance.textBlue.getId()) color = SubtitleSetting.SUBTITLE_COLOR_BLUE;
        return color;
    }

    private int chipForEdgeType(int edgeType) {
        var appearance = binding.appearance;
        int chip = appearance.edgeOutline.getId();
        if (edgeType == CaptionStyleCompat.EDGE_TYPE_NONE) chip = appearance.edgeNone.getId();
        else if (edgeType == CaptionStyleCompat.EDGE_TYPE_DROP_SHADOW) chip = appearance.edgeShadow.getId();
        return chip;
    }

    private int edgeTypeForChip(int chipId) {
        var appearance = binding.appearance;
        int edgeType = CaptionStyleCompat.EDGE_TYPE_OUTLINE;
        if (chipId == appearance.edgeNone.getId()) edgeType = CaptionStyleCompat.EDGE_TYPE_NONE;
        else if (chipId == appearance.edgeShadow.getId()) edgeType = CaptionStyleCompat.EDGE_TYPE_DROP_SHADOW;
        return edgeType;
    }

    private int chipForEdgeColor(int color) {
        var appearance = binding.appearance;
        int chip = appearance.edgeBlack.getId();
        if (color == Color.WHITE) chip = appearance.edgeWhite.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_GRAY) chip = appearance.edgeGray.getId();
        else if (color == SubtitleSetting.SUBTITLE_COLOR_YELLOW) chip = appearance.edgeYellow.getId();
        return chip;
    }

    private int edgeColorForChip(int chipId) {
        var appearance = binding.appearance;
        int color = SubtitleSetting.SUBTITLE_COLOR_BLACK;
        if (chipId == appearance.edgeWhite.getId()) color = SubtitleSetting.SUBTITLE_COLOR_WHITE;
        else if (chipId == appearance.edgeGray.getId()) color = SubtitleSetting.SUBTITLE_COLOR_GRAY;
        else if (chipId == appearance.edgeYellow.getId()) color = SubtitleSetting.SUBTITLE_COLOR_YELLOW;
        return color;
    }

    private int chipForBackgroundColor(int color) {
        var appearance = binding.appearance;
        int chip = appearance.backgroundTransparent.getId();
        if (color == SubtitleSetting.SUBTITLE_BACKGROUND_DIM) chip = appearance.backgroundDim.getId();
        else if (color == SubtitleSetting.SUBTITLE_BACKGROUND_BLACK) chip = appearance.backgroundBlack.getId();
        else if (color == SubtitleSetting.SUBTITLE_BACKGROUND_GRAY) chip = appearance.backgroundGray.getId();
        return chip;
    }

    private int backgroundColorForChip(int chipId) {
        var appearance = binding.appearance;
        int color = Color.TRANSPARENT;
        if (chipId == appearance.backgroundDim.getId()) color = SubtitleSetting.SUBTITLE_BACKGROUND_DIM;
        else if (chipId == appearance.backgroundBlack.getId()) color = SubtitleSetting.SUBTITLE_BACKGROUND_BLACK;
        else if (chipId == appearance.backgroundGray.getId()) color = SubtitleSetting.SUBTITLE_BACKGROUND_GRAY;
        return color;
    }

    private String formatPosition(float value) {
        return String.format(Locale.getDefault(), "%+.1f%%", value);
    }

    private String formatPercent(float value) {
        return String.format(Locale.getDefault(), "%.0f%%", value * 100.0f);
    }

    private float toTransparency(float opacity) {
        return 1.0f - opacity;
    }

    private float toOpacity(float transparency) {
        return 1.0f - transparency;
    }

    private String formatDecimal(float value) {
        return String.format(Locale.getDefault(), "%.1f", value);
    }

    private String formatSecondaryPosition(float value) {
        return String.format(Locale.getDefault(), "%.0f%%", value);
    }

    private boolean isStyleSettingsCurrent() {
        if (!secondaryPlayback.tv()) return true;
        if (released) return false;
        if (secondaryPlayback.isSettingsCurrent()) return true;
        return initialStyleOnly != null && secondaryPlayback.ownsNativeSettingsView() && initialStyleOnly.matches(player);
    }

    private boolean requireStyleSettings() {
        if (isStyleSettingsCurrent()) return true;
        if (!released) retireStalePlaybackView.run();
        return false;
    }

    private boolean isTrackSettingsCurrent() {
        return !secondaryPlayback.tv() || (!released && secondaryPlayback.isCurrent());
    }

    private boolean requirePlaybackPanel() {
        return requireStyleSettings() && isTrackSettingsCurrent();
    }

    private record InitialStyleOnly(Player source, String key, String playbackId, long attempt, long generation) {
        private boolean matches(PlayerManager player) {
            return source == player.getPlayer() && source.getCurrentMediaItem() == null &&
                    Objects.equals(key, player.getKey()) && Objects.equals(playbackId, player.getPlaybackId()) &&
                    attempt == player.getPlaybackAttempt() && generation == player.getSubtitleSettingsGeneration();
        }
    }

    private boolean canApplySecondary(SecondarySubtitleUiState state) {
        return requirePlaybackPanel() && (!secondaryPlayback.tv() || secondaryRows == state.rows());
    }

    private void setSecondarySubtitleSelection(SecondarySubtitleUiState state, @Nullable TrackSelectionOverride selection) {
        if (!canApplySecondary(state)) return;
        if (state.guard().scope() != null) player.setScopedSecondarySubtitleSelection(state.guard().scope(), selection);
        else if (isPlayerAvailable()) player.setSecondarySubtitleSelection(selection);
        if (!canApplySecondary(state)) return;
        updateStyleEnabled();
        updatePositionControls();
    }

    private SubtitleSelectionState getSubtitleSelectionState() {
        return isPlayerAvailable() ? player.getSubtitleSelectionState() : SubtitleSelectionState.EMPTY;
    }

    private boolean isPlayerAvailable() {
        return !player.isReleased();
    }

    private record SecondarySubtitleUiState(int mode, @Nullable SecondaryTrackOption selectedOption, List<SecondaryTrackOption> options,
                                            Object rows, PlaybackDialog.TrackSelectionGuard guard) {

        private SecondarySubtitleUiState withSelection(int mode, @Nullable SecondaryTrackOption selectedOption) {
            return new SecondarySubtitleUiState(mode, selectedOption, options, rows, guard);
        }

        private boolean hasTracks() {
            return !options.isEmpty();
        }

        private boolean usesSpecificTrack() {
            return mode == SECONDARY_UI_MODE_SELECT;
        }
    }

    private record SecondaryTrackOption(TrackSelectionOverride selection, String name) {
    }

    private interface ValueFormatter {
        String format(float value);
    }
}
