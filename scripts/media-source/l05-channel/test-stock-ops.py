"""The concrete integration adapter, with fixed valid/invalid owned Home/editor/ADB fixtures."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from xml.etree.ElementTree import Element,SubElement
import time

J=run_path(str(Path(__file__).with_name("journey.py")))
P=J["PKG"]
R=run_path(str(Path(__file__).with_name("release_transcript.py")))


class Stop(Exception):pass
def req(x,c):
    if not x:raise Stop(c)
def wait(p,r,_):
    x=p()
    if not x:raise Stop(r)
    return x


class TV:
    def __init__(self,case):
        self.case=case;self.pid=33;self.kind="HomeActivity";self.got=[]
        self.focus=0;self.entered="";self.panel=None;self.sent=False;self.mapped=None
        self.confirmed=False;self.violated=False
    def w(self):return (self.pid,"1a" if self.kind=="HomeActivity" else "2b",self.kind)
    def nodes(self):
        root=Element("hierarchy")
        def node(parent,res,text,box,focus=False,click=False,class_="",can=False):
            return SubElement(parent,"node",{"package":P,"resource-id":P+":id/"+res if res else "",
                "text":text,"bounds":box,"focused":str(focus).lower(),"clickable":str(click).lower(),
                "enabled":"true","focusable":str(can).lower(),"class":class_})
        frame=node(root,"","","[0,0][960,630]")
        node(frame,"title","TV","[0,0][960,40]")
        grid=node(frame,"recycler","","[0,45][960,600]")
        row=node(grid,"row_content","","[0,45][960,160]",class_="androidx.leanback.widget.HorizontalGridView")
        for n,role in enumerate(("Vod","Live","Setting")):
            x=50+170*n
            own=node(row,"","",f"[{x},55][{x+110},150]",n==self.focus,True,can=True)
            node(own,"text",role,f"[{x+3},66][{x+102},130]")
        return list(root.iter("node"))
    def shell(self,*a,**kw):
        if a==("pidof",P) and kw.get("check") is False:
            return SimpleNamespace(returncode=1 if self.pid==0 else 0, stdout="")
        if a==("pidof",P):return str(self.pid)
        if a==("dumpsys","window"):
            pid,tok,name=self.w()
            return f"  mCurrentFocus=Window{{{tok} u0 {P}/.ui.activity.{name}}}"
        if a==("dumpsys","media_session"):
            return SimpleNamespace(returncode=0,stdout=R["dump"]())
        if a==("dumpsys","activity","services",R["COMPONENT"]):
            return SimpleNamespace(returncode=0,stdout=R["NO_SERVICE"])
        if a[:3]==("input","dpad","keyevent"):
            k=a[-1].removeprefix("KEYCODE_");self.got.append(k)
            if k=="DPAD_RIGHT":
                self.focus=min(self.focus+1,2)
            elif k=="DPAD_CENTER":
                self.kind="SettingActivity" if self.focus==2 else "LiveActivity"
            elif k=="BACK":
                self.kind="HomeActivity";self.focus=0
            return SimpleNamespace(returncode=0,stdout="")
        if a[:2]==("input","text"):
            self.got.append("TEXT_PREFIX" if a[2]=="h" else "TEXT_SUFFIX")
            if a[2]=="h":
                self.entered="h" if self.case=="wrong_editor" else "http://"
            else:
                self.entered+=a[2]
            return ""
        if a==("am","force-stop",P):
            self.got.append("SCOPED_STOCK_FORCE_STOP")
            self.pid=0;return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(a)
    def option(self,role):
        assert self.kind=="SettingActivity"
        self.got.append("OPTION_"+role)
        if role=="enable_unknown":raise AssertionError("out of scope")
        if role=="live":self.panel="edit"
        if role=="positive":
            assert self.panel=="edit"
            self.confirmed=True;self.panel=None
    def option_entry(self,stage):
        assert self.panel=="edit"
        return {"text":self.entered}
    def tap(self,node):assert self.panel=="edit" and node["text"]==""
    def start(self):
        assert self.pid==0
        self.pid=34
        self.kind="HomeActivity"
    def adb(self,*a,**kw):
        if a==("reverse","--list"):
            return "" if self.mapped is None else "guest "+self.mapped[0]+" "+self.mapped[1]
        if a[:2]==("reverse","--no-rebind"):
            self.got.append("ADD")
            assert self.mapped is None
            self.mapped=(a[2],a[3]) if self.case!="unexpected_reverse" else ("tcp:7759","tcp:8880")
            return SimpleNamespace(returncode=0,stdout="")
        if a[:2]==("reverse","--remove"):
            self.got.append("REMOVE")
            assert self.mapped==(a[2],a[2])
            self.mapped=None
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(a)
    def env(self):
        return {"require":req,"wait":wait,"Stop":Stop,"ui":self.nodes,"shell":self.shell,"adb":self.adb,
                "open_option":self.option,"playlist_entry":self.option_entry,"tap":self.tap}


ok=TV("valid")
o=J["stock_ops"](ok.env(),ok.start)
b=SimpleNamespace(whole=lambda path,cut:path=="/catalog.json" and ok.confirmed and time.monotonic()>=cut)
d=time.monotonic()+100
a=o["configure_live"]("http://127.0.0.1:54321/catalog.json",b,d)
assert a==ok.w() and ok.got==["DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER","OPTION_live","TEXT_PREFIX","TEXT_SUFFIX","OPTION_positive","BACK"]
start=o["enter_live"](a,d)
assert ok.kind=="LiveActivity" and time.monotonic()>=start
assert ok.got[-2:]==["DPAD_RIGHT","DPAD_CENTER"]
ok.kind="HomeActivity"
new=o["cold_stock_home"](ok.w(),d)
assert new[0]==34 and ok.got[-1]=="SCOPED_STOCK_FORCE_STOP"

bad=TV("wrong_editor");o=J["stock_ops"](bad.env(),bad.start)
try:o["configure_live"]("http://127.0.0.1:54321/catalog.json",b,d)
except Stop as e:assert str(e)=="L05_EDITOR_SCHEME_NOT_OWNED"
else:raise AssertionError("unsafe config text accepted")
assert "TEXT_SUFFIX" not in bad.got and not bad.confirmed

ok=TV("valid");o=J["stock_ops"](ok.env(),ok.start)
try:
    with o["mirror"](7788):
        raise LookupError("synthetic test consumer abort")
except LookupError:pass
assert ok.got==["ADD","REMOVE"] and ok.mapped is None
old=TV("valid");old.mapped=("tcp:1234","tcp:1234")
try:
    with J["stock_ops"](old.env(),old.start)["mirror"](7788):raise AssertionError("preexisting map")
except Stop as e:assert str(e)=="L05_REVERSE_ALREADY_PRESENT"
assert old.got==[] and old.mapped==("tcp:1234","tcp:1234")
wrong=TV("unexpected_reverse")
try:
    with J["stock_ops"](wrong.env(),wrong.start)["mirror"](7788):raise AssertionError("foreign map")
except Stop as e:assert str(e)=="L05_REVERSE_OWNERSHIP_LOST"
assert wrong.got==["ADD"] and wrong.mapped==("tcp:7759","tcp:8880")
print("L05_STOCK_ADAPTER 7/7 owned Home/edit/cold launch and reverse cleanup; guest doubles")
