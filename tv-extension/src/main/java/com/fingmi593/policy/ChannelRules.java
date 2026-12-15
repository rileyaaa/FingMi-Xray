package com.fingmi593.policy;

import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;

/** Compiled, immutable selection policy; custom values stay outside this object's storage. */
public final class ChannelRules {
    static final int CUSTOM_LIMIT = 4096;
    private static final int BY_GROUP = 1, BY_STATION = 2, BY_CATALOG = 4;
    private final Set<String> groups, stations;
    private final boolean useCatalog;

    public ChannelRules(String groups, String stations, boolean useCatalog) {
        this.groups = patterns(groups);
        this.stations = patterns(stations);
        this.useCatalog = useCatalog;
    }

    public record Decision(boolean customGroup, boolean customChannel, boolean builtIn) {
        public boolean selected() { return customGroup || customChannel || builtIn; }
    }

    /** Decision reasons are data, not a log of private playback origins or rule text. */
    public Decision decide(String group, String name, String display, boolean catchUp) {
        if (catchUp) return new Decision(false, false, false);
        String n = key(name), d = key(display);
        int result = (match(groups, key(group)) ? BY_GROUP : 0)
                | (match(stations, n) || match(stations, d) ? BY_STATION : 0)
                | (useCatalog && (BuiltInStations.includes(n) || BuiltInStations.includes(d)) ? BY_CATALOG : 0);
        return new Decision((result & BY_GROUP) != 0, (result & BY_STATION) != 0, (result & BY_CATALOG) != 0);
    }

    static String key(String text) {
        if (text == null) return "";
        // TXT may retain a file signature in its first group or station name.
        // Normalize only the comparison key, never the persisted channel or rule.
        int first = text.startsWith("\uFEFF") ? 1 : 0, last = text.length();
        while (first < last && pad(text.charAt(first))) first++;
        while (last > first && pad(text.charAt(last - 1))) last--;
        return text.substring(first, last).toLowerCase(Locale.ROOT);
    }

    private static boolean pad(char c) {
        return Character.isWhitespace(c) || Character.isSpaceChar(c);
    }

    static boolean hasPatterns(String value) { return !patterns(value).isEmpty(); }

    private static Set<String> patterns(String raw) {
        if (raw == null || raw.isEmpty()) return Collections.emptySet();
        if (raw.length() > CUSTOM_LIMIT) throw new IllegalArgumentException("RULE_SIZE");
        Set<String> unique = new LinkedHashSet<>();
        for (String token : raw.split("[,，\\r\\n]")) {
            String k = key(token);
            if (!k.isEmpty()) unique.add(k);
        }
        return Collections.unmodifiableSet(unique);
    }

    private static boolean match(Set<String> rules, String value) {
        if (value.isEmpty()) return false;
        for (String rule : rules) if (wildcard(rule, value)) return true;
        return false;
    }

    // Only '*' is special. No regular-expression compilation is done on user input.
    private static boolean wildcard(String p, String v) {
        int i = 0, j = 0, star = -1, used = -1;
        while (j < v.length()) {
            if (i < p.length() && p.charAt(i) == '*') { star = i++; used = j; }
            else if (i < p.length() && p.charAt(i) == v.charAt(j)) { i++; j++; }
            else if (star >= 0) { i = star + 1; j = ++used; }
            else return false;
        }
        while (i < p.length() && p.charAt(i) == '*') i++;
        return i == p.length();
    }
}
