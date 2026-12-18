from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"tv-ci-media.py"))
F=runpy.run_path(str(D/"tv-ci-format-pair.py"))
prefix="INSTRUMENTATION_STATUS: probe="
tail="\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"

def make(mode,mark):
    return M["parse_control_output"](mode,SimpleNamespace(returncode=0,stdout=prefix+mark+tail))

class Diagnostic(unittest.TestCase):
    def test_distinct_advisory_domain_no_primary_gate_affinity(self):
        for mode,mark in (("MPV_HARDWARE_PREPARE","MPV_HARDWARE_PREFERENCE_READBACK"),
                          ("AV1_CAPS","AV1_SW_ADVERTISED"),
                          ("GRID_DIAG_EARLY","GRID_DIAG_EXACT_PATTERN"),
                          ("GRID_DIAG_LATE","GRID_DIAG_SHIFTED_EXPECTED")):
            self.assertIn(mode,M["MODES"])
            r=make(mode,mark)
            self.assertEqual((r.observation,r.reason),(mark,"ADVISORY_ONLY"))
            self.assertFalse(r)
            self.assertFalse(make("GRID_PHASE_EARLY",mark))
        self.assertIsNone(make("AV1_CAPS","GRID_DIAG_DARK_CROP").observation)
        self.assertIsNone(make("GRID_DIAG_EARLY","private raw image").observation)
        self.assertIsNone(make("MPV_HARDWARE_PREPARE","AV1_HW_ADVERTISED").observation)

    def test_correlation_valid_only_same_window_clock_and_label(self):
        capture=F["scoped_frame_diagnosis"]
        code="GRID_DIAG_DARK_CROP"
        for after,clock,label,expected,calls in (
          (True,True,"PALETTE_EARLY",code,1),
          (False,True,"PALETTE_EARLY",None,1),
          (True,False,"PALETTE_EARLY",None,1),
          (True,True,"PALETTE_LATE",None,0),
        ):
            seen=[]
            samples=iter([SimpleNamespace(position=7000,owned=True),SimpleNamespace(position=7350,owned=after)])
            clock_samples=iter([1000,1150])
            io=SimpleNamespace(deadline=120,now=lambda:1,pid=31,sample=lambda:next(samples),
               guest=lambda:next(clock_samples),view=lambda mode,**_:seen.append(mode) or make(mode,code))
            parser=dict(scope=lambda sample,pid:sample.owned and pid==31,
                 same=lambda first,second:second.owned,
                 paced_phase_clock=lambda *a:clock)
            self.assertEqual(capture(io,parser,label,"GRID_PHASE_EARLY"),expected)
            self.assertEqual(seen,["GRID_DIAG_EARLY"]*calls)

    def test_diagnostic_can_never_make_prior_failed_visible_test_pass(self):
        class Stop(Exception):pass
        def wait(predicate,reason,timeout):
            self.assertIsNone(predicate())
            self.assertIsNone(predicate())
            raise Stop(reason)
        trace=[]
        notes=[]
        diag=[]
        marks=iter(range(100,130))
        def view(mode,**timeout):
            trace.append(mode)
            if mode=="GRID_DIAG_EARLY":
                return make(mode,"GRID_DIAG_EXACT_PATTERN")
            return M["ControlEvidence"](False,"GRID_NOT_WITNESSED")
        io=SimpleNamespace(deadline=60,now=lambda:1,pid=31,sample=lambda:SimpleNamespace(position=3200),
            guest=lambda:next(marks),view=view,Stop=Stop,wait=wait)
        parser=dict(scope=lambda *_:True,same=lambda *_:True,paced_phase_clock=lambda *_:True)
        with self.assertRaisesRegex(Stop,"^FORMAT_GRID_PHASE_EARLY_UNWITNESSED$"):
            F["frames"](io,parser,lambda *_:self.fail("no pass"),notes.append,diagnose=True,observation=diag.append)
        self.assertEqual(trace,["GRID_PHASE_EARLY","GRID_DIAG_EARLY","GRID_PHASE_EARLY"])
        self.assertEqual(notes,["GRID_PHASE_EARLY_GRID_NOT_WITNESSED"])
        self.assertEqual(diag,["GRID_DIAG_EXACT_PATTERN"])

    def test_explicit_hardware_control_requires_exact_h264_and_later_progress(self):
        from unittest.mock import Mock
        class Stop(Exception):pass
        def require(ok,why):
            if not ok:raise Stop(why)
        def wait(fn,reason,_):
            for i in range(3):
                if value:=fn():return value
            raise Stop(reason)
        def replay(*,pref=True,move=True,route=True):
            events=[];samples=iter([0,100,650 if move else 110,113,114])
            choice=lambda tv,reader,role,labels:events.append((role,tuple(labels)))
            vod={"EPISODES":("E01","E02","E03"),"MEDIA":("A","B","C"),"prime_detail":lambda *_:None,
                 "choose_dpad":choice,
                 "observed_episode":lambda raw,label,proof:SimpleNamespace(
                      position=next(samples),label=label,pid=13,owner="same")}
            def view(mode,**timeout):
                events.append(mode)
                if mode=="OWNED_FULLSCREEN":return True
                if mode=="MPV_HARDWARE_PREPARE":
                    return make(mode,"MPV_HARDWARE_PREFERENCE_READBACK" if pref else "UNWITNESSED")
                raise AssertionError("wrong mode")
            witness=Mock(return_value=route)
            journal=SimpleNamespace(base=SimpleNamespace(newly_started=witness))
            codec={"scope":lambda a,pid:a.pid==pid and a.label=="E01","same":lambda a,b:a.owner==b.owner}
            try:
                F["prep_hardware"]({"require":require,"wait":wait},vod,codec,{},SimpleNamespace(pid="13"),
                   view,lambda:"media",lambda:"detail",events.append,journal,15,events.append)
                failure=None
            except Stop as e:failure=str(e)
            return events,failure,witness
        worked,failure,probe=replay()
        self.assertIsNone(failure)
        self.assertEqual(worked,[("episode",("E01",)),"DPAD_CENTER","OWNED_FULLSCREEN","MPV_HARDWARE_PREPARE",
             "MPV_HARDWARE_PREFERENCE_WITNESSED_ON_H264_CONTROL","MPV_HARDWARE_CONTROL_H264_TITLE_AND_PROGRESS",
             "OWNED_FULLSCREEN","BACK"])
        self.assertEqual(len(probe.call_args_list),3)
        self.assertEqual(probe.call_args.args,("A",15))
        for params,error in (({"pref":False},"FORMAT_MPV_HARDWARE_PREFERENCE_UNWITNESSED"),
                             ({"move":False},"FORMAT_MPV_HARDWARE_H264_CONTROL_NOT_ADVANCING"),
                             ({"route":False},"FORMAT_MPV_H264_PREVIEW_UNWITNESSED")):
            notes,failed,_=replay(**params)
            self.assertEqual(failed,error)
            self.assertNotIn("MPV_HARDWARE_CONTROL_H264_TITLE_AND_PROGRESS",notes)
            self.assertNotIn("BACK",notes)

    def test_hardware_option_is_read_only_in_followup_and_queue_types_separate(self):
        choices=[]
        def okay(value,message):
            if not value:raise ValueError(message)
        F["readback_hardware"]("MPV_HARDWARE_READ",lambda mode,timeout:
            choices.append(mode) or make(mode,"MPV_HARDWARE_PREFERENCE_READBACK"),okay)
        self.assertEqual(choices,["MPV_HARDWARE_READ"])
        self.assertEqual(F["EXPERIMENTS"]["P05_AV1_MPV_HARDWARE"],("AV1","MPV"))
        self.assertFalse(set(F["EXPERIMENTS"])&set(F["CASES"]))

if __name__=="__main__":
    unittest.main(verbosity=2)
