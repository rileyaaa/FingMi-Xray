"""Real synthetic TCP and exact Android policy/receipt with an ordinary device double."""
import contextlib
from hashlib import sha256
from http.client import HTTPConnection
import io
from pathlib import Path
import runpy
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
HOST=runpy.run_path(str(HERE/"hosted.py"))
WIRE=runpy.run_path(str(HERE/"live-cache-wire.py"))
UI=runpy.run_path(str(HERE/"cache-readback.py"))
GUIDE=runpy.run_path(str(BASE/"tv-ci-live-guide.py"))
SIGN=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
RELEASE=runpy.run_path(str(BASE/"v06-profile/session-release.py"))
SERVICE=runpy.run_path(str(BASE/"l05-channel/release.py"))
PROOF=runpy.run_path(str(BASE/"tv-ci-media-proof.py"))
ABI,CASE,PKG=HOST["ABI"],HOST["CASE"],HOST["PKG"]
PIN=sha256(b"isolated fake APK").hexdigest()
WHO={"run":"932","attempt":"1","source":"a"*40,"job":"android-test"}
SET=("34",PKG,".ui.activity.SettingActivity")
HOME=("12",PKG,".ui.activity.HomeActivity")
LIVE=("23",PKG,".ui.activity.LiveActivity")

DUMP=("MEDIA SESSION SERVICE (dumpsys media_session)\n\n0 sessions listeners.\n"
      "Global priority session is null\nUser Records:\nRecord for full_user=0\n"+
      "".join(k+("0 listener(s)" if k.endswith("added ") else "null")+"\n" for k in RELEASE["USER_FIELDS"])+
      "  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n")
SVC="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)"
NONCE="a060ca43e5931001"
CLIP=(BASE/"p10-external/res/raw/p10_control.mp4").read_bytes()

def fetch(origin,method,path,headers=None):
    u=urlsplit(origin)
    with contextlib.closing(HTTPConnection("127.0.0.1",u.port,timeout=2)) as c:
        c.request(method,path,headers=headers or {})
        b=c.getresponse()
        return b.status,b.read()

class Clock:
    def __init__(self):self.now=2000.;self.lock=threading.Lock()
    def read(self):
        with self.lock:self.now+=.002;return self.now
    def advance(self,n):
        with self.lock:self.now+=n

class Reverse:
    def __init__(self):self.port=None;self.actions=[]
    def adb(self,*args,**kwargs):
        self.actions.append(args)
        if args[:2]==("reverse","--no-rebind"):
            assert self.port is None and args[2]==args[3]
            self.port=args[2];return ""
        if args==("reverse","--remove",self.port):
            self.port=None;return SimpleNamespace(returncode=0)
        raise AssertionError(args)

@contextlib.contextmanager
def listener(clock,r):
    with WIRE["serve"]({"adb":r.adb},GUIDE,CLIP,NONCE,epoch=1789913100,zone=0,clock=clock.read) as bundle:
        yield bundle

