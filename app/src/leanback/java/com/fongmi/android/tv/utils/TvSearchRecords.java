package com.fongmi.android.tv.utils;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.ArrayList;
import java.util.List;

/** TV's ordinary recent-search list, including settings restored from an older backup. */
public final class TvSearchRecords {

    private static final int LIMIT = 9;

    private TvSearchRecords() {}

    public static List<String> read(String stored) {
        List<String> result = new ArrayList<>();
        if (stored == null || stored.isEmpty()) return result;
        try {
            JSONArray array = new JSONArray(stored);
            for (int i = 0; i < array.length() && result.size() < LIMIT; i++) {
                if (!(array.opt(i) instanceof String value)) continue;
                String keyword = value.trim();
                if (!keyword.isEmpty() && !result.contains(keyword)) result.add(keyword);
            }
        } catch (JSONException ignored) {
            // An invalid old setting is not a valid search term.
        }
        return result;
    }

    public static List<String> record(String stored, String keyword) {
        List<String> result = read(stored);
        if (keyword == null || keyword.trim().isEmpty()) return result;
        String value = keyword.trim();
        result.remove(value);
        result.add(0, value);
        if (result.size() > LIMIT) result.remove(LIMIT);
        return result;
    }
}
