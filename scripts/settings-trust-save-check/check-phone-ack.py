# SPDX-License-Identifier: GPL-3.0-only
"""Replay legacy TV form dispatch against the real 593 Action/Nano methods offline."""
from pathlib import Path
import re
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv/server"
action = (base / "process/Action.java").read_text(encoding="utf-8")
nano = (base / "Nano.java").read_text(encoding="utf-8")


def method(source, signature):
    body, = re.findall(r"(?ms)^    " + re.escape(signature) + r" \{.*?^    \}", source)
    return body


java = """
import java.util.Map;
class PhoneAck {
    interface IHTTPSession { Map<String, String> getParms(); }
    record Response(Status status, String text) { enum Status { OK, CONFLICT, INTERNAL_ERROR } }
    static class TextUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } }
    static class Nano {
        static final String MIME_PLAINTEXT = "text/plain";
        static Response newFixedLengthResponse(Response.Status status, String mime, String text) {
            return new Response(status,text);
        }
""" + "\n".join(method(nano, "public static Response " + x) for x in (
    "ok()", "ok(String text)", "error(String text)", "error(Response.Status status, String text)"
)) + """
    }
    int jobs;
    private Response onSync(Map<String, String> params) { throw new AssertionError(); }
    private Response onRefresh(Map<String, String> params) { throw new AssertionError(); }
    private void doJob(String param, Map<String, String> params) { jobs++; }
""" + method(action, "public boolean isRequest(IHTTPSession session, String url)") + """
""" + method(action, "public Response doResponse(IHTTPSession session, String url, Map<String, String> files)") + """
    Response send(Map<String, String> input) {
        IHTTPSession session = () -> input;
        if (!isRequest(session, "/action")) throw new AssertionError("not routed");
        return doResponse(session, "/action", Map.of());
    }
    public static void main(String[] args) {
        var app = new PhoneAck();
        int total = 0, rejected = 0;
        for (String name : new String[]{"xray", "xrayLiveRules"}) {
            for (var input : java.util.List.of(Map.of("do", name),
                    Map.of("do", name, "link", "fixture-link"),
                    Map.of("do", name, "groups", "fixture-group", "channels", "fixture-channel"))) {
                Response receipt = app.send(input);
                total++;
                if (receipt.status == Response.Status.CONFLICT && !receipt.text.contains("fixture-")) rejected++;
            }
        }
        int leaked = app.jobs;
        var ordinary = app.send(Map.of("do", "search", "word", "ordinary"));
        if (ordinary.status != Response.Status.OK || app.jobs != leaked+1)
            throw new AssertionError("unrelated action changed");
        if (leaked != 0 || rejected != total)
            throw new AssertionError("rejected=" + rejected + "/" + total + ", fell through=" + leaked);
        System.out.println("TV_LEGACY_PHONE_REJECT_PASS " + rejected + "/" + total
                + " search-dispatch=unchanged; LAN/phone input NOT_RUN");
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "PhoneAck.java"
    src.write_text(java, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-source", "17", "-target", "17", "-Xlint:all,-options", "-Werror",
                    "-d", tmp, str(src)], check=True)
    subprocess.run(["java", "-cp", tmp, "PhoneAck"], check=True)
