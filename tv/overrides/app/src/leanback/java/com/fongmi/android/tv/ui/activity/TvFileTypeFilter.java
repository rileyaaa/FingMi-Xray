// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.activity;

import android.content.Intent;
import android.webkit.MimeTypeMap;

import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/** The existing TV document selector honors its caller's requested file types. */
final class TvFileTypeFilter {

    private static final String BINARY = "application/octet-stream";
    private static final Pattern COMPONENT = Pattern.compile("[a-z0-9!#$%&'^_.+\\-`|~]+");
    private final Set<String> types;
    private final Set<String> extensions;

    private TvFileTypeFilter(Set<String> types, Set<String> extensions) {
        this.types = Set.copyOf(types);
        this.extensions = Set.copyOf(extensions);
    }

    static TvFileTypeFilter from(Intent request) {
        Set<String> types = new HashSet<>(), extensions = new HashSet<>();
        String[] alternatives = request == null ? null : request.getStringArrayExtra(Intent.EXTRA_MIME_TYPES);
        boolean specified = false;
        if (alternatives != null) {
            for (String value : alternatives) {
                if (value == null || value.trim().isEmpty()) continue;
                specified = true;
                add(value, types, extensions);
            }
        }
        // FileChooser uses */* with EXTRA_MIME_TYPES for an OR of alternatives.
        // A blank HTML accept list, or a legacy launch without a type, asks for everything.
        if (!specified) {
            String primary = request == null ? null : request.getType();
            add(primary == null || primary.trim().isEmpty() ? "*/*" : primary, types, extensions);
        }
        return new TvFileTypeFilter(types, extensions);
    }

    private static void add(String value, Set<String> types, Set<String> extensions) {
        // WebView accept lists also contain extension specifiers. Keep valid
        // entries without turning a malformed entry into an unrestricted picker.
        for (String part : value.split(",")) {
            String item = part.trim().toLowerCase(Locale.ROOT);
            if (item.startsWith(".")) {
                if (validExtension(item)) extensions.add(item.substring(1));
                continue;
            }
            int parameter = item.indexOf(';');
            if (parameter >= 0) item = item.substring(0, parameter).trim();
            if (item.equals("*") || item.equals("*/*")) {
                types.add("*/*");
                continue;
            }
            int slash = item.indexOf('/');
            if (slash <= 0 || slash != item.lastIndexOf('/')) continue;
            String major = item.substring(0, slash), minor = item.substring(slash + 1);
            if (COMPONENT.matcher(major).matches() && (minor.equals("*") || COMPONENT.matcher(minor).matches())) {
                types.add(item);
            }
        }
    }

    private static boolean validExtension(String item) {
        if (!item.startsWith(".") || item.length() < 2) return false;
        boolean named = false;
        for (int i = 1; i < item.length(); i++) {
            char character = item.charAt(i);
            if (character == '/' || character == '\\' || Character.isISOControl(character)) return false;
            if (character != '.' && !Character.isWhitespace(character)) named = true;
        }
        return named;
    }

    boolean allows(String filename) {
        if (types.contains("*/*")) return true;
        String lowerName = filename.toLowerCase(Locale.ROOT);
        for (String suffix : extensions) if (lowerName.endsWith("." + suffix)) return true;
        int dot = lowerName.lastIndexOf('.');
        String ext = dot <= 0 ? "" : lowerName.substring(dot + 1);
        Set<String> candidates = new HashSet<>(aliases(ext));
        String platform = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        if (platform != null && !platform.isEmpty() && (!BINARY.equalsIgnoreCase(platform) || candidates.isEmpty())) {
            candidates.add(platform.toLowerCase(Locale.ROOT));
        }
        if (candidates.isEmpty()) candidates.add(BINARY);
        for (String mime : candidates) {
            int slash = mime.indexOf('/');
            if (types.contains(mime) || slash > 0 && types.contains(mime.substring(0, slash) + "/*")) return true;
        }
        return false;
    }

    private static Set<String> aliases(String ext) {
        // Common subtitle/font associations differ between Android releases.
        // These are name-based hints only; the existing reader still checks
        // actual bytes, format support and permissions after document selection.
        return switch (ext) {
            case "ttf" -> Set.of("font/ttf", "application/x-font-ttf", "application/font-sfnt");
            case "otf" -> Set.of("font/otf", "application/x-font-opentype", "application/font-sfnt");
            case "ttc", "otc" -> Set.of("font/collection", "application/font-sfnt");
            case "woff" -> Set.of("font/woff");
            case "woff2" -> Set.of("font/woff2");
            case "srt" -> Set.of("application/x-subrip", "text/plain");
            case "ass", "ssa" -> Set.of("text/x-ssa", "text/plain");
            case "vtt" -> Set.of("text/vtt");
            case "ttml", "dfxp" -> Set.of("application/ttml+xml", "text/xml");
            case "smi", "sami", "sub", "lrc" -> Set.of("text/plain");
            case "xml" -> Set.of("application/xml", "text/xml");
            case "json" -> Set.of("application/json", "text/plain");
            case "mka" -> Set.of("audio/x-matroska");
            default -> Set.of();
        };
    }
}
