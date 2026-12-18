from dataclasses import dataclass,replace
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import runpy
import subprocess
from tempfile import TemporaryDirectory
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
            "center inset":Response(False,"PALETTE_ONLY_CENTER_INSET"),
            "primary order":Response(False,"PALETTE_COMPONENTS_PERMUTED"),
            "capture denied":Response(False,"PALETTE_CAPTURE_UNAVAILABLE"),
        }.get(self.mode,Response(True,"VERIFIED"))
    def guest_tick(self):
        if self.mode=="clock absent":return None
        if self.mode=="clock stale":return int((self.t+15)*1000)
        return int((self.t+9)*1000)
    def require(self,ok,label):
        if not ok:raise Stop(label)
    def wait(self,fn,label,seconds):
        until=self.t+seconds
        while self.t<until:
            out=fn()
            if out:return out
            self.t+=.5
        raise Stop(label)
    def go(self,fn,*,emits=True,paced=False):
        iface=SimpleNamespace(Stop=Stop,require=self.require,wait=self.wait,now=self.now,sample=self.sample,
                              controls=self.controls,guest_tick=self.guest_tick,pid=93)
        return fn(iface,self.phases.append,deadline=85.,paced=paced,**({"note":self.notes.append} if emits else {}))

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
            ("center inset","CAPTURED_PATTERN_ONLY_IN_CENTERED_CROP",True),
            ("primary order","CAPTURED_PRIMARY_ORDER_VARIANT",True),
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

    def test_paced_clock_valid_both_normal_phases(self):
        rig=EmulatorStub("")
        self.assertIs(rig.go(A["check_frames"],paced=True),True)
        self.assertEqual(rig.phases,["EARLY_FORMAT_FRAME_AND_PLAYING","LATE_FORMAT_FRAME_AND_PLAYING_PROGRESS"])
        self.assertEqual(rig.notes,[])

    def test_paced_capture_reasons_need_actual_capture_and_elapsed_window(self):
        for fault,expected in (("clock absent","OWNED_CAPTURE_NOT_ALIGNED_TO_GUEST_CLOCK"),
            ("clock stale","OWNED_CAPTURE_NOT_ALIGNED_TO_GUEST_CLOCK"),
            ("capture denied","NO_OWNED_CAPTURE_AVAILABLE"),("unknown pattern","CAPTURED_PATTERN_NOT_RECOGNIZED"),
            ("new session","FRAME_OBSERVED_BUT_TIME_OR_OWNER_UNCORRELATED")):
            with self.subTest(fault=fault):
                rig=EmulatorStub(fault)
                with self.assertRaisesRegex(Stop,"CODEC_PALETTE_EARLY_UNWITNESSED"):
                    rig.go(A["check_frames"],paced=True)
                self.assertEqual(rig.notes,["PALETTE_EARLY_"+expected])
                self.assertEqual(rig.phases,[])

    def test_clock_fails_closed_for_stale_seek_or_out_of_phase_interval(self):
        good=Point(position=5000,updated=51000)
        nxt=replace(good,position=5250,updated=51250)
        fn=A["paced_phase_clock"]
        self.assertTrue(fn("PALETTE_EARLY",good,nxt,51000,51250))
        for a,b,lo,hi in ((good,nxt,51251,51000),(good,nxt,51000,54301),
            (good,nxt,55900,56200),(good,replace(nxt,position=8000),51000,51250),
            (good,replace(nxt,updated=52250),51000,51250),
            (replace(good,position=15100),replace(nxt,position=15350),51000,51250)):
            self.assertFalse(fn("PALETTE_EARLY",a,b,lo,hi))
        self.assertEqual(A["guest_tick"](lambda *a,**k:"120.34 1013.44"),120340)
        self.assertIsNone(A["guest_tick"](lambda *a,**k:"120.341 1013.44"))
        self.assertIsNone(A["guest_tick"](lambda *a,**k:"120.34 1013.44\nunexpected"))

    def test_paced_authored_av1_lock_and_actual_frame_transitions(self):
        raw=A["paced_av1"]()
        self.assertEqual((len(raw),hashlib.sha256(raw).hexdigest()),
            (9056,"1a1a807cf23ec5ef6354414d8ed897bae29f988ced893cff2d3ed67a05e0398c"))
        with TemporaryDirectory() as scratch:
            folder=Path(scratch)
            saved=folder/"ordinary-av1-timing-palette.json"
            with self.assertRaisesRegex(ValueError,"CODEC_PACED_LOCK_MISSING"):A["paced_av1"](folder=folder)
            src=HERE/"fixtures"/saved.name
            saved.symlink_to(src)
            with self.assertRaisesRegex(ValueError,"CODEC_PACED_LOCK_MISSING"):A["paced_av1"](folder=folder)
            saved.unlink()
            saved.write_bytes(src.read_bytes()[:-1]+b" ")
            with self.assertRaisesRegex(ValueError,"CODEC_PACED_LOCK_MISMATCH"):A["paced_av1"](folder=folder)
        def tool(argv):
            return subprocess.run(argv,input=raw,check=True,timeout=12,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
        actual=json.loads(tool(("ffprobe","-v","error","-protocol_whitelist","pipe","-of","json","-show_entries",
            "stream=codec_name,width,height,codec_type:format=duration","pipe:0")))
        self.assertEqual(actual["streams"],[dict(codec_name="av1",width=160,height=90,codec_type="video")])
        self.assertEqual(float(actual["format"]["duration"]),36.)
        frames=tool(("ffmpeg","-v","error","-nostdin","-protocol_whitelist","pipe","-threads","1",
             "-i","pipe:0","-r","8","-f","rawvideo","-pix_fmt","rgb24","pipe:1"))
        self.assertEqual(len(frames),288*43_200)
        def center(idx):
            masks=[]
            for x,y in ((40,22),(120,22),(40,67),(120,67)):
                start=idx*43_200+y*480+x*3
                rgb=frames[start:start+3]
                self.assertTrue(all(c<=85 or c>=175 for c in rgb))
                masks.append(sum(1<<i for i,c in enumerate(rgb) if c>=175))
            return masks
        for frame in (8,32,120,143):
            self.assertEqual(center(frame),[1,2,4,3])
        for frame in (144,160,210,269,287):
            self.assertEqual(center(frame),[6,5,3,4])

    def test_report_wire_strict_alternate_and_dark_never_success(self):
        for mark in ("PALETTE_DARK_SAMPLE","PALETTE_ALTERNATE_PHASE","PALETTE_ONLY_CENTER_INSET","PALETTE_COMPONENTS_PERMUTED"):
            p=f"INSTRUMENTATION_STATUS: probe={mark}\nINSTRUMENTATION_STATUS_CODE: 1\n"
            se=SimpleNamespace(returncode=0,stdout=p+"INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")
            self.assertEqual(P["parse_control_output"]("PALETTE_EARLY",se).reason,mark)
            se.stdout=p+"INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
            self.assertFalse(P["parse_control_output"]("PALETTE_EARLY",se))

if __name__=="__main__":unittest.main(verbosity=2)
