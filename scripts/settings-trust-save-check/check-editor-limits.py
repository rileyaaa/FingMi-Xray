# SPDX-License-Identifier: GPL-3.0-only
"""Run the production TV draft filter on a host JDK, without a clipboard or real data."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]
source = (root / "app/src/leanback/java/com/fingmi593/tv/TvXraySettings.java").read_text(encoding="utf-8")
begin = source.index("    private static EditText field(")
end = source.index("\n    }", begin) + 6
field_code = source[begin:end]
wrapper = r"""
import com.fingmi593.policy.DraftInput;

class EditorLimits {
    interface InputFilter {
        CharSequence filter(CharSequence source, int start, int end, CharSequence dest, int from, int to);
    }
    static class Activity {}
    static class LinearLayout { void addView(TextView v) {} }
    static class InputType {
        static final int TYPE_CLASS_TEXT=1, TYPE_TEXT_FLAG_NO_SUGGESTIONS=2,
                TYPE_TEXT_VARIATION_PASSWORD=4, TYPE_TEXT_FLAG_MULTI_LINE=8;
    }
    static class View { static final int IMPORTANT_FOR_AUTOFILL_NO=2; }
    static class android { static class os { static class Build {
        static class VERSION { static final int SDK_INT=37; }
    }}}
    static class TextView {
        String message;
        TextView(Activity activity) {}
        void setText(String text) { message = text; }
    }
    static class EditText extends TextView {
        InputFilter filter;
        EditText(Activity activity) { super(activity); }
        void setSingleLine(boolean single) {
            if (single) filter = (s, a, b, d, f, t) -> b - a > 5000 ? s.subSequence(a, a + 5000) : null;
        }
        void setInputType(int kind) {}
        void setSaveEnabled(boolean enabled) {}
        void setImportantForAutofill(int value) {}
        void setFilters(InputFilter[] filters) {
            if (filters.length > 1) throw new AssertionError();
            filter = filters.length == 0 ? null : filters[0];
        }
        @Override void setText(String text) {
            CharSequence result = filter == null ? null : filter.filter(text, 0, text.length(), "", 0, 0);
            super.setText(result == null ? text : result.toString());
        }
    }
    FIELD
    static int checks;
    static void test(int length, String old, int left, int right, String insert, boolean fits) {
        Activity host = new Activity();
        TextView status = new TextView(host);
        EditText field = field(host, new LinearLayout(), status, "fixture", old, length, length != 4096);
        if (!field.message.equals(old) || status.message != null) throw new AssertionError("initial draft");
        String source = "skip" + insert + "skip";
        CharSequence change = field.filter.filter(source, 4, source.length() - 4, old, left, right);
        String next = old.substring(0, left) + (change == null ? insert : change) + old.substring(right);
        String expected = fits ? old.substring(0, left) + insert + old.substring(right) : old;
        if (!next.equals(expected) || fits != (status.message == null))
            throw new AssertionError("wrong replacement/feedback for case " + checks);
        checks++;
    }
    static int padded;
    static void full(int limit,String old,String raw,String expected){
        Activity host=new Activity();
        TextView status=new TextView(host);
        EditText field=field(host,new LinearLayout(),status,"fixture",old,limit,true);
        String source="skip"+raw+"skip";
        CharSequence changed=field.filter.filter(source,4,source.length()-4,old,0,old.length());
        String actual=changed==null ? raw : changed.toString();
        if(actual.equals(expected)&&(status.message==null)==!expected.equals(old))padded++;
    }
    static void outerSpace(){
        String old="12".repeat(32), pin="ab".repeat(32);
        String seed="vless://00000000-0000-4000-8000-000000000001@media.invalid:443?security=tls#";
        String link=seed+"x".repeat(DraftInput.LIMIT-seed.length());
        for(String pad:new String[]{" ","\r\n","\t","\u00a0","\u3000"}){
            full(64,old,pad+pin.toUpperCase(java.util.Locale.ROOT)+pad,pin);
            full(64,"",pin+pad,pin);
            full(64,old,pad+pin+"a",old);
            full(16384,seed,pad+link+pad,link);
            full(16384,"",link+pad,link);
            full(16384,seed,pad+link+"台",seed);
            full(16384,seed,pad+link.substring(1)+pad,seed);
        }
        System.out.println("EDITOR_PADDED "+padded+"/35 host filter only");
        if(padded!=35)throw new AssertionError("whole field paste");
    }
    public static void main(String[] args) {
        // The first 64 characters of a longer paste can be a well-formed but wrong fingerprint.
        test(64, "00".repeat(32), 0, 64, "11".repeat(32) + "f", false);
        test(64, "12", 0, 1, " " + "ab".repeat(32), false);
        test(64, "12", 0, 2, " ".repeat(65), false);
        test(4096, "rules", 0, 5, " " + "a".repeat(4096), false);
        for (int limit : new int[]{64, 4096, 16384}) {
            String full = "x".repeat(limit);
            test(limit, "", 0, 0, full, true);
            test(limit, "", 0, 0, full + "a", false);
            test(limit, full, 0, limit, full + "a", false);
            test(limit, full, 0, limit, full, true);
            test(limit, full, 5, 7, "AB", true);
            test(limit, full, 5, 7, "ABC", false);
            test(limit, full, 8, 9, "🎬", false);
            test(limit, full, 8, 10, "🎬", true);
            test(limit, full, 0, 0, "z", false);
            test(limit, full, 1, 3, "", true);
            test(limit, full + "extra", 0, 1, "", true);
        }
        System.out.println("EDITOR_LIMITS " + checks + " JVM_FILTER_ONLY");
        outerSpace();
    }
}
"""
with TemporaryDirectory() as d:
    fixture = Path(d) / "EditorLimits.java"
    fixture.write_text(wrapper.replace("FIELD", field_code, 1), encoding="utf-8")
    policy = root / "tv-extension/src/main/java/com/fingmi593/policy/DraftInput.java"
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-encoding", "UTF-8", "-Xlint:all,-classfile,-options", "-Werror", "-proc:none", "-d", d,
                    str(policy), str(fixture)], check=True)
    subprocess.run(["java", "-Dfile.encoding=UTF-8", "-cp", d, "EditorLimits"], check=True)
