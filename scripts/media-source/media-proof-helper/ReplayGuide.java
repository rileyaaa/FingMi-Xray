package org.fingmi593.wholeproof;

import java.util.List;

/** Play command must target the actual focused, visible authored archive row. */
final class ReplayGuide {
    static final String PAST="Atlas Replay Past", FUTURE="Atlas Replay Future";
    static final java.util.regex.Pattern CLOCK=
        java.util.regex.Pattern.compile("(?:[01][0-9]|2[0-3]):[0-5][0-9] ~ (?:[01][0-9]|2[0-3]):[0-5][0-9]");
    record Row(String title,String time,GuideRows.Box frame,GuideRows.Box titleFrame,GuideRows.Box timeFrame,
               boolean focused,boolean clickable,boolean enabled) {}
    private static boolean safe(GuideRows.Box pane,Row row) {
        return row!=null&&row.time!=null&&row.frame!=null&&row.titleFrame!=null&&row.timeFrame!=null&&
            CLOCK.matcher(row.time).matches()&&
            pane.contains(row.frame)&&row.frame.contains(row.titleFrame)&&row.frame.contains(row.timeFrame);
    }
    static boolean pastFocused(GuideRows.Box pane,List<Row> ordered) {
        if(pane==null||ordered==null||ordered.size()!=2)return false;
        var past=ordered.get(0);var future=ordered.get(1);
        return safe(pane,past)&&safe(pane,future)&&PAST.equals(past.title)&&FUTURE.equals(future.title)&&
            !past.time.equals(future.time)&&past.frame.bottom()<=future.frame.y()&&
            past.focused&&past.clickable&&past.enabled&&!future.focused;
    }
}
