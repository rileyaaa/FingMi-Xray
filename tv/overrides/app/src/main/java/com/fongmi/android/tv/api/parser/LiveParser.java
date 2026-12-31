package com.fongmi.android.tv.api.parser;

import androidx.media3.common.MimeTypes;

import com.fongmi.android.tv.api.loader.BaseLoader;
import com.fongmi.android.tv.bean.Catchup;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.ClearKey;
import com.fongmi.android.tv.bean.Drm;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.exception.ExtractException;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Auth;
import com.github.catvod.utils.Json;
import com.google.common.net.HttpHeaders;

import java.io.IOException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CancellationException;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import okhttp3.Response;

public class LiveParser {

    private static final Pattern M3U = Pattern.compile("^[\t ]*#EXTM3U(?:[\t ,:].*|$)", Pattern.MULTILINE);
    private static final Pattern TXT_ALT = Pattern.compile("#(?=[\t ]*https?://)");
    private static final Pattern URI_HEAD = Pattern.compile("^[A-Za-z][A-Za-z0-9+.-]*://");
    private static final Pattern LEGACY_NAME = Pattern.compile(".*,(.+?)$");

    private static String extract(String line, Pattern pattern) {
        Matcher matcher = pattern.matcher(line.trim());
        if (matcher.matches()) return matcher.group(1).trim();
        return "";
    }

    // Only a whole key immediately before a quoted value belongs to the station.
    // Key-like text in a description or after the title separator is not an attribute.
    private static String attributeName(String line, int opening) {
        int i = opening;
        while (i > 0 && Character.isWhitespace(line.charAt(i - 1))) i--;
        if (i == 0 || line.charAt(--i) != '=') return "";
        while (i > 0 && Character.isWhitespace(line.charAt(i - 1))) i--;
        int end = i;
        while (i > 0 && !Character.isWhitespace(line.charAt(i - 1))) i--;
        String key = line.substring(i, end);
        return switch (key) {
            case "x-tvg-url", "X-tvg-url" -> "tvg-url";
            case "x-url-tvg", "X-url-tvg" -> "url-tvg";
            default -> key;
        };
    }

    private static int skipSpaces(String line, int i) {
        while (i < line.length() && Character.isWhitespace(line.charAt(i))) i++;
        return i;
    }

    private static boolean endsQuotedValue(String line, int i) {
        if (i == line.length() || line.charAt(i) == ',') return true;
        if (!Character.isWhitespace(line.charAt(i))) return false;
        // In legacy "Kids' Choice, West" metadata, whitespace after an apostrophe
        // is not a boundary unless a separator, end of line or another key follows.
        int start = skipSpaces(line, i);
        if (start == line.length() || line.charAt(start) == ',') return true;
        i = start;
        while (i < line.length()) {
            char ch = line.charAt(i);
            if (ch == ',' || ch == '"' || ch == '\'') return false;
            if (ch == '=' || Character.isWhitespace(ch)) break;
            i++;
        }
        if (i == start) return false;
        i = skipSpaces(line, i);
        return i < line.length() && line.charAt(i) == '=';
    }

    private static String extractName(String line, Map<String, String> fields) {
        boolean header = line.startsWith("#EXTM3U");
        if (header) {
            int start = skipSpaces(line, "#EXTM3U".length());
            if (start < line.length() && (line.charAt(start) == ':' || line.charAt(start) == ',')) start++;
            line = line.substring(start);
        }
        char quote = 0;
        int opening = -1;
        StringBuilder value = new StringBuilder();
        boolean valueStart = false;
        for (int i = 0; i < line.length(); i++) {
            char ch = line.charAt(i);
            if (quote != 0) {
                // Quoted values may contain escaped or doubled quotes and apostrophes.
                if (ch == '\\' && i + 1 < line.length()) {
                    char escaped = line.charAt(++i);
                    if (escaped != quote) value.append(ch);
                    value.append(escaped);
                } else if (ch != quote) {
                    value.append(ch);
                } else if (i + 1 < line.length() && line.charAt(i + 1) == quote) {
                    value.append(ch);
                    i++;
                } else if (endsQuotedValue(line, i + 1)) {
                    String key = attributeName(line, opening);
                    switch (key) {
                        case "group-title", "tvg-name", "tvg-chno", "tvg-logo", "tvg-id", "http-user-agent",
                                "catchup", "catchup-days", "catchup-source", "catchup-replace", "tvg-url", "url-tvg" ->
                                fields.put(key, value.toString().trim());
                    }
                    quote = 0;
                } else {
                    value.append(ch);
                }
            } else if (!header && ch == ',') {
                return line.substring(i + 1).trim();
            } else if (ch == '"' || (ch == '\'' && valueStart)) {
                // Single quotes are tolerated only at the start of a legacy attribute value.
                quote = ch;
                opening = i;
                value.setLength(0);
                valueStart = false;
            } else if (valueStart && !Character.isWhitespace(ch) && attributeName(line, i).equals("catchup-days")) {
                int end = i + 1;
                while (end < line.length() && !Character.isWhitespace(line.charAt(end)) && line.charAt(end) != ',') end++;
                fields.put("catchup-days", line.substring(i, end));
                i = end - 1;
                valueStart = false;
            } else if (header && valueStart && !Character.isWhitespace(ch)) {
                // Legacy plain guide URLs may include query parameters and comma-separated lists.
                String key = attributeName(line, i);
                int end = i + 1;
                while (end < line.length() && !Character.isWhitespace(line.charAt(end))) end++;
                if (key.equals("tvg-url") || key.equals("url-tvg")) fields.putIfAbsent("plain-epg", line.substring(i, end));
                i = end - 1;
                valueStart = false;
            } else if (!Character.isWhitespace(ch)) {
                valueStart = ch == '=';
            }
        }
        // A truncated quoted header has no reliable separator. Preserve its previous parsing.
        return header || quote == 0 ? "" : extract(line, LEGACY_NAME);
    }

