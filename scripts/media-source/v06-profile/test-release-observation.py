"""Offline tests of optional API30 release observations. Never runs adb."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import runpy,unittest
d=Path(__file__).resolve().parent
z=runpy.run_path(str(d/"test-profile-journey.py"))
J=z["StockBoundaries"];PROOF=z["PROOF"];V=z["V"]
c=runpy.run_path(str(d/"profile-journey.py"))
NORMAL=c["Normal"]
P=c["Playback"]("613","ab","Atlas","north",c["EPISODE"]["north"],500,19000)
COMP="com.fongmi.android.tv/.service.PlaybackService"
HEAD="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n"
ACTIVE="  User 0 active services:\n"
REC=f"  * ServiceRecord{{b300 u0 {COMP}}}\n"
BODY="    app=ProcessRecord{a012 613:com.fongmi.android.tv/u0a71}\n    created=-1m12s219ms started=true connections=2\n"

class Tests(unittest.TestCase):
 def test_original_positive_and_session2_negative(self):
  d=J.dump()
  self.assertEqual(c["release_observation"](d,PROOF,P),(("MISSING",),"RELEASE_ACCEPTED"))
  s=d.replace("have 0 sessions","have 1 sessions").replace("Audio playback",
       "    token=Session2Token {pkg=fixture.android type=0 service=null Session2Link=@fixture}\n    controller=android.media.MediaController2@42ab\n      playbackActive=false\nAudio playback")
  self.assertIsNone(c["release_snapshot"](s,PROOF,P))
  self.assertEqual(c["release_observation"](s,PROOF,P),(None,"SESSION2_RECORD_PRESENT"))
 def test_service_reason_fails_closed(self):
  cases=((HEAD+ACTIVE+REC+BODY,"SERVICE_STARTED_AND_BOUND"),
     (HEAD+ACTIVE+REC+BODY.replace("started=true","started=false"),"SERVICE_BOUND_ONLY"),
     (HEAD+ACTIVE+REC+BODY.replace("connections=2","connections=0"),"SERVICE_STARTED"),
     (HEAD+ACTIVE+REC+BODY.replace("started=true","started=false").replace("connections=2","connections=0"),"SERVICE_LISTED_IDLE"),
     (HEAD+ACTIVE+REC+BODY.replace(BODY.splitlines()[0],"    app=null"),"SERVICE_LISTED_NO_PROCESS"),
     (HEAD+"  (nothing)\n","SERVICE_NOT_LISTED"),
     (HEAD+"  Last ANR service:\n"+ACTIVE+REC+BODY,"SERVICE_NOT_WITNESSED"),
     (HEAD+"  User 10 active services:\n"+REC+BODY,"SERVICE_NOT_WITNESSED"),
     (HEAD+"  Pending services:\n"+REC+BODY,"SERVICE_NOT_WITNESSED"),
     (HEAD+ACTIVE+REC+BODY+REC+BODY,"SERVICE_NOT_WITNESSED"),
     (HEAD+ACTIVE+REC+BODY.splitlines()[0]+"\n","SERVICE_NOT_WITNESSED"))
  for raw,want in cases:
   with self.subTest(want=want):self.assertEqual(c["service_observation"](raw),want)
 def invoke(self,stream,*,deadline=60,service=HEAD+ACTIVE+REC+BODY):
  home=("cd","613","HomeActivity");video=("ab","613","VideoActivity");cat=("de","613","VodActivity")
  clock=SimpleNamespace(t=44.0)
  reads=[];keys=[]
  class D:
   def owns(self,p,k):return video if k=="VideoActivity" else home
   def screen(self,k):return cat if k=="VodActivity" else home
   def back(self,o):keys.append(o[2])
  class Owner:
   def verify(self,*a):return True
   window="ab"
  def sh(*args,**kw):
   reads.append(args)
   if args==("dumpsys","activity","services",COMP):return service
   self.assertEqual(args,("dumpsys","media_session"))
   clock.t+=2.5
   return stream[len([s for s in reads if s==args])-1]
  def wait(read,reason,secs):
   self.assertEqual(secs,8)
   for _ in range(3):
    x=read()
    if x:return x
   raise ValueError(reason)
  n=NORMAL({"profile_driver":D(),"shell":sh,"wait":wait},V,PROOF,None,None,None,"613",deadline,lambda *_a,**_k:False)
  q=StringIO();error=None
  with patch.dict(NORMAL.exit_owned.__globals__,time=SimpleNamespace(monotonic=lambda:clock.t)),redirect_stdout(q):
   try:n.exit_owned(home,Owner(),cat,playback=P)
   except ValueError as e:error=str(e)
  return reads,keys,q.getvalue(),error
 def test_three_fresh_home_observations_disambiguate_advancing_and_stale(self):
  raw=J.dump(P.episode).replace("position=600","position=21000")
  def frame(i):return raw.replace("position=21000",f"position={21000+2500*i}").replace("updated=30000",f"updated={30000+2500*i}")
  for series,want in (([frame(0),frame(1),frame(2)],"CLOCK_ADVANCED_AT_HOME"),
                      ([frame(0)]*3,"CLOCK_ADVANCE_NOT_WITNESSED"),
                      ([frame(0),frame(1),frame(1)],"CLOCK_ADVANCE_NOT_WITNESSED"),
                      ([frame(0),frame(1),frame(2).replace("ownerPid=613","ownerPid=901")],"CLOCK_ADVANCE_NOT_WITNESSED")):
   with self.subTest(want=want):
    reads,keys,report,error=self.invoke(series)
    self.assertEqual(error,"V06_PROFILE_EXIT_RELEASE_UNWITNESSED")
    self.assertEqual(keys,["VideoActivity","VodActivity"])
    self.assertEqual(reads,[("dumpsys","media_session")]*3+[("dumpsys","activity","services",COMP)])
    self.assertIn(want,report);self.assertIn("SERVICE_STARTED_AND_BOUND",report)
    self.assertNotIn("21000",report);self.assertNotIn("613",report);self.assertNotIn("Atlas",report)
 def test_empty_or_two_states_still_use_old_gate_and_tight_budget_skips_aux(self):
  empty=J.dump()
  reads,keys,report,error=self.invoke([empty,empty])
  self.assertIsNone(error);self.assertFalse(report)
  self.assertEqual(reads,[("dumpsys","media_session")]*2)
  live=J.dump(P.episode)
  reads,keys,report,error=self.invoke([live,live,live],deadline=58)
  self.assertEqual(reads,[("dumpsys","media_session")]*3)
  self.assertIn("SERVICE_NOT_WITNESSED",report);self.assertEqual(error,"V06_PROFILE_EXIT_RELEASE_UNWITNESSED")
 def test_before_back_labels_have_no_pass_path(self):
  self.assertEqual((c["exit_leg"]("north",object()),c["exit_leg"]("south",object()),c["exit_leg"]("north",None)),
                    ("FIRST_A","FIRST_B","RETURN_A"))

if __name__=="__main__":unittest.main(verbosity=2)
