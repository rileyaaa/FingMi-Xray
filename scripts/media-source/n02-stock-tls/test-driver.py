"""Exact stock actor commands and real peer TLS; Android remains a substitute."""
from pathlib import Path
import tempfile,runpy,time,unittest
from types import SimpleNamespace

D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"driver.py"))
F=runpy.run_path(str(D/"fixture.py"))
T=runpy.run_path(str(D/"test-journey.py"),run_name="tv_n02_fixture_shapes")
REF=D.parent
SESSION=runpy.run_path(str(REF/"v06-profile/session-release.py"))
PROOF=runpy.run_path(str(REF/"tv-ci-media-proof.py"))
P=M["PKG"]
EMPTY="\n".join((M["HEADER"],"","0 sessions listeners.","Global priority session is null",
   "User Records:","Record for full_user=0","  Volume key long-press listener: null",
   "  Volume key long-press listener package: null","  Media key listener: null",
   "  Media key listener package: null","  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
   "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
   "  Last MediaButtonReceiver: null","  Media button session is null",
   "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)",""))

class Guest:
    def __init__(self,site,a,fault=""):
        self.t=25.;self.site=site;self.audit=a;self.fault=fault
        self.mode="Home";self.keys=[];self.leaf=None
        self.xml='<?xml version="1.0" encoding="UTF-8"?>'+T["view"]()
    def now(self):return self.t
    def sleep(self,d):self.t+=d
    def sh(self,*args,timeout=3,check=True):
        assert timeout>0
        self.t+=.025
        def out(t="",rc=0):return t if check else SimpleNamespace(returncode=rc,stdout=t)
        if args==("dumpsys","window"):
            n,key=("HomeActivity","abcdef") if self.mode=="Home" else ("VideoActivity","abccdd")
            return out(f"mCurrentFocus=Window{{{key} u0 {P}/.ui.activity.{n}}}\n")
        if args==("pidof",P):
            return out("88" if self.fault=="pid_changed" and self.mode=="Video" else "42")
        if args==("dumpsys","media_session"):
            if self.fault=="unknown_state" and self.mode=="Video":return out(EMPTY.rsplit("Audio playback",1)[0])
            return out(EMPTY)
        if args==("dumpsys","activity","services",M["SERVICE"]):
            if "BACK" in self.keys and self.fault=="service_remains":return out("Activity manager unknown output")
            return out("\n".join(M["SERVICE_ABSENT"]))
        if args[:6]==("am","start","-W","-a","android.intent.action.VIEW","-d"):
            assert check is False and self.mode=="Home" and not self.keys
            assert args[6:]==(self.site,"-t","video/mp4","--es","title","Atlas593","-n",M["EXTERNAL"])
            self.keys.append("VIEW");self.mode="Video"
            if self.fault!="no_peer":
                try:T["F"]["Proof"].read(None,self.site,False)
                except T["F"]["URLError"] as e:assert type(e.reason).__name__=="SSLCertVerificationError"
                for _ in range(120):
                    if self.audit.read().cert_refused:break
                    time.sleep(.002)
            return out("Status: ok\n")
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            assert check is False and self.mode=="Video" and self.keys==["VIEW"]
            self.keys.append("BACK");self.mode="Home"
            return out()
        assert M["S"]["FILE"].fullmatch(args[-1]) and check is False
        if args[0]=="test":return out(rc=0 if args[1]=="-e" and self.leaf==args[-1] else 1)
        if args[:2]==("uiautomator","dump"):
            assert self.leaf is None
            self.leaf=args[-1];return out("UI hierchary dumped to allowed path")
        if args[:3]==("stat","-c","%s"):
            assert self.leaf==args[-1];return out(str(len(self.xml.encode()))+"\n")
        if args[0]=="cat":
            assert self.leaf==args[-1];return out(self.xml)
        if args[:2]==("rm","-f"):
            assert self.leaf==args[-1];self.leaf=None;return out()
        raise AssertionError(args)

class Test(unittest.TestCase):
    def trial(self,kind="",failure=None):
        with tempfile.TemporaryDirectory(prefix="n02-driver-tls-") as tmp:
            cert,key,data,sha=F["create"](Path(tmp))
            with M["R"]["serve"](cert,key,data,digest=sha,size=len(data)) as (url,s):
                d=Guest(url,s,kind)
                a=M["Actor"](d.sh,url,SESSION,PROOF,160.,177.,now=d.now,sleep=d.sleep)
                f=[]
                if failure:
                    with self.assertRaisesRegex(ValueError,failure):M["J"]["run"](a,s,f.append,160.,identical_stock=True)
                else:self.assertTrue(M["J"]["run"](a,s,f.append,160.,identical_stock=True))
                self.assertIsNone(d.leaf)
                return d,f
    def test_normal_view_certificate_alert_owned_compact_error_back(self):
        d,f=self.trial()
        self.assertEqual((d.keys,tuple(f)),(["VIEW","BACK"],M["J"]["STEPS"]))
    def test_no_peer_or_different_pid_or_incomplete_session_never_sends_back(self):
        for kind,err in (("no_peer","ALERT_NOT_WITNESSED"),("pid_changed","VISIBLE_ERROR_NOT_WITNESSED"),
                         ("unknown_state","REJECTION_NOT_ISOLATED")):
            with self.subTest(kind=kind):
                d,f=self.trial(kind,err)
                self.assertEqual((d.keys,f),(["VIEW"],[]))
    def test_ordinary_back_by_itself_is_not_service_release(self):
        d,f=self.trial("service_remains","NORMAL_BACK_OR_RELEASE_NOT_WITNESSED")
        self.assertEqual((d.keys,tuple(f)),(["VIEW","BACK"],M["J"]["STEPS"][:2]))
if __name__=="__main__":unittest.main(verbosity=2)
