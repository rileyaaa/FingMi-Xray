import http.client, pathlib, runpy, sys, time, unittest
from contextlib import closing,contextmanager
from types import SimpleNamespace as N
from unittest.mock import patch
from urllib.parse import urlencode,urlsplit
ROOT=pathlib.Path(__file__).resolve().parent
D=runpy.run_path(str(ROOT/"manual-runtime.py"))
V=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
P=runpy.run_path(str(ROOT.parent/"tv-ci-media-proof.py"))
PKG=V["PKG"];APK="/data/app/~~manual/com.fixture/base.apk";SHA="a"*64
SCOPE=(D["CASE"],"arm64-v8a",30,"1",SHA)
class Fake:
 def __init__(self,kind="normal"):
    self.kind=kind;self.t=time.monotonic();self.initial=None
    self.activity="VodActivity";self.full=False;self.posFrozen=None;self.frozenStamp=None
    self.resumed=None;self.keys=[];self.commands=[];self.events=[];self.marks=[]
    self.hide_at=0;self.pause_reads=0;self.resumes=0;self.pauses=0;self.late_mark=None
 def tick(self,s):self.t+=s
 def seen(self):
    initial_pos=36000 if self.kind=="too_late_for_op_shortcut" else 12000
    return (initial_pos+(self.t-self.initial)*1000) if self.resumed is None else (
         self.posFrozen+(self.t-self.resumed+.15)*1000)
 def shell(self,*a,**kw):
    if a==("getprop","ro.kernel.qemu"):return "1"
    if a==("getprop","ro.build.version.sdk"):return "30"
    if a[:2]==("pm","path"):return "package:"+APK
    if a==("sha256sum",APK):return f"{'b'*64 if self.kind=='wrong_apk' else SHA}  {APK}"
    if a[:2]==("dumpsys","package"):return " versionCode=593\n versionName=5.9.3\n primaryCpuAbi=arm64-v8a"
    if a==("cat","/proc/uptime"):
       if self.kind=="malformed_boot_clock":return "helper chatter\n12.00 30.25"
       q=int(self.t*100)
       return f"{q//100}.{q%100:02d} 2.31"
    if a[0]=="pidof":return "42"
    if a[:3]==("dumpsys","activity","services"):
       return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  "+("another active service" if self.kind=="release" else "(nothing)")
    if a==("dumpsys","media_session"):
       if self.activity!="VideoActivity":return "OWNED_ABSENCE"
       state=2 if self.frozenStamp else 3
       bad=self.kind=="resume_jumps" and self.resumes>=2
       pos=(self.posFrozen if state==2 else self.seen()+(14000 if bad else 0))
       stamp=self.frozenStamp or int(self.t*1000)
       if state==3 and self.resumed is None and self.kind in ("aged_play_publication","too_old_play_publication"):
          pos-=4000
          stamp-=16000 if self.kind=="too_old_play_publication" else 4000
       if state==3 and self.resumes==1:
          if self.kind=="stale_play_publication_between_markers":
             pos=self.posFrozen+150;stamp=int(self.resumed*1000)
          if self.kind=="late_window_position_jump" and self.t>self.resumed+.5:pos+=38000
          if self.kind=="late_window_owner_changed" and self.t>self.resumed+.5:stamp=int(self.t*1000)
       if state==2:
          if self.kind=="late_pause_in_wrong_region" and self.pauses==2:pos=28000
          if self.kind=="pause_publication_future":stamp+=20000
          if self.kind=="pause_publication_before_key":stamp-=700
          if self.kind=="pause_position_jump":pos+=3000
          self.pause_reads+=1
          if self.kind=="fast_pause_changes" and self.pause_reads==2:pos+=700
       changed=(state==2 and self.kind=="pause_wrong_record" or
                state==3 and self.resumes==1 and self.kind=="late_window_owner_changed" and self.t>self.resumed+.5)
       tag="Switch" if changed else "Atlas"
       session_pid=57 if state==2 and self.kind=="pause_wrong_pid" else 42
       return (f"    {tag} {PKG}/{tag} (userId=0)\n"
               f"      ownerPid={session_pid}, ownerUid=10020, userId=0\n"
               f"      package={PKG}\n      active=true\n"
               "      metadata: size=2, description=Atlas Series 593, Atlas Episode One\n"
               f"      state=PlaybackState {{state={state}, position={int(pos)}, speed={0 if state==2 else 1}, updated={stamp}}}\n")
    raise AssertionError(a)
 def pause(self):
    self.posFrozen=self.seen()
    self.frozenStamp=int(self.t*1000)
    self.pauses+=1
    if self.pauses==2:self.late_mark=self.posFrozen
 def wait(self,pred,code,seconds):
    end=self.t+seconds
    while self.t<end:
       out=pred()
       if out is not None and out is not False:return out
       self.tick(.55)
    raise ValueError(code)
 def key(self,k):
    assert self.activity=="VideoActivity"
    self.keys.append(k)
    early=self.kind in ("fast_pause","fast_pause_changes") and self.full and k=="DPAD_CENTER" and self.frozenStamp is None
    self.tick(.08 if early else .35)
    if k=="DPAD_CENTER":
       if not self.full:self.full=True
       elif self.frozenStamp is None:self.pause()
       else:self.frozenStamp=None;self.resumed=self.t;self.resumes+=1
    elif k=="BACK":
       if self.full:self.full=False
       else:self.activity="VodActivity"
    else:raise AssertionError(k)
 def controls(self,name,timeout=4):
    if name=="OWNED_FULLSCREEN":
       return self.full and self.t>=self.hide_at
    assert name in D["MODES"] and self.full and self.frozenStamp
    self.commands.append(name)
    self.tick(.33)
    self.hide_at=self.t+3.
    if self.kind=="escaped_focus" and name=="V10_OP_ONE":
       return Evidence(False,"BAD_FOCUS")
    return Evidence(True,"VERIFIED")
 def window(self,t,which):
    return {"VodActivity":"abc","VideoActivity":"ef1"}.get(which) if self.activity==which else None
 def verify(self,t,why):
    if self.activity!="VideoActivity":raise AssertionError(why)
 def fetch(self,origin,path):
    u=urlsplit(origin)
    with closing(http.client.HTTPConnection(u.hostname,u.port,timeout=3)) as c:
       c.request("GET",path)
       a=c.getresponse()
       assert a.status==200 and a.read()
 def catalog(self,t,origin,j,note):
    self.events.append("CATALOG")
    note("CATALOG_OPEN")
    self.initial=j.gate("detail")
    self.fetch(origin,V["API"]+"?ac=detail&ids=atlas-series")
    self.fetch(origin,V["API"]+"?"+urlencode({"flag":"AtlasFixture","play":"atlas-v10-one"}))
    self.fetch(origin,D["SITE"]["CLIP"][0])
    stop=time.monotonic()+.8
    while time.monotonic()<stop and not j.after("full",D["SITE"]["CLIP"][0],self.initial):time.sleep(.005)
    self.activity="VideoActivity";self.t=self.initial+2.
    return N(pid="42",window="ef1",verify=self.verify)
 def direct(self,t,owner,controls):
    def inspect():
       self.verify(t,"not video")
       return None if self.full else N(order=V["EPISODES"],direction="→",focus=("episode",V["EPISODES"][0]))
    return inspect,self.key
 @contextmanager
 def reverse(self,t,p):
    self.events.append("REVERSE_OPEN")
    try:yield
    finally:self.events.append("REVERSE_REMOVED")
 def absence(self,body,user):
    assert user==0 and body=="OWNED_ABSENCE"
    return "COMPLETE_APP_ABSENT"
 def run(self,scope):
    deadline=self.t+465
    v={**V,"show_catalog":self.catalog,"direct_detail":self.direct,"current_window":self.window,
       "prime_detail":lambda *a:None,"choose_dpad":lambda t,inspect,*a:(None,inspect())}
    with patch.dict(D["run"].__globals__,socket=N(if_nameindex=lambda:[(1,"lo")]),
                   time=N(monotonic=lambda:self.t,sleep=self.tick)):
       return D["run"]({"shell":self.shell,"wait":self.wait},v,P,self.controls,self.marks.append,
           scope=scope,deadline=deadline,reverse=self.reverse,app_absence=self.absence)
