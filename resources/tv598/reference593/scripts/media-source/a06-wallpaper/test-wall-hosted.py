"""Stock ownership adapter tests, no SDK/external executable invoked."""
from copy import deepcopy
from pathlib import Path
import runpy,types,unittest
D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"wall-hosted.py"))
P=S["PKG"]; C=S["CASE"]; ABI=S["ABI"]; VERSION=S["VERSION"]; SHA="1"*64
B=runpy.run_path(str(D.parent/"tv-ci-background.py"))
HOME=PKG=P+"/.ui.activity.HomeActivity"

def base():
    who={"run":"4199","attempt":"1","source":"a"*40,"job":"android-test"}
    row={"install":"VERIFIED","apk_sha256":SHA,"cases":{C:"STARTED"},"proof":{}}
    return who,{"identity":who.copy(),"tests":{ABI:row},"v":VERSION,"phase":"ANDROID_READY","final":None}
class Test(unittest.TestCase):
    def test_display_geometry_retains_effective_landscape_size(self):
        for txt,expect in (("Physical size: 640x1280",(1280,640)),
                           ("Physical size: 640x1280\nOverride size: 1280x720",(1280,720)),
                           ("Physical size: 720x720",None),
                           ("Physical size: 1200x1900\nOverride size: 720x1280\nOverride size: 1920x1080",None)):
            self.assertEqual(S["geometry"](txt),expect)
    def test_identity_before_any_wallpaper_actuation(self):
        who,doc=base()
        ci={"A06_WALL_VERSION":VERSION,"A06_WALL_STEPS":{C:S["J"]["STEPS"]}}
        def run(w,d,network=("lo",),prefix=S["PLATFORM"],cap=510.):
            sh=lambda _,k,timeout: prefix[S["SDK"].index(k)]
            tv={"PKG":P,"shell":sh,"adb":lambda *_,**k:""}
            return S["admitted"](ci,tv,types.SimpleNamespace(who=w,load=lambda:d),ABI,SHA,VERSION,cap,
                clock=lambda:20.,interfaces=lambda:tuple(enumerate(network)),identity=lambda *a:"5002")
        self.assertEqual(run(who,doc),"5002")
        for k,v in (("phase","AVD_READY"),("tests",{}),("final","NOT_RUN"),("v",98)):
            diff=deepcopy(doc);diff[k]=v
            with self.subTest(k=k),self.assertRaisesRegex(ValueError,"A06_WALL_STOCK_SCOPE"):run(who,diff)
        for network,prefix,cap in ((("lo","eth0"),S["PLATFORM"],520.),(("lo",),("28","1","libndk_translation.so","1"),520.),
                                   (("lo",),S["PLATFORM"],480.)):
            with self.subTest(network=network,prefix=prefix,cap=cap),self.assertRaisesRegex(ValueError,"A06_WALL_STOCK_"):
                run(who,doc,network,prefix,cap)
    def test_real_framework_record_parser_not_fake_top_window_selection(self):
        def check(changed="",extra=""):
            seen=[]
            def shell(*a,timeout):
                if a==("dumpsys","window","displays"):
                    seen.append(1)
                    tag="cd" if changed=="window" and len(seen)>1 else "ab"
                    return f"mCurrentFocus=Window{{{tag} u0 {HOME}}}"
                if a==("pidof",P):return "5003" if changed=="pid" else "5002"
                if a==("dumpsys","activity","activities"):
                    return ("ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)\n"+
                        f"   topResumedActivity: ActivityRecord{{c1 u0 {HOME} t42}}\n"+
                        f"   * Hist #0: ActivityRecord{{c1 u0 {HOME} t42}}\n"+extra)
                if a==("wm","size"):return "Physical size: 720x1280"
                raise AssertionError(a)
            return S["home_owner"](shell,B,"5002")
        self.assertEqual(check(),((5002,"ab:c1","HomeActivity"),(1280,720)))
        for k in ("window","pid"):self.assertIsNone(check(k))
        self.assertIsNone(check(extra=f"   * Hist #1: ActivityRecord{{c1 u0 {HOME} t42}}\n"))
    def test_exact_stock_app_readback_untampered(self):
        leaf="/data/app/~~synthetic/local/base.apk"
        def shell(*cmd,timeout):
            if cmd[:1]==("pm",):return "package:"+leaf
            if cmd[:1]==("sha256sum",):return SHA+"  "+leaf
            if cmd[:1]==("pidof",):return "5002"
            raise AssertionError(cmd)
        self.assertEqual(S["stock_identity"](shell,SHA),"5002")
        for word,token in (("pm","package:/data/app/../bad/base.apk"),("sha256sum","2"*64+" "+leaf),("pidof","5002 6003")):
            with self.subTest(word=word),self.assertRaisesRegex(ValueError,"PACKAGE_"):
                S["stock_identity"](lambda *cmd,timeout:token if cmd[0]==word else shell(*cmd,timeout=timeout),SHA)

    def test_real_bounded_adb_contract_checks_ack_and_cleanup(self):
        live=S["checked_module"](D.parent,"tv-ci-live-import.py")
        for case in ("clear","late","bad_ack","preowned","still_present","foreign_after"):
            now=[100.]; entries=[]; calls=[]
            if case=="preowned":entries.append("serial tcp:5391 tcp:5391")
            def adb(*args,timeout):
                calls.append(args)
                if args==("reverse","--list"):return "\n".join(entries)
                if args==("reverse","--no-rebind","tcp:5390","tcp:5390"):
                    entries.append("serial tcp:5390 tcp:5390")
                    if case=="late":now[0]=111.
                    return "!unverified!" if case=="bad_ack" else "5390"
                if args==("reverse","--remove","tcp:5390"):
                    if case!="still_present":entries.clear()
                    return ""
                raise AssertionError(args)
            a=live["Bound"]({"adb":adb},110.,lambda:now[0],lambda _:None)
            c=live["Bound"]({"adb":adb},140.,lambda:now[0],lambda _:None)
            def task():
                with S["owned_route"](a,c,5390):
                    if case=="foreign_after":entries.append("serial tcp:5391 tcp:5391")
            if case=="clear":task()
            else:
                with self.subTest(case=case),self.assertRaises(ValueError):task()
            self.assertEqual(("reverse","--remove","tcp:5390") in calls,case in ("clear","late","still_present"))
            if case in ("clear","late"):self.assertEqual(entries,[])
            if case=="preowned":self.assertEqual(len(calls),1)
if __name__=="__main__":unittest.main(verbosity=2)
