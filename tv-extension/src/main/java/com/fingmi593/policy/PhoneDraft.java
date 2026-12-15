package com.fingmi593.policy;

import java.util.function.BiConsumer;
import java.util.function.Consumer;

/**
 * A one-shot, in-memory draft for one TV editor. This is not a transport or a pairing check.
 * Only the foreground QR receiver on a trusted LAN may offer input. Only the foreground TV confirmation
 * may call confirm*. The owner must cancel on dismissal, pause and timer expiry.
 */
public final class PhoneDraft {
    public enum Kind { SHARE, RULES }
    public enum Review { NONE, SHARE, RULES, CLEAR_GROUPS, CLEAR_CHANNELS, CLEAR_BOTH }
    public static final long TTL_MS = 180_000L;
    private final SettingsEpoch epochs;
    private final SettingsEpoch.Operation owner;
    private final Kind kind;
    private final long openedAt;
    // All transitions run under the same lock as editor replacement and close.
    private boolean retired;
    private Review review = Review.NONE;
    private String first, second;

    public PhoneDraft(SettingsEpoch epochs, SettingsEpoch.Editor editor, Kind kind, long openedAt) {
        this.epochs = epochs;
        this.kind = kind;
        this.openedAt = openedAt;
        this.owner = epochs.begin(editor);
    }

    /** All clock readings are elapsedRealtime, including time in suspend. */
    public boolean active(long now) {
        synchronized (epochs) {
            if (now < openedAt || now - openedAt >= TTL_MS || !epochs.current(owner)) retire();
            return !retired;
        }
    }

    public long remainingMs(long now) {
        return active(now) ? TTL_MS - (now - openedAt) : 0;
    }

    public void cancel() {
        synchronized (epochs) { retire(); }
    }

    private void retire() {
        retired = true;
        review = Review.NONE;
        first = second = null;
    }

    /** The TV can warn about clearing fields without echoing the share or rule text. */
    public Review review(long now) {
        synchronized (epochs) { return active(now) ? review : Review.NONE; }
    }

    public boolean pending(long now) { return review(now) != Review.NONE; }

    public boolean offerShare(long now, CharSequence value) {
        if (kind != Kind.SHARE || !active(now)) return false;
        String normalized;
        try {
            normalized = DraftInput.singleShare(value);
        } catch (IllegalArgumentException invalid) {
            return false;
        }
        return stage(now, Review.SHARE, normalized, null);
    }

    /** As in the old TV form, this is a pair of replacements. Missing is not the same as blank. */
    public boolean offerRules(long now, CharSequence groups, CharSequence channels) {
        if (kind != Kind.RULES || !active(now)) return false;
        String g, c;
        try {
            g = rule(groups);
            c = rule(channels);
        } catch (IllegalArgumentException invalid) {
            return false;
        }
        Review scope = g.isEmpty() ? (c.isEmpty() ? Review.CLEAR_BOTH : Review.CLEAR_GROUPS)
                : (c.isEmpty() ? Review.CLEAR_CHANNELS : Review.RULES);
        return stage(now, scope, g, c);
    }

    private static String rule(CharSequence input) {
        if (input == null || input.length() > ChannelRules.CUSTOM_LIMIT)
            throw new IllegalArgumentException("RULE_SIZE");
        String value = input.toString();
        for (int i = 0; i < value.length();) {
            int cp = value.codePointAt(i);
            if (Character.getType(cp) == Character.SURROGATE ||
                    (Character.isISOControl(cp) && cp != '\n' && cp != '\r' && cp != '\t'))
                throw new IllegalArgumentException("RULE_TEXT");
            i += Character.charCount(cp);
        }
        return ChannelRules.hasPatterns(value) ? value : "";
    }

    private boolean stage(long now, Review scope, String a, String b) {
        synchronized (epochs) {
            if (!active(now) || review != Review.NONE) return false;
            first = a;
            second = b;
            review = scope;
            return true;
        }
    }

    public boolean confirmShare(long now, Consumer<String> edit) {
        synchronized (epochs) {
            if (kind != Kind.SHARE || !pending(now)) return false;
            String value = first;
            retire(); // Re-entrant edits and late receipts cannot consume this draft again.
            edit.accept(value);
            return true;
        }
    }

    public boolean confirmRules(long now, BiConsumer<String,String> edit) {
        synchronized (epochs) {
            if (kind != Kind.RULES || !pending(now)) return false;
            String groups = first, channels = second;
            retire();
            edit.accept(groups, channels);
            return true;
        }
    }
}
