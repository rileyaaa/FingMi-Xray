// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;

import com.fingmi593.policy.ChannelRules;
import com.fingmi593.policy.DraftInput;

import java.io.*;
import java.lang.reflect.Proxy;
import java.nio.channels.Channels;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.security.*;
import java.security.cert.Certificate;
import java.security.spec.AlgorithmParameterSpec;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.SecretKeySpec;

/** Separate JVMs and two disposable files model the preference and key-custody restart boundary. */
public final class RestartWitness {
    private static final String STORE = "fingmi_tv_593_xray_v1";
    private static final String BODY = "record", IV = "iv", PENDING = "clear_pending";
    private static final String ONLY_FIXTURE_LINK = "vless://00000000-0000-4000-8000-000000000037@profile.invalid:443";
    private static final TvXrayStore.Value VALUE = new TvXrayStore.Value(ONLY_FIXTURE_LINK, "12".repeat(32),
            "本地測試分組", "本地測試頻道", true, false, true);
    private static Path profileFile, aliasFile;
    private static String scenario;
    private static int checks;
    private static int aliasDeletes;

    private static void check(boolean condition, String why) {
        if (!condition) throw new AssertionError(why);
        checks++;
    }

    private static void write(Path path, Output body) throws IOException {
        Path staging = path.resolveSibling(path.getFileName() + ".next");
        try (var channel = FileChannel.open(staging, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE)) {
            OutputStream out = Channels.newOutputStream(channel);
            body.write(out);
            out.flush();
            channel.force(true);
        }
        Files.move(staging, path, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    }

    @FunctionalInterface
    private interface Output { void write(OutputStream out) throws IOException; }

    private enum Commit { CONFIRMED, FALSE_AFTER_MEMORY, FALSE_UNCHANGED, THROW_UNCHANGED }

    private static final class Preferences {
        private final Map<String,Object> memory = new HashMap<>();
        private final ArrayDeque<Commit> outcomes = new ArrayDeque<>();
        private final SharedPreferences prefs = (SharedPreferences) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[]{SharedPreferences.class}, (proxy, method, args) -> switch(method.getName()) {
                    case "contains" -> memory.containsKey((String)args[0]);
                    case "getString" -> (String)memory.getOrDefault((String)args[0], args[1]);
                    case "getAll" -> new HashMap<>(memory);
                    case "edit" -> editor();
                    default -> throw new AssertionError("unexpected preference operation: " + method.getName());
                });

        Preferences() throws IOException {
            if (!Files.exists(profileFile)) return;
            Properties saved = new Properties();
            try (var source = Files.newInputStream(profileFile)) { saved.load(source); }
            for (String name : saved.stringPropertyNames()) {
                String encoded = saved.getProperty(name);
                if (encoded.startsWith("b:")) memory.put(name, Boolean.valueOf(encoded.substring(2)));
                else if (encoded.startsWith("s:")) memory.put(name, encoded.substring(2));
                else throw new AssertionError("unexpected fixture preference type");
            }
        }

        private SharedPreferences.Editor editor() {
            Map<String,Object> added = new HashMap<>();
            Set<String> removed = new HashSet<>();
            return (SharedPreferences.Editor) Proxy.newProxyInstance(getClass().getClassLoader(),
                    new Class<?>[]{SharedPreferences.Editor.class}, (proxy, method, args) -> switch(method.getName()) {
                        case "putString", "putBoolean" -> {
                            String name = (String)args[0];
                            removed.remove(name);
                            added.put(name, args[1]);
                            yield proxy;
                        }
                        case "remove" -> {
                            String name = (String)args[0];
                            added.remove(name);
                            removed.add(name);
                            yield proxy;
                        }
                        case "commit" -> {
                            Commit effect = outcomes.isEmpty() ? Commit.CONFIRMED : outcomes.remove();
                            if (effect == Commit.THROW_UNCHANGED)
                                throw new IllegalStateException("expected unchanged fixture failure");
                            if (effect == Commit.FALSE_UNCHANGED) yield false;
                            removed.forEach(memory::remove);
                            memory.putAll(added);
                            boolean ok = effect == Commit.CONFIRMED;
                            if (ok) {
                                Properties saved = new Properties();
                                memory.forEach((name,value) -> saved.setProperty(name,
                                        (value instanceof Boolean ? "b:" : "s:") + value));
                                write(profileFile, out -> saved.store(out, "disposable restart fixture"));
                            }
                            yield ok;
                        }
                        default -> throw new AssertionError("unexpected editor operation: " + method.getName());
                    });
        }

        Context context() {
            return new ContextWrapper(null) {
                @Override public Context getApplicationContext() { return this; }
                @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                    if (!STORE.equals(name) || mode != Context.MODE_PRIVATE) throw new AssertionError("incorrect namespace");
                    return prefs;
                }
            };
        }
    }

    public static final class KeyCustody extends KeyStoreSpi {
        private static void verify(String alias) {
            if (!STORE.equals(alias)) throw new AssertionError("unexpected alias");
        }
        @Override public KeyStore.Entry engineGetEntry(String alias, KeyStore.ProtectionParameter protection) {
            verify(alias);
            if (!Files.exists(aliasFile)) return null;
            try { return new KeyStore.SecretKeyEntry(new SecretKeySpec(Files.readAllBytes(aliasFile), "AES")); }
            catch(IOException e) { throw new UncheckedIOException(e); }
        }
        @Override public void engineLoad(InputStream input, char[] password) {}
        @Override public void engineStore(OutputStream out, char[] password) { throw new AssertionError("unsupported"); }
        @Override public Key engineGetKey(String alias, char[] password) {
            return engineGetEntry(alias, null) instanceof KeyStore.SecretKeyEntry entry ? entry.getSecretKey() : null;
        }
        @Override public boolean engineContainsAlias(String alias) { verify(alias); return Files.exists(aliasFile); }
        @Override public boolean engineIsKeyEntry(String alias) { return engineContainsAlias(alias); }
        @Override public int engineSize() { return Files.exists(aliasFile) ? 1 : 0; }
        @Override public Enumeration<String> engineAliases() { return Collections.enumeration(engineSize() == 1 ? List.of(STORE) : List.of()); }
        @Override public Certificate[] engineGetCertificateChain(String alias) { return null; }
        @Override public Certificate engineGetCertificate(String alias) { return null; }
        @Override public Date engineGetCreationDate(String alias) { return null; }
        @Override public boolean engineIsCertificateEntry(String alias) { return false; }
        @Override public String engineGetCertificateAlias(Certificate cert) { return null; }
        @Override public void engineDeleteEntry(String alias) throws KeyStoreException {
            verify(alias);
            aliasDeletes++;
            if (scenario.equals("interrupt-before")) Runtime.getRuntime().halt(91);
            if (scenario.equals("key-error")) throw new KeyStoreException("expected injected key error");
            if (scenario.equals("key-noop")) return;
            try { Files.deleteIfExists(aliasFile); }
            catch (IOException e) { throw new KeyStoreException(e); }
            if (scenario.equals("interrupt-after")) Runtime.getRuntime().halt(92);
        }
        @Override public void engineSetKeyEntry(String a, Key key, char[] p, Certificate[] chain) { throw new AssertionError("unsupported"); }
        @Override public void engineSetKeyEntry(String a, byte[] key, Certificate[] chain) { throw new AssertionError("unsupported"); }
        @Override public void engineSetCertificateEntry(String a, Certificate cert) { throw new AssertionError("unsupported"); }
    }

    public static final class FixtureGenerator extends KeyGeneratorSpi {
        private SecureRandom random;
        @Override protected void engineInit(SecureRandom r) { throw new AssertionError("expected alias parameters"); }
        @Override protected void engineInit(int size, SecureRandom r) { throw new AssertionError("expected alias parameters"); }
        @Override protected void engineInit(AlgorithmParameterSpec spec, SecureRandom r) {
            if (!(spec instanceof KeyGenParameterSpec parameters) || !parameters.getKeystoreAlias().equals(STORE))
                throw new AssertionError("unexpected alias creation parameters");
            random = r;
        }
        @Override protected SecretKey engineGenerateKey() {
            if (Files.exists(aliasFile)) throw new AssertionError("test key should not be recreated in place");
            var bytes = new byte[16];
            random.nextBytes(bytes);
            try { write(aliasFile, out -> out.write(bytes)); }
            catch (IOException e) { throw new UncheckedIOException(e); }
            return new SecretKeySpec(bytes, "AES");
        }
    }

    private static boolean rejected(Checked call, String code) throws Exception {
        try { call.run(); }
        catch (Exception e) {
            if (!code.equals(e.getMessage())) throw e;
            return true;
        }
        return false;
    }

    @FunctionalInterface
    private interface Checked { void run() throws Exception; }

    private static boolean unchanged(Preferences prefs, Map<String,Object> previous) throws IOException {
        return prefs.memory.equals(previous) && new Preferences().memory.equals(previous);
    }
    private static boolean ready(TvXrayStore store) {
        var read = store.read();
        return read.state() == TvXrayStore.State.READY && read.value().equals(VALUE);
    }
    private static boolean pending(TvXrayStore store) throws Exception {
        var read = store.read();
        // Also compile with the writer from the first 593 commit, whose Read shape was smaller.
        return read.state() == TvXrayStore.State.DAMAGED && read.value().equals(TvXrayStore.Value.empty())
                && (Boolean) read.getClass().getDeclaredMethod("clearPending").invoke(read);
    }

    private static TvXrayStore.Value rules(boolean on) {
        return new TvXrayStore.Value(DraftInput.singleShare("  " + ONLY_FIXTURE_LINK + "\r\n"), "",
                "  自訂， 自訂　\r\n測試", "\uFEFFPrivate-*， TVBS \r\n tvbs", on, true, false);
    }

    private static void verifyRules(TvXrayStore store, boolean on) {
        var read = store.read();
        var saved = read.value();
        check(read.state() == TvXrayStore.State.READY && saved.equals(rules(on)), "exact raw profile after restart");
        var rules = new ChannelRules(saved.groups(), saved.channels(), saved.builtin());
        for (String area : List.of("ViuTV", "澳视澳门", "台視"))
            check(rules.decide("", area, "", false).selected() == on, "stored regional opt-in");
        check(!rules.decide("", "CCTV-1", "", false).selected(), "no implicit mainland selection");
        check(rules.decide("測試", "", "", false).customGroup(), "stored custom group");
        check(rules.decide("", "", "PRIVATE-7", false).customChannel(), "stored custom alias");
        var overlap = rules.decide("自訂", "TVBS", "", false);
        check(overlap.customChannel() && overlap.customGroup() && overlap.builtIn() == on && overlap.selected(),
                "one choice for overlapping rules");
        check(!rules.decide("自訂", "TVBS", "", true).selected(), "catch-up excluded");
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("scenario and owned scratch directory required");
        String optionalHostProperties = System.getenv("TV_XRAY_WITNESS_HOST_PROPERTIES");
        if (optionalHostProperties != null) System.load(optionalHostProperties);
        scenario = args[0];
        Path owned = Path.of(args[1]).toRealPath();
        profileFile = owned.resolve("fixture-preferences");
        aliasFile = owned.resolve("fixture-alias");
        var provider = new Provider("AndroidKeyStore", "1", "Disposable offline integration fixture only") {};
        provider.put("KeyStore.AndroidKeyStore", KeyCustody.class.getName());
        provider.put("KeyGenerator.AES", FixtureGenerator.class.getName());
        check(Security.addProvider(provider) != -1, "expected new process and sole fake key provider");
        var p = new Preferences();
        var store = new TvXrayStore(p.context());

        switch (scenario) {
            case "seed" -> {
                check(store.read().state() == TvXrayStore.State.ABSENT, "blank before old writer");
                check(p.editor().putString("unrelated", "preserve").commit(), "fixture canary durable");
                store.saveValidated(VALUE);
                check(ready(store) && Files.exists(aliasFile), "historical production writer persisted exact fields");
            }
            case "rules-on" -> {
                check(store.read().state() == TvXrayStore.State.ABSENT, "new fixture");
                store.saveValidated(rules(true));
                verifyRules(store, true);
            }
            case "rules-rollback" -> {
                verifyRules(store, true);
                var previous = Map.copyOf(p.memory);
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(() -> store.saveValidated(rules(false)), "PREFERENCES_RESTORED"), "failed opt-out restored");
                check(unchanged(p, previous), "restored ciphertext and preferences on disk");
                verifyRules(store, true);
            }
            case "rules-retry-unchanged", "rules-retry-throwing" -> {
                verifyRules(store, true);
                var original = Map.copyOf(p.memory);
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY,
                        scenario.endsWith("unchanged") ? Commit.FALSE_UNCHANGED : Commit.THROW_UNCHANGED));
                check(rejected(() -> store.saveValidated(rules(false)), "PREFERENCES_UNCONFIRMED"),
                        "first write and its rollback both failed");
                check(!p.memory.equals(original) && new Preferences().memory.equals(original)
                                && store.read().state() == TvXrayStore.State.DAMAGED,
                        "memory contains the rejected draft, not the confirmed preferences");
                var second = new TvXrayStore(p.context());
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(() -> second.saveValidated(rules(false)), "PREFERENCES_RESTORED"),
                        "second failure got a successful rollback");
                check(unchanged(p, original), "a failed retry must not persist a previously rejected draft");
                verifyRules(second, true);
            }
            case "rules-check-after-retry" -> verifyRules(store, true);
            case "clear-retry-unchanged", "clear-retry-throwing" -> {
                check(ready(store), "seed recovered");
                p.outcomes.addAll(List.of(Commit.CONFIRMED, Commit.FALSE_AFTER_MEMORY,
                        scenario.endsWith("unchanged") ? Commit.FALSE_UNCHANGED : Commit.THROW_UNCHANGED));
                check(rejected(store::clear, "PREFERENCES_UNCONFIRMED"), "marker retirement and rollback failed");
                var original = Map.copyOf(new Preferences().memory);
                check(!p.memory.containsKey(PENDING) && Boolean.TRUE.equals(original.get(PENDING))
                                && !Files.exists(aliasFile), "durable intent outlives in-memory retirement");
                var second = new TvXrayStore(p.context());
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(second::clear, "PREFERENCES_RESTORED"), "failed clear retry rolled back");
                check(unchanged(p, original) && pending(second), "failed retry cannot erase the durable clear intent");
            }
            case "rules-off" -> {
                verifyRules(store, true);
                store.saveValidated(rules(false));
                verifyRules(store, false);
            }
            case "rules-reopen" -> {
                var previous = Map.copyOf(p.memory);
                verifyRules(store, false);
                check(unchanged(p, previous), "read did not rewrite rules");
            }
            case "read-old" -> {
                var data = Map.copyOf(p.memory);
                check(!data.containsKey(PENDING) && ready(store), "older 593 v1 reads without a marker");
                check(unchanged(p, data), "legacy reader does not migrate or rewrite record");
            }
            case "interrupt-before", "interrupt-after" -> {
                check(ready(store), "initial historical profile recovered");
                store.clear();
                throw new AssertionError("expected separate-process halt at alias deletion");
            }
            case "key-error", "key-noop" -> {
                check(ready(store), "initial historical profile recovered");
                check(rejected(store::clear, "KEY_REMOVAL_UNCONFIRMED"), "unconfirmed key deletion must fail");
                check(pending(store) && Files.exists(aliasFile), "same-process clear fences");
            }
            case "check-pending-key", "check-pending-no-key" -> {
                check(Files.exists(aliasFile) == scenario.equals("check-pending-key"), "expected key-custody result");
                var data = Map.copyOf(p.memory);
                check(data.equals(Map.of(PENDING, true, "unrelated", "preserve")), "only durable nonsecret marker and canary remain");
                check(pending(store) && !((Boolean) TvXrayStore.class.getDeclaredMethod("resetVerifiedFingerprint").invoke(store)), "new JVM cannot admit profile or reset only a pin");
                check(rejected(() -> store.saveValidated(VALUE), "CLEAR_PENDING"), "valid explicit save cannot consume incomplete clear");
                check(unchanged(p, data) && aliasDeletes == 0, "read/save did not change files or attempt a key deletion");
            }
            case "first-commit-error" -> {
                var data = Map.copyOf(p.memory);
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(store::clear, "PREFERENCES_RESTORED"), "first failing operation restored");
                check(unchanged(p, data) && ready(store), "original ciphertext/IV and settings survive");
                check(Files.exists(aliasFile) && aliasDeletes == 0, "never try to delete key without confirmed intent");
            }
            case "final-commit-error" -> {
                p.outcomes.addAll(List.of(Commit.CONFIRMED, Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(store::clear, "PREFERENCES_RESTORED"), "failed marker retirement does not report success");
                check(pending(store) && p.memory.get(PENDING).equals(true), "durable rollback restores intent");
                check(!Files.exists(aliasFile) && aliasDeletes == 1, "key absent even if retiring marker failed");
            }
            case "final-rollback-error" -> {
                p.outcomes.addAll(List.of(Commit.CONFIRMED, Commit.FALSE_AFTER_MEMORY, Commit.FALSE_AFTER_MEMORY));
                check(rejected(store::clear, "PREFERENCES_UNCONFIRMED"), "failed final rollback does not report success");
                check(pending(store) && p.memory.get(PENDING).equals(true), "in-memory rollback retains the same fence");
                check(!Files.exists(aliasFile) && aliasDeletes == 1, "key is gone while the durable fence remains");
            }
            case "final-unmodified-rollback-error", "final-throwing-rollback-error" -> {
                p.outcomes.addAll(List.of(Commit.CONFIRMED, Commit.FALSE_AFTER_MEMORY,
                        scenario.equals("final-unmodified-rollback-error")
                                ? Commit.FALSE_UNCHANGED : Commit.THROW_UNCHANGED));
                check(rejected(store::clear, "PREFERENCES_UNCONFIRMED"), "mixed final failure cannot confirm clear");
                check(!p.memory.containsKey(PENDING) && new Preferences().memory.containsKey(PENDING),
                        "fixture models failed retirement in memory and unchanged durable intent");
                var memoryBefore = Map.copyOf(p.memory);
                var diskBefore = Map.copyOf(new Preferences().memory);
                check(pending(store) && pending(new TvXrayStore(p.context())), "same-process stores keep pending recovery state");
                check(!((Boolean) TvXrayStore.class.getDeclaredMethod("resetVerifiedFingerprint").invoke(store)),
                        "fingerprint-only reset cannot complete full clear");
                check(rejected(() -> store.saveValidated(VALUE), "CLEAR_PENDING"), "valid save cannot retire unknown clear intent");
                check(p.memory.equals(memoryBefore) && new Preferences().memory.equals(diskBefore)
                                && !Files.exists(aliasFile),
                        "rejected save changes neither preference view nor generates a key");
            }
            case "damaged-marker" -> {
                check(p.editor().putString(PENDING, "malformed fixture metadata").commit(), "fixture marker seeded");
                check(pending(store) && rejected(() -> store.saveValidated(VALUE), "CLEAR_PENDING"), "malformed marker cannot enable accidental save");
                check(p.memory.containsKey(BODY) && p.memory.containsKey(IV), "rejected save did not alter existing bytes");
                var data = Map.copyOf(p.memory);
                p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED));
                check(rejected(store::clear, "PREFERENCES_RESTORED"), "failed recovering clear restores malformed marker");
                check(unchanged(p, data) && pending(store) && Files.exists(aliasFile) && aliasDeletes == 0,
                        "exact old marker type and ciphertext survive rollback");
            }
            case "retry" -> {
                check(pending(store), "only an explicit retry goes through clear");
                byte[] lingering = Files.exists(aliasFile) ? Files.readAllBytes(aliasFile) : null;
                store.clear();
                check(store.read().state() == TvXrayStore.State.ABSENT && !Files.exists(aliasFile), "clean empty state after verified retry");
                check(p.memory.equals(Map.of("unrelated", "preserve")), "unrelated state survives explicit clear");
                store.saveValidated(VALUE);
                check(ready(store) && Files.exists(aliasFile), "new validated save generates fresh key and restores all settings");
                if (lingering != null) check(!Arrays.equals(lingering, Files.readAllBytes(aliasFile)), "old alias contents were not reused");
            }
            case "observe-baseline" -> {
                check(Files.exists(aliasFile) && !p.memory.containsKey(BODY) && !p.memory.containsKey(IV), "fixture is at real interrupted-clear boundary");
                var lingering = Files.readAllBytes(aliasFile);
                check(store.read().state() == TvXrayStore.State.ABSENT, "old app silently reports ordinary absence after restart");
                store.saveValidated(VALUE);
                check(ready(store) && Arrays.equals(lingering, Files.readAllBytes(aliasFile)), "old app reused key after 'clear' interruption");
            }
            case "healthy-clear" -> {
                check(ready(store), "initial historical profile recovered");
                store.clear();
                check(store.read().state() == TvXrayStore.State.ABSENT && !Files.exists(aliasFile), "healthy clear succeeded");
                check(unchanged(p, Map.of("unrelated", "preserve")), "healthy clear only removed owned values");
            }
            case "blank-clear" -> {
                store.clear();
                check(store.read().state() == TvXrayStore.State.ABSENT && unchanged(p, Map.of()) && aliasDeletes == 0,
                        "empty clean install supports explicit clear without generating a key");
            }
            default -> throw new AssertionError("unknown scenario");
        }
        System.out.println("PASS " + scenario + " assertions=" + checks);
    }
}
