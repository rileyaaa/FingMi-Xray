"""Fake Android with actual owned-phase calls, no app or permissions changed."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
from xml.etree.ElementTree import Element

P=Path(__file__).resolve().parent
D=run_path(str(P/"picker-grant.py"))
T=run_path(str(P/"test-direct-entry.py"))
APP,SYS=D["APP"],D["SYS"]
HOME,VIDEO,SYSTEM=T["app_win"],T["vid_win"],T["sys_win"]
SETTING=("8a",APP,".ui.activity.SettingActivity")
EDITOR=("8b",APP,".ui.activity.SettingActivity")
FILE=("8c",APP,".ui.activity.FileActivity")
def row(nm,text):return Element("node",{"resource-id":APP+":id/"+nm,"text":text})
def unique(xs):
    x=list(xs)
    return x[0] if len(x)==1 else None
S={"unique":unique,"rid":lambda x,n:x.get("resource-id")==APP+":id/"+n,
   "name":lambda x:x.get("text","")}

class Guest(T["Fake"]):
    def __init__(self,mode):
        super().__init__("ok")
        self.mode=mode;self.seed_events=[];self.value="x" if mode=="original-has-source" else ""
    def home_settings(self):
        assert self.current==HOME
        self.current=SETTING;self.seed_events.append("SETTINGS")
    def snapshot(self,pkg,cls):
        if self.current!=SETTING:return None
        return N(owner=SETTING,nodes=[row("liveUrl",self.value)])
    def editor(self):
        assert self.current==SETTING
        self.current=EDITOR;self.seed_events.append("EDITOR")
    def editor_view(self):
        if self.current!=EDITOR:return None
        return self.current,row("text","wrong" if self.mode=="wrong-editor" else "")
    def choose(self,pred,cls,*,anchor):
        assert self.current==EDITOR and cls=="SettingActivity" and anchor==EDITOR
        if pred(row("negative","")):
            assert self.grant_possible and self.seed_events[-1]=="FILE_BACK"
            self.current=SETTING;self.seed_events.append("CANCEL")
            if self.mode=="value-changed":self.value="wrong"
            return
        assert pred(row("choose",""))
        self.current=FILE if self.mode=="already-granted" else SYSTEM
        self.seed_events.append("PICKER")
    def permit(self,v):
        assert v is True and self.current==SYSTEM and not self.grant_possible
        self.seed_events.append("PERMIT")
        self.grant_possible=True
        if self.mode=="focus":raise ValueError("STORAGE_FOCUS_UNWITNESSED")
        self.current=FILE
    def back(self,own):
        assert own==self.current==FILE
        self.current=EDITOR if self.mode!="wrong-returned-editor" else SETTING
        self.seed_events.append("FILE_BACK")
    def back_to_home(self):
        assert self.current==SETTING
        self.current=HOME
        self.seed_events.append("BACK")
    def sh(self,*a,timeout,check=True):
        if a[:3]==("am","start","-W"):
            assert self.current==HOME and self.grant_possible and len(self.seed_events)==7
            self.events.append("VIEW")
            self.current=SYSTEM if self.mode=="permission-reopened" else VIDEO
            return N(returncode=0,stdout="Status: ok\n")
        return super().sh(*a,timeout=timeout,check=check)

for mode,keys,views,yes in (
    ("ok",7,1,True),("original-has-source",1,0,False),("wrong-editor",2,0,False),
    ("already-granted",3,0,False),("focus",4,0,False),("value-changed",6,0,False),
    ("permission-reopened",7,1,False),("stale",7,0,False),("false-package",7,0,False),("wrong-returned-editor",5,0,False),
    ("unclean-start",0,0,False),
):
    g=Guest(mode)
    try:
        receipt=D["seed"](g,S,g,lambda:True,lambda:mode!="unclean-start",g.now,500.)
        if mode=="stale":g.t+=30
        v=D["enter"](g,g,T["nonce"],T["loc"],receipt,lambda:mode!="false-package",lambda:True,g.now,500.)
    except ValueError as e:v=str(e)
    assert (v==(HOME,VIDEO,35100))==yes,(mode,v)
    assert len(g.seed_events)==keys and len(g.events)==views,(mode,g.seed_events,g.events,v)
    assert all(x in ("VIEW",) for x in g.events)
print("A07_VISIBLE_PICKER_CANCEL_THEN_DIRECT_VIEW_HOST_11_OF_11; normal permission, no configuration save and no playback claimed")