    private static Catchup parseCatchup(Map<String, String> fields) {
        Catchup value = Catchup.create();
        value.setType(fields.getOrDefault("catchup", ""));
        value.setDays(fields.getOrDefault("catchup-days", ""));
        value.setSource(fields.getOrDefault("catchup-source", ""));
        value.setReplace(fields.getOrDefault("catchup-replace", ""));
        return value;
    }

    public static void start(Live live) throws Exception {
        requireActive();
        if (!live.getGroups().isEmpty()) return;
        String text = getText(live);
        if (Json.isArray(text)) json(live, text);
        else text(live, text);
    }

    private static String getText(Live live) throws Exception {
        live.setAuth(null);
        if (!live.getApi().isEmpty()) return live.spider().liveContent(live.getUrl());
        BaseLoader.get().requireProxy(live.getUrl());
        String url = UrlUtil.convert(live.getUrl());
        if (!url.startsWith("http")) return "";
        Map<String, String> headers = live.getHeaders();
        try (Response response = OkHttp.newCall(url, headers, Auth.Context.NONE).execute()) {
            String text = response.body().string();
            if (!response.isSuccessful()) {
                if (live.getUrl().startsWith("proxy://")) throw new ExtractException(text);
                throw new IOException();
            }
            live.setAuth(Auth.capture(live.getUrl(), headers, response.request().url().toString(), response.request().header(HttpHeaders.AUTHORIZATION)));
            return text;
        }
    }

    private static void requireActive() {
        if (Thread.currentThread().isInterrupted()) throw new CancellationException("Live catalog retired");
    }

    // Never let an interrupted import leave a nonempty prefix for the next
    // open to mistake for a complete catalog. Only the header guide and row
    // parsing policy belong to the scratch object, not the playback settings.
    private static Live pendingRows(Live live) {
        Live rows = new Live();
        rows.setPass(live.isPass());
        rows.setEpg(live.getEpg());
        return rows;
    }

    public static void text(Live live, String text) {
        requireActive();
        if (!live.getGroups().isEmpty()) return;
        if (text.startsWith("\uFEFF")) text = text.substring(1);
        if (Json.isArray(text)) {
            json(live, text);
            return;
        }
        Live rows = pendingRows(live);
        // A bare CR separates rows too; deleting it splices stations and their URLs.
        text = text.replace("\r\n", "\n").replace('\r', '\n');
        if (M3U.matcher(text).find()) m3u(rows, text);
        else txt(rows, text);
        apply(live, rows);
    }

    private static void json(Live live, String text) {
        requireActive();
        Live rows = pendingRows(live);
        rows.getGroups().addAll(Group.arrayFrom(text));
        apply(live, rows);
    }

