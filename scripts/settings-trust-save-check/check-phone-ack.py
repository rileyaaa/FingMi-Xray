# SPDX-License-Identifier: GPL-3.0-only
"""Offline, synthetic legacy forms and a still-editable local TV draft. No listener or network."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
base = root / "app/src/main/java/com/fongmi/android/tv/server"
policy = root / "tv-extension/src/main/java/com/fingmi593/policy"
action = (base / "process/Action.java").read_text(encoding="utf-8")
nano = (base / "Nano.java").read_text(encoding="utf-8")


def method(source, signature):
    body, = re.findall(r"(?ms)^    " + re.escape(signature) + r" \{.*?^    \}", source)
    return body


parser, = re.findall(r"(?ms)^    private (?:boolean|void) parse\(.*?^    \}", nano)
java = """
package com.fingmi593.tv;
import java.util.*;
import static com.fingmi593.tv.EditorOwnerContract.*;
import static com.fingmi593.tv.EditorProjection.*;
interface Process {
    boolean isRequest(PhoneAck.IHTTPSession session, String path);
    PhoneAck.Response doResponse(PhoneAck.IHTTPSession session, String path, Map<String,String> files);
}
class PhoneAck implements Process {
    enum Method { GET, POST }
    record IHTTPSession(Method getMethod, Map<String,String> getParms, boolean interrupted) {
        String getUri(){return "/action";}
        Map<String,String> getHeaders(){return Map.of();}
        void parseBody(Map<String,String> files) throws java.io.IOException {
            if (interrupted) throw new java.io.IOException("fixture-interrupted");
        }
    }
    record Response(Status status, String text) {
        enum Status { OK, CONFLICT, BAD_REQUEST, INTERNAL_ERROR }
    }
    static class TextUtils { static boolean isEmpty(String s) { return s == null || s.isEmpty(); } }
    class Nano {
        final List<Process> process = List.of(PhoneAck.this);
        static final class Ocr {
            static boolean isRequest(String path) {return false;}
            Response serve(IHTTPSession s,String path){throw new AssertionError();}
        }
        final Ocr ocr = new Ocr();
        static class Device {static Object get(){throw new AssertionError();}}
        static class LiveConfig {static String getResp(){throw new AssertionError();}}
        Response getAssets(String path){throw new AssertionError();}
        Response doResponse(Process job,IHTTPSession s,String path,Map<String,String> files) {
            return job.doResponse(s,path,files);
        }
        static final String MIME_PLAINTEXT = "text/plain";
        static Response newFixedLengthResponse(Response.Status status, String mime, String text) {
            return new Response(status,text);
        }
""" + "\n".join(method(nano, "public static Response " + x) for x in (
    "ok()", "ok(String text)", "error(String text)", "error(Response.Status status, String text)"
)) + method(nano, "public Response serve(IHTTPSession session)") + """
""" + parser + """
    }
    final List<String> jobs = new ArrayList<>();
    private Response onSync(Map<String,String> p) { jobs.add("sync"); return Nano.ok(); }
    private Response onRefresh(Map<String,String> p) { jobs.add("refresh"); return Nano.ok(); }
""" + "\n".join('    private void on%s(Map<String,String> p) { jobs.add("%s"); }' % (name.capitalize(), name)
        for name in ("file", "push", "cast", "search", "setting", "control", "danmaku")) + """
""" + method(action, "public boolean isRequest(IHTTPSession session, String url)") + """
""" + action[action.index("    public Response doResponse("):action.index("    private void onFile(")] + """
    Response send(Method method, Map<String,String> input, boolean interrupted) {
        return new Nano().serve(new IHTTPSession(method, input, interrupted));
    }
    public static void main(String[] args) {
        var app = new PhoneAck();
        var store = new TvXrayStore();
        var saved = new TvXrayStore.Value(TrustWitness.NORMAL,"","old group","old station",false,true,false);
        store.value=saved;
        var tv = new EditorProjection(saved);
        tv.groups.setText("本機分組");
        tv.channels.setText("本機頻道");
        tv.builtin.setChecked(true);
        int total = 0, rejected = 0;
        for (String name : List.of("xray", "xrayLiveRules")) {
            var fields = name.equals("xray") ? Map.of("link","fixture-link")
                    : Map.of("groups","fixture-group","channels","fixture-channel");
            var incomplete = new HashMap<>(fields);
            incomplete.put("do", name.substring(0,name.length()-1));
            var blank = new HashMap<>(fields);
            blank.put("do", "");
            var whole = new HashMap<>(fields);
            whole.put("do", name);
            // The legacy form appends "do" after its payload. Simulate a reader
            // stopping before, during or after that field, and a failed read.
            for (var input : List.of(Map.of("do",name),whole,
                    Map.of("do",name,"groups","","channels",""),fields,blank,incomplete,
                    Map.<String,String>of())) {
                boolean interrupted = input.isEmpty();
                Response receipt = app.send(Method.POST, input, interrupted);
                var expected = name.equals(input.get("do")) ? Response.Status.CONFLICT : Response.Status.BAD_REQUEST;
                total++;
                if (receipt.status == expected && !receipt.text.contains("fixture-")) rejected++;
                if (!app.jobs.isEmpty() || store.writes!=0 || store.value!=saved || hasWork()
                        || !tv.groups.text.equals("本機分組") || !tv.channels.text.equals("本機頻道")
                        || !tv.builtin.isChecked() || !tv.status.text.isEmpty())
                    throw new AssertionError("unexpected TV mutation");
            }
        }
        int partial = 0;
        for (String job : List.of("search","file","push","cast","setting","control","danmaku","sync","refresh")) {
            // Simulate a failed body read with a valid-looking action already present.
            var failed = app.send(Method.POST, Map.of("do",job,"word","fixture-interrupted"), true);
            if (failed.status == Response.Status.BAD_REQUEST && !failed.text.contains("fixture-")
                    && app.jobs.isEmpty()) partial++;
            app.jobs.clear();
            var ordinary = app.send(Method.POST, Map.of("do",job,"word","ordinary"), false);
            if (ordinary.status != Response.Status.OK || !app.jobs.equals(List.of(job)))
                throw new AssertionError("ordinary dispatch changed: " + job);
            app.jobs.clear();
        }
        if (app.send(Method.GET,Map.of(),false).status!=Response.Status.OK || !app.jobs.isEmpty())
            throw new AssertionError("unrelated GET changed");
        tv.draft(true,store);
        work().run();
        ui();
        tv.close();
        var reopened = new EditorProjection(store.read().value());
        if (store.writes!=1 || !reopened.groups.text.equals("本機分組") || !reopened.channels.text.equals("本機頻道")
                || !reopened.builtin.isChecked() || !saved.link().equals(reopened.link.text))
            throw new AssertionError("explicit local TV edit/save failed");
        reopened.close();
        System.out.println("TV_LEGACY_PHONE_REJECT_PASS "+rejected+"/"+total
                +" partial-rejected="+partial+"/9 known-actions=9/9 GET=unchanged local-draft=preserved local-save=1; JVM only");
        if (rejected!=total || partial!=9) throw new AssertionError("incomplete phone form reported success");
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "PhoneAck.java"
    src.write_text(java, encoding="utf-8")
    editor = Path(tmp) / "EditorProjection.java"
    subprocess.run([sys.executable, "-I", here / "extract-methods.py", root, editor, "--host-owner"], check=True)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-source", "17", "-target", "17", "-encoding", "UTF-8", "-Xlint:all,-options", "-Werror",
                    "-d", tmp, src, editor, here / "host/EditorOwnerContract.java",
                    *(policy / (name + ".java") for name in ("ChannelRules","BuiltInStations","DraftInput","SettingsEpoch"))],
                   check=True)
    result = subprocess.run(["java", "-cp", tmp, "com.fingmi593.tv.PhoneAck"], capture_output=True, text=True)
    if "fixture-" in result.stdout + result.stderr:
        raise AssertionError("phone input in captured output")
    print(result.stdout, end="")
    if result.returncode:
        raise AssertionError("phone or editor check failed")
