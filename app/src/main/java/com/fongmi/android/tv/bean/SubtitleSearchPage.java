package com.fongmi.android.tv.bean;

import java.util.List;

public final class SubtitleSearchPage {

    private final List<SubtitleSearchItem> items;
    private final int nextOffset;
    private final List<Integer> rawIds;

    private SubtitleSearchPage(List<SubtitleSearchItem> items, int nextOffset, List<Integer> rawIds) {
        this.rawIds = List.copyOf(rawIds);
        this.items = items;
        this.nextOffset = nextOffset;
    }

    public static SubtitleSearchPage from(List<SubtitleSearchItem> items, int nextOffset) {
        return from(items, nextOffset, List.of());
    }

    public static SubtitleSearchPage from(List<SubtitleSearchItem> items, int nextOffset, List<Integer> rawIds) {
        return new SubtitleSearchPage(items, nextOffset, rawIds);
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
