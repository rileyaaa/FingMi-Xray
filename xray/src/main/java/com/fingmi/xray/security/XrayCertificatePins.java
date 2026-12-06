package com.fingmi.xray.security;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.os.Bundle;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.Map;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Behavior-faithful reconstruction of the shipped certificate-pin store
 * (the Xray-specific responsibilities recovered from R8 class j81).
 */
public final class XrayCertificatePins {

    public static final String PREFS = "xray_hy2_pins";
    public static final String LEGACY_PREFS = "xray_secure";
    public static final String KEY_ALIAS = "fongmi_xray_hy2_pins_v1";

    private static final String PIN_PREFIX = "hy2_pin_";

    private final Context remoteContext;
    private final SharedPreferences preferences;
    private final SharedPreferences legacyPreferences;

    // Local construction is restricted to the provider's package. The service
    // must use remote(), which never obtains a SharedPreferences instance.
    XrayCertificatePins(Context context) {
        remoteContext = null;
        preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        legacyPreferences = context.getSharedPreferences(LEGACY_PREFS, Context.MODE_PRIVATE);
        migrateLegacyPins(preferences, legacyPreferences);
    }

    private XrayCertificatePins(Context context, boolean remote) {
        remoteContext = context.getApplicationContext();
        preferences = null;
        legacyPreferences = null;
    }

    public static XrayCertificatePins remote(Context context) { return new XrayCertificatePins(context, true); }

    public synchronized String get(String identity) throws Exception {
        if (remoteContext != null) {
            String pin = XraySecureClient.call(remoteContext, "getPin", identity, null).getString("pin");
            if (pin == null) throw new IllegalStateException("Missing certificate pin response");
            return pin;
        }
        String canonical = canonicalIdentity(identity);
        String key = pinKey(canonical);
        try {
            // Only the current certificate-store owner may migrate a matching pair.
            Map<String, ?> values = preferences.getAll();
            Map<String, ?> legacy = legacyPreferences.getAll();
            String current = readPin(key, values, legacy);
            if (!canonical.startsWith("hysteria2\n")) return current;
            String aliasKey = pinKey("hy2\n" + canonical.substring("hysteria2\n".length()));
            String old = readPin(aliasKey, values, legacy);
            if (old.isEmpty()) return current;
            if (!current.isEmpty() && !MessageDigest.isEqual(pinBytes(current), pinBytes(old))) {
                throw new IllegalStateException("Conflicting Hysteria2 aliases");
            }
            // Both ciphertext/IV pairs were validated. Copy and retire the alias
            // in a single durable edit; never discard an unconfirmed old trust.
            SharedPreferences.Editor editor = preferences.edit();
            if (current.isEmpty()) {
                editor.putString(key + "_ct", (String) values.get(aliasKey + "_ct"));
                editor.putString(key + "_iv", (String) values.get(aliasKey + "_iv"));
            }
            if (!editor.remove(aliasKey + "_ct").remove(aliasKey + "_iv").commit()) {
                throw new IllegalStateException("Hysteria2 alias migration was not persisted");
            }
            return current.isEmpty() ? old : current;
        } catch (Exception | LinkageError error) {
            // Do not regenerate a missing decryption key or fall through to enrollment.
            throw new IllegalStateException(
                    "Stored certificate pin is damaged; explicitly reset Xray security before trusting again",
                    error);
        }
    }

    static String canonicalIdentity(String identity) {
        if (identity.startsWith("hy2\n")) return "hysteria2\n" + identity.substring("hy2\n".length());
        return identity;
    }

    private static byte[] pinBytes(String value) {
        byte[] bytes = new byte[32];
        for (int i = 0; i < bytes.length; i++) {
            bytes[i] = (byte) ((Character.digit(value.charAt(2*i), 16) << 4)
                    | Character.digit(value.charAt(2*i+1), 16));
        }
        return bytes;
    }

