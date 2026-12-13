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
wrapper = """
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
    public static void main(String[] args) {
        // The first 64 characters of a longer paste can be a well-formed but wrong fingerprint.
        test(64, "00".repeat(32), 0, 64, "11".repeat(32) + "f", false);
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
    }
}
"""
with TemporaryDirectory() as d:
    fixture = Path(d) / "EditorLimits.java"
    fixture.write_text(wrapper.replace("FIELD", field_code, 1), encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(fixture)], check=True)
