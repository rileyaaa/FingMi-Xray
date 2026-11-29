package androidx.media3.common.text;

import static org.junit.Assert.*;

import com.fongmi.android.tv.utils.SubtitleOffsetUtil;
import org.junit.Test;

public final class SubtitleOffsetHostTest {
    @Test public void fixedTvShiftsAndRejectsOverflow() {
        SubtitleOffsets initial = new SubtitleOffsets(100, -200);
        assertEquals(new SubtitleOffsets(150, -200), SubtitleOffsetUtil.shift(initial, 50, true, false));
        assertEquals(new SubtitleOffsets(100, -150), SubtitleOffsetUtil.shift(initial, 50, false, true));
        assertEquals(new SubtitleOffsets(150, -150), SubtitleOffsetUtil.shift(initial, 50, true, true));
        assertEquals(initial, SubtitleOffsetUtil.shift(initial, 50, false, false));
        assertEquals(new SubtitleOffsets(300000, -200),
                SubtitleOffsetUtil.shift(initial, 299900, true, false));
        assertNull(SubtitleOffsetUtil.shift(initial, 299901, true, false));
        assertNull(SubtitleOffsetUtil.shift(initial, Long.MAX_VALUE, true, true));
        assertNull(SubtitleOffsetUtil.shift(initial, Long.MIN_VALUE, true, true));
    }
}