    private static void apply(Live live, Live rows) {
        // The TV keypad looks up integers across all groups. Reserve provider numbers
        // first, including later sections and zero-padded labels such as 0001.
        Set<Integer> reserved = new HashSet<>();
        for (Group group : rows.getGroups()) {
            for (Channel channel : group.getChannel()) {
                requireActive();
                String label = channel.getNumber();
                if (label.isEmpty()) continue;
                try {
                    reserved.add(Integer.parseInt(label));
                } catch (NumberFormatException ignored) {
                    // Keep non-numeric labels verbatim, as in Group.find(int).
                }
            }
        }
        int number = 0;
        for (Group group : rows.getGroups()) {
            for (Channel channel : group.trans().getChannel()) {
                requireActive();
                if (channel.getNumber().isEmpty()) {
                    do {
                        number++;
                    } while (reserved.contains(number));
                    channel.setNumber(number);
                }
                channel.trans().live(live, rows);
            }
        }
        synchronized (live) {
            requireActive();
            if (!live.getGroups().isEmpty()) return;
            if (live.getEpg().isEmpty() && !rows.getEpg().isEmpty()) live.setEpg(rows.getEpg());
            live.getGroups().addAll(rows.getGroups());
        }
    }

    private static void m3u(Live live, String text) {
        if (text.startsWith("\uFEFF")) text = text.substring(1);
        Setting setting = Setting.create();
        Catchup catchup = Catchup.create();
        Channel channel = Channel.create("");
        String pending = null;
        boolean ordinary = true;
        for (String line : text.split("\n")) {
            requireActive();
            // A URL inside an indented directive or comment is not a stream.
            int start = skipSpaces(line, 0);
            if (start > 0 && line.startsWith("#", start)) line = line.substring(start);
            if (setting.find(line)) {
                ordinary = false;
                setting.check(line);
            } else if (line.startsWith("#EXTM3U")) {
                Map<String, String> fields = new HashMap<>();
                extractName(line, fields);
                catchup = parseCatchup(fields);
                if (live.getEpg().isEmpty()) live.setEpg(fields.getOrDefault("tvg-url", ""));
                if (live.getEpg().isEmpty()) live.setEpg(fields.getOrDefault("url-tvg", ""));
                if (live.getEpg().isEmpty()) live.setEpg(fields.getOrDefault("plain-epg", ""));
            } else if (line.startsWith("#EXTINF:")) {
                // Do not publish or change a station until the entry has a stream.
                if (pending != null) {
                    setting.clear();
                    ordinary = true;
                }
                pending = line;
            } else if (!line.startsWith("#") && line.contains("://")) {
                String[] parts = line.split("\\|", 2);
                if (!parts[0].contains("://")) continue;
                if (pending != null) {
                    channel = m3uStation(live, pending, catchup);
                    pending = null;
                }
                if (parts.length > 1) setting.headers(parts[1]);
                channel.getUrls().add(ordinary && parts.length == 1 && plainHttpLine(parts[0]) ? parts[0].trim() : parts[0]);
                setting.copy(channel).clear();
                ordinary = true;
            }
        }
    }

    private static Channel m3uStation(Live live, String line, Catchup catchup) {
        Map<String, String> fields = new HashMap<>();
        String name = extractName(line, fields);
        Group group = live.find(Group.create(fields.getOrDefault("group-title", ""), live.isPass()));
        Channel channel = group.find(Channel.create(name));
        channel.setUa(fields.getOrDefault("http-user-agent", ""));
        // A backup URL may omit metadata. Only an explicit empty value clears it.
        if (fields.containsKey("tvg-name")) channel.setTvgName(fields.get("tvg-name"));
        if (fields.containsKey("tvg-chno")) channel.setNumber(fields.get("tvg-chno"));
        if (fields.containsKey("tvg-logo")) channel.setLogo(fields.get("tvg-logo"));
        if (fields.containsKey("tvg-id")) channel.setTvgId(fields.get("tvg-id"));
        channel.setCatchup(Catchup.decide(parseCatchup(fields), catchup));
        return channel;
    }

    private static boolean plainHttpLine(String value) {
        String line = value.trim();
        return line.startsWith("http://") || line.startsWith("https://");
    }

    private static boolean plainHttpTxt(String value) {
        if (!plainHttpLine(value) || value.indexOf('|') >= 0) return false;
        for (String token : value.split("#", -1)) {
            String part = token.trim();
            if (URI_HEAD.matcher(part).find() && !plainHttpLine(part)) return false;
        }
        return true;
    }

    private static String[] plainHttpAlternatives(String value) {
        String[] urls = TXT_ALT.split(value, -1);
        for (int i = 0; i < urls.length; i++) {
            String line = urls[i].trim();
            int hash = line.indexOf('#');
            // Empty trailing separators were ignored by the existing TXT
            // format. Keep non-empty fragments exactly as supplied.
            if (hash >= 0 && line.substring(hash).chars().allMatch(ch -> ch == '#' || Character.isWhitespace(ch)))
                line = line.substring(0, hash).trim();
            urls[i] = line;
        }
        return urls;
    }