    private static String readPin(String key, Map<String, ?> values, Map<String, ?> legacy) throws Exception {
        String ctKey = key + "_ct";
        String ivKey = key + "_iv";
        if (legacy.containsKey(ctKey) || legacy.containsKey(ivKey)) {
            throw new IllegalStateException("Unmigrated certificate pin");
        }
        boolean hasCiphertext = values.containsKey(ctKey);
        boolean hasIv = values.containsKey(ivKey);
        if (!hasCiphertext && !hasIv) return "";
        Object ct = values.get(ctKey);
        Object iv = values.get(ivKey);
        if (!(ct instanceof String) || !(iv instanceof String)
                || ((String) ct).isEmpty() || ((String) iv).isEmpty()) {
            throw new IllegalStateException("Incomplete certificate pin");
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(
                Cipher.DECRYPT_MODE,
                getExistingKey(),
                new GCMParameterSpec(128, Base64.decode((String) iv, Base64.NO_WRAP)));
        String pin = new String(
                cipher.doFinal(Base64.decode((String) ct, Base64.NO_WRAP)),
                StandardCharsets.US_ASCII);
        if (!pin.matches("[0-9a-fA-F]{64}")) {
            throw new IllegalStateException("Invalid certificate fingerprint");
        }
        return pin;
    }

    public synchronized void put(String identity, String sha256) throws Exception {
        if (remoteContext != null) {
            Bundle extras = new Bundle(); extras.putString("pin", sha256);
            XraySecureClient.call(remoteContext, "putPin", identity, extras);
            return;
        }
        identity = canonicalIdentity(identity);
        if (sha256 == null || !sha256.matches("[0-9a-fA-F]{64}")) {
            throw new IllegalArgumentException("Invalid certificate fingerprint");
        }
        String existing = get(identity);
        if (!existing.isEmpty()) {
            if (!MessageDigest.isEqual(pinBytes(existing), pinBytes(sha256))) {
                throw new IllegalStateException("Certificate pin changed; explicitly reset Xray security before trusting again");
            }
            return;
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());

        byte[] ciphertext = cipher.doFinal(sha256.getBytes(StandardCharsets.US_ASCII));
        String key = pinKey(identity);
        if (!preferences.edit()
                .putString(
                        key + "_ct",
                        Base64.encodeToString(ciphertext, Base64.NO_WRAP))
                .putString(
                        key + "_iv",
                        Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP))
                .commit()) {
            throw new IllegalStateException("Hysteria2 certificate pin was not persisted");
        }
    }

    private synchronized void clearPins() {
        SharedPreferences.Editor editor = preferences.edit();
        for (String key : preferences.getAll().keySet()) {
            if (key.startsWith(PIN_PREFIX)) {
                editor.remove(key);
            }
        }
        if (!editor.commit()) {
            throw new IllegalStateException("Hysteria2 certificate pins were not removed");
        }
    }

    static void resetLocal(Context context) throws Exception {
        // Explicit deletion must be possible even if old migration data is damaged.
        clearPins(context.getSharedPreferences(PREFS, Context.MODE_PRIVATE));
        clearPins(context.getSharedPreferences(LEGACY_PREFS, Context.MODE_PRIVATE));
        deleteEncryptionKey();
    }

    private static void clearPins(SharedPreferences prefs) {
        SharedPreferences.Editor editor = prefs.edit();
        for (String key : prefs.getAll().keySet()) {
            if (key.startsWith(PIN_PREFIX)) {
                editor.remove(key);
            }
        }
        if (!editor.commit()) {
            throw new IllegalStateException(
                    "Hysteria2 certificate pins were not removed");
        }
    }

    public static void deleteEncryptionKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);
        if (keyStore.containsAlias(KEY_ALIAS)) {
            keyStore.deleteEntry(KEY_ALIAS);
        }
    }

    private static void migrateLegacyPins(SharedPreferences current, SharedPreferences legacy) {
        Map<String, ?> old = legacy.getAll();
        Map<String, ?> now = current.getAll();
        for (String ct : old.keySet()) {
            if (!ct.startsWith(PIN_PREFIX) || !ct.endsWith("_ct")) continue;
            String key = ct.substring(0, ct.length() - 3), iv = key + "_iv";
            if (!(old.get(ct) instanceof String) || !(old.get(iv) instanceof String)) continue;
            try {
                String oldPin = readPin(key, old, java.util.Collections.emptyMap());
                String currentPin = readPin(key, now, java.util.Collections.emptyMap());
                if (!currentPin.isEmpty() && !MessageDigest.isEqual(pinBytes(oldPin), pinBytes(currentPin))) continue;
                String newCt = (String) (currentPin.isEmpty() ? old.get(ct) : now.get(ct));
                String newIv = (String) (currentPin.isEmpty() ? old.get(iv) : now.get(iv));
                // Always confirm the destination pair on disk, including retry
                // after Android commit(false) changed its in-memory cache.
                if (!current.edit().putString(ct, newCt).putString(iv, newIv).commit()) continue;
                legacy.edit().remove(ct).remove(iv).commit();
            } catch (Exception | LinkageError damaged) {
                // Leave malformed/conflicting data in place. readPin fails closed.
            }
        }
    }

    private static String pinKey(String identity) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256")
                .digest(identity.getBytes(StandardCharsets.UTF_8));
        StringBuilder result = new StringBuilder(PIN_PREFIX);
        for (byte value : digest) {
            result.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        }
        return result.toString();
    }

    private static SecretKey getExistingKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);
        KeyStore.Entry entry = keyStore.getEntry(KEY_ALIAS, null);
        if (!(entry instanceof KeyStore.SecretKeyEntry)) {
            throw new IllegalStateException("Certificate pin decryption key absent");
        }
        return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
    }

    private static SecretKey getOrCreateKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);

        KeyStore.Entry entry = keyStore.getEntry(KEY_ALIAS, null);
        if (entry instanceof KeyStore.SecretKeyEntry) {
            return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
        }

        KeyGenerator generator = KeyGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_AES,
                "AndroidKeyStore");
        generator.init(
                new KeyGenParameterSpec.Builder(
                        KEY_ALIAS,
                        KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                        .setRandomizedEncryptionRequired(true)
                        .build());
        return generator.generateKey();
    }
}

