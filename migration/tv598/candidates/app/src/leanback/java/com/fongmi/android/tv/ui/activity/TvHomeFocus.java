package com.fongmi.android.tv.ui.activity;

import android.os.Bundle;
import android.view.View;

import androidx.leanback.widget.BaseGridView;
import androidx.leanback.widget.HorizontalGridView;
import androidx.leanback.widget.ItemBridgeAdapter;
import androidx.leanback.widget.ListRow;
import androidx.leanback.widget.ListRowPresenter;
import androidx.leanback.widget.ObjectAdapter;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.bean.Func;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Vod;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Objects;

/** Ordinary Home focus only. A row position is not the identity of a restored card. */
final class TvHomeFocus {

    private static final String STATE = "tv.home.semantic_focus";

    enum Kind { TITLE, FUNCTION, HISTORY, RECOMMENDATION }
    enum Outcome { DONE, RETRY, MISSING }

    record Target(Kind kind, int catalog, int function, String source, String site, String key, String role, long created) {
        boolean sameCatalog(int current, String currentSource, String currentSite) {
            return switch (kind) {
                case TITLE, FUNCTION -> true;
                case HISTORY -> catalog == current && Objects.equals(source, currentSource);
                case RECOMMENDATION -> catalog == current && Objects.equals(source, currentSource) && Objects.equals(site, currentSite);
            };
        }
    }

    private record Location(int row, int child, Object rowItem, Object card) {}

    private TvHomeFocus() {}

    // A normal source edit can retain Config.id. Use only its opaque local
    // identity, never the potentially sensitive source URL in saved state.
    static String catalogSource(String url) {
        return nonempty(url) ? fingerprint(url) : null;
    }

    private static String fingerprint(String value) {
        try {
            byte[] bytes = MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
            char[] hex = new char[bytes.length * 2];
            for (int i = 0; i < bytes.length; i++) {
                hex[i * 2] = Character.forDigit((bytes[i] & 0xff) >>> 4, 16);
                hex[i * 2 + 1] = Character.forDigit(bytes[i] & 0xf, 16);
            }
            return new String(hex);
        } catch (NoSuchAlgorithmException unavailable) {
            return null;
        }
    }

    static void save(Bundle state, Target target) {
        if (target == null) return;
        Bundle saved = new Bundle();
        saved.putString("kind", target.kind().name());
        saved.putInt("catalog", target.catalog());
        saved.putInt("function", target.function());
        saved.putString("source", target.source());
        saved.putString("site", target.site());
        saved.putString("key", target.key());
        saved.putString("role", target.role());
        saved.putLong("created", target.created());
        state.putBundle(STATE, saved);
    }

    static Target restore(Bundle state) {
        Bundle saved = state == null ? null : state.getBundle(STATE);
        if (saved == null) return null;
        String name = saved.getString("kind");
        if (name == null) return null;
        try {
            Kind kind = Kind.valueOf(name);
            int catalog = saved.getInt("catalog", -1);
            int function = saved.getInt("function", 0);
            String source = saved.getString("source"), site = saved.getString("site"), key = saved.getString("key"), role = saved.getString("role");
            long created = saved.getLong("created");
            return switch (kind) {
                case TITLE -> new Target(kind, -1, 0, null, null, null, null, 0);
                case FUNCTION -> function != 0 ? new Target(kind, -1, function, null, null, null, null, 0) : null;
                case HISTORY -> catalog >= 0 && validSource(source) && nonempty(key) ? new Target(kind, catalog, 0, source, null, key, null, created) : null;
                case RECOMMENDATION -> catalog >= 0 && validSource(source) && nonempty(site) && nonempty(key) && validSource(role)
                        ? new Target(kind, catalog, 0, source, site, key, role, 0) : null;
            };
        } catch (IllegalArgumentException ignored) {
            return null;
        }
    }

    private static boolean nonempty(String value) {
        return value != null && !value.isEmpty();
    }

