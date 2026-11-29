/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer;

import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * Source-backed lexical stage for the missing config inspector. Not an MPV
 * option registry, profile evaluator, include loader, or native runtime.
 * Behavior reference: FongMi/mpv f964d1495355d5c6626df3de1d3eeb90ddee2aba,
 * options/parse_configfile.c fef03c96b02efb6986575a769c58d84f767dc0ab.
 */
final class MpvConfigSyntax {
    private MpvConfigSyntax() {}

    static final class Entry {
        final int line;
        final String profile;
        final String name;
        final String value;

        Entry(int line, String profile, String name, String value) {
            this.line = line;
            this.profile = profile;
            this.name = name;
            this.value = value;
        }
    }

    static final class Result {
        final List<Entry> entries;
        final List<Integer> invalidLines;
        final Set<String> profiles;

        Result(List<Entry> entries, List<Integer> invalidLines, Set<String> profiles) {
            this.entries = Collections.unmodifiableList(new ArrayList<>(entries));
            this.invalidLines = Collections.unmodifiableList(new ArrayList<>(invalidLines));
            this.profiles = Collections.unmodifiableSet(new LinkedHashSet<>(profiles));
        }
    }

    static Result parse(CharSequence content) {
        if (content == null) throw new NullPointerException("content");
        List<Entry> entries = new ArrayList<>();
        List<Integer> invalid = new ArrayList<>();
        byte[] input = utf8(content);
        int start = input.length >= 3 && (input[0] & 255) == 0xef
                && (input[1] & 255) == 0xbb && (input[2] & 255) == 0xbf ? 3 : 0;
        int line = 0;
        String profile = "default";
        Set<String> profiles = new LinkedHashSet<>();
        profiles.add(profile);
        while (start < input.length) {
            line++;
            int end = start;
            while (end < input.length && input[end] != '\n') end++;
            int limit = end;
            while (limit > start && input[limit - 1] == '\r') limit--;
            int p = skip(input, start, limit);
            start = end < input.length ? end + 1 : end;
            if (p == limit || input[p] == '#') continue;
            try {
                if (input[p] == '[') {
                    int close = find(input, p + 1, limit, (byte) ']');
                    if (close == limit || !finished(input, close + 1, limit)) throw malformed();
                    profile = decode(input, p + 1, close);
                    if (profile.isEmpty()) profile = "default";
                    profiles.add(profile);
                    continue;
                }
                if (p + 1 < limit && input[p] == '-' && input[p + 1] == '-') p += 2;
                int nameStart = p;
                while (p < limit && optionByte(input[p])) p++;
                if (nameStart == p) throw malformed();
                String name = decode(input, nameStart, p);
                p = skip(input, p, limit);
                String value = "";
                if (p < limit && input[p] == '=') {
                    p = skip(input, p + 1, limit);
                    if (p < limit && (input[p] == '\'' || input[p] == '"')) {
                        int close = find(input, p + 1, limit, input[p]);
                        if (close == limit) throw malformed();
                        value = decode(input, p + 1, close);
                        p = close + 1;
                    } else if (p < limit && input[p] == '%') {
                        p++;
                        if (p < limit && input[p] == '+') p++;
                        int digits = p;
                        int count = 0;
                        while (p < limit && input[p] >= '0' && input[p] <= '9') {
                            int digit = input[p++] - '0';
                            if (count > (Integer.MAX_VALUE - digit) / 10) throw malformed();
                            count = count * 10 + digit;
                        }
                        if (digits == p || p == limit || input[p++] != '%' || count > limit - p) throw malformed();
                        value = decode(input, p, p + count);
                        p += count;
                    } else {
                        int close = find(input, p, limit, (byte) '#');
                        while (close > p && space(input[close - 1])) close--;
                        value = decode(input, p, close);
                        p = limit;
                    }
                }
                if (!finished(input, p, limit)) throw malformed();
                entries.add(new Entry(line, profile, name, value));
            } catch (IllegalArgumentException e) {
                invalid.add(line);
                // Fixed native parser stops after the seventeenth error.
                // This is a lexical error count, not native option validation.
                if (invalid.size() > 16) break;
            }
        }
        return new Result(entries, invalid, profiles);
    }

    private static boolean optionByte(byte b) {
        return b >= 'a' && b <= 'z' || b >= 'A' && b <= 'Z' || b >= '0' && b <= '9' || b == '_' || b == '-';
    }

    private static boolean space(byte b) {
        return b == ' ' || b == '\t' || b == '\r' || b == '\n' || b == '\f' || b == 11;
    }

    private static int skip(byte[] bytes, int p, int end) {
        while (p < end && space(bytes[p])) p++;
        return p;
    }

    private static int find(byte[] bytes, int p, int end, byte value) {
        while (p < end && bytes[p] != value) p++;
        return p;
    }

    private static boolean finished(byte[] bytes, int p, int end) {
        p = skip(bytes, p, end);
        return p == end || bytes[p] == '#';
    }

    private static IllegalArgumentException malformed() {
        return new IllegalArgumentException("invalid mpv config syntax");
    }

    private static byte[] utf8(CharSequence text) {
        try {
            ByteBuffer bytes = StandardCharsets.UTF_8.newEncoder().encode(CharBuffer.wrap(text));
            byte[] result = new byte[bytes.remaining()];
            bytes.get(result);
            return result;
        } catch (CharacterCodingException e) {
            throw malformed();
        }
    }

    private static String decode(byte[] data, int from, int to) {
        try {
            return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(data, from, to - from)).toString();
        } catch (CharacterCodingException e) {
            throw malformed();
        }
    }
}
