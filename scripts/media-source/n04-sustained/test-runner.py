from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
import runpy
import time
REAL_SLEEP=time.sleep
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"long-play.py"))
L=P["refs"]()
RT=L["runtime"]
CASE=P["CASE"]
PKG=P["PKG"]
ABI=P["ABI"]
TITLE=RT["TITLE"]
PHASES=P["PHASES"]
VERSION=73
PIN="8"*64
FILE="/data/app/~~api30/stock-owner/base.apk"
EMPTY_INITIAL="MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"
REL=L["release"]
EMPTY_FINAL=("MEDIA SESSION SERVICE (dumpsys media_session)\n\n0 sessions listeners.\n"
             "Global priority session is null\nUser Records:\nRecord for full_user=0\n"+
             "".join(k+("0 listener(s)" if k.endswith("added ") else "null")+"\n" for k in REL["USER_FIELDS"])+
             "  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n")
NOSVC="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)"
RUNNING=("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  User 0 active services:\n"
         f"  * ServiceRecord{{e021 u0 {P['SERVICE']}}}\n    app=ProcessRecord{{ab12 571:{PKG}/u0a73}}\n"
         "    created=0ms started=true connections=1")

class Guest:
    def __init__(self,fault=""):
        self.fault=fault;self.now=800.;self.epoch=None
        self.pid="571";self.page="HOME";self.opens=0;self.backs=0;self.reads=0
        self.receiver=None;self.bound=False;self.commands=[];self.proof=[];self.removed=0
        self.who={"run":"888","attempt":"1","source":"3"*40,"job":"android-test"}
        self.row={"v":VERSION,"identity":self.who.copy(),"phase":"ANDROID_READY","final":None,
                  "tests":{ABI:{"install":"VERIFIED","cases":{CASE:"STARTED"},"apk_sha256":PIN,"proof":{}}}}
    def mono(self):return self.now
    def sleep(self,secs):
        assert 0<=secs<9
        REAL_SLEEP(.0004)
        self.now+=secs
    def adb(self,*a,timeout,check=True):
        self.commands.append(a)
        assert a[0]=="reverse"
        if a==("reverse","--list"):
            return ("(reverse) "+self.receiver+" "+self.receiver) if self.bound else ""
        if a[1]=="--no-rebind":
            assert len(a)==4 and a[2]==a[3] and not self.bound
            self.receiver=a[2];self.bound=True
            if self.fault=="LATE_MAP_ACK":raise ValueError("E_COMMAND_TIMED_OUT")
            return ""
        if a==("reverse","--remove",self.receiver):
            self.removed+=1;self.bound=self.fault=="STALE_REVERSE"
            return ""
        raise AssertionError(a)
    def local_file(self,address,phase):
        u=urlsplit(address);assert u.scheme=="http" and u.hostname=="127.0.0.1"
        assert self.receiver=="tcp:"+str(u.port)
        cn=HTTPConnection("127.0.0.1",u.port,timeout=2)
        try:
            args={"headers":{"Range":"bytes=0-200"}} if self.fault=="PARTIAL" else {}
            cn.request("HEAD" if self.fault=="HEAD_ONLY" else "GET",u.path,**args)
            reply=cn.getresponse();data=reply.read()
            if phase=="LATE":
                assert reply.status==409
            elif self.fault=="HEAD_ONLY":
                assert reply.status==200 and not data
            elif self.fault=="PARTIAL":
                assert reply.status==206 and data==P["sealed"]()[:201]
            else:
                assert reply.status==200 and data==P["sealed"]()
        finally:cn.close()
    def shell(self,*a,timeout=20,check=True):
        self.commands.append(a);self.now+=.010
        def result(s="",rc=0):return s if check else NS(returncode=rc,stdout=s)
        if a==("getprop","ro.kernel.qemu"):return result("1")
        if a==("getprop","ro.build.version.sdk"):return result("28" if self.fault=="WRONG_API" else "30")
        if a==("pm","path",PKG):return result("package:"+FILE)
        if a==("sha256sum",FILE):return result(("7"*64 if self.fault=="WRONG_BYTES" else PIN)+"  "+FILE)
        if a==("pidof",PKG):
            return result("578" if self.backs and self.fault=="RETURN_PID" else self.pid)
        if a==("dumpsys","window"):
            w,package=("ab24",RT["VIDEO"]) if self.page=="VIDEO" else ("ab13",RT["HOME"])
            if self.fault=="CHANGED_WINDOW" and self.epoch is not None and self.now>self.epoch+45 and self.page=="VIDEO":w="ab25"
            return result(f"  mCurrentFocus=Window{{{w} u0 {package}}}")
        if a==("cat","/proc/uptime"):return result(f"{self.now:.2f} 199.01")
        if a==("dumpsys","meminfo","-s","--local",self.pid):
            assert not check and timeout<=1.5
            if self.fault=="MEMINFO_TIMEOUT":raise ValueError("N04_FAKE_MEMINFO_TIMEOUT")
            tick=int(round(self.now*100))*10
            pid="999" if self.fault=="MEMINFO_WRONG_PID" else self.pid
            return result("Applications Memory Usage (in Kilobytes):\n"+f"Uptime: {tick-4} Realtime: {tick}\n\n"
                          +f"** MEMINFO in pid {pid} [{PKG}] **\n"
                          +" \n App Summary\n          Pss(KB)          Rss(KB)\n"
                          +"         TOTAL PSS: 217000    TOTAL RSS: 281000    TOTAL SWAP PSS: 0\n")
        if a==("dumpsys","activity","services",P["SERVICE"]):
            self.reads+=1
            # Use the exact stock service grammar, not a Boolean stub.
            return result(RUNNING if self.fault=="SERVICE_REMAINS" or self.reads>1 and self.fault=="SERVICE_RETURNS" else NOSVC)
        if a==("dumpsys","media_session"):
            if self.page=="HOME":
                return result(EMPTY_INITIAL if not self.backs or self.fault=="TRUNCATED_RELEASE" else EMPTY_FINAL)
            elapsed=self.now-self.epoch
            idx=int(elapsed//3)
            if self.fault=="STALE" and elapsed>32:idx=min(idx,10)
            pos=600+idx*3000
            if self.fault=="JUMP" and elapsed>18:pos+=12000
            base= int(self.epoch*100)*10+idx*3000
            title="Other Clip" if self.fault=="WRONG_TITLE" else TITLE
            owner="581" if self.fault=="WRONG_OWNER" else self.pid
            tag="tv-owner-changed" if self.fault=="WRONG_RECORD" and elapsed>15 else "tv-owner"
            if self.fault=="LONG_BUFFER" and elapsed>140:state=6
            else:state=3
            return result(EMPTY_INITIAL+f"    {tag} {PKG}/{tag} (userId=0)\n"+
                          f"      ownerPid={owner}, ownerUid=10073, userId=0\n      package={PKG}\n"+
                          f"      active=true\n      metadata: size=3, description={title}, null, null\n"+
                          f"      state=PlaybackState {{state={state}, position={pos}, speed=1.0, updated={base}}}\n")
        if a[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert a[5]=="-d" and a[7:]==("-t","video/mp4","--es","title",TITLE,"-n",RT["EXTERNAL"])
            assert self.page=="HOME" and not self.opens and not check
            self.address=a[6];self.opens+=1
            self.page="VIDEO";self.epoch=self.now
            self.local_file(self.address,"OPEN")
            return result("Status: ok")
        if a==("input","dpad","keyevent","KEYCODE_BACK"):
            assert self.page=="VIDEO" and not self.backs and not check
            self.backs+=1;self.page="HOME"
            if self.fault=="LATE_REQUEST":self.late=True
            return result()
        raise AssertionError(a)
    def execute(self,seconds=500.,ifaces=((1,"lo"),)):
        report=NS(who=self.who,load=lambda:self.row)
        if self.fault=="LATE_REQUEST":
            real=self.shell
            def late(*a,**k):
                if getattr(self,"late",False) and a==("dumpsys","activity","services",P["SERVICE"]):
                    self.local_file(self.address,"LATE");self.late=False
                return real(*a,**k)
            sh=late
        else:sh=self.shell
        tv={"PKG":PKG,"REPORT":report,"adb":self.adb,"shell":sh}
        with patch.object(P["socket"],"if_nameindex",lambda:ifaces):
            return P["run"](tv,report,self.proof.append,sha=PIN,version=VERSION,deadline=float(self.now+seconds),
                            clock=self.mono,sleep=self.sleep,libs=L)

class ScopedCases(unittest.TestCase):
    def test_actual_runner_route_one_long_video_and_complete_double_back_release(self):
        f=Guest()
        self.assertTrue(f.execute())
        self.assertEqual((f.opens,f.backs,f.removed),(1,1,1))
        self.assertEqual(f.proof,list(PHASES))
        self.assertGreaterEqual(f.now-f.epoch,240)
        self.assertLess(f.now-f.epoch,256)
        self.assertFalse(f.bound)
        self.assertEqual(len([e for e in f.commands if e==("dumpsys","activity","services",P["SERVICE"])]),2)
    def test_all_scope_rejections_precede_any_adb(self):
        for fault in ("short","uplink","expired","wrong_attempt","wrong-profile"):
            f=Guest()
            s=429. if fault=="short" else 1200. if fault=="expired" else 500.
            if fault=="wrong_attempt":f.who["attempt"]="2"
            if fault=="wrong-profile":f.row["v"]=72
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,"N04_SUSTAINED_RUN_SCOPE"):
                f.execute(s,((1,"lo"),(2,"eth0")) if fault=="uplink" else ((1,"lo"),))
            self.assertEqual(f.commands,[])
    def test_wrong_device_or_reinstalled_bytes_never_opens_or_claims_reverse(self):
        for fault,w in (("WRONG_API","DEVICE_SCOPE"),("WRONG_BYTES","CURRENT_APK_HASH")):
            f=Guest(fault)
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,"N04_SUSTAINED_"+w):f.execute()
            self.assertEqual((f.opens,f.backs,f.bound),(0,0,False))
            self.assertFalse(any(a[0]=="reverse" for a in f.commands))
    def test_true_early_transport_negative_and_nonadvancing_players_clean(self):
        for fault,count in (("HEAD_ONLY",0),("PARTIAL",0),("WRONG_TITLE",0),("WRONG_OWNER",0),
                            ("STALE",1),("JUMP",1),("CHANGED_WINDOW",1),("WRONG_RECORD",1),("LONG_BUFFER",1)):
            f=Guest(fault)
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,"N04_SUSTAINED_"):f.execute()
            self.assertEqual((f.opens,f.backs,f.removed),(1,0,1))
            self.assertEqual(f.proof,list(PHASES[:count]))
            self.assertFalse(f.bound)
    def test_late_fixture_truncated_dump_service_or_pid_fail_no_false_release(self):
        for fault in ("SERVICE_REMAINS","SERVICE_RETURNS","RETURN_PID","LATE_REQUEST","TRUNCATED_RELEASE"):
            f=Guest(fault)
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,"N04_SUSTAINED_.*RELEASE"):f.execute()
            self.assertEqual(f.proof,list(PHASES[:2]))
            self.assertEqual((f.opens,f.backs,f.removed,f.bound),(1,1,1,False))
    def test_reverse_late_ack_is_clean_and_no_movie_is_opened(self):
        f=Guest("LATE_MAP_ACK")
        with self.assertRaisesRegex(ValueError,"E_COMMAND_TIMED_OUT"):f.execute()
        self.assertEqual((f.opens,f.backs,f.removed,f.bound),(0,0,1,False))
    def test_failed_reverse_cleanup_refuses_final_phase_even_after_regular_back(self):
        f=Guest("STALE_REVERSE")
        with self.assertRaisesRegex(ValueError,"REVERSE_CLEANUP"):f.execute()
        self.assertEqual((f.opens,f.backs,f.removed),(1,1,1))
        self.assertEqual(f.proof,list(PHASES[:2]))
if __name__=="__main__":unittest.main(verbosity=2)
