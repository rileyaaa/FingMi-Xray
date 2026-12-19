"""Exercise the full local L06 driver with real loopback and fake Android only."""
from pathlib import Path
import runpy
import time
from unittest import TestCase, main
from unittest.mock import patch
from urllib.request import ProxyHandler, Request, build_opener

# These fixtures are loopback only, even if the runner has a proxy.
urlopen=build_opener(ProxyHandler({})).open

ROOT=Path(__file__).resolve().parent
wire=runpy.run_path(str(ROOT/"test-guide-cold-wire.py"))
candidate=wire["candidate"];guide=wire["guide"];cross=wire["cross"]
fixture=wire["FIXTURE"].read_bytes()

class Stop(ValueError):pass

class Fake:
    def __init__(self,variant=""):
        self.variant=variant
        self.pid=81;self.state="HOME";self.pos=0;self.epoch=0
        self.log=[];self.phases=[];self.keys=[];self.adb_log=[]

    def require(self,ok,code):
        if not ok:raise Stop(code)
    def wait(self,p,label,budget):
        for _ in range(6):
            got=p()
            if got:return got
            time.sleep(.175)
        raise Stop(label)
    def shell(self,*a):
        if a==("getprop","ro.build.version.sdk"):return "30"
        if a==("getprop","ro.kernel.qemu"):return "1"
        if a==("date","+%s"):return "1797681600"
        if a==("date","+%z"):return "+0000"
        if a[0]=="pidof":return str(self.pid)
        if a==("dumpsys","window"):
            part="HomeActivity" if self.state=="HOME" else "LiveActivity"
            return f"  mCurrentFocus=Window{{a1 u0 com.fongmi.android.tv/.ui.activity.{part}}}"
        raise AssertionError("unexpected synthetic app command")
    def adb(self,*a,**opts):
        self.adb_log.append(a)
    def d07(self,abi,server):
        self.require(self.state=="LIVE" and abi=="arm64-v8a","MOCK_MEDIA")
        return True
    def read(self):
        if self.state=="HOME":return None
        self.pos+=220
        return ("0",3,self.pos)
    def request(self,path,head=False):
        method="HEAD" if head else "GET"
        self.log.append((self.epoch,method,path))
        with urlopen(Request(self.origin+path,method=method),timeout=2) as reply:
            return reply.read()
    def select(self,origin,server):
        self.origin=origin;self.state="LIVE"
        self.request("/live.m3u")
        self.request(guide["GUIDE"])
        self.request(guide["CLIPS"][0])
    def boot(self,warm,deadline):
        self.require(self.state=="HOME" and self.pid==warm and deadline>time.monotonic(),"MOCK_COLD_PHASE")
        self.epoch=1
        if self.variant!="same_pid":self.pid+=1
        if self.variant=="cold_head":self.request(guide["GUIDE"],head=True)
        self.request(guide["CLIPS"][0])
        self.state="LIVE";self.pos=0
        return True
    def controls(self,mode,timeout):
        if timeout!=8:raise AssertionError("different bounded query")
        expect={"LG_PLAYER":"LIVE","LNAV":"LIVE","LG_LIST":"LIST","LG_MIDNIGHT_ROWS":"GUIDE"}
        return self.state==expect[mode]
    def key(self,tv,key,code):
        controls={("LIVE","DPAD_CENTER"):"LIST",("LIST","DPAD_RIGHT"):"GUIDE",
                  ("GUIDE","BACK"):"LIVE",("LIVE","BACK"):"HOME"}
        self.keys.append((self.epoch,self.state,key))
        self.state=controls[(self.state,key)]
    def run(self,seconds=450,stock=("arm64-v8a",30,True,True)):
        tv={"require":self.require,"wait":self.wait,"shell":self.shell,"adb":self.adb,
            "Clip":wire["Clip"],"D07Requests":wire["D07Requests"],"select_playlist":self.select,
            "d07_initial":self.d07,"d07_session":self.read,
            "media_state":lambda:(0,-1) if self.state=="HOME" else (3,self.pos)}
        vod={"current_window":lambda _tv,n:self.state=="HOME" and n=="HomeActivity","dpad_key":self.key}
        with patch.object(candidate["socket"],"if_nameindex",lambda:[(1,"lo")]):
            return candidate["run"](tv,vod,guide,cross,fixture,self.controls,self.boot,
                     lambda new_pid:self.pid==new_pid and self.state=="HOME" and self.variant!="session_remains",
                     self.phases.append,stock=stock,deadline=time.monotonic()+seconds)

class ColdJourney(TestCase):
    def test_full_warm_and_cold_two_public_journeys(self):
        f=Fake()
        self.assertTrue(f.run())
        self.assertEqual(f.phases,["MIDNIGHT_OWNED_XML_AND_NORMAL_BACK","COLD_GUIDE_VISIBLE_WITH_NO_XML_GET"])
        self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT","BACK","BACK"]*2)
        self.assertEqual([t for t in f.log if t[2]==guide["GUIDE"]],[(0,"GET",guide["GUIDE"])])
        self.assertEqual([t[0] for t in f.log if t[2]==guide["CLIPS"][0]],[0,1])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_cold_head_attempt_disallows_cache_even_with_correct_ui(self):
        f=Fake("cold_head")
        with self.assertRaisesRegex(Stop,"^GUIDE_CACHE_COLD_SERVER_OR_CLOCK_REFUSED$"):f.run()
        self.assertEqual(f.phases,["MIDNIGHT_OWNED_XML_AND_NORMAL_BACK"])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_old_pid_no_second_visit_or_final_receipt(self):
        f=Fake("same_pid")
        with self.assertRaisesRegex(Stop,"^GUIDE_CACHE_PROCESS_DID_NOT_RESTART$"):f.run()
        self.assertEqual(f.phases,["MIDNIGHT_OWNED_XML_AND_NORMAL_BACK"])
        self.assertFalse([e for e,_,_ in f.keys if e==1])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_home_is_not_release_evidence(self):
        f=Fake("session_remains")
        with self.assertRaisesRegex(Stop,"^GUIDE_CACHE_NORMAL_BACK_RELEASE_UNWITNESSED$"):f.run()
        self.assertEqual(f.state,"HOME")
        self.assertEqual(f.phases,[])
        self.assertFalse(f.epoch)
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_insufficient_time_or_fake_provenance_does_not_start_fixture(self):
        f=Fake()
        self.assertFalse(f.run(299))
        with self.assertRaisesRegex(Stop,"^GUIDE_CACHE_WRONG_SCOPE$"):f.run(stock=("arm64-v8a",30,True,1))
        self.assertEqual(f.keys+f.adb_log+f.log,[])

if __name__=="__main__":main(verbosity=2)
