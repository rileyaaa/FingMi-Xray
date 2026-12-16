package com.fongmi.android.tv.bean;

import java.util.List;

public final class SubtitleSearchPage {

    private final List<SubtitleSearchItem> items;
    private final int nextOffset;
    private final List<Integer> rawIds;
    private final String windowKey;

    private SubtitleSearchPage(List<SubtitleSearchItem> items, int nextOffset, List<Integer> rawIds, String windowKey) {
        this.windowKey = windowKey;
        this.rawIds = List.copyOf(rawIds);
        this.items = items;
        this.nextOffset = nextOffset;
    }

    public static SubtitleSearchPage from(List<SubtitleSearchItem> items, int nextOffset) {
        return from(items, nextOffset, List.of());
    }

    public static SubtitleSearchPage from(List<SubtitleSearchItem> items, int nextOffset, List<Integer> rawIds) {
        return new SubtitleSearchPage(items, nextOffset, rawIds, "");
    }

    public static SubtitleSearchPage fromWindow(List<SubtitleSearchItem> items, int nextOffset, String windowKey) {
        return new SubtitleSearchPage(items, nextOffset, List.of(), windowKey);
    }

    public String getWindowKey() {
        return windowKey;
    }

    public List<Integer> getRawIds() {
        return rawIds;
    }

    public static SubtitleSearchPage empty() {
        return from(List.of(), 0);
    }

    public List<SubtitleSearchItem> getItems() {
        return items;
    }

    public int getNextOffset() {
        return nextOffset;
    }
}