    private static void txt(Live live, String text) {
        Setting setting = Setting.create();
        boolean ordinary = true;
        for (String line : text.split("\n")) {
            requireActive();
            String[] split = line.split(",", 2);
            // A station name can start with "ua" or "origin"; its URL is not a directive.
            if (setting.txtDirective(split[0])) {
                ordinary = false;
                setting.check(line);
                continue;
            }
            boolean plain = ordinary && split.length > 1 && plainHttpTxt(split[1]);
            if (!plain && line.contains("#genre#")) {
                setting.clear();
                ordinary = true;
                live.getGroups().add(Group.create(split[0], live.isPass()));
            }
            if (split.length > 1 && live.getGroups().isEmpty()) live.getGroups().add(Group.create());
            if (split.length > 1 && split[1].contains("://")) {
                Group group = live.getGroups().get(live.getGroups().size() - 1);
                Channel channel = null;
                Setting row = setting.forRow();
                for (String url : plain ? plainHttpAlternatives(split[1]) : split[1].split("#")) {
                    String[] parts = url.split("\\|", 2);
                    // Empty # alternatives and header-only fields are not playback lines.
                    if (parts[0].trim().isEmpty()) continue;
                    if (channel == null) channel = group.find(Channel.create(split[0]));
                    if (parts.length > 1) row.headers(parts[1]);
                    channel.getUrls().add(parts[0]);
                    row.copy(channel);
                }
            }
        }
    }

    private static class Setting {

        private String ua;
        private String key;
        private String type;
        private String click;
        private String format;
        private String origin;
        private String referer;
        private Integer parse;
        private boolean forceKey;
        private Map<String, String> header;
        private Map<String, String> drmHeader;

        private static Setting create() {
            return new Setting();
        }

        public Setting() {
            header = new HashMap<>();
            drmHeader = new HashMap<>();
        }

        private boolean find(String line) {
            return line.startsWith("ua") || line.startsWith("parse") || line.startsWith("click") || line.startsWith("header") || line.startsWith("format") || line.startsWith("origin") || line.startsWith("referer") || line.startsWith("forceKey") || line.startsWith("#EXTHTTP:") || line.startsWith("#EXTVLCOPT:") || line.startsWith("#KODIPROP:");
        }

        private boolean txtDirective(String field) {
            if (field.startsWith("#")) return find(field);
            int separator = field.indexOf('=');
            if (separator < 0) return false;
            return switch (field.substring(0, separator)) {
                case "ua", "parse", "click", "header", "format", "origin", "referer", "forceKey" -> true;
                default -> false;
            };
        }

        private void check(String line) {
            if (line.startsWith("ua")) ua(line);
            else if (line.startsWith("parse")) parse(line);
            else if (line.startsWith("click")) click(line);
            else if (line.startsWith("header")) header(line);
            else if (line.startsWith("format")) format(line);
            else if (line.startsWith("origin")) origin(line);
            else if (line.startsWith("referer")) referer(line);
            else if (line.startsWith("#EXTHTTP:")) header(line);
            else if (line.startsWith("forceKey")) forceKey(line);
            else if (line.startsWith("#EXTVLCOPT:http-cookie")) cookie(line);
            else if (line.startsWith("#EXTVLCOPT:http-origin")) origin(line);
            else if (line.startsWith("#EXTVLCOPT:http-user-agent")) ua(line);
            else if (line.startsWith("#EXTVLCOPT:http-referrer")) referrer(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.license_key")) key(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.license_type")) type(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.drm_legacy")) drmLegacy(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.manifest_type")) format(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.stream_headers")) headers(line);
            else if (line.startsWith("#KODIPROP:inputstream.adaptive.common_headers")) headers(line);
        }

        // TXT directives apply to following rows, but inline options belong to one row only.
        private Setting forRow() {
            Setting row = create();
            row.ua = ua;
            row.parse = parse;
            row.click = click;
            row.format = format;
            row.origin = origin;
            row.referer = referer;
            row.key = key;
            row.type = type;
            row.forceKey = forceKey;
            row.header.putAll(header);
            row.drmHeader.putAll(drmHeader);
            return row;
        }

        private Setting copy(Channel channel) {
            if (ua != null) channel.setUa(ua);
            if (parse != null) channel.setParse(parse);
            if (click != null) channel.setClick(click);
            if (format != null) channel.setFormat(format);
            if (origin != null) channel.setOrigin(origin);
            if (referer != null) channel.setReferer(referer);
            if (!header.isEmpty()) channel.setHeader(header);
            if (key != null && type != null) channel.setDrm(Drm.create(key, type, drmHeader, forceKey));
            return this;
        }