class WireAndCycle(unittest.TestCase):
    def test_two_true_range_transactions_and_distinct_same_source_title(self):
        q=Clock();r=Reverse()
        with listener(q,r) as (source,path,book):
            first=fetch(source,"GET",path);self.assertEqual(first[0],200)
            self.assertTrue(first[1].startswith(b'#EXTM3U x-tvg-url='))
            self.assertIn(b'/atlas-guide.xml',first[1])
            self.assertIn(b'Fixture0',first[1])
            for level,expected in ((0,b"Atlas One Current"),(1,b"Atlas Two Current")):
                marked=book.arm(level)
                begin=fetch(source,"GET",WIRE["GUIDE"])
                self.assertEqual(begin[0],200);self.assertIn(expected,begin[1])
                if level: self.assertNotIn(b"Atlas One Current",begin[1])
                self.assertEqual(fetch(source,"GET",WIRE["CLIP"],{"Range":"bytes=0-199"})[0],206)
                self.assertFalse(WIRE["covered"](book.snapshot(),WIRE["CLIP"],level,marked,len(CLIP)))
                tail=fetch(source,"GET",WIRE["CLIP"],{"Range":"bytes=200-"})
                self.assertEqual(tail,(206,CLIP[200:]))
                self.assertTrue(WIRE["covered"](book.snapshot(),WIRE["CLIP"],level,marked,len(CLIP)))
            self.assertEqual(fetch(source,"GET",path),first)
            faces=book.guide(UI["GuideReceipt"])
            self.assertEqual(len(faces),2)
            self.assertNotEqual(faces[0].digest,faces[1].digest)
        self.assertIsNone(r.port)
        self.assertEqual(len(r.actions),2)
    def test_early_guide_and_head_are_not_fresh_proof(self):
        for issue in ("EARLY","HEAD","RANGE","IN_FLIGHT"):
            with self.subTest(issue=issue):
                q=Clock();r=Reverse()
                with listener(q,r) as (source,path,book):
                    if issue=="EARLY":
                        self.assertEqual(fetch(source,"GET",WIRE["GUIDE"])[0],404)
                        with self.assertRaisesRegex(ValueError,"EARLY_MEDIA"):book.arm(0)
                    else:
                        book.arm(0)
                        if issue=="HEAD":self.assertEqual(fetch(source,"HEAD",WIRE["GUIDE"]),(404,b""))
                        elif issue=="RANGE":self.assertEqual(fetch(source,"GET",WIRE["GUIDE"],{"Range":"bytes=0-20"}),(416,b""))
                        else:
                            token,_=book.begin(WIRE["GUIDE"],"GET")
                        face=book.guide(UI["GuideReceipt"])
                        self.assertEqual(len(face),1)
                        self.assertFalse(face[0].complete)
                        if issue=="IN_FLIGHT":book.finish(token,404,(),False)
                        with self.assertRaisesRegex(ValueError,"EARLY_EPG"):book.arm(1)
                self.assertIsNone(r.port)
    def test_exact_programme_and_back_context_require_two_live_releases(self):
        for fault in ("","UNRELEASED","INVALID_GUIDE","STALE_CLOCK","WRONG_MEDIA_TITLE","WRONG_OWNER"):
            with self.subTest(fault=fault):
                q=Clock();r=Reverse()
                with listener(q,r) as (source,path,book):
                    f=Guest(q,source,book,fault)
                    args=(f,f,f.controls,book,WIRE,UI["GuideReceipt"],HOST["isolated_proof"](PROOF),
                          RELEASE["complete_stack_absent"],SERVICE["service_status"],
                          0,len(CLIP),HOME,f.pid,q.read()+280,q.read)
                    if fault:
                        with self.assertRaisesRegex(ValueError,"^A06_CACHE_"):HOST["cycle"](*args)
                    else:
                        self.assertTrue(HOST["cycle"](*args))
                        self.assertEqual(f.keys,["DPAD_CENTER","DPAD_RIGHT","BACK","BACK"])
                        self.assertGreaterEqual(f.released,2)
                self.assertIsNone(r.port)

class Guest:
    def __init__(self,q,source,book,fault):
        self.q,self.source,self.book,self.fault=q,source,book,fault
        self.pid="681"; self.page=HOME;self.shape="NOPANE";self.keys=[];self.released=0
    def owns(self,pkg,page):
        return self.page if self.page[1]==pkg and self.page[2].endswith(page) else None
    def screen(self,page):
        assert self.page[2].endswith(page);return self.page
    def wait(self,fn,why,seconds):
        end=self.q.read()+seconds
        while self.q.read()<end:
            result=fn()
            if result:return result
            self.q.advance(.55)
            time.sleep(.0008)
        raise ValueError(why)
    def home_function(self,name,action):
        assert name=="live" and self.page==HOME
        action()
        self.page=LIVE
        assert fetch(self.source,"GET",WIRE["CLIP"])[1]==CLIP
        assert fetch(self.source,"GET",WIRE["GUIDE"])[0]==200
    def controls(self,mode,*,timeout):
        return self.page==LIVE and (
            mode in ("LG_PLAYER","LNAV") and self.shape=="NOPANE" or
            mode=="LG_LIST" and self.shape=="LIST" or
            mode in ("LG_ROWS","LG_SECOND_ROWS") and self.shape=="GUIDE" and self.fault!="INVALID_GUIDE")
    def sh(self,*a,timeout=4):
        now=self.q.read()
        if a==("cat","/proc/uptime"):return f"{now:.2f} 144.20"
        if a==("dumpsys","activity","services",HOST["SERVICE"]):
            self.released+=1
            if self.fault=="UNRELEASED":
                return SVC.replace("(nothing)","* ServiceRecord{ef20 u0 "+HOST["SERVICE"]+"}")
            return SVC
        if a==("dumpsys","media_session"):
            if self.page==HOME:return DUMP
            actual="Fixture0" if self.fault!="WRONG_MEDIA_TITLE" else "Fixture1"
            tick=123 if self.fault=="STALE_CLOCK" else int(now*1000)-12
            thispos=max(400,int(now-2000)*1000+500)
            pid="689" if self.fault=="WRONG_OWNER" else self.pid
            return (DUMP+"    label "+PKG+"/label (userId=0)\n"+
                   "      ownerPid="+pid+", ownerUid=10216, userId=0\n      package="+PKG+"\n"+
                   f"      active=true\n      metadata: size=3, description={actual}, null, null\n"+
                   f"      state=PlaybackState {{state=3, position={thispos}, speed=1.0, updated={tick}}}\n")
        raise AssertionError(a)
    def key(self,owner,key):
        self.keys.append(key);assert owner==self.page==LIVE
        if key=="DPAD_CENTER" and self.shape=="NOPANE":self.shape="LIST"
        elif key=="DPAD_RIGHT" and self.shape=="LIST":self.shape="GUIDE";self.q.advance(3.)
        elif key=="BACK" and self.shape=="GUIDE":self.shape="NOPANE"
        elif key=="BACK" and self.shape=="NOPANE":self.page=HOME
        else:raise AssertionError((self.shape,key))