    private static boolean validSource(String source) {
        return source != null && source.matches("[0-9a-f]{64}");
    }

    private static String part(String value) {
        return value == null ? "-1:" : value.length() + ":" + value;
    }

    private static String recommendationRole(Vod vod, boolean index) {
        // Follow the actual ordinary Home click semantics and existing in-place
        // recommendation replacement contract. A direct movie may change its label,
        // but an index card's name is its search argument, not just display text.
        String action = vod.getAction();
        String query = index && !nonempty(action) ? vod.getName() : "";
        return fingerprint((vod.isFolder() ? "folder:" : "card:") + (index ? "index:" : "vod:")
                + part(vod.getSiteKey()) + part(action) + part(query));
    }

    private static Target target(Object item, int catalog, String source, String site, boolean index) {
        if (item instanceof Func func) return new Target(Kind.FUNCTION, -1, func.getResId(), null, null, null, null, 0);
        if (nonempty(source) && item instanceof History history && history.getCid() == catalog && history.ownsHistoryStore() && nonempty(history.getKey()))
            return new Target(Kind.HISTORY, catalog, 0, source, null, history.getKey(), null, history.getCreateTime());
        if (nonempty(source) && item instanceof Vod vod && nonempty(site) && nonempty(vod.getId())) {
            String role = recommendationRole(vod, index);
            if (role != null) return new Target(Kind.RECOMMENDATION, catalog, 0, source, site, vod.getId(), role, 0);
        }
        return null;
    }

    private static boolean matches(Target desired, Object item, int catalog, String source, String site, boolean index) {
        // Only fingerprint a recommendation whose id can actually match.
        if (desired.kind() == Kind.RECOMMENDATION && (!(item instanceof Vod vod) || !desired.key().equals(vod.getId()))) return false;
        if (desired.kind() != Kind.RECOMMENDATION && item instanceof Vod) return false;
        return desired.equals(target(item, catalog, source, site, index));
    }

    static Target capture(View title, BaseGridView recycler, ObjectAdapter rows, int catalog, String source, String site, boolean index) {
        if (title.hasFocus() && title.isAttachedToWindow() && title.isShown() && title.isEnabled())
            return new Target(Kind.TITLE, -1, 0, null, null, null, null, 0);
        View focused = recycler.findFocus();
        if (focused == null || rows == null) return null;
        ItemBridgeAdapter.ViewHolder row = bound(recycler, recycler.findContainingViewHolder(focused));
        if (row == null) return null;
        int position = row.getBindingAdapterPosition();
        if (position >= rows.size()) return null;
        Object current = rows.get(position);
        if (current instanceof ListRow list) {
            if (row.getItem() != list) return null;
            HorizontalGridView children = children(row);
            if (children == null) return null;
            ItemBridgeAdapter.ViewHolder child = bound(children, children.findContainingViewHolder(focused));
            if (child == null || !child.itemView.isEnabled() || child.getBindingAdapterPosition() >= list.getAdapter().size()) return null;
            return boundTarget(child.getItem(), list.getAdapter().get(child.getBindingAdapterPosition()), catalog, source, site, index);
        }
        return row.itemView.isEnabled() ? boundTarget(row.getItem(), current, catalog, source, site, index) : null;
    }

    private static Target boundTarget(Object displayed, Object current, int catalog, String source, String site, boolean index) {
        Target target = target(current, catalog, source, site, index);
        if (target == null || !target.equals(target(displayed, catalog, source, site, index))) return null;
        // Recommendations require the actual current item, not a recycled
        // instance with the same provider id. Functions/history have stable
        // semantic identity even when their unchanged holder is retained.
        return current instanceof Vod && current != displayed ? null : target;
    }

    private static boolean sameRecommendationId(Target desired, Object item) {
        return desired.kind() == Kind.RECOMMENDATION && item instanceof Vod vod && desired.key().equals(vod.getId());
    }

