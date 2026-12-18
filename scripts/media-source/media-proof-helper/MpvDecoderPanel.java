package org.fingmi593.wholeproof;

import java.util.Set;

/** Ordinary TV decoder settings: setting readback is not decoder initialization. */
final class MpvDecoderPanel {
    private static final Set<String> AUTO=Set.of("Auto","自動","自动");
    private static final Set<String> HARD=Set.of("Hardware","硬體","硬件","硬解");
    private static final Set<String> SOFTWARE=Set.of("Software","軟體","软件","软解");

    record Row(String label,boolean selected,boolean visible,boolean enabled,boolean focusable,boolean clickable) {
        boolean usable(Set<String> values) {
            return label!=null&&visible&&enabled&&focusable&&clickable&&values.contains(label);
        }
    }

    static String selection(boolean videoOnly,Row auto,Row hard,Row ff) {
        if(!videoOnly||auto==null||hard==null||ff==null||!auto.usable(AUTO)||!hard.usable(HARD)||!ff.usable(SOFTWARE))
            return null;
        int decisions=(auto.selected?1:0)+(hard.selected?1:0)+(ff.selected?1:0);
        return decisions!=1?null:(auto.selected?"AUTO":hard.selected?"HARDWARE":"FFMPEG");
    }
}
