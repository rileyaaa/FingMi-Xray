"""Full ordinary command-to-title gate under fake device + actual production proof parser."""
from pathlib import Path
from types import SimpleNamespace
import runpy
import unittest
here=Path(__file__).resolve().parent
fix=runpy.run_path(str(here/"test-tv-ci-vod-queue-proof.py"))
P,O,V=fix["PROOF"],fix["OBS"],fix["VOD"]
point,E2,E3=fix["point"],fix["E2"],fix["E3"]
class Stop(ValueError):pass


class Fixture:
    def __init__(self, fault):
        self.fault=fault
        self.now=100.
        self.label=E2
        self.phases=[]
        self.ops=[]
        self.selected=0
        self.pub=0
        self.body=0
        self.keys=0
        self.last_spec=None
    def need(self,b,c):
        if not b:raise Stop(c)
    def wait(self, predicate, why, seconds):
        end=self.now+seconds
        while self.now<=end:
            found=predicate()
            if found:return found
            self.now+=0.32
        raise Stop(why)
    def Observe(self,target):
        if not self.selected and self.fault=="old first not playing":return None
        if self.label!=target:return None
        stamp=self.now
        self.now+=.1
        self.pub=10000+int(stamp*1000)
        pos=2000+int((stamp-100)*1000)
        if self.fault=="stuck title clock" and self.selected:pos=2200
        if self.fault=="past end" and not self.selected:pos=62500
        return point(self.label,stamp,pos,self.pub,window="wrong" if self.selected and self.fault=="other owner" else "wm")
    def command(self, mode):
        self.ops.append(mode)
        self.now+=.64
        if self.fault in ("ack refused","ack unknown"):return self.fault
        self.keys+=1
        if self.fault!="unchanged detail":
            self.label=E2 if self.label==E3 else E3
            self.selected+=1
        return "QUEUE_KEY_SENT"
    def media_gate(self,route):
        self.need(route=="/atlas-ep03.mp4","WRONG_ROUTE")
        if self.fault=="preloaded":raise ValueError("VOD_MEDIA_ALREADY_REQUESTED")
        return self.now
    def media(self,route,gate):
        self.need(route=="/atlas-ep03.mp4" and self.now>gate,"WRONG_ROUTE")
        return self.keys==1 and self.fault!="partial only"
    @property
    def io(self):
        return SimpleNamespace(clock=lambda:self.now,wait=self.wait,require=self.need,observe=self.Observe,
                               ready=lambda:self.fault!="overlay before buttons",
                               command=self.command,pid=42,Stop=Stop)
    def run(self):
        return O["run_buttons"](self.io,P,SimpleNamespace(untouched_media_gate=self.media_gate,full_file_after=self.media),
                                self.phases.append,durations={"QUEUE_NEXT":66060,"QUEUE_PREV":45000},deadline=160.)


class Whole(unittest.TestCase):
    def test_regular_show_play_next_then_prev(self):
        f=Fixture("")
        self.assertIs(f.run(),True)
        self.assertEqual(f.ops,["QUEUE_NEXT","QUEUE_PREV"])
        self.assertEqual(f.phases,["NEXT_DIFFERENT_EPISODE_PLAYING","PREVIOUS_EPISODE_PLAYING"])
    def test_never_repeat_keys_or_credit_partial(self):
        for fault,why,keys in (
            ("old first not playing","QUEUE_START_NOT_PLAYING",[]),("past end","QUEUE_PRECONDITION",[]),
            ("overlay before buttons","QUEUE_FULLSCREEN_UNWITNESSED",[]),
            ("preloaded","QUEUE_NEW_MEDIA_ALREADY_REQUESTED",[]),
            ("ack refused","QUEUE_ACTION_NOT_WITNESSED",["QUEUE_NEXT"]),
            ("ack unknown","QUEUE_ACTION_NOT_WITNESSED",["QUEUE_NEXT"]),
            ("partial only","QUEUE_PLAYBACK_PROGRESS_UNWITNESSED",["QUEUE_NEXT"]),
            ("unchanged detail","QUEUE_PLAYBACK_PROGRESS_UNWITNESSED",["QUEUE_NEXT"]),
            ("other owner","QUEUE_WRONG_EPISODE_OR_OWNER",["QUEUE_NEXT"]),
            ("stuck title clock","QUEUE_CLOCK_WINDOW_NOT_WITNESSED",["QUEUE_NEXT"])):
            with self.subTest(fault=fault):
                f=Fixture(fault)
                with self.assertRaisesRegex(Stop,why):f.run()
                self.assertEqual(f.ops,keys)
                self.assertEqual(f.phases,[])
if __name__=="__main__":unittest.main(verbosity=2)
