package com.fingmi.xray.config;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.IdentityHashMap;
import java.util.Map;
import java.util.UUID;

/** Main-process journal shared by the settings store and the private security provider. */
public final class XraySecureState {
    public static final Object LOCK = new Object();
    static final String PENDING = "security_delete_pending";
    private static final String EPOCH = "security_epoch";
    // Android commit(false) can still change the in-memory preferences. Keep
    // admission closed in this process until the journal write is confirmed.
    private static final Map<SharedPreferences, String> UNCERTAIN = new IdentityHashMap<>();
    private final SharedPreferences prefs;

    public XraySecureState(Context context) {
        prefs = context.getApplicationContext().getSharedPreferences(XrayPreferences.PREFS, Context.MODE_PRIVATE);
    }

    private static String token(Map<String, ?> values, String key, String fallback) {
        if (!values.containsKey(key)) return fallback;
        Object value = values.get(key);
        if (!(value instanceof String) || ((String) value).isEmpty()) {
            throw new IllegalStateException("Xray security journal is damaged");
        }
        return (String) value;
    }

    static boolean blocked(SharedPreferences prefs, Map<String, ?> values) {
        // Validate the epoch even when no delete is in progress.
        token(values, EPOCH, "initial");
        return UNCERTAIN.containsKey(prefs) || values.containsKey(PENDING);
    }

    public String pending() {
        synchronized (LOCK) {
            String uncertain = UNCERTAIN.get(prefs);
            if (uncertain != null) return uncertain;
            return token(prefs.getAll(), PENDING, "");
        }
    }

    public String readyEpoch() {
        synchronized (LOCK) {
            Map<String, ?> values = prefs.getAll();
            if (blocked(prefs, values)) throw new IllegalStateException("Xray deletion is pending; retry in settings");
            return token(values, EPOCH, "initial");
        }
    }

    public String beginDelete() {
        synchronized (LOCK) {
            String id;
            try { id = pending(); }
            catch (IllegalStateException damaged) { id = ""; }
            if (id.isEmpty()) id = UUID.randomUUID().toString();
            persistPending(id);
            return id;
        }
    }

    private void persistPending(String id) {
        UNCERTAIN.put(prefs, id);
        if (!prefs.edit().putString(PENDING, id).putString(EPOCH, id).commit()) {
            throw new IllegalStateException("Xray deletion intent was not persisted");
        }
        UNCERTAIN.remove(prefs);
    }

    public boolean ownsDelete(String id) {
        synchronized (LOCK) { return id != null && !id.isEmpty() && id.equals(pending()); }
    }

    public boolean completed(String id) {
        synchronized (LOCK) {
            Map<String, ?> values = prefs.getAll();
            return id != null && !id.isEmpty() && !blocked(prefs, values)
                    && id.equals(token(values, EPOCH, "initial"));
        }
    }

    @FunctionalInterface public interface ClearAction { void run() throws Exception; }

    /** Idempotent retry; never let a late reset erase a later saved node. */
    public boolean completeDelete(String id, ClearAction clear) throws Exception {
        synchronized (LOCK) {
            if (!ownsDelete(id)) return false;
            persistPending(id);
            clear.run(); // Keep the journal until both stores and their keys are cleared.
            UNCERTAIN.put(prefs, id);
            if (!prefs.edit().remove(PENDING).commit()) {
                // Restore the blocking marker even if the failed commit changed memory.
                try { persistPending(id); } catch (RuntimeException ignored) { }
                throw new IllegalStateException("Xray deletion completion was not persisted");
            }
            UNCERTAIN.remove(prefs);
            return true;
        }
    }
}
