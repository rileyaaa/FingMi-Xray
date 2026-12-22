"""Actual proof parser, synthetic Android 11 transcript, no Android reader."""
from pathlib import Path
import runpy,unittest
D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"stock-tail.py"))
A=runpy.run_path(str(D.parent/"l05-channel/release_transcript.py"))
t=S["TITLE"];e=S["EPISODES"][0]
p=783
def played(label=e,*,pos=4000,stamp=100000,pid=p,tag="v09",state=3):
 suffix=(", "+label+", null") if label else ", null, null"
 r=A["record"](pid,title=t,state=state,pos=pos,updated=stamp,tag=tag)
 r[-2]="  metadata: size=2, description="+t+suffix
 return A["dump"](r)
class Fake:
 def __init__(self,mode,wanted=("VideoActivity","ab84")):
  self.mode,self.wanted=mode,wanted;self.pid=p
  self.tv={"shell":self.shell};self.n=0;self.i=0;self.timeline=[0.0,3.,6.,8.]
  self.b=self.timeline[0];self.j=S["M"]["Ledger"]()
 def shell(self,*args,timeout):
  if args==("cat","/proc/uptime"):
   raw=(100.05+self.timeline[self.i] if self.mode!="clock-aged" else 130+self.timeline[self.i])
   return f"{raw:.2f} 30.00"
  if args==("dumpsys","media_session"):
   self.n+=1
   if self.wanted[0]=="HomeActivity":
    if self.mode=="late-transport" and self.n==2:self.j.media_attempts.append(self.b)
    if self.mode=="kept-session":return played(state=1)
    if self.mode=="partial-dump":return A["SHORT_ABSENT"]
    return A["dump"]()
   n=self.n-1
   label=S["EPISODES"][1] if self.mode=="wrong-episode" else e
   if self.mode=="missing-episode":label=None
   return played(label,pos=4000+(10000 if self.mode=="seeked" and n else n*3000),
    stamp=100000+(0 if self.mode in ("stale-same","stale-changed") else n*3000),
    pid=(p+1 if self.mode=="old-pid" else p),
    tag=("other" if self.mode=="changed-session" and n else "v09"),
    state=(2 if self.mode=="paused" else 3)).replace(
      f"position={4000+n*3000}", "position=4000",1) if self.mode=="stale-same" else played(
      label,pos=4000+(10000 if self.mode=="seeked" and n else n*3000),
      stamp=100000+(0 if self.mode in ("stale-same","stale-changed") else n*3000),
      pid=(p+1 if self.mode=="old-pid" else p),
      tag=("other" if self.mode=="changed-session" and n else "v09"),
      state=(2 if self.mode=="paused" else 3))
  if args[:3]==("dumpsys","activity","services"):
   return A["OWN_SERVICE"] if self.mode=="kept-service" else A["NO_SERVICE"]
  raise AssertionError(args)
 def token(self):
  if self.mode=="window-moved" and self.n:return (self.wanted[0],"1234")
  return self.wanted
 def now(self):return self.b
 def until(self,fn,code,seconds):
  for i,b in enumerate(self.timeline[:(1 if self.mode=="one-publication" else len(self.timeline))]):
   self.i=i;self.b=b
   if fn() is True:return True
  raise ValueError(code)
class Tests(unittest.TestCase):
 def test_aosp_description_may_repeat_same_artist_and_subtitle_but_not_another_episode(self):
  text=played()
  self.assertIsNotNone(S["read_session"](text,t,e,p))
  doubled=text.replace(", "+e+", null",", "+e+", "+e)
  self.assertIsNotNone(S["read_session"](doubled,t,e,p))
  mixed=text.replace(", "+e+", null",", "+e+", "+S["EPISODES"][1])
  self.assertIsNone(S["read_session"](mixed,t,e,p))
  unknown=text.replace(", "+e+", null",", "+e+", Unknown")
  self.assertIsNone(S["read_session"](unknown,t,e,p))

 def test_witness_requires_stock_pid_same_episode_two_publications(self):
  f=Fake("good");self.assertTrue(S["witness"](f,"ab84",t,e,now=f.now));self.assertEqual(f.n,2)
  for mode,label in {"seeked":"POSITION_NOT_CONTINUOUS","old-pid":"NOT_ADVANCING",
   "changed-session":"PLAYBACK_RECORD_CHANGED","wrong-episode":"NOT_ADVANCING",
   "missing-episode":"NOT_ADVANCING","one-publication":"NOT_ADVANCING","paused":"NOT_ADVANCING",
   "stale-same":"NOT_ADVANCING","stale-changed":"NOT_ADVANCING","clock-aged":"NOT_ADVANCING",
   "window-moved":"PLAYBACK_WINDOW_CHANGED"}.items():
   with self.subTest(mode=mode):
    f=Fake(mode)
    with self.assertRaisesRegex(ValueError,"V09_TAIL_.*"+label):S["witness"](f,"ab84",t,e,now=f.now)
 def test_release_requires_two_full_no_service_no_session_reads(self):
  f=Fake("good",("HomeActivity","c8"));self.assertTrue(S["release"](f,"c8",f.j,now=f.now));self.assertEqual(f.n,2)
  for mode,label in {"window-moved":"RELEASE_HOME_WRONG","kept-session":"SESSION_AND_SERVICE_RELEASE",
      "late-transport":"MEDIA_AFTER_HOME","one-publication":"SESSION_AND_SERVICE_RELEASE",
      "kept-service":"SESSION_AND_SERVICE_RELEASE","partial-dump":"SESSION_AND_SERVICE_RELEASE"}.items():
    with self.subTest(mode=mode):
     f=Fake(mode,("HomeActivity","c8"))
     with self.assertRaisesRegex(ValueError,"V09_TAIL_.*"+label):S["release"](f,"c8",f.j,now=f.now)
if __name__=="__main__":
 SnapshotTests=runpy.run_path(str(D/"test-owned-snapshot.py"))["Tests"]
 HeldDetailTests=runpy.run_path(str(D/"test-held-detail.py"))["Cases"]
 unittest.main(verbosity=2)
