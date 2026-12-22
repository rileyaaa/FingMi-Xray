"""Use real projected stock keys and exact cold adapter with fake Android."""
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace as NS
import unittest
D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"ordinary-owned-adapter.py"))
X=runpy.run_path(str(D/"test-one-history-entry.py"))
F,V,Q=X["F"],X["V"],X["Q"]
Class=M["project"](D.parent/"a04-home")
SEQ=M["A"]["STEPS"]
PID="2294"
PKG=M["PKG"]
L=".ui.activity.HomeActivity"

class Host:
    def __init__(self,fault=""):
        self.pid=PID
        self.driver=NS(pid=PID)
        self.ui=X["Fake"](None)
        self.flags=[];self.actions=[];self.result=[]
        self.phase="top"
        self.window=(0xabc,PKG,L)
        self.tv={"shell":self.command,"wait":self.wait}
        self.v=V;self.cut=215.;self.snapshot_note="CURRENT"
        self.release={"complete_stack_absent":lambda evidence,u:evidence=="empty" and u==0}
        self.service=lambda evidence:"SERVICE_NOT_LISTED" if evidence=="vanished" else "SERVICE_BOUND"
        self.process_live=PID
        self.fault=fault
        self.observed_exit=False;self.latency=0.;self.probes=0
    def clock(self):return 5.+self.latency
    def left(self,n):assert self.cut-self.clock()>n
    def ready(self,kind):
        assert kind=="HomeActivity"
        return self.window
    def own(self,owner,kind):return owner==self.window and kind=="HomeActivity" and self.process_live==self.pid
    def nodes(self):
        if self.phase in ("top","card","delete"):
            return F["screen"](self.phase)
        self.ui.mode=self.phase
        return self.ui.snap()[1]
    def home(self):return (self.pid,*self.window),self.nodes()
    def snap(self,where,what):
        if not self.own(where,what):return None
        return NS(nodes=self.nodes())
    def key(self,owner,code,kind):
        assert self.own(owner,kind)
        phase={("top","DPAD_DOWN"):"card",("delete","DPAD_CENTER"):"after",("after","BACK"):"quiet"}
        self.actions.append(code)
        self.phase=phase[self.phase,code]
    def hold(self):
        assert self.phase=="card"
        self.phase="delete";self.actions.append("HELD_OK")
        return True
    def note(self,step):self.result.append(step)
    def wait(self,r,label,seconds):
        assert seconds<=18
        for _ in range(8):
            a=r()
            if a is not None and a is not False:return a
        raise ValueError(label)
    def command(self,*a,timeout=4,check=True):
        self.flags.append(a)
        if a==("pidof",PKG):
            if not self.observed_exit or self.phase=="cold":
                rc,raw=0,self.process_live+"\n"
            else:
                self.probes+=1
                rc,raw={
                    "ambiguous":(0,PID+" 1149\n"),
                    "all-whitespace":(1,"\n"),
                    "new-before-launch":(0,"4319\n"),
                    "transport":(1,"adb: closed\n"),
                    "bad-transport":(255,""),
                    "unexpected-zero":(0,""),
                    "stays":(0,PID+"\n"),
                }.get(self.fault,(1,""))
                if self.fault=="draining" and self.probes==1:
                    rc,raw=0,PID+"\n"
                if self.fault=="late":
                    self.latency+=8.
                if self.fault=="timeout":
                    raise ValueError("ADB_SHELL_TIMEOUT")
            # Exact Runner semantics: checked mode throws for a normal
            # empty-result status; raw mode preserves status and output.
            if check:
                if rc:raise ValueError("ADB_SHELL_RC"+str(rc))
                return raw.strip()
            return NS(returncode=rc,stdout=raw)
        if a==("dumpsys","media_session"):return "active" if self.fault=="playback" else "empty"
        if a==("dumpsys","activity","services",PKG+"/.service.PlaybackService"):return "vanished"
        if a==("am","force-stop","--user","0",PKG):
            assert self.phase=="quiet" and check is False
            if self.fault=="stop":return NS(returncode=1,stdout="")
            self.process_live=""
            self.observed_exit=True
            return NS(returncode=0,stdout="")
        if a==("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
               "-f","0x10200000","-n",M["LAUNCH"]):
            assert self.process_live==""
            self.phase="cold";self.window=(0xadd,PKG,L)
            self.process_live=PID if self.fault=="samepid" else "3421"
            return "Status: ok"
        raise AssertionError(a)