class Batch(unittest.TestCase):
    def test_remote_receipt_requires_real_case_shape_and_cleanup(self):
        for fault,prefix in (("",3),("PARTIAL",1),("DIRTY",3),("LOW",0)):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory(prefix="a06-cache-hosted-") as temp:
                q=Clock(); root=Path(temp); apk=root/"candidate.apk";apk.write_bytes(b"isolated fake APK")
                report=SIGN["Receipt"](root/"proof",WHO)
                report.start(regression=True,a06_cache=True)
                for stage in SIGN["PHASES"][1:]:report.advance(stage)
                current=[False];calls=[];emitted=[]
                def sh(*a,timeout):
                    calls.append(a)
                    assert a==("pm","list","packages",PKG)
                    return "package:"+PKG if current[0] else ""
                def adb(*a,timeout):
                    calls.append(a)
                    assert a==("uninstall",PKG) and current[0]
                    current[0]=False;return "Success"
                def package(abi,file,pin,*,install_timeout):
                    assert abi==ABI and file==apk and pin==PIN and install_timeout==155 and not current[0]
                    current[0]=True
                def clean(*args):
                    return fault!="DIRTY" or not emitted
                @contextlib.contextmanager
                def line(runner,*args):yield runner
                def exercise(tv,media,who,source,file,pin,emit,*args):
                    for stage in HOST["STEPS"][:prefix]:
                        emit(stage);emitted.append(stage)
                    return prefix==3
                stubs={"same_install":lambda sh,pin:pin==PIN and current[0],"fresh":lambda *a:True,
                       "clean_handoff":clean,"line_gateway":line}
                limited=q.read()+(700. if fault=="LOW" else 1040.)
                scope=HOST["batch"].__globals__
                with patch.dict(scope,exercise=exercise,script=lambda base,name:stubs), \
                     patch.object(socket_module(),"if_nameindex",lambda:[(1,"lo")]),contextlib.redirect_stdout(io.StringIO()):
                    failed=HOST["batch"](SIGN,{"PACKAGE":"helper"},dict(shell=sh,adb=adb,package_info=package,Stop=RuntimeError),
                                         report,apk,ABI,PIN,BASE,limited,clock=q.read)
                report.finish()
                data=report.export(root/"export","success")
                raw=(root/"export/receipt.json").read_bytes()
                self.assertEqual(data,SIGN["decode"](raw,WHO));self.assertLessEqual(len(raw),8192)
                self.assertFalse(any(x in raw for x in (b"127.0.0.1",b"Fixture0",b"/atlas-guide",b"MediaSession")))
                self.assertEqual((not failed,data["final"]=="VERIFIED_TV_ARM64_GUIDE_CACHE_CLEAR"),(not fault,not fault))
                self.assertEqual(data["tests"][ABI]["proof"].get(CASE,[]),list(HOST["STEPS"][:prefix]))
                self.assertFalse(current[0])
                self.assertEqual(calls.count(("uninstall",PKG)),0 if fault=="LOW" else 1)
                if fault=="LOW":self.assertEqual(calls,[])

def socket_module():return HOST["socket"]

if __name__=="__main__":unittest.main(verbosity=2)
