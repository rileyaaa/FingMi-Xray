"""Exact API30 record layout controls and real V06 exit adapter on fake Android."""
from pathlib import Path
import runpy
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import patch

H=Path(__file__).resolve().parent
R=runpy.run_path(str(H/"session-release.py"))
V=runpy.run_path(str(H/"profile-journey.py"))
P=runpy.run_path(str(H.parent/"tv-ci-media-proof.py"))
VIDEO=runpy.run_path(str(H.parent/"tv-ci-vod.py"))
PKG=V["PKG"]
PLAY=V["Playback"]("501","10a","Atlas","north",V["EPISODE"]["north"],100,19400,0)
OWN=(PKG,"Atlas",0)
ALIEN=("android.test.cast","Recorder",0)
MANAGED=("com.sample.media","Recorder",12)
SERVICE_EMPTY="ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)\n"
SERVICE_STARTED=("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  User 0 active services:\n"
                 "  * ServiceRecord{5acd u0 com.fongmi.android.tv/.service.PlaybackService}\n"
                 "    app=ProcessRecord{c1bb 501:com.fongmi.android.tv/u0a71}\n"
                 "    created=-15s246ms started=true connections=1\n")

def ref(row):
    return "null" if row is None else f"{row[0]}/{row[1]} (userId={row[2]})"

def rec(row,prefix):
    pkg,tag,u=row
    a=prefix+tag+" "+ref(row)
    values=(f"ownerPid=501, ownerUid={u*100000+10071}, userId={u}","package="+pkg,"launchIntent=null",
            "mediaButtonReceiver=null","active=true","flags=3","rating type=0","controllers: 0",
            "state=PlaybackState {state=3, position=19400, speed=1, updated=90000}",
            "audioAttrs=AudioAttributes: usage=USAGE_MEDIA",
            "volumeType=1, controlType=2, max=15, current=9","metadata: size=1, description=Atlas Series 593",
            "queueTitle=null, size=0")
    return [a]+[prefix+"  "+x for x in values]

def dump(*,priority=None,groups=None,button=None):
    if groups is None:groups=[(0,(),())]
    l=[R["PREFIX"],"","0 sessions listeners.","Global priority session is "+ref(priority)]
    if priority is not None:l+=rec(priority,"  ")
    l+=["User Records:"]
    for parent,profiles,rows in groups:
        l += ["Record for full_user="+str(parent)+"".join(", profile_user="+str(p) for p in profiles),
              "  Volume key long-press listener: null","  Volume key long-press listener package: null",
              "  Media key listener: null","  Media key listener package: null",
              "  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
              "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
              "  Last MediaButtonReceiver: null","  Media button session is "+ref(button),
              f"  Sessions Stack - have {len(rows)} sessions:"]
        for row in rows:l+=rec(row,"    ")
    return "\n".join(l+[R["AUDIO"],"  uid=10071 packages=com.fongmi.android.tv "])+"\n"

