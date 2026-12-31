package com.fongmi.android.tv.playback.vod;

import com.fongmi.android.tv.bean.Episode;
import com.fongmi.android.tv.bean.Flag;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.utils.SourceUrl;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class VodEpisodeExpansion {

    private VodEpisodeExpansion() {
    }

    static void replace(Flag flag, Episode selected, List<Episode> children) {
        List<Episode> rows = flag.getEpisodes();
        Episode.ExpansionParent owner = selected.getExpansionParent();
        boolean knownParent = owner != null || !SourceUrl.isResolved(selected.getUrl());
        if (owner == null) {
            String id = SourceUrl.original(selected.getUrl());
            owner = new Episode.ExpansionParent(selected, rows.stream().anyMatch(row ->
                    row != selected && SourceUrl.original(row.getUrl()).equals(id)));
        }
        String original = SourceUrl.original(owner.row().getUrl());
        List<Episode> updated = new ArrayList<>();
        List<Episode.ExpansionParent> collapsed = new ArrayList<>();
        boolean inserted = false;
        for (Episode row : rows) {
            Episode.ExpansionParent current = row.getExpansionParent();
            if (row == selected || current == owner) {
                if (!inserted) updated.addAll(children);
                inserted = true;
            } else if (knownParent && current != null && SourceUrl.original(current.row().getUrl()).equals(original)) {
                // Keep one expanded group per original ID. Expanding its sibling collapses this
                // group back to its own visible parent instead of removing the parent altogether.
                if (collapsed.stream().noneMatch(parent -> parent == current)) {
                    collapsed.add(current);
                    updated.add(current.row());
                }
            } else {
                updated.add(row);
            }
        }
        if (!inserted) return;
        for (Episode child : children) child.setExpansionParent(owner);
        rows.clear();
        rows.addAll(updated);
    }

    static void restore(Flag next, Flag previous, boolean reversed) {
        List<Episode> rows = next.getEpisodes();
        List<Episode> incoming = new ArrayList<>(rows);
        for (int i = rows.size() - 1; i >= 0; i--) {
            Episode parent = rows.get(i);
            if (SourceUrl.isResolved(parent.getUrl())) continue;
            String id = parent.getUrl();
            boolean shared = incoming.stream().filter(row -> id.equals(row.getUrl())).limit(2).count() > 1
                    || previous.getEpisodes().stream().anyMatch(row -> id.equals(row.getUrl()));
            List<Episode> children = children(previous, parent, !shared);
            if (children.isEmpty()) continue;
            Episode.ExpansionParent original = children.get(0).getExpansionParent();
            Episode.ExpansionParent owner = new Episode.ExpansionParent(parent, shared || original != null && original.sharedId());
            for (Episode child : children) child.setExpansionParent(owner);
            if (reversed) Collections.reverse(children);
            rows.remove(i);
            rows.addAll(i, children);
        }
    }

    private static List<Episode> children(Flag previous, Episode parent, boolean unique) {
        List<Episode> matches = new ArrayList<>();
        String id = parent.getUrl();
        for (Episode child : previous.getEpisodes()) {
            if (!SourceUrl.isResolved(child.getUrl()) || !SourceUrl.original(child.getUrl()).equals(id)) continue;
            Episode.ExpansionParent owner = child.getExpansionParent();
            if (owner == null ? unique : owner.row().equals(parent) || unique && !owner.sharedId()) matches.add(child);
        }
        return matches;
    }

    static void restoreSaved(Flag flag, History history) {
        String saved = history.getEpisodeUrl();
        if (!SourceUrl.isResolved(saved)) return;
        String id = SourceUrl.original(saved);
        List<Episode> rows = flag.getEpisodes();
        int position = -1;
        for (int i = 0; i < rows.size(); i++) {
            Episode row = rows.get(i);
            if (!id.equals(SourceUrl.original(row.getUrl()))) continue;
            // No parent label was persisted. Don't guess among multiple parents or inject a
            // saved child into a different raw row when the original is already expanded.
            if (position != -1 || SourceUrl.isResolved(row.getUrl())) return;
            position = i;
        }
        if (position == -1) return;
        Episode parent = rows.get(position);
        String selected = SourceUrl.restore(saved, parent.getUrl());
        if (selected == null) return;
        Episode child = Episode.create(history.getVodRemarks(), parent.getDesc(), selected);
        child.setExpansionParent(new Episode.ExpansionParent(parent, false));
        history.setEpisodeUrl(selected);
        rows.set(position, child);
    }
}
