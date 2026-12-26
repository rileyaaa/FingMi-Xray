"""Synthetic log-only assertions. No device access, no mutable crash data."""
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

D = Path(__file__).resolve().parent
P = runpy.run_path(str(D / "native-crash-summary.py"))
classify = P["classify"]
T = runpy.run_path(str(D.parent / "media-source/tv-emulator-test.py"))
PKG=P["PACKAGE"]
THREAD="12-18 00:13:46.282  2130  2130 F DEBUG   : "
PID="345124"
SECRET="never-log-private-host.tld"
BUILDID="ab115ca6222a6788cf75bf0017ad9986a2efd829"

def body(pid=PID, name=PKG, signal="signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0000000000000002 (read)", frames=None):
    if frames is None:
        frames=(f"#00 pc 00000000000100aa  /data/app/{SECRET}/base.apk!lib/arm64-v8a/libgojni.so (runtime.vdsoFindVersion+20) (BuildId: {BUILDID})",
                f"#01 pc 000000000032abcd  /system/lib64/libndk_translation.so ({SECRET}) (BuildId: invalid)",
                f"#02 pc 000000000032cdab  /system/lib64/{SECRET}.so",
                "#03 pc ffffffffffff0000  /system/lib64/libc.so")
    return "\n".join(THREAD+s for s in (P["BEGIN"],"ABI: 'x86_64'",f"pid: {pid}, tid: 378, name: owner executor >>> {name} <<<",signal,*frames))

out=classify(body(),PID)
assert out==("NATIVE_OWNED SIGSEGV SEGV_MAPERR","NATIVE_FAULT_NULL_PAGE","NATIVE_TOMBSTONE_ABI X86_64",
             f"NATIVE_FRAME 00 GO pc=000100aa id={BUILDID} mark=GO_VDSO_VERSION",
             "NATIVE_FRAME 01 TRANSLATOR pc=0032abcd id=UNAVAILABLE"),out
assert SECRET not in repr(out) and PID not in repr(out) and "ffffffffffff0000" not in repr(out)
print("PASS KNOWN_MODULE_ONLY_AND_NULL_PAGE_NO_ABSOLUTE_ADDRESS")
for label,text,pid in (
    ("WRONG_PID",body(pid="345125"),PID),
    ("FOREIGN_PACKAGE_PREFIX",body(name=PKG+".notours"),PID),
    ("FOREIGN_PROCESS",body(name=PKG+":fingmi_xray"),PID),
    ("AMBIGUOUS_IDENTITY",body()+"\n"+body(),PID),
    ("WRONG_LOG_TAG",body().replace("F DEBUG","I Main_"),PID),
    ("UNKNOWN_SIGNAL",body(signal="signal 11 (SIGILL), code 1 (SEGV_MAPERR), fault addr 0x2"),PID),
    ("INVALID_EXPECTED",body(),PID+"\n"),
    ("MISSING_EXPECTED",body(),None),
    ("OVERSIZED",body()+"x"*(256*1024),PID),
    ("NO_TOMBSTONE_BOUNDARY",body().replace(P["BEGIN"],"short"),PID),
):
    assert classify(text,pid)==(),label
    print("PASS",label)
assert classify(body(name=PKG+":fingmi_xray"),PID,core=True)==out
assert classify(body(pid="345125")+"\n"+body(),PID)==out
assert classify(body(frames=("#00 pc 0000badx /tmp/libgojni.so",)),PID)==out[:3]
unknown=classify(body(signal="signal 4 (SIGILL), code 97 (UNRECOGNIZED), fault addr 0xeeeeeeee"),PID)
assert unknown[0]=="NATIVE_OWNED SIGILL CODE_OTHER" and "NATIVE_FAULT_NULL_PAGE" not in unknown
print("PASS MIXED_RECORDS FILTERED_HEX AND_UNRECOGNIZED_SIGNAL_CODE")

f=T["verify_same_process"]
for stage in ("OFFLINE","SAVE","UNSCOPED"):
    calls=[];messages=[]
    def adb(*a,**kw):
        calls.append(a)
        return SimpleNamespace(returncode=0,stdout=body() if "crash" in a else "")
    with patch.dict(f.__globals__,adb=adb,shell=lambda *a,**kw:SimpleNamespace(returncode=1,stdout=""),
                    print=lambda *a:messages.append(a)):
        try:f(PID,stage)
        except T["Stop"]:pass
        else:raise AssertionError("process change was accepted")
    assert [x for x in calls if "crash" in x]==([("logcat","-d","-b","crash","-v","threadtime","-t","220")] if stage!="UNSCOPED" else [])
    assert SECRET not in repr(messages) and PID not in repr(messages)
    assert ("NATIVE_FRAME" in repr(messages))==(stage!="UNSCOPED")
    print("PASS RUNNER_SCOPE",stage)
print("NATIVE_SCOPED_LOG 15/15; synthetic logs, no device")

fresh=P["new_draft_crash"]
draft=body(name=PKG+":fingmi_draft")
earlier=body()+"\n"
assert fresh(earlier,earlier+draft)==out
assert fresh(draft,draft)==()
assert fresh(earlier,draft)==()
assert fresh("",body(name=PKG+":fingmi_latency"))==()
assert fresh("",body(name=PKG+":fingmi_xray"))==()
assert fresh("",body())==()
assert fresh("",draft+"\n"+draft)==()
assert fresh(None,draft)==()
assert classify(draft,PID)==()
assert classify(draft,PID,draft=True,core=True)==()
print("NEW_DRAFT_CRASH 10/10; synthetic logs only")

# A verifier crash or a pending-trust reply never satisfies the exact valid-draft gate.
g=T["draft_result"]
valid="草稿格式有效；沒有儲存或連線。"
for result in (valid,"草稿格式有效，但尚未確認憑證；沒有儲存或連線。","原生驗證服務未回應或已中斷；未儲存，請保留草稿。"):
    messages=[];samples=iter(("",draft))
    def select(label,predicate,scroll):
        if not predicate({"text":result}):raise T["Stop"]("missing")
    with patch.dict(g.__globals__,find=select,draft_crash_buffer=lambda:next(samples),tap=lambda _:None,
                    verify_same_process=lambda *a:None,time=SimpleNamespace(sleep=lambda _:None),
                    print=lambda *a:messages.append(a)):
        try:g(PID,"OFFLINE",None,"OFFLINE_VALID",valid,4)
        except T["Stop"]:assert result!=valid
        else:assert result==valid
    assert ("DRAFT_WORKER" in repr(messages))==(result!=valid)
    assert SECRET not in repr(messages) and PID not in repr(messages)
r=T["review_synthetic_pin"]
for mode in ("accept","reject","wrong","duplicate","disabled"):
    pressed=[]
    prompt="請用管理者提供的 SHA-256 核對。此畫面未連線，也未驗證伺服器。\n\n"+"\n".join(["a"*16]*4)
    nodes=[{"text":t,"enabled":"true"} for t in ("核對憑證 SHA-256",prompt,"取消","已核對，繼續儲存")]
    if mode=="wrong":nodes[1]["text"]=prompt[:-1]+"b"
    if mode=="duplicate":nodes.append(nodes[-1])
    if mode=="disabled":nodes[-1]["enabled"]="false"
    with patch.dict(r.__globals__,ui=lambda:nodes,tap=pressed.append):
        try:r(mode!="reject")
        except T["Stop"]:assert mode in ("wrong","duplicate","disabled") and not pressed
        else:assert mode in ("accept","reject") and pressed==[nodes[2 if mode=="reject" else 3]]
print("DRAFT_STATUS_AND_PIN_CONTROLS 8/8; no device")
