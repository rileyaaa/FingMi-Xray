"""Offline candidate-entry controls: fail closed before first ordinary UI action."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest import TestCase,main

B=run_path(str(Path(__file__).with_name("bridge-stock-only.py")))
FAKE_VERSION=995
SOURCE="a"*40; SHA="5"*64
who=dict(run="105932",attempt="1",source=SOURCE,job="android-test")
LEAF="/data/app/~~fakea/com.fongmi.android.tv--test/base.apk"
CI={"A06_UA_OUTBOUND_VERSION":FAKE_VERSION,"A06_UA_OUTBOUND_STEPS":{B["CASE"]:B["W"]["FACTS"]}}
class T(TestCase):
 def admission(self,f,dest=None):
    log=[]
    rt=dict(who)
    if f=="attempt":rt["attempt"]="2"
    d=dict(identity=rt,phase="ANDROID_READY",v=FAKE_VERSION,final=None,
        tests={B["ABI"]:dict(apk_sha256=SHA,install="VERIFIED",cases={B["CASE"]:"STARTED"},proof={})})
    if f=="wrong case":d["tests"][B["ABI"]]["cases"]={"A06_USER_AGENT":"STARTED"}
    if f=="prior result":d["tests"][B["ABI"]]["proof"]={"A06_USER_AGENT":["EARLIER"]}
    if f=="runner":d["phase"]="RUNNER_READY"
    if f=="other sha":d["tests"][B["ABI"]]["apk_sha256"]="3"*64
    def shell(*a,timeout):
        log.append(a)
        if a[0]=="getprop":
            ver=B["PLATFORM"][B["SDK"].index(a[1])]
            return "28" if f=="wrong API" and a[1]==B["SDK"][0] else ver
        if a[0]=="pm":return "package:"+(LEAF if f!="bad path" else "/data/app/../base.apk")
        if a[0]=="sha256sum":return (SHA if f!="bad bytes" else "4"*64)+"  "+LEAF
        if a[0]=="pidof":return "501"
        raise AssertionError(a)
    tv={"PKG":B["PKG"],"shell":shell}
    args=(CI,tv,SimpleNamespace(who=rt,load=lambda:d),B["ABI"],SHA,
          FAKE_VERSION if f!="old profile" else 94,800. if f!="late" else 699.)
    params=dict(ports=lambda:[(1,"lo")] if f!="foreign net" else [(1,"lo"),(2,"eth0")],clock=lambda:0.)
    if dest is None: self.assertEqual(B["admitted"](*args,**params)[0],"501")
    else:
        with self.assertRaisesRegex(ValueError,"^A06_UA_WIRE_"+dest+"$"):B["admitted"](*args,**params)
        if dest in ("STOCK_ADMISSION","TIME_ADMISSION"):self.assertEqual(log,[])
 def test_positive(self):self.admission("")
 def test_admission_refuses_launch_before_identity(self):
    cases={"attempt":"STOCK_ADMISSION","wrong case":"STOCK_ADMISSION","prior result":"STOCK_ADMISSION",
           "runner":"STOCK_ADMISSION","other sha":"STOCK_ADMISSION","late":"TIME_ADMISSION",
           "old profile":"STOCK_ADMISSION","foreign net":"STOCK_ADMISSION","wrong API":"API30_TRANSLATED_STOCK",
           "bad path":"PACKAGE_PATH","bad bytes":"PACKAGE_SHA"}
    for f,k in cases.items():
        with self.subTest(f): self.admission(f,k)
 def test_scoped_reverse_ownership_cleanup(self):
    for kind in ("normal","wrong","occupied","lost"):
        with self.subTest(kind):
            rows=["adb tcp:17001 tcp:17001"] if kind=="occupied" else [];calls=[]
            def adb(*a,timeout):
                calls.append(a[1]);port="tcp:17000"
                if a[1]=="--list":return "\n".join(rows)
                if a[1]=="--no-rebind":
                    assert a[2:]==(port,port)
                    if kind=="lost":raise TimeoutError("ADB may have opened the port")
                    rows.append(f"adb {port} "+("tcp:18888" if kind=="wrong" else port))
                elif a[1]=="--remove":
                    assert a[2:]==(port,) and kind=="normal"; rows.clear()
                else:raise AssertionError(a)
            def act():
                with B["opened"]({"adb":adb},17000): pass
            if kind=="normal":act();self.assertFalse(rows);self.assertEqual(calls.count("--remove"),1)
            elif kind=="lost":
                with self.assertRaises(TimeoutError):act()
            else:
                with self.assertRaises(ValueError):act()
                self.assertNotIn("--remove",calls)
            self.assertLessEqual(calls.count("--no-rebind"),1)

if __name__=="__main__":main(verbosity=2)