class Evidence:
 def __init__(self,value,reason):self.value,self.reason=value,reason
 def __bool__(self):return self.value
class Test(unittest.TestCase):
 def test_all_manual_controls_stay_paused_then_resume_and_release(self):
    x=Fake()
    self.assertTrue(x.run(SCOPE))
    self.assertEqual(tuple(x.marks),D["STEPS"])
    self.assertEqual(tuple(x.commands),D["MODES"])
    self.assertEqual(x.keys,(5*["DPAD_CENTER"]+2*["BACK"]))
    self.assertEqual(x.events,["REVERSE_OPEN","CATALOG","REVERSE_REMOVED"])
 def test_fast_ordinary_pause_confirms_same_publication_before_opening_settings(self):
    x=Fake("fast_pause")
    self.assertTrue(x.run(SCOPE))
    self.assertEqual(tuple(x.marks),D["STEPS"])
    self.assertEqual(x.keys,(5*["DPAD_CENTER"]+2*["BACK"]))
    self.assertGreaterEqual(x.pause_reads,3)
 def test_fast_pause_changed_position_never_retries_key_or_grants_controls(self):
    x=Fake("fast_pause_changes")
    with self.assertRaisesRegex(ValueError,"PAUSE_HOLD_POSITION_OR_OWNER_CHANGED"):x.run(SCOPE)
    self.assertEqual((x.keys,x.commands,x.marks),(["DPAD_CENTER","DPAD_CENTER"],[],[]))
    self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_aged_raw_playing_publication_can_pause_with_current_guest_timestamp(self):
    x=Fake("aged_play_publication")
    self.assertTrue(x.run(SCOPE))
    self.assertEqual((tuple(x.marks),x.keys),(D["STEPS"],(5*["DPAD_CENTER"]+2*["BACK"])))
 def test_refuses_timestamp_outside_key_window_or_position_discontinuity(self):
    for kind,why in (("pause_publication_future","PUBLICATION_OUTSIDE_KEY_WINDOW"),
                     ("pause_publication_before_key","PUBLICATION_OUTSIDE_KEY_WINDOW"),
                     ("pause_position_jump","POSITION_INCONSISTENT")):
       with self.subTest(kind=kind):
          x=Fake(kind)
          with self.assertRaisesRegex(ValueError,"PAUSE_EDGE_"+why):x.run(SCOPE)
          self.assertEqual((x.keys,x.commands,x.marks),(["DPAD_CENTER","DPAD_CENTER"],[],[]))
          self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_matches_same_process_and_record_before_accepting_pause(self):
    for kind,why in (("pause_wrong_record","PAUSE_EDGE_OWNER_CHANGED"),("pause_wrong_pid","MEDIA_PID")):
       with self.subTest(kind=kind):
          x=Fake(kind)
          with self.assertRaisesRegex(ValueError,why):x.run(SCOPE)
          self.assertEqual((x.keys,x.commands,x.marks),(["DPAD_CENTER","DPAD_CENTER"],[],[]))
          self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_bad_boot_clock_and_expired_baseline_do_not_send_pause(self):
    for kind,why in (("malformed_boot_clock","BOOT_CLOCK_UNAVAILABLE"),("too_old_play_publication","BASELINE_CLOCK_UNANCHORED")):
       with self.subTest(kind=kind):
          x=Fake(kind)
          with self.assertRaisesRegex(ValueError,"PAUSE_"+why):x.run(SCOPE)
          self.assertEqual((x.keys,x.commands,x.marks),(["DPAD_CENTER"],[],[]))
          self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_guest_clock_encoding_rejects_fraction_shape_and_multiple_rows(self):
    self.assertEqual(D["guest_boot_millis"]("1234.05 120.24\n"),1234050)
    self.assertEqual(D["guest_boot_millis"]("1234.05 120.24"),1234050)
    for bad in ("1234.5 120.24","1234.05 120.24 9","1234.05 120.24\n1234.05 120.24",None):
       with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"BOOT_CLOCK_UNAVAILABLE"):
          D["guest_boot_millis"](bad)
 def test_late_short_up_is_earned_from_same_episode_and_fresh_paused_position(self):
    for kind in ("normal","stale_play_publication_between_markers"):
       with self.subTest(kind=kind):
          x=Fake(kind)
          self.assertTrue(x.run(SCOPE))
          self.assertEqual(tuple(x.commands),D["MODES"])
          self.assertEqual((x.pauses,x.resumes),(2,2))
          self.assertTrue(D["ED_SHORTCUT_MIN"]<=x.late_mark<D["ED_PAUSED_CEILING"])
 def test_never_attempts_ending_keys_when_late_owner_or_real_position_is_missing(self):
    for kind,reason in (("late_window_position_jump","ED_WINDOW_OVERSHOT"),
                         ("late_window_owner_changed","ED_WINDOW_OWNER_CHANGED"),
                         ("late_pause_in_wrong_region","PAUSE_EDGE_POSITION_INCONSISTENT")):
       with self.subTest(kind=kind):
          x=Fake(kind)
          with self.assertRaisesRegex(ValueError,reason):x.run(SCOPE)
          self.assertEqual(tuple(x.commands),D["MODES"][:3])
          self.assertEqual(tuple(x.marks),D["STEPS"][:1])
          self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_bad_focus_stops_without_retry_or_unwitnessed_back(self):
    x=Fake("escaped_focus")
    with self.assertRaisesRegex(ValueError,"MODE_OP_ONE_BAD_FOCUS"):x.run(SCOPE)
    self.assertEqual(x.commands,list(D["MODES"][:2]))
    self.assertEqual(x.keys,["DPAD_CENTER","DPAD_CENTER"])
    self.assertEqual(x.marks,list(D["STEPS"][:1]))
    self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_bad_resume_and_service_retention_are_not_final_pass(self):
    for kind,n in (("resume_jumps",2),("release",3)):
       with self.subTest(kind=kind):
          x=Fake(kind)
          with self.assertRaisesRegex(ValueError,"V10_MANUAL"):x.run(SCOPE)
          self.assertEqual(x.marks,list(D["STEPS"][:n]))
          self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_later_verified_pause_does_not_guess_the_opening_shortcut(self):
     x=Fake("too_late_for_op_shortcut")
     with self.assertRaisesRegex(ValueError,"OP_SHORTCUT_POSITION"):x.run(SCOPE)
     self.assertEqual((x.keys,x.commands,x.marks),(["DPAD_CENTER","DPAD_CENTER"],[],list(D["STEPS"][:1])))
 def test_wrong_apk_before_any_guest_fixture(self):
    x=Fake("wrong_apk")
    with self.assertRaisesRegex(ValueError,"APK_BYTES"):x.run(SCOPE)
    self.assertEqual((x.keys,x.commands,x.events,x.marks),([],[],[],[]))
if __name__=="__main__":unittest.main(verbosity=2)