        private void ua(String line) {
            try {
                if (line.contains("user-agent=")) ua = line.split("(?i)user-agent=")[1].trim().replace("\"", "");
                if (line.contains("ua=")) ua = line.split("ua=")[1].trim().replace("\"", "");
            } catch (Exception ignored) {
                ua = null;
            }
        }

        private void referer(String line) {
            try {
                referer = line.split("(?i)referer=")[1].trim().replace("\"", "");
            } catch (Exception ignored) {
                referer = null;
            }
        }

        private void referrer(String line) {
            try {
                referer = line.split("(?i)referrer=")[1].trim().replace("\"", "");
            } catch (Exception ignored) {
                referer = null;
            }
        }

        private void parse(String line) {
            try {
                parse = Integer.parseInt(line.split("parse=")[1].trim());
            } catch (Exception ignored) {
                parse = null;
            }
        }

        private void click(String line) {
            try {
                click = line.split("click=")[1].trim();
            } catch (Exception ignored) {
                click = null;
            }
        }

        private void format(String line) {
            try {
                if (line.startsWith("format=")) format = line.split("format=")[1].trim();
                if (line.contains("manifest_type=")) format = line.split("manifest_type=")[1].trim();
                if ("mpd".equals(format) || "dash".equals(format)) format = MimeTypes.APPLICATION_MPD;
                if ("hls".equals(format)) format = MimeTypes.APPLICATION_M3U8;
            } catch (Exception ignored) {
                format = null;
            }
        }

        private void cookie(String line) {
            try {
                header.put("Cookie", line.split("(?i)cookie=")[1].trim().replace("\"", ""));
            } catch (Exception ignored) {
            }
        }

        private void origin(String line) {
            try {
                origin = line.split("(?i)origin=")[1].trim();
            } catch (Exception ignored) {
                origin = null;
            }
        }

        private void key(String line) {
            try {
                key = line.contains("license_key=") ? line.split("license_key=")[1].trim() : line;
                if (key.startsWith("http")) httpKey();
                else localKey();
            } catch (Exception ignored) {
                key = null;
            }
        }

        private void type(String line) {
            try {
                type = line.contains("license_type=") ? line.split("license_type=")[1].trim() : line;
            } catch (Exception ignored) {
                type = null;
            }
        }

        private void drmLegacy(String line) {
            try {
                line = line.split("drm_legacy=")[1].trim();
                String[] split = line.split("\\|", 2);
                type(split[0].trim());
                key(split[1].trim());
            } catch (Exception ignored) {
                type = null;
                key = null;
            }
        }

        private void header(String line) {
            try {
                if (line.contains("#EXTHTTP:")) header.putAll(Json.toMap(Json.parse(line.split("#EXTHTTP:")[1].trim())));
                if (line.contains("header=")) header.putAll(Json.toMap(Json.parse(line.split("header=")[1].trim())));
            } catch (Exception ignored) {
            }
        }

        private void headers(String line) {
            try {
                if (line.contains("headers=")) headers(header, line.split("headers=")[1].trim().split("&"));
                else if (line.contains("|")) for (String text : line.split("\\|")) headers(text);
                else headers(header, line.trim().split("&"));
            } catch (Exception ignored) {
            }
        }

        private void drmHeaders(String line) {
            try {
                if (line.contains("|")) for (String text : line.split("\\|")) drmHeaders(text);
                else headers(drmHeader, line.trim().split("&"));
            } catch (Exception ignored) {
            }
        }

        private void headers(Map<String, String> map, String[] params) {
            for (String param : params) {
                if (!param.contains("=")) continue;
                String[] a = param.split("=", 2);
                String k = a[0].trim().replace("\"", "");
                String v = a[1].trim().replace("\"", "");
                if ("drmScheme".equals(k)) type(v);
                else if ("drmLicense".equals(k)) key(v);
                else map.put(k, v);
            }
        }

        private void forceKey(String line) {
            try {
                forceKey = Boolean.parseBoolean(line.split("forceKey=")[1].trim());
            } catch (Exception ignored) {
            }
        }

        private void httpKey() {
            String[] parts = key.split("\\|", 2);
            if (parts.length > 1) drmHeaders(parts[1]);
            key = parts[0].trim();
        }

        private void localKey() {
            try {
                ClearKey.objectFrom(key);
            } catch (Exception e) {
                key = ClearKey.get(key.replace("\"", "").replace("{", "").replace("}", "")).toString();
            }
        }

        private void clear() {
            ua = null;
            key = null;
            type = null;
            parse = null;
            click = null;
            format = null;
            origin = null;
            referer = null;
            forceKey = false;
            header = new HashMap<>();
            drmHeader = new HashMap<>();
        }
    }
}
