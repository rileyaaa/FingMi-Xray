/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/**
 * Read-only inspection of the local mpv.conf used by the TV font picker and
 * configuration-conflict UI. This is NOT a replacement for mpv's option
 * registry, native initialization, runtime properties or Lua auto profiles.
 *
 * Static reachability follows the fixed mpv default/profile/include order.
 * Names are configuration mentions, including options intentionally ignored
 * by the app: the UI needs those names to explain its setting precedence.
 * No option is applied to a player, and no remote include is fetched.
 */
public final class MpvConfigFileInspector {
    static final int MAX_FILE_BYTES = 1024 * 1024;
    static final int MAX_TOTAL_BYTES = 4 * MAX_FILE_BYTES;
    static final int MAX_FILES = 64;
    static final int MAX_INCLUDE_DEPTH = 8;
    static final int MAX_PROFILE_DEPTH = 20;
    static final int MAX_OPERATIONS = 50000;
    final File configDirectory;
    final File workingDirectory;
    final File homeDirectory;

    public MpvConfigFileInspector(File configDirectory) {
        this(configDirectory, new File("."), environmentHome());
    }

    // Explicit process paths for deterministic tests. Plain relative paths
    // are relative to the process working directory, not the include's parent.
    MpvConfigFileInspector(File configDirectory, File workingDirectory, File homeDirectory) {
        this.configDirectory = Objects.requireNonNull(configDirectory).getAbsoluteFile();
        this.workingDirectory = Objects.requireNonNull(workingDirectory).getAbsoluteFile();
        this.homeDirectory = homeDirectory == null ? null : homeDirectory.getAbsoluteFile();
    }

    private static File environmentHome() {
        String home = System.getenv("HOME");
        if (home == null || home.isEmpty()) home = System.getenv("USERPROFILE");
        return home == null || home.isEmpty() ? null : new File(home);
    }

    /** Lexically valid names reachable in the static configuration only. */
    public Set<String> getEffectiveOptionNames(CharSequence content) {
        return inspect(content).optionNames;
    }

    /** Explicit static subtitle directory, or null (the TV also scans its default fonts directory). */
    public File readSubtitleFontsDirectory() {
        return inspectFile().subtitleFontsDirectory;
    }

    public Inspection inspect(CharSequence content) {
        Objects.requireNonNull(content, "content");
        Traversal traversal = new Traversal(this);
        try {
            File root = new File(configDirectory, "mpv.conf").getCanonicalFile();
            Set<File> ancestry = Collections.singleton(root);
            if (content.length() > MAX_FILE_BYTES) traversal.unresolved = true;
            else traversal.addText(content.toString(), ancestry);
            traversal.apply("default");
        } catch (IOException | SecurityException e) {
            traversal.unresolved = true;
        }
        return traversal.finish();
    }

    public Inspection inspectFile() {
        Traversal traversal = new Traversal(this);
        try {
            File root = new File(configDirectory, "mpv.conf").getCanonicalFile();
            if (root.exists()) traversal.load(root, Collections.singleton(root));
            traversal.apply("default");
        } catch (IOException | SecurityException e) {
            traversal.unresolved = true;
        }
        return traversal.finish();
    }

    /**
     * No native validation is implied, even if traversal completed. Dynamic
     * profiles and unresolved references are separately visible to callers.
     */
    public static final class Inspection {
        public final Set<String> optionNames;
        public final File subtitleFontsDirectory;
        public final boolean unresolvedReferences;
        public final boolean hasConditionalProfiles;

        Inspection(Set<String> names, File directory, boolean unresolved, boolean conditional) {
            optionNames = Collections.unmodifiableSet(new LinkedHashSet<>(names));
            subtitleFontsDirectory = directory;
            unresolvedReferences = unresolved;
            hasConditionalProfiles = conditional;
        }
    }

    static final class Located {
        final MpvConfigSyntax.Entry entry;
        final Set<File> ancestry;
        Located(MpvConfigSyntax.Entry entry, Set<File> ancestry) {
            this.entry = entry;
            this.ancestry = ancestry;
        }
    }

    static final class Profile {
        final List<Located> options = new ArrayList<>();
        boolean conditional;
    }

    static final class Traversal {
        final MpvConfigFileInspector owner;
        final Map<String, Profile> profiles = new LinkedHashMap<>();
        final Set<String> stack = new LinkedHashSet<>();
        final Set<String> names = new LinkedHashSet<>();
        int files;
        int bytes;
        int operations;
        int storedOptions;
        boolean unresolved;
        File fontDirectory;

        Traversal(MpvConfigFileInspector owner) {
            this.owner = owner;
            profiles.put("default", new Profile());
        }

        void addText(String text, Set<File> ancestry) {
            // Account UTF-8 bytes, not just Java characters. The lexical stage
            // also rejects malformed UTF-16 instead of replacing it silently.
            if (text.length() > MAX_FILE_BYTES) { unresolved = true; return; }
            int length = text.getBytes(StandardCharsets.UTF_8).length;
            if (length > MAX_FILE_BYTES || length > MAX_TOTAL_BYTES - bytes || files >= MAX_FILES) {
                unresolved = true;
                return;
            }
            bytes += length;
            files++;
            try {
                MpvConfigSyntax.Result result = MpvConfigSyntax.parse(text);
                if (!result.invalidLines.isEmpty()) unresolved = true;
                for (String name : result.profiles) profiles.computeIfAbsent(name, ignored -> new Profile());
                for (MpvConfigSyntax.Entry entry : result.entries) {
                    if (++storedOptions > MAX_OPERATIONS) { unresolved = true; break; }
                    Profile profile = profiles.get(entry.profile);
                    if (entry.name.equals("profile-cond")) profile.conditional = !entry.value.trim().isEmpty();
                    else if (!entry.name.equals("profile-desc") && !entry.name.equals("profile-restore"))
                        profile.options.add(new Located(entry, ancestry));
                }
            } catch (IllegalArgumentException e) {
                unresolved = true;
            }
        }

