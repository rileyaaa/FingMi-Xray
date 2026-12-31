package com.fongmi.android.tv.playback.live;

import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Keep;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

/** Ordinary TV favorites: names still merge by name; nameless stations need an
 * independently identifiable set of lines rather than the shared empty name. */
public final class TvLiveFavoriteKey {

    private static final String PREFIX = "tv593-anonymous-live-v1:";
    private static final String RECORD_KIND = "tv593-anonymous-live-v1";

    private TvLiveFavoriteKey() {}

    public static String key(Channel channel) {
        if (channel == null) return null;
        if (!channel.getName().isEmpty()) return channel.getName();
        List<String> lines = new ArrayList<>(channel.getUrls());
        if (lines.isEmpty()) return null;
        for (String line : lines) if (line == null || line.isEmpty()) return null;
        // The generated channel number and line order may change on a refresh.
        try {
            Collections.sort(lines);
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            for (String line : lines) {
                byte[] bytes = line.getBytes(StandardCharsets.UTF_8);
                for (int shift = 24; shift >= 0; shift -= 8) digest.update((byte) (bytes.length >>> shift));
                digest.update(bytes);
            }
            StringBuilder result = new StringBuilder(PREFIX);
            for (byte value : digest.digest()) {
                result.append(Character.forDigit((value >>> 4) & 15, 16));
                result.append(Character.forDigit(value & 15, 16));
            }
            return result.toString();
        } catch (NoSuchAlgorithmException unavailable) {
            return null;
        }
    }

    private static boolean anonymous(Keep record) {
        return record.getKey().startsWith(PREFIX) && RECORD_KIND.equals(record.getSiteName());
    }

    public static void configure(Keep record, Channel channel, String key) {
        record.setKey(key);
        if (channel.getName().isEmpty()) record.setSiteName(RECORD_KIND);
    }

    public static boolean sameRow(Channel a, Channel b) {
        if (a == null || b == null) return false;
        if (a == b) return true;
        if (!a.getName().isEmpty() || !b.getName().isEmpty()) {
            return !a.getName().isEmpty() && a.getName().equals(b.getName());
        }
        String key = key(a);
        return key != null && key.equals(key(b));
    }

    public static int indexOf(List<Channel> channels, Channel channel) {
        for (int i = 0; i < channels.size(); i++) if (sameRow(channels.get(i), channel)) return i;
        return -1;
    }

    private static final class AnonymousRows {
        final Map<Channel, String> keys = new IdentityHashMap<>();
        final Map<String, Integer> counts = new HashMap<>();

        AnonymousRows(List<Group> groups) {
            for (Group group : groups) {
                if (group.isKeep() || group.isHidden()) continue;
                for (Channel channel : group.getChannel()) {
                    if (!channel.getName().isEmpty()) continue;
                    String key = key(channel);
                    if (key == null) continue;
                    keys.put(channel, key);
                    counts.merge(key, 1, Integer::sum);
                }
            }
        }

        boolean unique(String key) {
            return key != null && counts.getOrDefault(key, 0) == 1;
        }
    }

    /** Null means identity cannot be established; never use an ambiguous entry
     * or a different kind of stored row as an add/remove operation. */
    public static Boolean saved(Channel channel, List<Group> groups) {
        String key = key(channel);
        if (key == null) return null;
        boolean nameless = channel.getName().isEmpty();
        if (!nameless && !key.startsWith(PREFIX)) return Keep.exist(key);
        if (nameless && !new AnonymousRows(groups).unique(key)) return null;
        for (Keep record : Keep.getLive()) {
            if (!key.equals(record.getKey())) continue;
            return nameless == anonymous(record) ? Boolean.TRUE : null;
        }
        return false;
    }

    public static void populate(List<Group> groups, List<Keep> records) {
        if (groups.isEmpty() || !groups.get(0).isKeep()) return;
        Map<String, Keep> saved = new HashMap<>();
        for (Keep record : records) saved.put(record.getKey(), record);
        AnonymousRows nameless = new AnonymousRows(groups);
        for (Group group : groups) {
            if (group.isKeep()) continue;
            for (Channel channel : group.getChannel()) {
                String name = channel.getName();
                if (!name.isEmpty()) {
                    Keep record = saved.get(name);
                    if (record != null && !anonymous(record)) groups.get(0).add(channel);
                    continue;
                }
                if (group.isHidden()) continue;
                String key = nameless.keys.get(channel);
                if (!nameless.unique(key)) continue;
                Keep record = saved.get(key);
                if (record != null && anonymous(record)) groups.get(0).add(channel);
            }
        }
    }
}
