package com.fingmi593.tv;

import com.github.catvod.utils.Prefers;
import java.math.BigDecimal;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Consumer;

/** Commit only the restored keys as the last operation inside Room's transaction. */
public final class TvRestorePreferences {
    // These ordinary TV value consumers require SharedPreferences Float,
    // independently of how a JSON backup spells a number (2, 2.0, 2e0).
    private static final Set<String> ORDINARY_FLOAT_KEYS = Set.of(
            "subtitle_scale", "subtitle_bitmap_brightness", "subtitle_position",
            "subtitle_edge_width", "subtitle_shadow", "subtitle_secondary_position",
            "subtitle_foreground_opacity", "subtitle_background_opacity", "subtitle_edge_opacity",
            "danmaku_text_scale", "danmaku_transparency", "danmaku_shadow_transparency",
            "danmaku_stroke_width_multiplier", "danmaku_projection_offset_x", "danmaku_projection_offset_y",
            "danmaku_projection_transparency", "danmaku_scroll_area_ratio",
            "danmaku_line_spacing", "danmaku_scroll_gap_ratio",
            "speed_long_press", "speed",
            "video_saturation", "video_contrast", "video_brightness", "video_sharpness",
            "video_shadow", "video_gamma", "video_hue", "video_temperature");

    private static final Set<String> ORDINARY_INT_KEYS = Set.of(
            "subtitle_style", "subtitle_foreground_color", "subtitle_background_color",
            "subtitle_edge_type", "subtitle_edge_color", "subtitle_secondary_track",
            "danmaku_style_mode", "danmaku_color_mode", "danmaku_max_on_screen",
            "danmaku_max_scroll_lines", "danmaku_max_top_lines", "danmaku_max_bottom_lines",
            "video_preset",
            "audio_preset", "audio_stability", "audio_dialogue", "audio_boost", "audio_preamp",
            "audio_center_gain", "audio_balance", "audio_channel_mode",
            "size", "scale", "background", "buffer", "wall", "wall_type", "theme_color", "wall_color",
            "preload_threads", "preload_size", "preload_time", "scale_live");

    private static final Set<String> ORDINARY_LONG_KEYS = Set.of("danmaku_duration", "danmaku_fixed_duration");
    // These are the existing paired flags in ordinary audio/video preset and advanced reset actions.
    private static final Set<String> ORDINARY_COMPOUND_FLAG_KEYS = Set.of("audio_enabled", "video_enabled", "audio_loudness");

    private static final Object ORDINARY_EDIT_GATE = new Object();
    private record OrdinaryEdit(Object value) {}
    private static final Map<String, OrdinaryEdit> LAST_ORDINARY_EDIT = new HashMap<>();

    private TvRestorePreferences() {}

    private static boolean isOrdinaryControl(String key) {
        return ORDINARY_FLOAT_KEYS.contains(key) || ORDINARY_INT_KEYS.contains(key)
                || ORDINARY_LONG_KEYS.contains(key) || ORDINARY_COMPOUND_FLAG_KEYS.contains(key);
    }

    /** Used only by the existing TV ordinary numeric and paired compound controls. */
    public static void putOrdinaryControl(String key, Object value) {
        if (!isOrdinaryControl(key)) throw new IllegalArgumentException("Not an ordinary preference control");
        synchronized (ORDINARY_EDIT_GATE) {
            OrdinaryEdit edit = new OrdinaryEdit(value);
            OrdinaryEdit previous = LAST_ORDINARY_EDIT.put(key, edit);
            try {
                Prefers.put(key, value);
            } catch (RuntimeException error) {
                if (LAST_ORDINARY_EDIT.get(key) == edit) {
                    if (previous == null) LAST_ORDINARY_EDIT.remove(key);
                    else LAST_ORDINARY_EDIT.put(key, previous);
                }
                throw error;
            }
        }
    }

    private static void preserveOrdinaryEdits(Map<String, OrdinaryEdit> snapshot) {
        // Never hold this gate over Room or synchronous SharedPreferences.commit().
        // A completed ordinary UI apply during a failed write remains the latest
        // intent even when its value exactly equals the restore's value.
        synchronized (ORDINARY_EDIT_GATE) {
            for (var pair : snapshot.entrySet()) {
                String key = pair.getKey();
                OrdinaryEdit latest = LAST_ORDINARY_EDIT.get(key);
                if (latest != null && latest != pair.getValue()
                        && !Objects.equals(Prefers.getPrefers().getAll().get(key), latest.value())) {
                    Prefers.put(key, latest.value());
                }
            }
        }
    }

