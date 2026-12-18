from pathlib import Path
from types import SimpleNamespace
from dataclasses import dataclass,replace
import runpy,unittest

root=Path(__file__).resolve().parent
p=runpy.run_path(root/"tv-ci-format-pair.py")
codec=runpy.run_path(root/"tv-ci-vod-codec.py")

class Stop(Exception):pass
@dataclass
class Sample:
    position:int
    updated:int
    owner:tuple=(71,"tv",0)
    active:bool=True
    record_tag:str="diagnostic-slot"
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    speed:float=1.0
@dataclass
class Control:
    good:bool
    reason:str
    def __bool__(self):return self.good

def fake(*,samples=None,control=None,ticks=None,host=None):
    when=iter(host if host is not None else (0.,.1,13.,13.1,13.2))
    samples=iter(samples if samples is not None else (Sample(10000,10000),Sample(10004,10004),
                                                      Sample(23000,23000),Sample(23004,23004)))
    clocks=iter(ticks if ticks is not None else (10013,10100,23010,23100))
    reports,notes,calls=[],[],[]
    def wait(predicate, label, seconds):
        witness=predicate()
        if witness:return witness
        raise Stop(label)
    def view(mode,timeout):
        calls.append(mode)
        return control(mode) if control is not None else Control(True,"VERIFIED")
    io=SimpleNamespace(view=view,guest=lambda:next(clocks),sample=lambda:next(samples),pid=71,deadline=100.,
                       Stop=Stop,now=lambda:next(when),wait=wait)
    try:
        p["frames"](io,codec,reports.append,notes.append)
        status="DONE"
    except Stop as error:
        status=str(error)
    return status,reports,notes,calls

class Controls(unittest.TestCase):
    def test_both_real_time_windows_and_forward_clock_are_required(self):
        status,seen,notes,calls=fake()
        self.assertEqual(status,"DONE")
        self.assertEqual(seen,["EARLY_GRID_AND_PLAYING_WITNESSED","LATE_GRID_AND_PROGRESS_WITNESSED"])
        self.assertFalse(notes)
        self.assertEqual(calls,["GRID_PHASE_EARLY","GRID_PHASE_LATE"])

    def test_valid_first_image_alone_still_not_playback_pass(self):
        r=fake(control=lambda stage:Control(stage=="GRID_PHASE_EARLY","GRID_NOT_WITNESSED"))
        self.assertEqual(r[:3],("FORMAT_GRID_PHASE_LATE_UNWITNESSED",["EARLY_GRID_AND_PLAYING_WITNESSED"],
                               ["GRID_PHASE_LATE_GRID_NOT_WITNESSED"]))

    def test_new_owner_or_another_title_wins_over_pixel_label(self):
        for fix in (replace(Sample(10004,10004),owner=(72,"tv",0)),
                    replace(Sample(10004,10004),title="TITLE_OTHER")):
            r=fake(samples=(Sample(10000,10000),fix))
            self.assertEqual(r[:3],("FORMAT_GRID_PHASE_EARLY_UNWITNESSED",[],["GRID_PHASE_EARLY_GRID_SESSION_NOT_WITNESSED"]))

    def test_early_frame_without_a_guest_time_witness_never_passes(self):
        for pair in ((0,0),(None,10100),(23100,23200),(10050,13401)):
            r=fake(ticks=pair)
            self.assertEqual(r[:3],("FORMAT_GRID_PHASE_EARLY_UNWITNESSED",[],["GRID_PHASE_EARLY_GRID_TIME_NOT_CORRELATED"]))

    def test_unknown_mode_output_is_finite_and_cannot_be_success(self):
        r=fake(control=lambda _:Control(False,"UNSCOPED_RAW_DATA_MUST_NOT_ECHO"))
        self.assertEqual(r[:3],("FORMAT_GRID_PHASE_EARLY_UNWITNESSED",[],["GRID_PHASE_EARLY_GRID_HELPER_PROTOCOL_NOT_WITNESSED"]))

    def test_stale_clock_cannot_match_both_captures(self):
        r=fake(samples=(Sample(10000,10000),Sample(10004,10004),Sample(23000,10800),Sample(23004,10804)),
               ticks=(10013,10100,10820,10900))
        self.assertEqual(r[:3],("FORMAT_GRID_PHASE_LATE_UNWITNESSED",["EARLY_GRID_AND_PLAYING_WITNESSED"],
                               ["GRID_PHASE_LATE_GRID_NO_ADVANCING_CLOCK"]))

if __name__=="__main__":unittest.main(verbosity=2)