        void load(File file, Set<File> ancestry) {
            try {
                int limit = Math.min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - bytes);
                if (files >= MAX_FILES || limit < 0 || !file.isFile() || file.length() > limit) {
                    unresolved = true;
                    return;
                }
                try (FileInputStream input = new FileInputStream(file);
                     ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                    byte[] buffer = new byte[8192];
                    int n;
                    while ((n = input.read(buffer)) != -1) {
                        if (n > limit - output.size()) { unresolved = true; return; }
                        output.write(buffer, 0, n);
                    }
                    String text = StandardCharsets.UTF_8.newDecoder()
                            .decode(ByteBuffer.wrap(output.toByteArray())).toString();
                    addText(text, ancestry);
                }
            } catch (IOException | SecurityException e) {
                unresolved = true;
            }
        }

        boolean apply(String name) {
            Profile profile = profiles.get(name);
            if (profile == null || stack.contains(name) || stack.size() > MAX_PROFILE_DEPTH) {
                unresolved = true;
                return false;
            }
            stack.add(name);
            try {
                // mpv parses all declarations before applying default, and an
                // include appends its own default entries to that same list.
                // Index iteration is deliberate: later appended entries run.
                for (int i = 0; i < profile.options.size(); i++) {
                    if (++operations > MAX_OPERATIONS) { unresolved = true; break; }
                    Located located = profile.options.get(i);
                    MpvConfigSyntax.Entry e = located.entry;
                    if (e.name.equals("include")) {
                        include(e.value, located.ancestry);
                    } else if (e.name.equals("profile") || e.name.equals("profile-set") || e.name.equals("profile-add") || e.name.equals("profile-pre")) {
                        for (String next : splitProfiles(e.value)) if (!apply(next)) break;
                    } else if (e.name.equals("profile-append")) {
                        apply(e.value);
                    } else if (e.name.startsWith("profile-")) {
                        // Special list mutation actions need native evaluation.
                        unresolved = true;
                    } else {
                        names.add(e.name);
                        if (e.name.equals("sub-fonts-dir")) {
                            fontDirectory = e.value.isEmpty() ? null : resolve(e.value);
                            if (!e.value.isEmpty() && fontDirectory == null) unresolved = true;
                        }
                    }
                }
                return true;
            } finally {
                stack.remove(name);
            }
        }

        void include(String value, Set<File> ancestry) {
            File file = resolve(value);
            if (file == null || ancestry.contains(file) || ancestry.size() > MAX_INCLUDE_DEPTH) {
                unresolved = true;
                return;
            }
            Set<File> next = new LinkedHashSet<>(ancestry);
            next.add(file);
            load(file, Collections.unmodifiableSet(next));
        }

        File resolve(String value) {
            try {
                if (value.isEmpty() || value.indexOf('\0') >= 0 || value.matches("^[A-Za-z][A-Za-z0-9+.-]*:.*")) return null;
                File result;
                if (value.startsWith("~~/")) {
                    // mp_find_config_file tries pipe-separated names in the
                    // forced config directory before the literal home fallback.
                    String tail = value.substring(3);
                    result = child(owner.configDirectory, tail);
                    for (String part : tail.split("\\|", -1)) {
                        if (part.isEmpty()) continue;
                        File candidate = child(owner.configDirectory, part);
                        if (candidate.exists()) { result = candidate; break; }
                    }
                } else if (value.startsWith("~~home/")) result = child(owner.configDirectory, value.substring(7));
                else if (value.startsWith("~/")) {
                    if (owner.homeDirectory == null) return null;
                    result = child(owner.homeDirectory, value.substring(2));
                } else if (value.startsWith("~")) return null;
                else result = child(owner.workingDirectory, value);
                return result.getCanonicalFile();
            } catch (IOException | SecurityException e) {
                return null;
            }
        }

        Inspection finish() {
            boolean conditional = false;
            for (Profile profile : profiles.values()) conditional |= profile.conditional;
            // Do not offer a possibly stale explicit font directory when a
            // static include/profile was missing or traversal was bounded out.
            return new Inspection(names, unresolved ? null : fontDirectory, unresolved, conditional);
        }
    }

    static File child(File directory, String value) {
        File file = new File(value);
        return file.isAbsolute() ? file : new File(directory, value);
    }

    static List<String> splitProfiles(String value) {
        List<String> result = new ArrayList<>();
        StringBuilder part = new StringBuilder();
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '\\' && i + 1 < value.length() && value.charAt(i + 1) == ',') {
                part.append(',');
                i++;
            } else if (c == ',') {
                result.add(part.toString());
                part.setLength(0);
            } else part.append(c);
        }
        result.add(part.toString());
        return result;
    }
}
