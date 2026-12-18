from dataclasses import dataclass
from pathlib import Path
import runpy
import unittest

P=runpy.run_path(str(Path(__file__).with_name("tv-ci-remote-seek.py")))
Seen,W=P["Seen"],P["SeekWitness"]

@dataclass(frozen=True)
class Session:
    position:int
    updated:int
    identity:int=1
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    speed:float=1.
    active:bool=True
    owner:tuple=(100,"normal")
    @property
    def record_tag(self):return str(self.identity)


class Proof(unittest.TestCase):
    def test_actual_ten_seconds_each_way_and_new_publication(self):
        a=Seen(Session(15000,1000),51.)
        self.assertEqual(W(a,51.1,1).verdict(Seen(Session(25400,1400),51.5)),"EXPECTED_NEW_SEEK")
        b=Seen(Session(25750,1750),51.86)
        self.assertEqual(W(b,51.95,-1).verdict(Seen(Session(16250,2250),52.4)),"EXPECTED_NEW_SEEK")
    def test_old_bytes_or_playing_progress_do_not_fake_a_jump(self):
        a=Seen(Session(15000,1000),51.)
        w=W(a,51.1,1)
        expect=tuple((Session(p,u),t,result) for p,u,t,result in (
            (25000,1000,51.6,"OLD_PUBLICATION"),(15450,1450,51.65,"STILL_ORDINARY_PLAYBACK"),
            (5440,1440,51.62,"WRONG_DIRECTION_OR_AMOUNT"),(34400,1400,51.5,"WRONG_DIRECTION_OR_AMOUNT"),
            (25275,1275,51.25,"TOO_EARLY_TO_HAVE_COMMITTED"),(28000,4000,51.56,"DEVICE_CLOCK_INCONSISTENT"),
            (27000,3000,56.2,"TIMING_UNVERIFIED")))
        for obj,host,got in expect:
            self.assertEqual(w.verdict(Seen(obj,host)),got)
    def test_session_foreign_pause_title_and_nonunity_speed_fail_closed(self):
        a=Seen(Session(15000,1000),51.)
        for obj,result in ((Session(25400,1400,identity=2),"SESSION_REPLACED"),
                           (Session(25400,1400,owner=(100,"new")),"SESSION_REPLACED"),
                           (Session(25400,1400,status="PAUSED"),"PLAY_STATE_CHANGED"),
                           (Session(25400,1400,title="TITLE_OTHER"),"PLAY_STATE_CHANGED"),
                           (Session(25400,1400,speed=2.0),"PLAY_STATE_CHANGED"),
                           (Session(25400,1400,active=False),"PLAY_STATE_CHANGED")):
            self.assertEqual(W(a,51.1,1).verdict(Seen(obj,51.6)),result)
    def test_out_of_window_or_ambiguous_direction_is_not_verified(self):
        a,b=Seen(Session(15000,1000),51.),Seen(Session(25600,1600),51.7)
        for w,result in ((W(a,51.05,True),"BAD_DIRECTION"),(W(a,52.,1),"TIMING_UNVERIFIED"),
                         (W(a,float("nan"),1),"TIMING_UNVERIFIED")):
            self.assertEqual(w.verdict(b),result)

if __name__=="__main__":unittest.main(verbosity=2)
