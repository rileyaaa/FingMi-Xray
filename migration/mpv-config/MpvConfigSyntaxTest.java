/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer;

import java.util.Arrays;

/** Pure Java lexical fixture, not the native MPV config evaluator. */
public final class MpvConfigSyntaxTest {
    private static int count;

    private static void check(boolean condition) {
        if (!condition) throw new AssertionError("case " + count);
        count++;
    }

    public static void main(String[] args) {
        MpvConfigSyntax.Result r = MpvConfigSyntax.parse("\ufeff# comment\r\n --hwdec = auto # note\r\n"
                + "pause\nno-resume-playback\nsub-fonts-dir='a#b' # note\n"
                + "title=\"hello # world\"\nmsg-level=  all=warn   # comment\n"
                + "[movie] # note\nsub-fonts-dir=%6%\u4e2d\u6587 # utf8\n"
                + "[default]\ninclude=~~/extra.conf\nprofile=movie\n"
                + "title=%0%\ntext=%+3%\u4e2d\n");
        check(r.invalidLines.isEmpty());
        check(r.entries.size() == 11);
        check(r.entries.get(0).line == 2 && r.entries.get(0).name.equals("hwdec") && r.entries.get(0).value.equals("auto"));
        check(r.entries.get(1).value.isEmpty());
        check(r.entries.get(2).name.equals("no-resume-playback"));
        check(r.entries.get(3).value.equals("a#b"));
        check(r.entries.get(4).value.equals("hello # world"));
        check(r.entries.get(5).value.equals("all=warn"));
        check(r.entries.get(6).profile.equals("movie") && r.entries.get(6).value.equals("\u4e2d\u6587"));
        check(r.entries.get(7).profile.equals("default") && r.entries.get(7).name.equals("include"));
        check(r.entries.get(8).name.equals("profile") && r.entries.get(8).value.equals("movie"));
        check(r.entries.get(9).value.isEmpty());
        check(r.entries.get(10).value.equals("\u4e2d"));
        MpvConfigSyntax.Result bad = MpvConfigSyntax.parse("[bad\nname='unterminated\nname=\"ok\"junk\n"
                + "name=%2%\u4e2d\nname=%99%short\nname=%-1%a\nname=%999999999999%a\n"
                + "[ok]junk\nname with-space=1\n=1\nname=%x%y\nname=%1%ab\nvalid=yes\n");
        check(bad.invalidLines.equals(Arrays.asList(1,2,3,4,5,6,7,8,9,10,11,12)));
        check(bad.entries.size() == 1 && bad.entries.get(0).name.equals("valid"));
        StringBuilder errors = new StringBuilder();
        for (int i = 0; i < 17; i++) errors.append("bad='\n");
        errors.append("valid=yes\n");
        check(MpvConfigSyntax.parse(errors).invalidLines.size() == 17);
        check(MpvConfigSyntax.parse(errors).entries.isEmpty());
        try {
            r.entries.clear();
            throw new AssertionError("mutable entries");
        } catch (UnsupportedOperationException expected) { count++; }
        try {
            MpvConfigSyntax.parse("name=\ud800");
            throw new AssertionError("invalid UTF-16 accepted");
        } catch (IllegalArgumentException expected) { count++; }
        System.out.println("PASS_MPV_CONFIG_LEXICAL_JVM " + count + " NOT_NATIVE_PROFILE_INCLUDE_OR_HOST_COMPILE");
    }
}
