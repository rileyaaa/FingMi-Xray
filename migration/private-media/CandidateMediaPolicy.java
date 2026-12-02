package com.fongmi.android.tv.player.media;

import com.google.gson.Strictness;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/** Explicit caller-supplied temporary ClearKey JWK only. No discovery or extraction. */
final class CandidateMediaPolicy {
    static byte[] localJwk(String input) {
        if (input == null || input.length() > 32768 || !input.trim().startsWith("{")) return null;
        try (JsonReader reader = new JsonReader(new StringReader(input))) {
            reader.setStrictness(Strictness.STRICT);
            Set<String> root = new HashSet<>(), ids = new HashSet<>();
            StringBuilder output = new StringBuilder("{\"keys\":[");
            reader.beginObject();
            while (reader.hasNext()) {
                String name = reader.nextName();
                if (!root.add(name)) return null;
                if (name.equals("type")) {
                    if (!"temporary".equals(string(reader))) return null;
                } else if (name.equals("keys")) {
                    reader.beginArray();
                    while (reader.hasNext()) {
                        if (ids.size() >= 128) return null;
                        String kid = null, key = null, kty = null;
                        Set<String> fields = new HashSet<>();
                        reader.beginObject();
                        while (reader.hasNext()) {
                            String field = reader.nextName();
                            if (!fields.add(field)) return null;
                            String value = string(reader);
                            switch (field) {
                                case "kid" -> kid = value;
                                case "k" -> key = value;
                                case "kty" -> kty = value;
                                default -> { return null; }
                            }
                        }
                        reader.endObject();
                        if (!"oct".equals(kty) || !key128(kid) || !key128(key)) return null;
                        if (!ids.add(kid)) return null;
                        if (ids.size() > 1) output.append(',');
                        output.append("{\"kty\":\"oct\",\"kid\":\"").append(kid)
                              .append("\",\"k\":\"").append(key).append("\"}");
                    }
                    reader.endArray();
                } else return null;
            }
            reader.endObject();
            if (!root.contains("keys") || ids.isEmpty() || reader.peek() != JsonToken.END_DOCUMENT) return null;
            return output.append("],\"type\":\"temporary\"}").toString().getBytes(StandardCharsets.UTF_8);
        } catch (Exception e) {
            // Never include key material or parser input in exceptions or logs.
            return null;
        }
    }
    private static String string(JsonReader reader) throws java.io.IOException {
        if (reader.peek() != JsonToken.STRING) throw new IllegalArgumentException("Invalid JWK");
        return reader.nextString();
    }
    private static boolean key128(String s) {
        if (s == null || !s.matches("[A-Za-z0-9_-]{22}")) return false;
        byte[] bytes = Base64.getUrlDecoder().decode(s);
        return bytes.length == 16 && Base64.getUrlEncoder().withoutPadding().encodeToString(bytes).equals(s);
    }
    static boolean explicitCmg(String scheme, String mime, Set<String> queryNames, String fragment) {
        String s = lower(scheme), m = lower(mime), f = lower(fragment);
        return s.equals("cmg") || s.equals("cmg+hls") || m.equals("application/cmg")
            || m.equals("application/x-cmg") || m.equals("video/cmg") || m.equals("video/x-cmg")
            || m.equals("application/vnd.cmg") || queryNames.stream().anyMatch(n -> lower(n).equals("cmg"))
            || f.equals("cmg") || f.startsWith("cmg=");
    }
    static boolean explicitDiscMenu(String scheme, String mime, Set<String> queryNames, String fragment) {
        String s = lower(scheme), m = lower(mime), f = lower(fragment);
        return Set.of("bd","bdj","bdnav","bluray","dvd","dvdnav","disc-menu").contains(s)
            || Set.of("application/x-bdj","application/x-bluray-menu","application/x-disc-menu").contains(m)
            || queryNames.stream().anyMatch(n -> Set.of("bdj","disc-menu","disc_menu","menu").contains(lower(n)))
            || Set.of("bdj","disc-menu","disc_menu","menu").contains(f)
            || f.startsWith("bdj=") || f.startsWith("disc-menu=") || f.startsWith("menu=");
    }
    private static String lower(String s) { return s == null ? "" : s.trim().toLowerCase(Locale.ROOT); }
}
