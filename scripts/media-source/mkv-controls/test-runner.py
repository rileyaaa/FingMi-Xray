"""Full isolated dispatch through the actual 593 runner with a fake ADB boundary."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import socket
import tempfile
from types import SimpleNamespace as N
from unittest.mock import Mock, patch

D=Path(__file__).resolve().parent
Q=runpy.run_path(str(D/"test-tail.py"))
K=runpy.run_path(str(D.parent/"test-tv-ci-mkv-only.py"))
PROJECT=D.parents[2]
Mode=K["MODE"]
P,ABI="com.fongmi.android.tv",K["ABI"]

def check(assets,who):
    s,T,G,C,F=K["load"](PROJECT)
    mkv=T["MEDIA_ASSETS"]["load_assets"](assets,who,mkv_only=True)
    runpy.run_path(str(s/"tv-ci-pinned-media.py"))["attest_staged"](mkv,mkv_only=True)
    assert C["version_for_mode"](Mode)==123
    R=Q["R"]; GUEST=Q["F"]
    class Tv(F.Scenario):
        def __init__(self,label,raw):
            super().__init__(label,raw)
            self.backs=0;self.centers=0;self.paths=set()
        def shell(self,*a,**kw):
            if a==("getprop","ro.kernel.qemu"):return "1"
            if a==("getprop","ro.build.version.sdk") and self.name=="WRONG_API":return "29"
            if a==("dumpsys","window","windows"):return GUEST["windows"]()
            if a==("dumpsys","window","displays"):
                if self.active:return GUEST["snapshot"]("Video","aa" if self.name=="CHANGED" and self.backs else "7a","8a")
                return GUEST["snapshot"]("Home","9a","ba")
            if a==("dumpsys","activity","services",R["SERVICE"]):
                if self.name=="LINGERING_SERVICE" and self.backs==2:
                    return ("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  User 0 active services:\n"
                            "  * ServiceRecord{a u0 "+R["SERVICE"]+"}")
                return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)"
            if a[:7]==("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER"):
                self.trace.append(("shell",*a));self.home=True;return "Status: ok" if kw.get("check",True) else N(returncode=0,stdout="Status: ok")
            if a==("dumpsys","media_session") and self.active is None:
                return GUEST["session"](False)
            if a==("dumpsys","media_session"):
                raw=super().shell(*a,**kw)
                return raw.replace("Media button session is "+P+"/","Media button session is synthetic.foreign/")
            if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
                assert self.active and self.backs==0
                self.trace.append(("shell",*a));self.centers+=1
                assert self.centers in (1,2)
                if self.name=="IGNORE_PAUSE":return N(returncode=0,stdout="")
                change="paused" if self.centers==1 else "resumed"
                if change=="resumed" and self.name=="RESUME_DENIED":return N(returncode=1,stdout="")
                self.transport=change;self.transport_samples=0
                return N(returncode=0,stdout="")
            if a==("input","dpad","keyevent","KEYCODE_BACK"):
                assert self.centers==2 and self.transport=="resumed"
                self.trace.append(("shell",*a));self.backs+=1
                if self.backs==2:self.active=None;self.home=True
                return N(returncode=0,stdout="")
            if a[:2]==("uiautomator","dump"):
                self.trace.append(("shell","uiautomator","dump"))
                self.paths.add(a[2]);return N(returncode=0,stdout="UI hierchary dumped to: "+a[2])
            if a[0]=="cat":
                assert self.backs==1 and a[1] in self.paths
                return N(returncode=0,stdout=Q["tree"](title="Other" if self.name=="WRONG_COMPACT_TITLE" else "AtlasMKVProof"))
            if a[:2]==("rm","-f"):
                assert a[2] in self.paths
                self.paths.remove(a[2]);return N(returncode=0,stdout="")
            if a[:6]==("am","instrument","-w","-r","-e","mode") and a[6]=="OWNED_FULLSCREEN":
                self.trace.append(("shell",*a));self.controls.append(a[6])
                return N(returncode=0,stdout=("INSTRUMENTATION_STATUS: probe=OWNED_FULLSCREEN_READY\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
                        if self.name!="WRONG_FOCUS" else "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"))
            if a[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
                out=super().shell(*a,**kw)
                self.media_delivery.request_begin();self.media_delivery.request_end()
                if self.name=="TRUNCATED_BODY":self.media_delivery.ranges["/tracks.mkv"]=[(0,100)]
                return out
            return super().shell(*a,**kw)
    rows={
        "OK":(2,2,"VERIFIED"),"WRONG_API":(0,0,None),"APK_PIN":(0,0,None),
        "TRUNCATED_BODY":(0,0,None),"WRONG_FOCUS":(0,0,None),
        "IGNORE_PAUSE":(1,0,None),"RESUME_DENIED":(2,0,None),
        "WRONG_COMPACT_TITLE":(2,1,"ASSERTION_NOT_MET"),"CHANGED":(2,1,"ASSERTION_NOT_MET"),
        "LINGERING_SERVICE":(2,2,"ASSERTION_NOT_MET"),
    }
    for label,(centers,backs,done) in rows.items():
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();pair=root/"media-pair";pair.mkdir(mode=0o700)
            fresh=b"PK\x03\x04v123 fake APK only";n=Tv(label,fresh)
            helper=b"PK\x03\x04test-only fake helper"
            (pair/(ABI+".apk")).write_bytes(fresh)
            (pair/"signed-pair.json").write_text(json.dumps(dict(identity=who,sha256={ABI:"9"*64 if label=="APK_PIN" else n.sha})))
            (pair/"media-helper.apk").write_bytes(helper)
            (pair/"media-helper.json").write_text(json.dumps(dict(identity=who,size=len(helper),sha256=n.helper_pin)))
            receipt=C["Receipt"](root/"r",who);receipt.start(media=True,mkv_only=True,mkv_owned=True)
            receipt.advance("RUNNER_READY");receipt.advance("AVD_READY")
            forbid=Mock(side_effect=AssertionError("SCOPE_NOT_MKV"))
            with patch.dict(T["isolated"].__globals__,REPORT=receipt,adb=n.adb,shell=n.shell,wait=n.wait,
                    probe=Mock(),sdk_tools=Mock(),call=Mock(),time=N(monotonic=n.clock,sleep=n.sleep),
                    **dict.fromkeys(("batch","manifest","resume_suite","qr_suite","media_suite","draft_suite",
                                     "xray_setup","xray_switch","one_worker","core_state","make_clip"),forbid)), \
                   patch.dict(G,loopback=n.server),patch.dict(T["CUE"],run=forbid), \
                   patch.dict(T["MEDIA_ASSETS"],load_assets=Mock(return_value=mkv)), \
                   patch.object(T["sp"],"Popen",return_value=n.proc), \
                   patch.object(socket,"if_nameindex",return_value=[(1,"lo")]), \
                   contextlib.redirect_stdout(io.StringIO()) as transcript:
                try:T["isolated"](root/"phone-avd",root,pair,mode=Mode)
                except T["Stop"] as e:fail=C["failure"](str(e))
                else:fail=None
            forbid.assert_not_called();receipt.finish(fail);body=receipt.load()
            obs=body["tests"][ABI]["observations"];out=body["tests"][ABI]["cases"]
            assert (n.centers,n.backs,obs.get("MEDIA_MKV_BACK_RELEASE"))==(centers,backs,done), \
                (label,fail,body["phase"],out,n.centers,n.backs,obs,n.trace[-12:],transcript.getvalue()[-1400:])
            assert not n.paths and not any("KEYCODE_MEDIA_" in arg for t in n.trace for arg in t)
            assert all(t==("shell",*F.view("MKV")) for t in n.trace if t[:6]==("shell","am","start","-W","-a","android.intent.action.VIEW"))
            assert set(out)<={"MEDIA_HOME","MEDIA_MKV"}
            assert (body["final"]=="VERIFIED_MKV_OWNED_CONTROL")== (label=="OK")
            assert (receipt.folder/"receipt.json").stat().st_size<=8192
            print("MKV_OWNED_RUNNER_FAKE",label,body["final"],"D_PAD",n.centers,"BACK",n.backs,"JSON",(receipt.folder/"receipt.json").stat().st_size)
    print("MKV_OWNED_RUNNER_FAKE_PASS",len(rows),"NO_ANDROID")
    # Match successful initial HTTP ranges in the real bounded loopback handler.
    from urllib.request import Request, ProxyHandler, build_opener
    client=build_opener(ProxyHandler({}))
    env={**T,"adb": lambda *a,**kw: None}
    with G["loopback"](env,mkv["MKV"]) as (server,url):
        addr=url+"/tracks.mkv"
        with client.open(Request(addr,method="HEAD"),timeout=4) as res:
            assert res.status==200 and res.read()==b""
        assert not server.media_delivery.initial_body("/tracks.mkv")
        for lo,hi in ((32768,65535),(0,32767)):
            with client.open(Request(addr,headers={"Range":f"bytes={lo}-{hi}"}),timeout=4) as res:
                assert res.status==206 and res.read()==mkv["MKV"]["/tracks.mkv"][lo:hi+1]
            # read() can complete before ThreadingHTTPServer records its write.
            # The test rereads counters for at most one second, never a new request.
            from time import monotonic, sleep
            wanted=(1,1) if lo else (2,2)
            cut=monotonic()+1.
            while server.media_delivery.traffic()!=wanted and monotonic()<cut:sleep(.01)
            assert server.media_delivery.traffic()==wanted
            assert server.media_delivery.initial_body("/tracks.mkv")== (lo==0)
    print("MKV_INITIAL_BODY_LOOPBACK", "HEAD excluded; completed noncontiguous then contiguous ranges verified")

if __name__=="__main__":
    import argparse, os
    os.umask(0o077)
    a=argparse.ArgumentParser();a.add_argument("assets",type=Path)
    check(a.parse_args().assets,K["WHO"])
