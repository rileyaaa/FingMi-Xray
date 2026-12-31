package androidx.media3.common;

import androidx.media3.exoplayer.TvChapters;
import java.util.List;

/** Navigation uses the source-backed chapter catalog and its playback ownership checks. */
public final class ChapterNavigation {
    private ChapterNavigation() {}
    public static int getSelectedIndex(Player player) {
        for (MediaChapter chapter : new TvChapters().get(player)) if (chapter.selected) return chapter.index;
        return C.INDEX_UNSET;
    }
    public static boolean selectIndex(Player player, int index) {
        TvChapters catalog = new TvChapters();
        for (MediaChapter chapter : catalog.get(player)) if (chapter.index == index) return catalog.select(player, chapter);
        return false;
    }
    public static boolean step(Player player, boolean forward, long restartThresholdMs) {
        if (player == null || restartThresholdMs < 0) return false;
        TvChapters catalog = new TvChapters();
        List<MediaChapter> chapters = catalog.get(player);
        int selected = -1;
        for (int i = 0; i < chapters.size(); i++) if (chapters.get(i).selected) { selected = i; break; }
        if (selected < 0) return forward && !chapters.isEmpty() && catalog.select(player, chapters.get(0));
        if (!forward && player.getCurrentPosition() - chapters.get(selected).timeUs / 1000 > restartThresholdMs)
            return catalog.select(player, chapters.get(selected));
        int next = selected + (forward ? 1 : -1);
        return next >= 0 && next < chapters.size() && catalog.select(player, chapters.get(next));
    }
}