    public static void run(Map<String,?> values, Consumer<Runnable> room) {
        Map<String,Object> updates = new HashMap<>();
        for (var pair : values.entrySet()) {
            String key = pair.getKey();
            Object value = pair.getValue();
            if (ORDINARY_FLOAT_KEYS.contains(key)) {
                if (!(value instanceof Number number)) continue;
                float restored;
                try { restored = number.floatValue(); }
                catch (NumberFormatException ignored) { continue; }
                // A corrupted optional value must not replace the current setting.
                if (!Float.isFinite(restored)) continue;
                value = restored;
            } else if (ORDINARY_INT_KEYS.contains(key)) {
                if (!(value instanceof Number number)) continue;
                try { value = new BigDecimal(number.toString()).intValueExact(); }
                catch (NumberFormatException | ArithmeticException ignored) { continue; }
            } else if (ORDINARY_LONG_KEYS.contains(key)) {
                if (!(value instanceof Number number)) continue;
                try { value = new BigDecimal(number.toString()).longValueExact(); }
                catch (NumberFormatException | ArithmeticException ignored) { continue; }
            } else if (ORDINARY_COMPOUND_FLAG_KEYS.contains(key)) {
                // These optional paired controls must remain Boolean even in a malformed backup.
                if (!(value instanceof Boolean)) continue;
            } else if (key.startsWith("module_update_")) {
                if (!(value instanceof Number)) continue;
                try { value = Long.parseLong(value.toString()); }
                catch (NumberFormatException ignored) { continue; }
            } else if (value instanceof Number number) {
                if (number.toString().contains(".")) value = number.floatValue();
                else value = number.intValue();
            } else if (!(value instanceof String || value instanceof Boolean)) continue;
            updates.put(key, value);
        }
        Map<String,Object> previous = new HashMap<>();
        Map<String,OrdinaryEdit> ordinarySnapshot = new HashMap<>();
        try {
            room.accept(() -> {
                if (Thread.currentThread().isInterrupted()) throw new IllegalStateException("Restore cancelled");
                if (updates.isEmpty()) return;
                synchronized (ORDINARY_EDIT_GATE) {
                    var current = Prefers.getPrefers().getAll();
                    for (String key : updates.keySet()) {
                        previous.put(key, current.get(key));
                        if (isOrdinaryControl(key)) ordinarySnapshot.put(key, LAST_ORDINARY_EDIT.get(key));
                    }
                }
                write(updates);
            });
        } catch (RuntimeException error) {
            // commit() may already have changed the in-memory view even on a failed disk write.
            if (!previous.isEmpty()) {
                try {
                    Map<String,Object> rollback = new HashMap<>(previous);
                    synchronized (ORDINARY_EDIT_GATE) {
                        var current = Prefers.getPrefers().getAll();
                        for (var pair : ordinarySnapshot.entrySet()) {
                            String key = pair.getKey();
                            Object observed = current.get(key);
                            if (LAST_ORDINARY_EDIT.get(key) != pair.getValue()
                                    || (!Objects.equals(observed, updates.get(key)) && !Objects.equals(observed, previous.get(key)))) {
                                rollback.remove(key);
                            }
                        }
                    }
                    if (!rollback.isEmpty()) write(rollback);
                } catch (RuntimeException rollback) {
                    error.addSuppressed(rollback);
                }
                try {
                    // A UI apply may also land while the rollback commit is
                    // in progress. Reconcile its latest completed ordinary
                    // intent using the same short setter gate, not a disk lock.
                    preserveOrdinaryEdits(ordinarySnapshot);
                } catch (RuntimeException latestEdit) {
                    error.addSuppressed(latestEdit);
                }
            }
            throw error;
        }
    }

    private static void write(Map<String,Object> values) {
        var editor = Prefers.getPrefers().edit();
        for (var pair : values.entrySet()) {
            String k = pair.getKey();
            Object value = pair.getValue();
            if (value == null) editor.remove(k);
            else if (value instanceof String s) editor.putString(k, s);
            else if (value instanceof Integer i) editor.putInt(k, i);
            else if (value instanceof Long l) editor.putLong(k, l);
            else if (value instanceof Boolean b) editor.putBoolean(k, b);
            else if (value instanceof Float f) editor.putFloat(k, f);
            else if (value instanceof Set<?> set) {
                Set<String> strings = new HashSet<>();
                for (Object item : set) strings.add((String) item);
                editor.putStringSet(k, strings);
            }
        }
        if (!editor.commit()) throw new IllegalStateException("Preference commit failed");
    }
}
