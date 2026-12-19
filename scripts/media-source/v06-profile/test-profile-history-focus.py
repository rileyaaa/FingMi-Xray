from __future__ import annotations
import io,re,runpy,sys,unittest
from contextlib import redirect_stdout
from pathlib import Path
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
def screen(current,*,history_profile="n",shift=False,unowned=False):
    x=E.Element("node",{"package":P,"class":"android.widget.LinearLayout","bounds":"[0,0][1280,720]"})
    x.append(e("title",north,"[10,10][600,75]"))
    grid=e("recycler","","[0,100][1280,720]");x.append(grid)
    row=e("row_content","","[10,120][1240,236]");row.set("class",vod["MENU_ROW"]);grid.append(row)
    for i,(role,word) in enumerate(zip(Roles,Words)):
        a=40+i*236
        card=e("item","",f"[{a},135][{a+150},211]","true" if role==current else "false","true")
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
    self.tv={"wait":self.wait,"Stop":mod["Refused"],"require":lambda ok,why:mod["need"](ok,why.removeprefix("V06_PROFILE_")),
             "shell":self.shell}
    m=mod["Normal"].__new__(mod["Normal"])
    m.tv,m.v,m.pid,m.d=self.tv,vod,"42",self
    m.home=lambda p:HH;m.play=lambda p,o,g,x,y:("PLAY",p,g)
    m.j=SimpleNamespace(observed=lambda p,k,g: p=="north" and k=="detail" and g==17)
    m.snap=self.snap
    self.work=m
 def owns(self,p,c=None):
    return self.win if self.win[1]==p and (c is None or self.win[2].endswith("."+c)) else None
 def snap(self,c,w):
    self.reads+=1
    if self.owns(P,c)!=w:return None
    return SimpleNamespace(owner=self.win,nodes=screen(self.nav,history_profile=self.r3_history,shift=self.shift,
                                                     unowned=self.variant=="unowned" and self.nav=="history"))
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

if __name__=="__main__":unittest.main(verbosity=2)
