// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.ui.danmaku.parser;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONException;

/** Bounded, inert comment parsing. No scripts, URI fetches or credentials. */
final class ParserUtil {
    static final int MAX_BYTES = 8 * 1024 * 1024;
    static void checkCancelled() throws IOException {
        if (Thread.currentThread().isInterrupted()) throw new IOException("Comment source retired");
    }
    static byte[] readBytes(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] bytes = new byte[8192];
        for (;;) {
            checkCancelled();
            int n = in.read(bytes);
            if (n == -1) return out.toByteArray();
            if (n <= 0 || n > MAX_BYTES - out.size()) throw new IOException("Comment size/read limit");
            out.write(bytes, 0, n);
        }
    }
    static String utf8(byte[] bytes) throws IOException {
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
    }
    static String readToString(InputStream in) throws IOException {
        String text = utf8(readBytes(in));
        if (text.startsWith("\ufeff")) text = text.substring(1);
        checkJsonDepth(text);
        return text;
    }
    static void checkJsonDepth(String text) throws IOException {
        int depth = 0; boolean quoted = false, escaped = false;
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (quoted) {
                if (escaped) escaped = false;
                else if (c == '\\') escaped = true;
                else if (c == '"') quoted = false;
            } else if (c == '"') quoted = true;
            else if ((c == '[' || c == '{') && ++depth > 64) throw new IOException("Comment nesting limit");
            else if (c == ']' || c == '}') depth--;
        }
    }
    static String readSniffHeader(InputStream in, int limit) throws IOException {
        if (limit < 0 || limit > 65536) throw new IOException("Invalid sniff bound");
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (int i = 0; i < limit; i++) {
            checkCancelled();
            int value = in.read(); if (value < 0) break; out.write(value);
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8).replaceFirst("^\ufeff", "");
    }
    static void checkEmbeddedJson(String text) {
        if (text.length() > 65536) throw new IllegalArgumentException("Comment style size limit");
        try { checkJsonDepth(text); } catch (IOException error) { throw new IllegalArgumentException(error); }
    }
    static long milliseconds(double value) {
        if (!Double.isFinite(value) || value < 0 || value > Long.MAX_VALUE / 1000)
            throw new IllegalArgumentException("Invalid comment time");
        return Math.round(value);
    }
    static int parseHexColor(String hex, int fallback) {
        if (hex == null) return fallback;
        String value = hex.trim();
        if (value.startsWith("#")) value = value.substring(1);
        if (!value.matches("[0-9A-Fa-f]{6}")) return fallback;
        return 0xff000000 | Integer.parseInt(value, 16);
    }
    static int[] parseGradientHexColors(JSONArray a) {
        if (a == null || a.length() < 2 || a.length() > 8) return null;
        int[] colors = new int[a.length()];int size = 0;
        for (int i = 0; i < a.length(); i++) {
            int color = parseHexColor(a.optString(i, ""), 0);
            if (color != 0) colors[size++] = color;
        }
        return size < 2 ? null : Arrays.copyOf(colors, size);
    }
    static int[] parseGradientDecimalColors(JSONArray a) {
        if (a == null || a.length() < 2 || a.length() > 8) return null;
        int[] colors = new int[a.length()];int size = 0;
        for (int i = 0; i < a.length(); i++) try {
            double value = a.getDouble(i);
            if (Double.isFinite(value) && value >= 0 && value <= 0xffffff)
                colors[size++] = 0xff000000 | (int)Math.round(value);
        } catch (JSONException ignored) {}
        return size < 2 ? null : Arrays.copyOf(colors, size);
    }
}
