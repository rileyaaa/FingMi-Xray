"""Host synthetic Android MediaSession text; actual existing VOD reader."""
from dataclasses import replace
from pathlib import Path
import runpy
import unittest
root=Path(__file__).resolve().parent
OBS=runpy.run_path(str(Path(__file__).with_name("tv-ci-queue-proof.py")))
VOD=runpy.run_path(str(root/"tv-ci-vod.py"))
PROOF=runpy.run_path(str(root/"tv-ci-media-proof.py"))
E2,E3=VOD["EPISODES"][1:]
PID=42

def point(episode,t,pos,pub,*,slot="target",window="wm",state=3,speed=1):
    raw=f"""MEDIA SESSION SERVICE (dumpsys media_session)

User Records:
    {slot} com.fongmi.android.tv/{slot} (userId=0)
      ownerPid=42, ownerUid=10102, userId=0
      package=com.fongmi.android.tv
      active=true
      state=PlaybackState {{state={state}, position={pos}, speed={speed}, updated={pub}}}
      metadata: size=3, description={VOD['SHOW']}, {episode}, {episode}
"""
    read=VOD["observed_episode"](raw,episode,PROOF)
    return OBS["Observation"](window,episode,t,read)

class Tests(unittest.TestCase):
    def setUp(self):
        self.old=point(E2,10.,8000,12000)
        self.new=point(E3,12.,700,14500)
        self.advanced=point(E3,13.,1700,15500)
        self.next=OBS["Turn"]("QUEUE_NEXT",self.old,PID,10.4,66060)
    def test_actual_reader_accepts_new_title_and_two_real_publications(self):
        actual=self.next.qualify(self.new,self.advanced,PROOF,key="QUEUE_KEY_SENT",media=True)
        self.assertEqual(actual,"QUEUE_EPISODE_PLAYING")

    def test_fast_prev_can_reuse_previous_clip_only_with_fresh_playback(self):
        prior=point(E3,18.,5200,18000)
        a,b=point(E2,19.5,2000,19500),point(E2,20.2,2700,20200)
        trial=OBS["Turn"]("QUEUE_PREV",prior,PID,18.2,45000)
        self.assertEqual(trial.qualify(a,b,PROOF,key="QUEUE_KEY_SENT",media=False),"QUEUE_EPISODE_PLAYING")
        self.assertNotEqual(trial.qualify(prior,b,PROOF,key="QUEUE_KEY_SENT",media=False),"QUEUE_EPISODE_PLAYING")

    def test_visible_actions_are_not_advance(self):
        for old,actual,key,media,outcome in (
            (self.old,self.old,"QUEUE_KEY_SENT",True,"QUEUE_WRONG_EPISODE_OR_OWNER"),
            (self.old,self.new,"QUEUE_MODE_REFUSED",True,"QUEUE_ACTION_NOT_WITNESSED"),
            (self.old,self.new,"QUEUE_KEY_SENT",False,"QUEUE_FRESH_BODY_NOT_WITNESSED"),
            (point(E2,10.,60000,12000),self.new,"QUEUE_KEY_SENT",True,"QUEUE_ACTION_NOT_WITNESSED"),
            (self.old,point(E3,12.,600,14500,window="foreign"),"QUEUE_KEY_SENT",True,"QUEUE_WRONG_EPISODE_OR_OWNER"),
            (self.old,point(E3,12.,600,14500,slot="wrong"),"QUEUE_KEY_SENT",True,"QUEUE_SESSION_CHANGED_OR_STALE"),
            (self.old,point(E3,12.,600,11900),"QUEUE_KEY_SENT",True,"QUEUE_SESSION_CHANGED_OR_STALE"),
            (self.old,point(E3,22.,600,14500),"QUEUE_KEY_SENT",True,"QUEUE_CLOCK_WINDOW_NOT_WITNESSED"),
            (self.old,point(E3,12.,600,14500,state=2),"QUEUE_KEY_SENT",True,"QUEUE_WRONG_EPISODE_OR_OWNER"),
            (self.old,point(E3,12.,16000,14500),"QUEUE_KEY_SENT",True,"QUEUE_PROGRESS_NOT_WITNESSED"),
        ):
            with self.subTest(outcome=outcome, actual=actual):
                trial=replace(self.next,original=old)
                self.assertEqual(trial.qualify(actual,self.advanced,PROOF,key=key,media=media),outcome)

if __name__=="__main__":unittest.main(verbosity=2)