class Adapter(unittest.TestCase):
    def test_real_predecessor_ordinary_input_and_cold_launch(self):
        h=Host()
        self.assertTrue(Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note))
        self.assertEqual(h.actions,["DPAD_DOWN","HELD_OK","DPAD_CENTER","BACK"])
        self.assertEqual(h.result,list(SEQ))
        self.assertEqual(sum(a[:2]==("am","force-stop") for a in h.flags),1)
        self.assertEqual(sum(a[:2]==("am","start") for a in h.flags),1)
        self.assertFalse(any(a[0]=="pm" for a in h.flags))
    def test_real_child_preserves_empty_nonzero_status(self):
        h=Host()
        def local(*args,**opts):
            if args==("pidof",PKG) and h.observed_exit and h.phase!="cold":
                r=subprocess.run((sys.executable,"-I","-B","-c","raise SystemExit(1)"),capture_output=True,
                                 text=True,timeout=opts["timeout"],check=False)
                self.assertEqual((r.returncode,r.stdout,r.stderr),(1,"",""))
                self.assertIs(opts["check"],False)
                return r
            return h.command(*args,**opts)
        h.tv["shell"]=local
        self.assertTrue(Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note))
        self.assertEqual(h.result,list(SEQ))
    def test_old_pid_may_be_pending_but_not_counted_as_gone(self):
        h=Host("draining")
        self.assertTrue(Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note))
        self.assertEqual(h.probes,2)
        self.assertEqual(h.result,list(SEQ))
    def test_wrong_status_output_or_later_pid_cannot_restart(self):
        for fault in ("ambiguous","transport","bad-transport","unexpected-zero",
                      "all-whitespace","new-before-launch","stays","late","timeout"):
            with self.subTest(fault=fault):
                h=Host(fault)
                expected={"late":"PROCESS_LIVE","stays":"PROCESS_LIVE","timeout":"PID_READ_TIMEOUT"}
                with self.assertRaisesRegex(ValueError,"A04_SHORT_COLD_"+expected.get(fault,"PID_READ_UNWITNESSED")):
                    Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note)
                self.assertEqual(sum(a[:2]==("am","force-stop") for a in h.flags),1)
                self.assertFalse(any(a[:2]==("am","start") for a in h.flags))
                self.assertEqual(h.result,[SEQ[0]])
    def test_already_playing_no_force_stop(self):
        h=Host("playback")
        with self.assertRaisesRegex(ValueError,"A04_SHORT_COLD_PRIOR_PLAYBACK"):
            Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note)
        self.assertFalse(any(a[:2]==("am","force-stop") for a in h.flags))
        self.assertEqual(h.result,[SEQ[0]])
    def test_ambiguous_stop_does_not_restart(self):
        h=Host("stop")
        with self.assertRaisesRegex(ValueError,"A04_SHORT_COLD_STOP_UNWITNESSED"):
            Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note)
        self.assertFalse(any(a[:2]==("am","start") for a in h.flags))
        self.assertEqual(h.result,[SEQ[0]])
    def test_same_pid_no_cold_claim(self):
        h=Host("samepid")
        with self.assertRaisesRegex(ValueError,"A04_SHORT_COLD_NEW_PID_UNWITNESSED"):
            Class.run.__globals__["owned_history"](h,h.window,h.home,h.hold,h.note)
        self.assertEqual(h.result,[SEQ[0]])

if __name__=="__main__":unittest.main(verbosity=2)
