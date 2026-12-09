package com.fingmi.xray.config;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Behavior-faithful reconstruction of the shipped saved-node store (R8 name: lu2).
 */
public final class XrayPreferences {

    public static final String PREFS = "xray_secure";
    public static final String KEY_ALIAS = "fongmi_xray_share_link_v1";

    private static final String LINK_CIPHERTEXT = "link_ciphertext";
    private static final String LINK_IV = "link_iv";
    private static final String UDP = "udp";
    private static final String TLS_FRAGMENT = "tls_fragment";
    private static final String LIVE_GROUPS = "live_auto_groups";
    private static final String LIVE_CHANNELS = "live_auto_channels";

    private static final String LIVE_BUILTIN = "live_auto_builtin";

    private static final String[] CONFIG_KEYS = { LINK_CIPHERTEXT, LINK_IV, UDP, TLS_FRAGMENT, LIVE_GROUPS, LIVE_CHANNELS, LIVE_BUILTIN };

    private final SharedPreferences preferences;

    public XrayPreferences(Context context) {
        preferences = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public enum State { ABSENT, VALID, DAMAGED }

    /** One typed view of the saved record; intentionally no credential-bearing toString. */
    public static final class Snapshot {
        private final State state;
        private final String link;
        private final boolean udp;
        private final boolean tlsFragment;
        private final String groups;
        private final String channels;
        private final boolean liveBuiltin;

        private Snapshot(State state, String link, boolean udp, boolean tlsFragment,
                         String groups, String channels, boolean liveBuiltin) {
            this.state = state;
            this.link = link;
            this.udp = udp;
            this.tlsFragment = tlsFragment;
            this.groups = groups;
            this.channels = channels;
            this.liveBuiltin = liveBuiltin;
        }
        public State state() { return state; }
        public String shareLink() { requireReadable(); return link; }
        public boolean udp() { requireReadable(); return udp; }
        public boolean tlsFragment() { requireReadable(); return tlsFragment; }
        public String groups() { requireReadable(); return groups; }
        public String channels() { requireReadable(); return channels; }
        public boolean isLiveAutoBuiltinEnabled() { requireReadable(); return liveBuiltin; }
        private void requireReadable() {
            if (state == State.DAMAGED) throw damaged();
        }
    }

    private static IllegalStateException damaged() {
        return new IllegalStateException("Saved Xray configuration is damaged; clear or replace it in settings");
    }

    private static Snapshot empty(State state) {
        return new Snapshot(state, "", false, false, "", "", false);
    }

    private static <T> T typed(java.util.Map<String, ?> values, String key, Class<T> type, T fallback) {
        if (!values.containsKey(key)) return fallback;
        Object value = values.get(key);
        if (!type.isInstance(value)) throw damaged();
        return type.cast(value);
    }

    public Snapshot snapshot() {
        synchronized (XraySecureState.LOCK) {
            try {
                java.util.Map<String, ?> values = preferences.getAll();
                if (XraySecureState.blocked(preferences, values)) return empty(State.DAMAGED);
                boolean hasCiphertext = values.containsKey(LINK_CIPHERTEXT);
                boolean hasIv = values.containsKey(LINK_IV);
                if (!hasCiphertext && !hasIv) {
                    // Options without a node are a partial saved record, not opt-out.
                    if (values.containsKey(UDP) || values.containsKey(TLS_FRAGMENT)
                            || values.containsKey(LIVE_GROUPS) || values.containsKey(LIVE_CHANNELS)
                            || values.containsKey(LIVE_BUILTIN)) return empty(State.DAMAGED);
                    return empty(State.ABSENT);
                }
                if (!hasCiphertext || !hasIv) return empty(State.DAMAGED);
                String ciphertext = typed(values, LINK_CIPHERTEXT, String.class, "");
                String iv = typed(values, LINK_IV, String.class, "");
                if (ciphertext.isEmpty() || iv.isEmpty()) return empty(State.DAMAGED);
                boolean udp = typed(values, UDP, Boolean.class, false);
                boolean tlsFragment = typed(values, TLS_FRAGMENT, Boolean.class, false);
                XrayLiveAutoRules rules = new XrayLiveAutoRules(
                        typed(values, LIVE_GROUPS, String.class, ""),
                        typed(values, LIVE_CHANNELS, String.class, ""));
                boolean liveBuiltin = typed(values, LIVE_BUILTIN, Boolean.class, false);
                KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
                keyStore.load(null);
                KeyStore.Entry entry = keyStore.getEntry(KEY_ALIAS, null);
                if (!(entry instanceof KeyStore.SecretKeyEntry)) return empty(State.DAMAGED);
                Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
                cipher.init(Cipher.DECRYPT_MODE, ((KeyStore.SecretKeyEntry) entry).getSecretKey(),
                        new GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)));
                String plaintext = new String(cipher.doFinal(Base64.decode(ciphertext, Base64.NO_WRAP)),
                        StandardCharsets.UTF_8);
                String normalized = XrayShareLinkNormalizer.normalize(plaintext);
                if (normalized.isEmpty()) return empty(State.DAMAGED);
                return new Snapshot(State.VALID, normalized, udp, tlsFragment, rules.groups(), rules.channels(), liveBuiltin);
            } catch (Exception | LinkageError error) {
                // Do not return a direct-play opt-out or expose stored values in diagnostics.
                return empty(State.DAMAGED);
            }
        }
    }

    /** Legacy presence check: damaged is not absent. Use snapshot().state() for validity. */
    public boolean isConfigured() { return snapshot().state() != State.ABSENT; }
    public String getShareLink() throws Exception { return snapshot().shareLink(); }
    public boolean isUdpEnabled() { return snapshot().udp(); }
    public boolean isTlsFragmentEnabled() { return snapshot().tlsFragment(); }
    public String getLiveAutoGroups() { return snapshot().groups(); }
    public String getLiveAutoChannels() { return snapshot().channels(); }

    public void save(String shareLink, boolean udp) throws Exception {
        save(shareLink, udp, false);
    }

    public void save(String shareLink, boolean udp, boolean tlsFragment) throws Exception {
        synchronized (XraySecureState.LOCK) {
            Snapshot current = snapshot();
            save(shareLink, udp, tlsFragment, current.groups(), current.channels(), current.isLiveAutoBuiltinEnabled());
        }
    }

    public void save(String shareLink, boolean udp, boolean tlsFragment,
                     String groups, String channels) throws Exception {
        synchronized (XraySecureState.LOCK) {
            Snapshot current = snapshot();
            save(shareLink, udp, tlsFragment, groups, channels,
                    current.state() == State.VALID && current.isLiveAutoBuiltinEnabled());
        }
    }

    public void save(String shareLink, boolean udp, boolean tlsFragment,
                     String groups, String channels, boolean liveBuiltin) throws Exception {
        synchronized (XraySecureState.LOCK) {
            java.util.Map<String, ?> previous = preferences.getAll();
            if (XraySecureState.blocked(preferences, previous)) throw new IllegalStateException("Xray deletion is pending; retry in settings");
            XrayLiveAutoRules rules = new XrayLiveAutoRules(groups, channels);
            String normalized = XrayShareLinkNormalizer.normalize(shareLink);

            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());

            if (!preferences.edit()
                    .putString(
                            LINK_CIPHERTEXT,
                            Base64.encodeToString(
                                    cipher.doFinal(normalized.getBytes(StandardCharsets.UTF_8)),
                                    Base64.NO_WRAP))
                    .putString(
                            LINK_IV,
                            Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP))
                    .putBoolean(UDP, udp)
                    .putBoolean(TLS_FRAGMENT, tlsFragment)
                    .putString(LIVE_GROUPS, rules.groups())
                    .putString(LIVE_CHANNELS, rules.channels())
                    .putBoolean(LIVE_BUILTIN, liveBuiltin)
                    .commit()) {
                // Android may update process-visible preferences even when commit
                // reports a disk failure. Restore the old record under the same lock.
                restoreRecord(previous);
                throw new IllegalStateException("Unable to persist Xray configuration");
            }
        }
    }

    @SuppressWarnings("unchecked") // Android SharedPreferences only supports Set<String>.
    private void restoreRecord(java.util.Map<String, ?> previous) {
        SharedPreferences.Editor rollback = preferences.edit();
        for (String key : CONFIG_KEYS) {
            Object value = previous.get(key);
            if (value instanceof String s) rollback.putString(key, s);
            else if (value instanceof Boolean b) rollback.putBoolean(key, b);
            else if (value instanceof Integer n) rollback.putInt(key, n);
            else if (value instanceof Long n) rollback.putLong(key, n);
            else if (value instanceof Float n) rollback.putFloat(key, n);
            else if (value instanceof java.util.Set<?> s) rollback.putStringSet(key, (java.util.Set<String>) s);
            else rollback.remove(key);
        }
        if (!rollback.commit()) throw new IllegalStateException("Unable to confirm Xray configuration rollback");
    }

    public void clear() throws Exception {
        synchronized (XraySecureState.LOCK) {
            if (!preferences.edit()
                    .remove(LINK_CIPHERTEXT)
                    .remove(LINK_IV)
                    .remove(UDP)
                    .remove(TLS_FRAGMENT)
                    .remove(LIVE_GROUPS)
                    .remove(LIVE_CHANNELS)
                    .remove(LIVE_BUILTIN)
                    .commit()) {
                throw new IllegalStateException("Unable to remove Xray configuration");
            }

            KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
            keyStore.load(null);
            if (keyStore.containsAlias(KEY_ALIAS)) {
                keyStore.deleteEntry(KEY_ALIAS);
            }
        }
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