    private static Location locate(ObjectAdapter rows, Target desired, int catalog, String source, String site, boolean index) {
        Location found = null;
        int sameIds = 0;
        for (int i = 0; i < rows.size(); i++) {
            Object row = rows.get(i);
            if (row instanceof ListRow list) {
                ObjectAdapter items = list.getAdapter();
                for (int j = 0; j < items.size(); j++) {
                    Object item = items.get(j);
                    if (sameRecommendationId(desired, item) && ++sameIds > 1) return null;
                    if (!matches(desired, item, catalog, source, site, index)) continue;
                    if (found != null) return null;
                    found = new Location(i, j, row, item);
                }
            } else {
                if (sameRecommendationId(desired, row) && ++sameIds > 1) return null;
                if (matches(desired, row, catalog, source, site, index)) {
                    if (found != null) return null;
                    found = new Location(i, -1, row, row);
                }
            }
        }
        return found;
    }

    private static ItemBridgeAdapter.ViewHolder bound(BaseGridView grid, RecyclerView.ViewHolder holder) {
        if (!(holder instanceof ItemBridgeAdapter.ViewHolder item) || item.getBindingAdapter() != grid.getAdapter()
                || item.getBindingAdapterPosition() < 0 || !item.itemView.isAttachedToWindow()
                || !item.itemView.isShown()) return null;
        return item;
    }

    private static HorizontalGridView children(ItemBridgeAdapter.ViewHolder row) {
        if (!(row.getPresenter() instanceof ListRowPresenter presenter)
                || !(presenter.getRowViewHolder(row.getViewHolder()) instanceof ListRowPresenter.ViewHolder holder)) return null;
        HorizontalGridView grid = holder.getGridView();
        return grid.getAdapter() == holder.getBridgeAdapter() ? grid : null;
    }

    static Outcome focus(View title, BaseGridView recycler, ObjectAdapter rows, Target desired, int catalog, String source, String site, boolean index) {
        if (desired == null || !desired.sameCatalog(catalog, source, site)) return Outcome.MISSING;
        if (!recycler.isAttachedToWindow() || !recycler.isShown()) return Outcome.RETRY;
        if (desired.kind() == Kind.TITLE) return title.isAttachedToWindow() && title.isShown()
                && title.isEnabled() && title.isFocusable() && title.requestFocus() ? Outcome.DONE : Outcome.RETRY;
        Location at = locate(rows, desired, catalog, source, site, index);
        if (at == null) return Outcome.MISSING;
        ItemBridgeAdapter.ViewHolder row = bound(recycler, recycler.findViewHolderForAdapterPosition(at.row()));
        if (at.child() < 0) {
            if (row == null || row.getBindingAdapterPosition() != at.row()
                    || !desired.equals(boundTarget(row.getItem(), at.card(), catalog, source, site, index))) {
                recycler.setSelectedPosition(at.row());
                return Outcome.RETRY;
            }
            return row.itemView.isEnabled() && row.itemView.requestFocus() ? Outcome.DONE : Outcome.RETRY;
        }
        if (row == null || row.getBindingAdapterPosition() != at.row() || row.getItem() != at.rowItem()) {
            recycler.setSelectedPosition(at.row());
            return Outcome.RETRY;
        }
        HorizontalGridView grid = children(row);
        if (grid == null) return Outcome.MISSING;
        if (!grid.isAttachedToWindow() || !grid.isShown()) return Outcome.RETRY;
        ItemBridgeAdapter.ViewHolder child = bound(grid, grid.findViewHolderForAdapterPosition(at.child()));
        if (child == null || child.getBindingAdapterPosition() != at.child()
                || !desired.equals(boundTarget(child.getItem(), at.card(), catalog, source, site, index))) {
            grid.setSelectedPosition(at.child());
            return Outcome.RETRY;
        }
        return child.itemView.isEnabled() && child.itemView.requestFocus() ? Outcome.DONE : Outcome.RETRY;
    }
}
