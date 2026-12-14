package com.fingmi593.tv;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import com.fingmi593.policy.DraftInput;
import com.fingmi593.policy.SettingWrites;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** TV-local authenticated record. No node, pin or raw rule text leaves the application. */
final class TvXrayStore {
    private static final Object GUARD = new Object();
    // Profile revocation only; no profile or context is stored here. Never wait on
    // Keystore I/O while closing a player on the UI thread.
    private static final Object MEDIA_LOCK = new Object();
    private static volatile MediaEpoch playback = new MediaEpoch();

    static MediaEpoch mediaEpoch() { return playback; }

    static final class MediaEpoch {
        private final Set<Runnable> listeners = java.util.Collections.newSetFromMap(new java.util.WeakHashMap<>());

        boolean current() { return this == playback; }

        boolean register(Runnable listener) {
            synchronized (MEDIA_LOCK) { return current() && listeners.add(listener); }
        }

        void unregister(Runnable listener) {
            synchronized (MEDIA_LOCK) { listeners.remove(listener); }
        }

        boolean activate(AtomicBoolean gate) {
            synchronized (MEDIA_LOCK) {
                if (!current()) return false;
                gate.set(true);
                return true;
            }
        }
    }

    private static void retireMedia() {
        synchronized (MEDIA_LOCK) {
            MediaEpoch old = playback;
            playback = new MediaEpoch();
            // Listeners only close an atomic gate and enqueue UI-thread cleanup.
            for (Runnable listener : old.listeners) listener.run();
            old.listeners.clear();
        }
    }

    // The next edit may be admitted by a different store over the same preferences.
    // Never let a failed in-memory draft become that edit's rollback target.
    private record RollbackValues(Object ciphertext, Object iv, Object clearPending) {}
    private static RollbackValues unconfirmedRollback; // guarded, retained only after a double failure
    private static boolean clearIncomplete; // guarded; durable clear intent survives a failed in-memory rollback.
    private static final String KEY = "fingmi_tv_593_xray_v1";
    private static final String RECORD = "record", IV = "iv", CLEAR_PENDING = "clear_pending";
    private final SharedPreferences prefs;

    enum State { ABSENT, READY, DAMAGED }
    record Value(String link, String pin, String groups, String channels, boolean builtin, boolean udp, boolean fragment) {
        static Value empty() { return new Value("", "", "", "", false, false, false); }
        Value withoutPin() { return new Value(link, "", groups, channels, builtin, udp, fragment); }
        @Override public String toString() { return "TvXrayStore.Value[redacted]"; }
    }
    record Read(State state, Value value, boolean clearPending) {
        Read(State state, Value value) { this(state, value, false); }
    }

    TvXrayStore(Context c) { prefs = c.getApplicationContext().getSharedPreferences(KEY, Context.MODE_PRIVATE); }

