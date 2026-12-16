package com.fongmi.android.tv.bean;

import android.text.TextUtils;

import com.google.gson.annotations.SerializedName;

import java.net.URI;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class Catchup {

    private static final Pattern TOKEN_PATTERN = Pattern.compile("(\\$?\\{[^}]*\\})");
    private static final Pattern TAG_PATTERN = Pattern.compile("\\{([^}]+)\\}");

    @SerializedName("type")
    private String type;
    @SerializedName("days")
    private String days;
    @SerializedName("regex")
    private String regex;
    @SerializedName("source")
    private String source;
    @SerializedName("replace")
    private String replace;

    public static Catchup PLTV() {
        Catchup item = new Catchup();
        item.setDays("7");
        item.setType("append");
        item.setRegex("/PLTV/");
        item.setReplace("/PLTV/,/TVOD/");
        item.setSource("?playseek=${(b)yyyyMMddHHmmss}-${(e)yyyyMMddHHmmss}");
        return item;
    }

    public static Catchup create() {
        return new Catchup();
    }

    public static Catchup decide(Catchup major, Catchup minor) {
        if (!major.isEmpty()) return major;
        if (!minor.isEmpty()) return minor;
        return null;
    }

    public String getType() {
        return TextUtils.isEmpty(type) ? "" : type;
    }

    public void setType(String type) {
        this.type = type;
    }

    public String getDays() {
        return TextUtils.isEmpty(days) ? "" : days;
    }

    public void setDays(String days) {
        this.days = days;
    }

    public String getRegex() {
        return TextUtils.isEmpty(regex) ? "" : regex;
    }

    public void setRegex(String regex) {
        this.regex = regex;
    }

    public String getReplace() {
        return TextUtils.isEmpty(replace) ? "" : replace;
    }

    public void setReplace(String replace) {
        this.replace = replace;
    }

    public String getSource() {
        return TextUtils.isEmpty(source) ? "" : source;
    }

    public void setSource(String source) {
        this.source = source;
    }

    public boolean match(String url) {
        return url.contains(getRegex()) || Pattern.compile(getRegex()).matcher(url).find();
    }

    public boolean isEmpty() {
        return getSource().isEmpty();
    }

    private boolean isDefault() {
        return getType().equals("default");
    }

    private String append(String url, String result) {
        String[] splits = getReplace().split(",", 2);
        if (splits.length == 2) url = url.replaceAll(splits[0], splits[1]);
        URI base = URI.create(url);
        if (!base.isOpaque() && ("http".equalsIgnoreCase(base.getScheme()) || "https".equalsIgnoreCase(base.getScheme()))
                && result.startsWith("?")) {
            int hash = url.indexOf('#');
            String target = hash < 0 ? url : url.substring(0, hash);
            String query = base.getRawQuery();
            // Only merge the leading delimiter. Nested question marks and percent-encoded data are provider input.
            String delimiter = query == null ? "?" : query.isEmpty() || target.endsWith("&") ? "" : "&";
            // Fragments are local to the player: put the replay parameters on the HTTP request.
            String fragment = hash < 0 || result.indexOf('#') >= 0 ? "" : url.substring(hash);
            return target + delimiter + result.substring(1) + fragment;
        }
        if (!TextUtils.isEmpty(base.getQuery())) result = result.replace("?", "&");
        return url + result;
    }

    public String format(String url, EpgData data) {
        Matcher matcher = TOKEN_PATTERN.matcher(getSource());
        StringBuffer result = new StringBuffer();
        while (matcher.find()) {
            String token = format(matcher.group(1), data.getStartTime(), data.getEndTime());
            matcher.appendReplacement(result, Matcher.quoteReplacement(token));
        }
        String expanded = matcher.appendTail(result).toString();
        return isDefault() ? expanded : append(url, expanded);
    }

    private String formatTime(long millis, String fmt) {
        boolean utc = fmt.endsWith("|UTC");
        if (utc) fmt = fmt.substring(0, fmt.length() - 4);
        if (fmt.equals("timestamp")) return String.valueOf(millis / 1000);
        ZoneId zoneId = utc ? ZoneId.of("UTC") : ZoneId.systemDefault();
        return DateTimeFormatter.ofPattern(fmt, Locale.getDefault()).format(Instant.ofEpochMilli(millis).atZone(zoneId));
    }

    private String format(String group, long start, long end) {
        Matcher matcher = TAG_PATTERN.matcher(group);
        if (!matcher.find()) return "";
        String tag = matcher.group(1);
        int paren = tag.indexOf(')');
        if (tag.startsWith("(b") && paren >= 0) return formatTime(start, tag.substring(paren + 1));
        if (tag.startsWith("(e") && paren >= 0) return formatTime(end, tag.substring(paren + 1));
        if (tag.equals("utcend") || tag.startsWith("utcend:") || group.equals("${end}")) return String.valueOf(end / 1000);
        if (tag.equals("utc") || tag.startsWith("utc:") || group.equals("${start}")) return String.valueOf(start / 1000);
        if (tag.equals("duration") || tag.startsWith("duration:")) return formatDuration(tag, start, end);
        return "";
    }

    private String formatDuration(String tag, long start, long end) {
        if (end < start) return "";
        long divisor;
        try {
            divisor = tag.equals("duration") ? 1 : Long.parseLong(tag.substring("duration:".length()));
        } catch (NumberFormatException ignored) {
            return "";
        }
        if (divisor <= 0) return "";
        long seconds = Duration.between(Instant.ofEpochMilli(start), Instant.ofEpochMilli(end)).getSeconds();
        return String.valueOf(seconds / divisor);
    }
}
