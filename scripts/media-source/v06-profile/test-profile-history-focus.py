from __future__ import annotations
import io,re,runpy,sys,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from xml.etree import ElementTree as E

here=Path(__file__).resolve().parent
P="com.fongmi.android.tv"
vod=runpy.run_path(str(here.parent/"tv-ci-vod.py"))
cand=runpy.run_path(str(here/"profile-journey.py"))
base=cand
north=base["NAMES"]["north"];south=base["NAMES"]["south"]
A=base["EPISODE"]["north"];B=base["EPISODE"]["south"]
Roles=("vod","search","keep","connect","setting")
Words=("Vod","Search","Keep","Connect","Setting")
HH=("ca80",P,".ui.activity.HomeActivity")
VV=("ca81",P,".ui.activity.VideoActivity")
def e(id_,text="",shape="[20,20][100,70]",focus="false",click="false"):
    return E.Element("node",{"package":P,"class":"android.widget.TextView","resource-id":P+":id/"+id_,"text":text,
                             "bounds":shape,"enabled":"true","focused":focus,"clickable":click,"focusable":click})
def screen(current,*,history_profile="n",shift=False,unowned=False,reflow="none"):
    x=E.Element("node",{"package":P,"class":"android.widget.LinearLayout","bounds":"[0,0][1280,720]"})
    toolbar=e("toolbar","","[0,0][1280,100]")
    toolbar.set("class","androidx.appcompat.widget.LinearLayoutCompat")
    toolbar.append(e("title",north,"[10,10][600,75]"))
    if reflow in ("none","visible_toolbar"):x.append(toolbar)
    rect={"none":"[0,100][1280,720]","collapse":"[0,0][1280,720]",
          "visible_toolbar":"[0,0][1280,720]","offset":"[0,15][1280,720]",
          "width":"[10,0][1280,720]","bottom":"[0,0][1280,700]",
          "replacement":"[0,0][1280,720]","two_focus":"[0,0][1280,720]"}
    grid=e("recycler","",rect[reflow]);x.append(grid)
    grid.set("class","androidx.leanback.widget.VerticalGridView" if reflow!="replacement"
             else "android.widget.FrameLayout")
    row=e("row_content","","[10,120][1240,236]");row.set("class",vod["MENU_ROW"]);grid.append(row)
    for i,(role,word) in enumerate(zip(Roles,Words)):
        a=40+i*236
        card=e("item","",f"[{a},135][{a+150},211]",
               "true" if role==current or reflow=="two_focus" and role=="vod" else "false","true")
        card.append(e("text",word,f"[{a+10},150][{a+126},191]"));row.append(card)
    grid.append(e("text","History","[20,245][175,269]"))
    if history_profile=="missing":return tuple(x.iter("node"))
    tile=e("row_content","","[15,278][1200,665]");tile.set("class",vod["MENU_ROW"])
    box="[20,300][220,629]" if not shift else "[16,290][226,640]"
    card=e("vodCard","",box,"true" if current=="history" else "false","true")
    card.append(e("name",base["MOVIE"],"[45,492][205,519]"))
    card.append(e("site",north if history_profile=="n" else south,"[45,523][205,553]"))
    card.append(e("remark",A if history_profile=="n" else B,"[45,562][205,596]"))
    if unowned:card.set("package","com.android.other")
    tile.append(card);grid.append(tile)
    return tuple(x.iter("node"))

