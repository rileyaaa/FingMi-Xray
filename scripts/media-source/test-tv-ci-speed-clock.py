from dataclasses import make_dataclass, replace
from pathlib import Path
import runpy
import unittest

r=runpy.run_path(Path(__file__).resolve().with_name("tv-ci-speed-clock.py"))
media=make_dataclass("Media",["owner","record_tag","title","status","active","speed","position","updated"])
PID=21

def see(t,p,rate,**add):
    values=dict(owner=(PID,"tv",0),record_tag="test",title="TITLE_MATCH",status="PLAYING",
                active=True,speed=rate,position=p,updated=t)
    one=dict(earliest_ms=t+80,latest_ms=t+100)
    for k,val in add.items():
        if k in one:one[k]=val
        else:values[k]=val
    return r["Snapshot"](media(**values),**one)


class OrdinaryTvClock(unittest.TestCase):
    def test_normal_and_twice_publication_and_actual_position(self):
        for rate in (1,2):
            self.assertEqual("RATE_AND_POSITION_WITNESSED",
                r["interval"](see(10000,2620,rate),see(13200,2620+3200*rate,rate),PID,rate,transition_after=9950))

    def test_mislabeled_runtime_live_speed_is_not_enough(self):
        self.assertEqual("POSITION_NOT_AT_RATE",
                r["interval"](see(10000,2620,2),see(13200,5820,2),PID,2,transition_after=9950))

    def test_forward_seek_and_rewind_are_not_steady_rate(self):
        for p in (300,22000):
            self.assertEqual("POSITION_NOT_AT_RATE",
                 r["interval"](see(10000,2620,2),see(13200,p,2),PID,2,transition_after=9950))

    def test_clock_must_not_be_synthetic_or_stale(self):
        for b in (see(13100,8850,2,earliest_ms=11030,latest_ms=13200),
                  see(13100,8850,2,updated=9999),
                  see(13100,8850,2,earliest_ms=11010,latest_ms=11050)):
            self.assertEqual("PLAYBACK_UNWITNESSED",r["interval"](see(10000,2620,2),b,PID,2,transition_after=9950))
        self.assertEqual("STALE_RATE_PUBLICATION",
                 r["interval"](see(10000,2620,2),see(13200,9020,2),PID,2,transition_after=10001))

    def test_background_previous_episode_and_pid_replacement_are_refused(self):
        for updates in ({"owner":(22,"tv",0)},{"active":False},{"title":"TITLE_OTHER"},{"status":"PAUSED"}):
            self.assertEqual("PLAYBACK_UNWITNESSED",
                 r["interval"](see(10000,2620,2),see(13200,9020,2,**updates),PID,2,transition_after=9950))
        self.assertEqual("SESSION_CHANGED",
                 r["interval"](see(10000,2620,2),see(13200,9020,2,record_tag="new"),PID,2,transition_after=9950))

    def test_same_item_before_after_actual_control_cannot_restart(self):
        for old,new in ((1,2),(2,1)):
            a=see(5000,9660,old)
            key=5200
            moved=200*old+600*new
            self.assertTrue(r["expected_transition"](a,see(5800,9660+moved,new),PID,old,new,key))
            self.assertFalse(r["expected_transition"](a,see(5800,200,new),PID,old,new,key))
            self.assertFalse(r["expected_transition"](a,see(5200,9660+moved,new),PID,old,new,key))
            self.assertFalse(r["expected_transition"](a,see(5800,9660+moved,new,record_tag="new"),PID,old,new,key))


if __name__=="__main__":
    unittest.main(verbosity=2)
