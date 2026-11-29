/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.stream.Stream;

/** File-backed static tests, not a native MPV oracle or Android integration. */
public final class MpvConfigFileInspectorTest {
    private static int count;

    private static void check(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
        count++;
    }

    private static void write(Path file, String text) throws IOException {
        Files.write(file, text.getBytes(StandardCharsets.UTF_8));
    }

    private static Set<String> names(String... values) {
        return new LinkedHashSet<>(Arrays.asList(values));
    }

    private static void equalDirectory(File actual, Path expected, String label) throws IOException {
        check(expected.toFile().getCanonicalFile().equals(actual), label);
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("mpv-config-inspector-");
        try {
            exercise(root);
        } finally {
            try (Stream<Path> paths = Files.walk(root)) {
                for (Path p : (Iterable<Path>) paths.sorted(Comparator.reverseOrder())::iterator) Files.delete(p);
            }
        }
        System.out.println("PASS_MPV_CONFIG_FILE_INSPECTOR_JVM " + count + " STATIC_ONLY_NOT_NATIVE_OR_HOST_COMPILE");
    }

    private static void exercise(Path root) throws Exception {
        Path config = Files.createDirectory(root.resolve("config & \u4e2d\u6587"));
        Path cwd = Files.createDirectory(root.resolve("cwd"));
        Path home = Files.createDirectory(root.resolve("home"));
        Path main = config.resolve("mpv.conf");
        MpvConfigFileInspector inspector = new MpvConfigFileInspector(config.toFile(), cwd.toFile(), home.toFile());
        MpvConfigFileInspector.Inspection missing = inspector.inspectFile();
        check(missing.optionNames.isEmpty() && missing.subtitleFontsDirectory == null && !missing.unresolvedReferences, "missing root");
        write(main, "\ufeff# comment\r\nsub-fonts-dir='~~/fonts # \u4e2d\u6587'\r\nno-pause\nconfig-ignore-options=sub-fonts-dir\n");
        equalDirectory(inspector.readSubtitleFontsDirectory(), config.resolve("fonts # \u4e2d\u6587"), "explicit font path");
        check(inspector.inspectFile().optionNames.equals(names("sub-fonts-dir", "no-pause", "config-ignore-options")), "conflict mentions retained");
        byte[] saved = Files.readAllBytes(main);
        check(inspector.getEffectiveOptionNames("--cache=yes\n[unused]\nsub-font-size=24\n").equals(names("cache")), "unsaved active options only");
        check(Arrays.equals(saved, Files.readAllBytes(main)), "inspection does not write config");
        MpvConfigFileInspector.Inspection profiles = inspector.inspect("profile=blank,a,b\\,c\n"
                + "[blank]\n[a]\nsub-fonts-dir=~~/one\ncache=yes\n[a]\nsub-fonts-dir=~~home/two\n"
                + "[b,c]\nno-pause\n[]\nvolume=5\n[unused]\nspeed=2\n");
        check(!profiles.unresolvedReferences && profiles.optionNames.equals(names("sub-fonts-dir", "cache", "no-pause", "volume")), "empty and repeated profiles, escaped comma and default");
        equalDirectory(profiles.subtitleFontsDirectory, config.resolve("two"), "explicit profile order");
        check(MpvConfigSyntax.parse("[empty]\n[]\n[other]\n").profiles.equals(names("default", "empty", "other")), "declaration inventory");
        check(!inspector.inspect("profile=blank\n[blank]\n").unresolvedReferences, "empty profile actually resolves");
        write(config.resolve("extra.conf"), "sub-fonts-dir=~~/included\ninclude=~~/nested.conf\n[late]\ncontrast=5\n");
        write(config.resolve("nested.conf"), "sub-fonts-dir=~~/nested\nbrightness=1\n");
        MpvConfigFileInspector.Inspection included = inspector.inspect("include=~~/extra.conf\nprofile=late\nsub-fonts-dir=~~/root\n");
        check(!included.unresolvedReferences && included.optionNames.equals(names("contrast", "sub-fonts-dir", "brightness")), "include defines profile before explicit use");
        equalDirectory(included.subtitleFontsDirectory, config.resolve("nested"), "included default appended after root default");
        write(cwd.resolve("relative.conf"), "sub-fonts-dir=relative-fonts\nvolume=10\n");
        write(config.resolve("relative.conf"), "speed=9\n");
        MpvConfigFileInspector.Inspection relative = inspector.inspect("include=relative.conf\n");
        check(relative.optionNames.equals(names("sub-fonts-dir", "volume")), "plain relative path uses process cwd");
        equalDirectory(relative.subtitleFontsDirectory, cwd.resolve("relative-fonts"), "relative font path");
        write(home.resolve("home.conf"), "sub-fonts-dir=~/my-fonts\n");
        equalDirectory(inspector.inspect("include=~/home.conf\n").subtitleFontsDirectory, home.resolve("my-fonts"), "home expansion");
        equalDirectory(inspector.inspect("include=~~/missing.conf|extra.conf\n").subtitleFontsDirectory, config.resolve("nested"), "config search fallback");
        equalDirectory(inspector.inspect("sub-fonts-dir='" + root.resolve("absolute fonts") + "'\n").subtitleFontsDirectory, root.resolve("absolute fonts"), "absolute path");
        check(inspector.inspect("sub-fonts-dir=~~/one\nsub-fonts-dir=\n").subtitleFontsDirectory == null, "explicit empty clears directory");
        MpvConfigFileInspector.Inspection unknown = inspector.inspect("profile=absent,known\nvolume=7\n[known]\nbrightness=8\n");
        check(unknown.unresolvedReferences && unknown.optionNames.equals(names("volume")), "missing profile stops list, not subsequent options");
        MpvConfigFileInspector.Inspection dynamic = inspector.inspect("sub-fonts-dir=~~/static\n[auto]\nprofile-cond=width > 1000\nsub-fonts-dir=~~/dynamic\nspeed=2\n");
        check(dynamic.hasConditionalProfiles && !dynamic.unresolvedReferences && dynamic.optionNames.equals(names("sub-fonts-dir")), "conditional not evaluated");
        equalDirectory(dynamic.subtitleFontsDirectory, config.resolve("static"), "static directory distinct from dynamic");
        MpvConfigFileInspector.Inspection explicit = inspector.inspect("profile=auto\n[auto]\nprofile-cond=width > 1000\nspeed=2\n");
        check(explicit.hasConditionalProfiles && explicit.optionNames.equals(names("speed")), "explicit conditional profile still applies");
        check(!inspector.inspect("[auto]\nprofile-cond=width > 1000\n[auto]\nprofile-cond=\n").hasConditionalProfiles, "condition cleared by later definition");
        MpvConfigFileInspector.Inspection profileCycle = inspector.inspect("profile=a\n[a]\nprofile=b\ncache=yes\n[b]\nprofile=a\nno-pause\n");
        check(profileCycle.unresolvedReferences && profileCycle.optionNames.equals(names("no-pause", "cache")), "profile cycle bounded");
        write(config.resolve("cycle.conf"), "include=~~/cycle.conf\ncache=yes\n");
        MpvConfigFileInspector.Inspection includeCycle = inspector.inspect("include=~~/cycle.conf\nsub-fonts-dir=~~/root\n");
        check(includeCycle.unresolvedReferences && includeCycle.optionNames.equals(names("sub-fonts-dir", "cache")) && includeCycle.subtitleFontsDirectory == null, "include cycle and uncertain font result");
        check(inspector.inspect("include=~~/absent.conf\n").unresolvedReferences, "missing include");
        check(inspector.inspect("include=https://example.invalid/never-requested\n").unresolvedReferences, "remote include refused");
        check(inspector.inspect("include=~~cache/foo.conf\n").unresolvedReferences, "unresolved native platform path");
        check(new MpvConfigFileInspector(config.toFile(), cwd.toFile(), null).inspect("sub-fonts-dir=~/fonts\n").unresolvedReferences, "unknown home");
        Files.write(config.resolve("bad.conf"), new byte[]{(byte) 0xc3, 0x28});
        check(inspector.inspect("include=~~/bad.conf\n").unresolvedReferences, "invalid UTF-8");
        check(inspector.inspect("broken='\nvolume=5\n").unresolvedReferences, "syntax error visible");
        check(inspector.inspect("sub-fonts-dir=\ud800\n").unresolvedReferences, "invalid UTF-16");
        Files.write(config.resolve("large.conf"), new byte[MpvConfigFileInspector.MAX_FILE_BYTES + 1]);
        check(inspector.inspect("include=~~/large.conf\n").unresolvedReferences, "per-file byte bound");
        StringBuilder large = new StringBuilder();
        for (int i = 0; i < MpvConfigFileInspector.MAX_FILES + 2; i++) large.append("include=~~/relative.conf\n");
        check(inspector.inspect(large).unresolvedReferences, "include count bound");
        StringBuilder deep = new StringBuilder("profile=p0\n");
        for (int i = 0; i < 30; i++) deep.append("[p").append(i).append("]\nprofile=p").append(i + 1).append('\n');
        check(inspector.inspect(deep).unresolvedReferences, "profile depth bound");
        try {
            profiles.optionNames.clear();
            throw new AssertionError("mutable snapshot");
        } catch (UnsupportedOperationException expected) { count++; }
        write(main, "volume=12\n");
        check(inspector.readSubtitleFontsDirectory() == null && inspector.inspectFile().optionNames.equals(names("volume")), "fresh read, no stale directory");
        Files.delete(main);
        check(inspector.inspectFile().optionNames.isEmpty(), "missing after previous load");
    }
}
