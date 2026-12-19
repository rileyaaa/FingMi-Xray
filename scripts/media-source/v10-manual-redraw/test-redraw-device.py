import http.client,pathlib,runpy,threading,time,unittest
from contextlib import closing,contextmanager
from types import SimpleNamespace as N
from unittest.mock import patch
from urllib.parse import urlsplit
ROOT=pathlib.Path(__file__).resolve().parent
D=runpy.run_path(str(ROOT/"redraw-device.py"))
K=runpy.run_path(str(ROOT/"test-redraw.py"))
W=runpy.run_path(str(ROOT/"redraw-wire.py"))
V=K["V"];EP=K["EP"];P=runpy.run_path(str(ROOT.parent/"tv-ci-media-proof.py"))
PKG=V["PKG"];APK="/data/app/~~redraw/com.fixture/base.apk";SHA="a"*64
SCOPE=(D["CASE"],"arm64-v8a",30,"1",SHA)
class Fake:
 def __init__(self,kind="normal"):
    self.kind=kind;self.t=100.;self.first=None;self.next=None
    self.activity="VodActivity";self.keys=[];self.events=[];self.marks=[]
    self.focus="video";self.sample_select=EP[0];self.j=None
    self.orig=None;self.worker=None;self.finished=threading.Event()
    self.leaves=set();self.row_reads=0;self.pre_xml=0;self.after_xml=0
    self.full=False
 def tick(self,s):self.t+=s
 def shell(self,*a,**kw):
    def rep(out="",rc=0):return out if kw.get("check",True) else N(stdout=out,returncode=rc)
    if a==("getprop","ro.kernel.qemu"):return rep("1")
    if a==("getprop","ro.build.version.sdk"):return rep("30")
    if a[:2]==("pm","path"):return rep("package:"+APK)
    if a==("sha256sum",APK):return rep(f"{'b'*64 if self.kind=='wrong_apk' else SHA}  {APK}")
    if a[:2]==("dumpsys","package"):return rep(" versionCode=593\n versionName=5.9.3\n primaryCpuAbi=arm64-v8a")
    if a[0]=="pidof":return rep("42")
    if a[:3]==("test","!","-e"):return rep("",0 if a[-1] not in self.leaves else 1)
    if a[:2]==("uiautomator","dump"):
       self.leaves.add(a[-1])
       if self.finished.is_set():
          self.after_xml+=1;self.tick(10.)
          return rep("ERROR: could not get idle state.",1)
       self.pre_xml+=1
       return rep("UI hierchary dumped to: "+a[-1])
    if a[0]=="cat":
       assert a[-1] in self.leaves
       cards=3 if self.finished.is_set() and self.kind!="not_redrawn" else 1
       alias="wrong_pkg" if self.kind=="foreign_before" or self.kind=="foreign_after" and cards==3 else ""
       fake=K["view"](cards,self.focus,self.sample_select,"other_pkg" if alias else "")
       self.tick(.04)
       return rep(fake)
    if a[:2]==("rm","-f"):self.leaves.remove(a[-1]);return rep()
    if a[:3]==("dumpsys","activity","services"):
       return rep("ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  "+("another active service" if self.kind=="release" else "(nothing)"))
    if a==("dumpsys","media_session"):
       if self.activity!="VideoActivity":return rep("OWNED_ABSENCE")
       if self.first is None:return rep("WAITING")
       ep=self.sample_select
       pos=(self.t-(self.next if ep==EP[2] else self.first))*1000
       return rep(f"    Atlas {PKG}/Atlas (userId=0)\n"
               "      ownerPid=42, ownerUid=10020, userId=0\n"
               f"      package={PKG}\n      active=true\n"
               f"      metadata: size=2, description=Atlas Series 593, {ep}\n"
               f"      state=PlaybackState {{state=3, position={int(pos)}, speed=1, updated={int(self.t*1000)}}}\n")
    raise AssertionError(a)
 def wait(self,pred,code,seconds):
    end=self.t+seconds
    while self.t<end:
       out=pred()
       if out is not None and out is not False:return out
       self.tick(.55);time.sleep(.003)
    raise ValueError(code)
 def key(self,t,k,reason):
    assert self.activity=="VideoActivity"
    self.keys.append(k);self.tick(.18)
    prior=self.focus
    if k=="DPAD_DOWN":self.focus={"video":"flag","flag":EP[0]}[prior]
    elif k=="DPAD_RIGHT":self.focus=EP[EP.index(prior)+1]
    elif k=="DPAD_CENTER":
       assert prior==EP[-1] and self.sample_select==EP[0]
       a,b=K["get"](self.orig,K["route"](2))
       assert a==200 and b
       a,b=K["get"](self.orig,D["SITE"]["THIRD"])
       assert a==200 and b
       self.await_body(D["SITE"]["THIRD"],self.j.third_at)
       self.sample_select=EP[2];self.next=self.t
    elif k=="BACK":
       if self.full and self.kind!="full_back_loses_owner":self.full=False
       else:self.activity="VodActivity"
    else:raise AssertionError((k,reason))
 def await_body(self,label,at):
    stop=time.monotonic()+.5
    while time.monotonic()<stop:
       if self.j.after("full",label,at):return
       time.sleep(.002)
    raise AssertionError("actual HTTP test body was not journaled")
 def controls(self,mode,**kw):
    if mode=="OWNED_FULLSCREEN":return self.full and self.kind!="fullscreen_unwitnessed"
    assert mode=="V10_REDRAW_ROWS" and self.first is not None and self.activity=="VideoActivity"
    assert .5<kw["timeout"]<=9
    self.row_reads+=1
    if self.kind=="foreign_after":return W["Evidence"](False,"V10_REDRAW_ROW_CHANGED")
    if self.full or self.kind=="not_redrawn" or self.kind=="one_wait" and self.row_reads==1:
       return W["Evidence"](False,"V10_REDRAW_ROW_NOT_READY")
    selected=EP[1] if self.kind=="row_selection_only_changes" else self.sample_select
    observed=D["OBS"]["read"](("42","ef1"),K["view"](3,self.focus,selected),EP)
    focus={"video":"V","flag":"F"}.get(observed.focus[0])
    if focus is None:focus="E"+str(EP.index(observed.focus[1])+1)
    number=EP.index(observed.selected)+1
    wid=43 if self.kind in ("ui_window_changed","ui_id_and_shape_changed","real_wms_owner_changes") and self.row_reads>=2 else 31
    boxes=list(observed.boxes)
    if self.kind=="ui_id_and_shape_changed" and self.row_reads>=2:
       l,u,r,b=boxes[1]
       boxes[1]=(l+1,u,r,b)
    coords="/".join(",".join(map(str,v)) for v in (observed.frame,observed.rail,*boxes))
    wire=f"V10_REDRAW_ROW_READY;{wid};{number};{focus};{coords}"
    return W["parse"](N(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+wire+
                 "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"))
 def window(self,t,which):return {"VodActivity":"abc","VideoActivity":"ef1"}.get(which) if self.activity==which else None
 def verify(self,t,why):
    if self.activity!="VideoActivity" or self.kind=="real_wms_owner_changes" and self.row_reads>=2:
       raise ValueError(why)
 def producer(self):
    a,b=K["get"](self.orig,K["route"](0))
    if a!=200:return
    assert b and self.j.released_at is not None
    a,b=K["get"](self.orig,D["SITE"]["FIRST"])
    assert a==200 and b
    self.await_body(D["SITE"]["FIRST"],self.j.released_at)
    self.first=self.t
    self.full=self.kind in ("direct_full","full_back_loses_owner","fullscreen_unwitnessed")
    self.finished.set()
 def catalog(self,t,origin,j,note,before_catalog=None):
    self.events.append("CATALOG");self.orig,self.j=origin,j
    before_catalog()
    note("CATALOG_OPEN")
    j.gate("detail")
    self.assert_out=K["get"](origin,V["API"]+"?ac=detail&ids=atlas-series")
    assert self.assert_out[0]==200
    self.activity="VideoActivity";self.worker=threading.Thread(target=self.producer,daemon=True);self.worker.start()
    assert j.once_started.wait(.5)
    return N(pid="42",window="ef1",verify=self.verify)
 @contextmanager
 def reverse(self,t,p):
    self.events.append("REVERSE_OPEN")
    try:yield
    finally:self.events.append("REVERSE_REMOVED")
 @contextmanager
 def wrapped_server(self,vod,clips):
    with D["SITE"]["run"](vod,clips) as (addr,j):
       j.clock=lambda:self.t
       try:yield addr,j
       finally:
          j.abandon()
          if self.worker is not None:self.worker.join(3)
          assert self.worker is None or not self.worker.is_alive()
 def absence(self,body,user):
    assert user==0 and body=="OWNED_ABSENCE"
    return "COMPLETE_APP_ABSENT"
 def run(self,scope=SCOPE):
    deadline=self.t+580
    v={**V,"show_catalog":self.catalog,"current_window":self.window,"dpad_key":self.key}
    storage={"Driver":type("Driver",(),{"__init__":lambda self,*a:None})}
    setup={**D["SETUP"],"read_disabled":lambda *a:D["STEPS"][0]}
    with patch.dict(D["run"].__globals__,socket=N(if_nameindex=lambda:[(1,"lo")]),
                   time=N(monotonic=lambda:self.t,monotonic_ns=lambda:time.monotonic_ns(),sleep=self.tick),
                   SITE={**D["SITE"],"run":self.wrapped_server},SETUP=setup):
       return D["run"]({"shell":self.shell,"wait":self.wait},v,P,storage,self.controls,self.marks.append,
           scope=scope,deadline=deadline,reverse=self.reverse,app_absence=self.absence)