class Fake:
 def __init__(self,mod,start="setting",variant="expected"):
    self.mod=mod;self.nav=start;self.variant=variant;self.r3_history="n";self.shift=False;self.win=HH;self.keys=[]
    self.owner=object();self.reads=0;self.sample=SimpleNamespace(owner=HH)
    self.released=False
    self.tv={"wait":self.wait,"Stop":mod["Refused"],"require":lambda ok,why:mod["need"](ok,why.removeprefix("V06_PROFILE_")),
             "shell":self.shell}
    m=mod["Normal"].__new__(mod["Normal"])
    m.tv,m.v,m.pid,m.d=self.tv,vod,"42",self
    m.home=lambda p:HH;m.play=lambda p,o,g,x,y:("PLAY",p,g)
    m.resume_play=lambda p,o,g,t:("PLAY",p,g)
    def finish_route(home,owner,*,playback):
       assert self.win==VV and home==HH
       self.win=HH;self.released=True
       if self.variant=="bad_return_focus":self.nav="unknown"
    m.exit_owned=finish_route
    m.j=SimpleNamespace(observed=lambda p,k,g: p=="north" and k=="detail" and g==17)
    m.snap=self.snap
    self.work=m
 def owns(self,p,c=None):
    return self.win if self.win[1]==p and (c is None or self.win[2].endswith("."+c)) else None
 def snap(self,c,w):
    self.reads+=1
    if self.owns(P,c)!=w:return None
    reflows=("collapse","offset","width","bottom","replacement","visible_toolbar","two_focus")
    mode=self.variant if self.nav=="history" and self.variant in reflows else (
          "collapse" if self.nav=="unknown" else "none")
    return SimpleNamespace(owner=self.win,nodes=screen(self.nav,history_profile=self.r3_history,shift=self.shift,
                                                     unowned=self.variant=="unowned" and self.nav=="history",reflow=mode))
 def wait(self,call,reason,seconds):
    for _ in range(5):
      a=call()
      if a:return a
    raise self.mod["Refused"](reason)
 def shell(self,*args,**kw):
    if args[:3]==("input","dpad","keyevent"):
       self.key(HH,args[3].removeprefix("KEYCODE_"))
       return SimpleNamespace(returncode=0,stdout="")
    raise AssertionError(args)
 def key(self,owner,code):
    if owner!=self.win:raise AssertionError("unsafe key after lost window")
    self.keys.append(code)
    if code=="DPAD_LEFT":
       if self.variant=="lost":self.win=("z",P,".ui.activity.HomeActivity");return
       idx=Roles.index(self.nav)
       self.nav=Roles[max(0,idx-1)]
       return
    if code=="DPAD_DOWN":
       if self.nav!="vod" or self.variant=="stuck":return
       if self.variant=="other":self.r3_history="s"
       elif self.variant=="missing":self.r3_history="missing"
       self.nav="history";self.shift=True
       return
    if code=="DPAD_UP":
       if not self.released or self.nav!="history":raise AssertionError("unsafe up")
       self.nav="vod";return
    if code=="DPAD_CENTER":
       if self.nav!="history" or self.r3_history!="n":raise AssertionError("unsafe center")
       self.win=VV
       return
    raise AssertionError(code)
 def screen(self,c):
    one=self.owns(P,c)
    if one is None:raise AssertionError(c)
    return one

class Test(unittest.TestCase):
 def test_vod_anchor_normal_select_same_visible_card(self):
    f=Fake(cand)
    self.assertEqual(f.work.resume("north",17),("PLAY","north",17))
    self.assertEqual(f.keys,["DPAD_LEFT"]*4+["DPAD_DOWN","DPAD_CENTER"])
    self.assertTrue(f.shift)
 def test_existing_first_anchor_and_already_focused(self):
    for focus,keys in (("vod",["DPAD_DOWN","DPAD_CENTER"]),("history",["DPAD_CENTER"])):
       f=Fake(cand,start=focus)
       self.assertEqual(f.work.resume("north",17),("PLAY","north",17))
       self.assertEqual(f.keys,keys)
 def test_wrong_profile_is_rejected_before_center(self):
    f=Fake(cand,variant="other")
    with self.assertRaisesRegex(cand["Refused"],"WRONG_PROFILE_IN_HISTORY"):f.work.resume("north",17)
    self.assertNotIn("DPAD_CENTER",f.keys)
 def test_no_double_down_or_wrong_surface(self):
    for variant,reason in (("stuck","OWNED_CARD_NOT_FOCUSED"),("missing","PROFILE_CARD_NOT_WITNESSED"),("unowned","PROFILE_CARD_NOT_WITNESSED")):
       f=Fake(cand,variant=variant)
       stream=io.StringIO()
       with redirect_stdout(stream),self.assertRaisesRegex(cand["Refused"],"HISTORY_FOCUS_NOT_MOVED"):
           f.work.resume("north",17)
       self.assertEqual(f.keys,["DPAD_LEFT"]*4+["DPAD_DOWN"])
       self.assertIn(reason,stream.getvalue())
 def test_changed_window_terminates_lateral_navigation(self):
    f=Fake(cand,variant="lost")
    with self.assertRaisesRegex(cand["Refused"],"HISTORY_HOME_OWNER_CHANGED"):f.work.resume("north",17)
    self.assertEqual(f.keys,["DPAD_LEFT"])

 def test_measured_toolbar_collapse_permits_only_one_confirmation(self):
    f=Fake(cand,variant="collapse")
    stream=io.StringIO()
    with redirect_stdout(stream):
       self.assertEqual(f.work.resume("north",17),("PLAY","north",17))
       self.assertTrue(f.work.finish("north"))
    self.assertIn("HISTORY_RETURN OWNED_TOOLBAR_COLLAPSED",stream.getvalue())
    self.assertIn("HISTORY_RETURN OWNED_MENU_RESTORED",stream.getvalue())
    self.assertEqual(f.keys,["DPAD_LEFT"]*4+["DPAD_DOWN","DPAD_CENTER","DPAD_UP"])
    self.assertTrue(f.released)
 def test_unexplained_viewport_and_wrong_focus_send_no_confirm(self):
    for variant in ("offset","width","bottom","replacement","visible_toolbar","two_focus"):
       with self.subTest(variant=variant):
          f=Fake(cand,start="vod",variant=variant)
          with redirect_stdout(io.StringIO()),self.assertRaisesRegex(cand["Refused"],"HISTORY_FOCUS_NOT_MOVED"):
             f.work.resume("north",17)
          self.assertEqual(f.keys,["DPAD_DOWN"])
 def test_unowned_return_does_not_send_up(self):
    f=Fake(cand,start="history",variant="bad_return_focus")
    self.assertEqual(f.work.resume("north",17),("PLAY","north",17))
    with self.assertRaisesRegex(cand["Refused"],"HISTORY_RETURN_CARD_UNWITNESSED"):
       f.work.finish("north")
    self.assertEqual(f.keys,["DPAD_CENTER"])
    self.assertTrue(f.released)


