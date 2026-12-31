package com.fongmi.android.tv.ui.activity;

import androidx.leanback.widget.ArrayObjectAdapter;
import androidx.leanback.widget.ListRow;

import com.fongmi.android.tv.bean.Vod;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Refresh an unchanged catalogue in place, keeping its existing row identities. */
final class TvRecommendationUpdate {

    private record Replacement(ArrayObjectAdapter adapter, int position, Vod oldCard, Vod newCard) {}

    static boolean replace(ArrayObjectAdapter home, int start, int columns, List<Vod> before, List<Vod> after, Runnable publish) {
        if (start <= 0 || columns < 0 || before.isEmpty() || before.size() != after.size()) return false;
        Set<String> ids = new HashSet<>();
        for (int i = 0; i < before.size(); i++) {
            Vod oldCard = before.get(i), newCard = after.get(i);
            if (oldCard == null || newCard == null || oldCard.getId().isEmpty() || !ids.add(oldCard.getId())
                    || !oldCard.getId().equals(newCard.getId()) || oldCard.getSite() != newCard.getSite()
                    || oldCard.isFolder() != newCard.isFolder() || !oldCard.getAction().equals(newCard.getAction())) return false;
        }
        List<Replacement> changes = new ArrayList<>();
        if (columns == 0) {
            if (home.size() - start != before.size() || !collect(home, start, before.size(), before, after, 0, changes)) return false;
        } else {
            int rows = (before.size() - 1) / columns + 1;
            if (home.size() - start != rows) return false;
            for (int row = 0, offset = 0; row < rows; row++) {
                if (!(home.get(start + row) instanceof ListRow list) || !(list.getAdapter() instanceof ArrayObjectAdapter cards)) return false;
                int count = Math.min(columns, before.size() - offset);
                if (cards.size() != count || !collect(cards, 0, count, before, after, offset, changes)) return false;
                offset += count;
            }
        }
        // Publish the fresh card ownership before notifying adapters. Any late
        // key callback on a retired card is then rejected by the Home activity.
        publish.run();
        for (Replacement change : changes)
            if (change.oldCard() != change.newCard()) change.adapter().replace(change.position(), change.newCard());
        return true;
    }

    private static boolean collect(ArrayObjectAdapter adapter, int start, int count, List<Vod> before, List<Vod> after,
                                   int offset, List<Replacement> changes) {
        for (int i = 0; i < count; i++) {
            Vod oldCard = before.get(offset + i);
            if (adapter.get(start + i) != oldCard) return false;
            changes.add(new Replacement(adapter, start + i, oldCard, after.get(offset + i)));
        }
        return true;
    }
}