class Unit(TestCase):
    def test_android11_real_layout_global_and_managed_profile(self):
        a=dump(priority=ALIEN,groups=[(0,(12,),(MANAGED,)),(10,(),())])
        self.assertEqual(V["release_observation"](a,P,PLAY),(None,"STACK_OWNER"))
        self.assertTrue(R["complete_stack_absent"](a,0))
        self.assertTrue(R["complete_stack_absent"](a,12))
        self.assertFalse(R["complete_stack_absent"](a,7))
    def test_late_own_legacy_frames_never_match(self):
        own_profile=(PKG,"Atlas",12)
        for raw in (dump(priority=OWN),dump(groups=[(0,(),(OWN,))]),
                    dump(groups=[(0,(12,),(own_profile,))]),dump(button=OWN),
                    dump(groups=[(0,(),()),(10,(),((PKG,"Atlas",10),))])):
            self.assertFalse(R["complete_stack_absent"](raw,0))
    def test_unknown_or_truncated_frames_are_not_absent(self):
        legal=dump(priority=ALIEN,groups=[(0,(12,),(MANAGED,)),(10,(),())])
        for raw in (legal.split(R["AUDIO"])[0], legal.replace("0 sessions listeners.","omit"),
                    legal.replace("Recorder android.test.cast/Recorder","Alien android.test.cast/Recorder"),
                    legal.replace("size=0\n","different=0\n",1),
                    legal.replace("ownerUid=10071","ownerUid=1210071",1),
                    legal.replace("  Sessions Stack - have 1 sessions:","  Sessions Stack - have 2 sessions:"),
                    legal+"dangling owned record\n",
                    legal.replace("Record for full_user=10","Record for full_user=12"),
                    legal.replace("User Records:","User Records:\nUser Records:",1),
                    legal.replace("  Media key listener package: null\n",""),
                    legal.replace("metadata: ","metadata_unknown: ",1), "", legal+"\x00",
                    dump(groups=[(0,(),())]).replace("have 0 sessions:","have 1 sessions:").replace(
                      R["AUDIO"],"    token=Session2Token pkg=com.example\n    controller=android.media.MediaController2@48\n      playbackActive=true\n"+R["AUDIO"])):
            self.assertFalse(R["complete_stack_absent"](raw,0))
    def invoke(self, sequence, modes, *, clock=33,cut=100, wrong=False):
        h=("ac","501","HomeActivity");v=("10a","501","VideoActivity");cat=("11b","501","VodActivity")
        ev=[];out=StringIO()
        t=SimpleNamespace(clock=clock)
        def delay(s):t.clock+=s
        ns=SimpleNamespace(monotonic=lambda:t.clock,sleep=delay)
        class D:
            def owns(self,p,name):
                if name=="VideoActivity":return v
                if wrong and len(ev)>3:return None
                return h
            def screen(self,name):
                return cat if name=="VodActivity" else h
            def back(self,owner):ev.append(("KEY",owner[2]))
        class Owner:
            window="10a"
            def verify(self,*a):return True
        def sh(*a,**k):
            t.clock+=.5
            if a==("dumpsys","media_session"):
                ev.append(("READ","media"))
                return next(sequence)
            self.assertEqual(a,("dumpsys","activity","services",PKG+"/.service.PlaybackService"))
            ev.append(("READ","service"))
            return next(modes)
        def wait(func,reason,seconds):
            self.assertEqual(seconds,8)
            return func() or (_ for _ in ()).throw(ValueError(reason))
        n=V["Normal"]({"profile_driver":D(),"wait":wait,"shell":sh},VIDEO,P,None,None,None,"501",cut,lambda *_a,**_k:False)
        error=None
        with patch.dict(V["Normal"].exit_owned.__globals__,time=ns),redirect_stdout(out):
            try:n.exit_owned(h,Owner(),cat,playback=PLAY)
            except ValueError as e:error=str(e)
        return ev,out.getvalue(),error
    def test_one_normal_back_on_each_activity_and_two_owned_reads(self):
        foreign=dump(priority=ALIEN)
        ev,text,error=self.invoke(iter([foreign]*3),iter([SERVICE_EMPTY]*2))
        self.assertIsNone(error)
        self.assertEqual(ev,[("KEY","VideoActivity"),("KEY","VodActivity"),("READ","media"),
                              ("READ","media"),("READ","service"),("READ","media"),("READ","service")])
        self.assertEqual(text,"arm64-v8a V06_PROFILE RELEASE_APP_SCOPED FIRST_A VERIFIED\n")
    def test_full_stack_own_or_missing_service_witness_never_overrides(self):
        foreign=dump(priority=ALIEN)
        for a,b in (([foreign,dump(priority=OWN)], [SERVICE_EMPTY]),([foreign,foreign],[SERVICE_STARTED]),
                    ([foreign,foreign,dump(priority=OWN)],[SERVICE_EMPTY,SERVICE_EMPTY])):
            ev,text,error=self.invoke(iter(a),iter(b))
            self.assertEqual(ev[:2],[("KEY","VideoActivity"),("KEY","VodActivity")])
            self.assertNotIn(" RELEASE_APP_SCOPED FIRST_A VERIFIED",text)
            self.assertIn(" RELEASE_APP_SCOPED_REASON FIRST_A ",text)
            self.assertEqual(error,"V06_PROFILE_EXIT_RELEASE_UNWITNESSED")
    def test_low_budget_or_replaced_home_do_not_gain_proof(self):
        foreign=dump(priority=ALIEN)
        for wrong,cut in ((False,49),(True,100)):
            _,text,error=self.invoke(iter([foreign]*3),iter([SERVICE_EMPTY]*3),wrong=wrong,cut=cut)
            self.assertNotIn(" RELEASE_APP_SCOPED FIRST_A VERIFIED",text)
            self.assertIn(" RELEASE_APP_SCOPED_REASON FIRST_A ",text)
            self.assertEqual(error,"V06_PROFILE_EXIT_RELEASE_UNWITNESSED")

if __name__=="__main__":main(verbosity=2)