class ClockTest(unittest.TestCase):
 def test_single_history_activation_compares_instance_clock_and_fresh_publication(self):
    proof=runpy.run_path(str(here.parent/"tv-ci-media-proof.py"))
    ac=base["Normal"]
    def trial(name):
       keys=[]; clk=0.
       def clock():return clk
       def s(*args,**kwargs):
          assert args==("dumpsys","media_session")
          if name=="needs-second-key" or name=="not-ready":return ""
          tag="Other" if name=="changed-owner" and clk>=3 else "Atlas"
          episode=B if name=="other-episode" else A
          pos=3500 if name=="early-zero" else (19500 if clk<3 or name=="stale" else 22500)
          speed=1.5 if name=="not-default-rate" else 1
          published=101000 if clk<3 or name=="stale" else 104000
          return (f"    {tag} {P}/{tag} (userId=0)\n"
                  f"      ownerPid={43 if name=='other-pid' else 42}, ownerUid=10014, userId=0\n"
                  f"      package={P}\n      active=true\n"
                  f"      metadata: size=2, description=Atlas Series 593, {episode}, null\n"
                  f"      state=PlaybackState {{state=3, position={pos}, speed={speed}, updated={published}}}\n")
       def shell_window(cls):
          nonlocal clk
          assert cls=="VideoActivity"
          if name=="late-zero":clk=18.5
          if name=="early-zero":clk=3.0
          return VV
       def wait(read,why,seconds):
          nonlocal clk
          until=clk+seconds
          while clk<until:
             if (sample:=read()) is not None:return sample
             clk+=.5
          raise base["Refused"](why)
       def key(win,code):
          self.assertEqual(win,HH)
          keys.append(code)
       owner=SimpleNamespace(window=VV[0],verify=lambda *args:None)
       driver=SimpleNamespace(key=key,screen=shell_window)
       flow=ac({"profile_driver":driver,"shell":s,"wait":wait},
               {"observed_episode":vod["observed_episode"],"DetailOwner":lambda *args:owner},
               proof,{}, {},SimpleNamespace(observed=lambda *args:True),"42",60.,lambda *a:None)
       h=SimpleNamespace(focused=True)
       flow.home=lambda p:HH
       flow.home_history=lambda p:h
       flow.history_focus=lambda *args:h
       flow.history_row=lambda *args:h
       expected={
          "needs-second-key":"HISTORY_RESUME_NOT_PLAYING","late-zero":"HISTORY_RESUME_CLOCK_BUDGET",
          "early-zero":"HISTORY_RESUME_POSITION_NOT_PROVEN","not-default-rate":"HISTORY_RESUME_SPEED",
          "stale":"HISTORY_RESUME_NOT_ADVANCING","changed-owner":"SESSION_CHANGED",
          "other-episode":"HISTORY_RESUME_NOT_PLAYING","other-pid":"MEDIA_PID",
       }
       with patch.dict(ac.resume.__globals__,time=SimpleNamespace(monotonic=clock)):
          if name=="history":
             returned=flow.resume("north",17)
             self.assertEqual((returned.first,returned.position),(19500,22500))
          else:
             with self.assertRaisesRegex(base["Refused"],expected[name]):flow.resume("north",17)
       self.assertEqual(keys,["DPAD_CENTER"])
    for case in ("history","needs-second-key","late-zero","early-zero","not-default-rate",
                 "stale","changed-owner","other-episode","other-pid"):
       with self.subTest(case=case):trial(case)

if __name__=="__main__":unittest.main(verbosity=2)
