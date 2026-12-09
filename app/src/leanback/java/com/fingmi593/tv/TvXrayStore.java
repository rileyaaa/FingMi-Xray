package com.fingmi593.tv;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** TV-local authenticated record. No node, pin or raw rule text leaves the application. */
final class TvXrayStore {
    private static final Object GUARD = new Object();
    private static final String KEY = "fingmi_tv_593_xray_v1";
    private static final String RECORD = "record", IV = "iv";
    private final SharedPreferences prefs;

    enum State { ABSENT, READY, DAMAGED }
    record Value(String link, String pin, String groups, String channels, boolean builtin, boolean udp, boolean fragment) {
        static Value empty() { return new Value("", "", "", "", false, false, false); }
        @Override public String toString() { return "TvXrayStore.Value[redacted]"; }
    }
    record Read(State state, Value value) {}

    TvXrayStore(Context c) { prefs = c.getApplicationContext().getSharedPreferences(KEY, Context.MODE_PRIVATE); }

    Read read() {
        synchronized (GUARD) {
            try {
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

    void saveValidated(Value value) throws Exception {
        synchronized (GUARD) {
            JSONObject record = new JSONObject().put("version", 1).put("link", value.link()).put("pin", value.pin())
                    .put("groups", value.groups()).put("channels", value.channels()).put("builtIn", value.builtin())
                    .put("udp", value.udp()).put("fragment", value.fragment());
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key(true));
            String oldCiphertext = prefs.getString(RECORD, null), oldIv = prefs.getString(IV, null);
            if (!prefs.edit().putString(RECORD, encode(cipher.doFinal(record.toString().getBytes(StandardCharsets.UTF_8))))
                    .putString(IV, encode(cipher.getIV())).commit()) {
                // Android can publish an in-memory edit even when commit() returns false.
                var rollback = prefs.edit();
                if (oldCiphertext == null) rollback.remove(RECORD); else rollback.putString(RECORD, oldCiphertext);
                if (oldIv == null) rollback.remove(IV); else rollback.putString(IV, oldIv);
                if (!rollback.commit()) throw new IllegalStateException("ROLLBACK_UNCONFIRMED");
                throw new IllegalStateException("SAVE_FAILED");
            }
        }
    }

    void clear() throws Exception {
        synchronized (GUARD) {
            if (!prefs.edit().remove(RECORD).remove(IV).commit()) throw new IllegalStateException("CLEAR_FAILED");
            KeyStore store = KeyStore.getInstance("AndroidKeyStore");
            store.load(null);
            if (store.containsAlias(KEY)) store.deleteEntry(KEY);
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