    Read read() {
        synchronized (GUARD) {
            try {
                // A durable marker also fences playback after the process is restarted.
                if (clearIncomplete || prefs.contains(CLEAR_PENDING)) return new Read(State.DAMAGED, Value.empty(), true);
                if (unconfirmedRollback != null) return new Read(State.DAMAGED, Value.empty());
                boolean body = prefs.contains(RECORD), iv = prefs.contains(IV);
                if (!body && !iv) return new Read(State.ABSENT, Value.empty());
                if (!body || !iv) return new Read(State.DAMAGED, Value.empty());
                SecretKey key = key(false);
                if (key == null) return new Read(State.DAMAGED, Value.empty());
                Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
                cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, decode(prefs.getString(IV, ""))));
                JSONObject input = new JSONObject(new String(cipher.doFinal(decode(prefs.getString(RECORD, ""))), StandardCharsets.UTF_8));
                if (input.getInt("version") != 1) return new Read(State.DAMAGED, Value.empty());
                Value value = new Value(input.getString("link"), input.getString("pin"), input.getString("groups"),
                        input.getString("channels"), input.getBoolean("builtIn"), input.getBoolean("udp"), input.getBoolean("fragment"));
                if (value.link().isEmpty()) return new Read(State.DAMAGED, Value.empty());
                return new Read(State.READY, value);
            } catch (Exception | LinkageError ignored) {
                return new Read(State.DAMAGED, Value.empty());
            }
        }
    }

    static final class PinResetRequired extends Exception {
        PinResetRequired() { super("PIN_RESET_REQUIRED"); }
    }

    static final class ClearPending extends Exception {
        ClearPending() { super("CLEAR_PENDING"); }
    }

    void saveValidated(Value value) throws Exception {
        synchronized (GUARD) {
            if (clearIncomplete || prefs.contains(CLEAR_PENDING)) throw new ClearPending();
            Read prior=read();
            if (prior.state()==State.READY && DraftInput.needsPinReset(
                    prior.value().link(),prior.value().pin(),value.link(),value.pin()))
                throw new PinResetRequired();
            write(value);
            if (prior.state()!=State.READY || !value.equals(prior.value())) retireMedia();
        }
    }

    boolean resetVerifiedFingerprint() throws Exception {
        synchronized (GUARD) {
            Read prior=read();
            if (prior.state()!=State.READY || prior.value().pin().isEmpty()) return false;
            write(prior.value().withoutPin());
            retireMedia();
            return true;
        }
    }

    private void write(Value value) throws Exception {
        JSONObject record = new JSONObject().put("version", 1).put("link", value.link()).put("pin", value.pin())
                .put("groups", value.groups()).put("channels", value.channels()).put("builtIn", value.builtin())
                .put("udp", value.udp()).put("fragment", value.fragment());
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key(true));
        commitRecordEdit(prefs.edit().putString(RECORD, encode(cipher.doFinal(record.toString().getBytes(StandardCharsets.UTF_8))))
                .putString(IV, encode(cipher.getIV())));
    }

    private void commitRecordEdit(SharedPreferences.Editor preferred) {
        RollbackValues prior = rollbackValues();
        var result = SettingWrites.attempt(preferred::commit, () -> {
            var rollback = prefs.edit();
            restorePreference(rollback, RECORD, prior.ciphertext());
            restorePreference(rollback, IV, prior.iv());
            restorePreference(rollback, CLEAR_PENDING, prior.clearPending());
            return rollback.commit();
        });
        if (result == SettingWrites.Outcome.UNCONFIRMED) {
            unconfirmedRollback = prior;
            retireMedia();
            throw new IllegalStateException("PREFERENCES_UNCONFIRMED");
        }
        unconfirmedRollback = null;
        if (result == SettingWrites.Outcome.RESTORED) throw new IllegalStateException("PREFERENCES_RESTORED");
    }

    private RollbackValues rollbackValues() {
        if (unconfirmedRollback != null) return unconfirmedRollback;
        var previous = prefs.getAll();
        return new RollbackValues(copyPreference(previous.get(RECORD)), copyPreference(previous.get(IV)),
                copyPreference(previous.get(CLEAR_PENDING)));
    }

    private static Object copyPreference(Object value) {
        return value instanceof Set<?> set ? new HashSet<>(set) : value;
    }

    private static void restorePreference(SharedPreferences.Editor editor, String name, Object value) {
        if (value == null) editor.remove(name);
        else if (value instanceof String text) editor.putString(name, text);
        else if (value instanceof Boolean flag) editor.putBoolean(name, flag);
        else if (value instanceof Integer number) editor.putInt(name, number);
        else if (value instanceof Long number) editor.putLong(name, number);
        else if (value instanceof Float number) editor.putFloat(name, number);
        else if (value instanceof Set<?> set) {
            Set<String> text = new HashSet<>();
            for (Object item : set) text.add((String)item);
            editor.putStringSet(name, text);
        } else throw new IllegalStateException("PREFERENCE_TYPE_UNSUPPORTED");
    }

    void clear() throws Exception {
        synchronized (GUARD) {
            // Remove the body and durably record the intent in the same preference edit.
            // A retry is explicit and idempotent, even if the alias is already gone.
            commitRecordEdit(prefs.edit().remove(RECORD).remove(IV).putBoolean(CLEAR_PENDING, true));
            clearIncomplete = true;
            retireMedia();
            try {
                KeyStore store=KeyStore.getInstance("AndroidKeyStore");
                store.load(null);
                if (store.containsAlias(KEY)) {
                    store.deleteEntry(KEY);
                    if (store.containsAlias(KEY)) throw new IllegalStateException("ALIAS_STILL_PRESENT");
                }
            } catch (Exception | LinkageError incomplete) {
                throw new IllegalStateException("KEY_REMOVAL_UNCONFIRMED");
            }
            commitRecordEdit(prefs.edit().remove(CLEAR_PENDING));
            clearIncomplete = false;
        }
    }

    private static SecretKey key(boolean create) throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (store.getEntry(KEY, null) instanceof KeyStore.SecretKeyEntry k) return k.getSecretKey();
        if (!create) return null;
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true).build());
        return g.generateKey();
    }

    private static byte[] decode(String text) { return Base64.decode(text, Base64.NO_WRAP); }
    private static String encode(byte[] value) { return Base64.encodeToString(value, Base64.NO_WRAP); }
}
