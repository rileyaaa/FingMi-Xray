from dataclasses import dataclass,replace
from pathlib import Path
from types import SimpleNamespace
import runpy
import unittest

HERE=Path(__file__).parent
A=runpy.run_path(str(HERE/"tv-ci-vod-codec.py"))
P=runpy.run_path(str(HERE/"tv-ci-media.py"))
class Stop(Exception):pass

@dataclass(frozen=True)
class Response:
    ok:bool
    reason:str=""
    def __bool__(self):return self.ok

@dataclass(frozen=True)
class Point:
    owner:tuple=(93,10102,0)
    record_tag:str="local"
    active:bool=True
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    speed:float=1.
    position:int=3300
    updated:int=6100

class EmulatorStub:
    def __init__(self,mode):
        self.t=4.
        self.mode=mode
        self.in_capture=False
        self.notes=[]
        self.phases=[]
        self.command=[]
    def now(self):return self.t
    def sample(self):
        if self.mode=="no owned state":return None
        if self.in_capture and self.mode=="new session":
            self.in_capture=False
            return Point(record_tag="other")
        if self.mode=="window lost":
            return Point(position=9500,updated=10050)
        if self.mode=="before window":
            return Point(position=0,updated=5050)
        return Point(position=int(self.t*1000),updated=int((self.t+9)*1000))
    def controls(self,mode,timeout):
        assert mode in ("PALETTE_EARLY","PALETTE_LATE") and timeout==3
        self.command.append(mode)
        self.t+=.25
        self.in_capture=True
        return {
            "wrong phase":Response(False,"PALETTE_ALTERNATE_PHASE"),
            "dark":Response(False,"PALETTE_DARK_SAMPLE"),
            "unknown":Response(False,"unexpected network-shaped text not echoed"),
            "unknown pattern":Response(False,"PALETTE_NOT_WITNESSED"),
            "capture denied":Response(False,"PALETTE_CAPTURE_UNAVAILABLE"),
        }.get(self.mode,Response(True,"VERIFIED"))
    def require(self,ok,label):
        if not ok:raise Stop(label)
    def wait(self,fn,label,seconds):
        until=self.t+seconds
        while self.t<until:
            out=fn()
            if out:return out
            self.t+=.5
        raise Stop(label)
    def go(self,fn,*,emits=True):
        iface=SimpleNamespace(Stop=Stop,require=self.require,wait=self.wait,now=self.now,sample=self.sample,
                              controls=self.controls,pid=93)
        return fn(iface,self.phases.append,deadline=85.,**({"note":self.notes.append} if emits else {}))

class Proof(unittest.TestCase):
    def test_original_valid_unchanged(self):
        new=EmulatorStub("")
        self.assertIs(new.go(A["check_frames"]),True)
        self.assertEqual(new.command,["PALETTE_EARLY","PALETTE_LATE"])
        self.assertEqual(new.phases,["EARLY_FORMAT_FRAME_AND_PLAYING","LATE_FORMAT_FRAME_AND_PLAYING_PROGRESS"])
        self.assertEqual(new.notes,[])
        self.assertEqual(A["FIXTURE_LOCK"],(22688,"6c189d686d5c3a56fda1418cb7102bfb2d6d1977098eb701bc20e5b897f53cf0"))
        self.assertEqual(A["WINDOWS"],{"PALETTE_EARLY":(500,8000),"PALETTE_LATE":(10000,16800)})

    def test_different_early_failure_evidence_never_counts_as_success(self):
        for cause,why,probed in (
            ("wrong phase","CAPTURED_ALTERNATE_FIXED_PHASE",True),
            ("dark","CAPTURED_DARK_FIXED_SAMPLES",True),
            ("unknown pattern","CAPTURED_PATTERN_NOT_RECOGNIZED",True),
            ("capture denied","NO_OWNED_CAPTURE_AVAILABLE",True),
            ("window lost","OWNED_PLAYING_WINDOW_ALREADY_PASSED",False),
            ("before window","OWNED_PLAYING_WINDOW_NOT_REACHED",False),
            ("new session","FRAME_OBSERVED_BUT_TIME_OR_OWNER_UNCORRELATED",True),
            ("unknown","HELPER_RECEIPT_NOT_VERIFIED",True),
            ("no owned state","OWNED_PLAYING_SAMPLE_NOT_WITNESSED",False)):
            with self.subTest(cause=cause):
                e=EmulatorStub(cause)
                with self.assertRaisesRegex(Stop,"CODEC_PALETTE_EARLY_UNWITNESSED"):e.go(A["check_frames"])
                self.assertEqual(e.notes,["PALETTE_EARLY_"+why])
                self.assertEqual(e.phases,[])
                self.assertEqual(bool(e.command),probed)

    def test_report_wire_strict_alternate_and_dark_never_success(self):
        for mark in ("PALETTE_DARK_SAMPLE","PALETTE_ALTERNATE_PHASE"):
            p=f"INSTRUMENTATION_STATUS: probe={mark}\nINSTRUMENTATION_STATUS_CODE: 1\n"
            se=SimpleNamespace(returncode=0,stdout=p+"INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")
            self.assertEqual(P["parse_control_output"]("PALETTE_EARLY",se).reason,mark)
            se.stdout=p+"INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
            self.assertFalse(P["parse_control_output"]("PALETTE_EARLY",se))

if __name__=="__main__":unittest.main(verbosity=2)