class Test(unittest.TestCase):
 def test_full_real_loopback_old_row_then_redraw_and_user_choice(self):
    x=Fake();self.assertTrue(x.run());self.assertEqual(tuple(x.marks),D["STEPS"])
    self.assertEqual(x.keys,["DPAD_DOWN","DPAD_DOWN","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER","BACK"])
    self.assertLess(x.j.first_at,x.j.third_at)
    self.assertFalse(x.leaves);self.assertEqual(x.events,["REVERSE_OPEN","CATALOG","REVERSE_REMOVED"])
    self.assertEqual((x.pre_xml,x.after_xml),(2,0))
    late=Fake("one_wait")
    self.assertTrue(late.run())
    self.assertEqual((late.keys,late.after_xml),(x.keys,0))
 def test_new_accessibility_registration_without_new_activity_is_not_a_window_switch(self):
    x=Fake("ui_window_changed")
    self.assertTrue(x.run())
    self.assertEqual(tuple(x.marks),D["STEPS"])
    self.assertEqual(x.after_xml,0)
    self.assertEqual(x.keys,["DPAD_DOWN","DPAD_DOWN","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER","BACK"])
 def test_wrong_owner_or_no_actual_redraw_sends_no_keys(self):
    for name,marks in (("foreign_before",1),("foreign_after",2),("not_redrawn",2),
                       ("row_selection_only_changes",2),("ui_id_and_shape_changed",2),("real_wms_owner_changes",2)):
       with self.subTest(name=name):
          x=Fake(name)
          with self.assertRaises(ValueError):x.run()
          self.assertEqual(x.keys,[])
          self.assertEqual(x.marks,list(D["STEPS"][:marks]))
          self.assertEqual(x.events[-1],"REVERSE_REMOVED");self.assertFalse(x.leaves)
 def test_typed_wire_rejects_changed_size_geometry_role_or_only_assertion(self):
    base="V10_REDRAW_ROW_READY;412;1;V;0,0,960,600/0,390,950,500/5,400,200,490/205,400,400,490/405,400,600,490"
    prefix="INSTRUMENTATION_STATUS: probe="
    def packet(body,outcome="WITNESSED",final="-1"):
       return W["parse"](N(returncode=0,stdout=(prefix+body+"\nINSTRUMENTATION_STATUS_CODE: 1\n"
                              "INSTRUMENTATION_RESULT: signal="+outcome+"\nINSTRUMENTATION_CODE: "+final+"\n")))
    self.assertTrue(packet(base))
    for a,b in ((";412;",";2147483648;"),(";1;V;",";0;V;"),(";1;V;",";1;X;"),
               ("205,400","190,400"),("400,490","400,510"),("0,0,960","0,0,99")):
       self.assertFalse(packet(base.replace(a,b)))
    self.assertFalse(packet(base,"NO_MATCH","0"))
    rejected=packet("V10_REDRAW_ROW_NOT_READY","NO_MATCH","0")
    self.assertEqual((bool(rejected),rejected.reason),(False,"V10_REDRAW_ROW_NOT_READY"))
 def test_only_proven_fullscreen_gets_one_normal_back_to_same_detail(self):
    good=Fake("direct_full")
    self.assertTrue(good.run())
    self.assertEqual(good.keys,["BACK","DPAD_DOWN","DPAD_DOWN","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER","BACK"])
    self.assertEqual(good.after_xml,0)
    invalid=Fake("fullscreen_unwitnessed")
    with self.assertRaisesRegex(ValueError,"ROW_NOT_READY"):invalid.run()
    self.assertEqual((invalid.keys,invalid.marks),([],list(D["STEPS"][:2])))
    lost=Fake("full_back_loses_owner")
    with self.assertRaisesRegex(ValueError,"VIDEO_OWNER"):lost.run()
    self.assertEqual((lost.keys,lost.marks),(["BACK"],list(D["STEPS"][:2])))
 def test_missing_release_cannot_claim_full_journey(self):
    x=Fake("release")
    with self.assertRaisesRegex(ValueError,"RELEASE_NOT_WITNESSED"):x.run()
    self.assertEqual(x.marks,list(D["STEPS"][:-1]))
    self.assertEqual(x.events[-1],"REVERSE_REMOVED");self.assertFalse(x.leaves)
 def test_wrong_apk_before_any_guest_fixture(self):
    x=Fake("wrong_apk")
    with self.assertRaisesRegex(ValueError,"APK_BYTES"):x.run()
    self.assertEqual((x.keys,x.events,x.marks),([],[],[]))
if __name__=="__main__":unittest.main(verbosity=2)
