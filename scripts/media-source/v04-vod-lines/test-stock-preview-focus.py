"""V04 exact stock Driver and normal VOD focus helpers at a synthetic Android boundary."""
import argparse
from pathlib import Path
import hashlib
import runpy
from types import SimpleNamespace

p=argparse.ArgumentParser()
p.add_argument("--base",type=Path,default=Path(__file__).resolve().parents[1])
p.add_argument("--expect-old",action="store_true")
p.add_argument("--product-source",type=Path)
a=p.parse_args()
base=a.base.resolve()
stock=runpy.run_path(str(base/"v04-vod-lines/stock-adapter.py"))
V=stock["load"](base,"tv-ci-vod.py")
if a.product_source is not None:
    b=a.product_source.read_bytes();assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()=="cbb0454d0f48e786a6de28084fa22a7b0a01fa3d"
    j=b.decode().split("public void renderDetail(Vod item, History history) {",1)[1].split("@Override",1)[0]
    assert j.count("mBinding.video.requestFocus();")==1

O=stock["ORDER"]; labels=stock["CAT"]["LABELS"]; pkg=stock["APP"]; label=O["LABEL"]
assert pkg==V["PKG"] and label in V["EPISODES"] and "video" not in V["ALLOWED_ROWS"]
class Refused(ValueError): pass

def require(ok,why):
    if not ok:raise Refused(why)

def slot(role):
    boxes={"video":(40,40,280,184),"flag":(40,189,104,220),"episode":(40,224,101,252)}
    return (role,label if role=="episode" else "",boxes[role])

class Guest:
    def __init__(self,role,kind="normal"):
        self.role,self.kind=role,kind; self.pid="123";self.window="bead";self.keys=[];self.reads=0
        self.selected=0;self.playing=False;self.t=100.
    def shell(self,*arg,timeout=20,check=True):
        if arg==("pidof",pkg):return self.pid
        if arg==("dumpsys","window"):
            return f"mCurrentFocus=Window{{{self.window} u0 {pkg}/.ui.activity.VideoActivity}}"
        if arg==("am","instrument","-w","-r","-e","mode","V04_LINE_FLAGS",stock["INSTRUMENT"]):
            if self.kind=="cell_set_probe":
                return SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe=V04_FLAG_READ_CELL_SET\n"
                    "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")
            chosen=2 if self.kind=="wrong_line" else self.selected+1
            if self.kind=="wrong_line_after" and len(self.keys):chosen=2
            focus=self.selected+1 if self.role=="flag" else 0
            return SimpleNamespace(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe=V04_LINE_STRIP_READY;{chosen};{focus}\n"
                   "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
        if arg[:3]==("input","dpad","keyevent") and len(arg)==4:
            k=arg[3].removeprefix("KEYCODE_");self.keys.append(k)
            if self.kind=="no_ack":return SimpleNamespace(returncode=1,stdout="")
            if k=="DPAD_DOWN":
                if self.kind=="lost_focus":self.role=None
                elif self.kind=="does_not_move":pass
                elif self.role=="video":self.role="episode" if self.kind=="wrong_row" else "flag"
                elif self.role=="flag":self.role="episode"
                if self.kind=="different_window":self.window="dead"
            elif k=="DPAD_UP" and self.role=="episode":self.role="flag"
            elif k=="DPAD_CENTER" and self.role=="episode":self.playing=True
            elif k=="BACK" and self.playing:self.playing=False;self.role="video"
            else:raise AssertionError((arg,self.role))
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(arg)
    def controls(self,mode,*,timeout):
        if mode=="OWNED_FULLSCREEN":return self.playing
        assert mode=="VOD_DETAIL"
        self.reads+=1
        focus=slot(self.role) if self.role is not None else None
        if self.kind=="preview_changed" and not self.keys and self.reads>=2:
            focus=("video","",(44,40,280,184))
        return SimpleNamespace(detail=SimpleNamespace(window=141,order=V["EPISODES"],direction="→",
                                                       focus=focus,shape=((0,0,320,260),)*5))
    def driver(self):
        tv={"shell":self.shell,"require":require,"Stop":Refused}
        q=stock["Driver"](tv,V,{}, {},self.controls,{}, {},{},None,None,10043,800.,lambda:True)
        q.now=lambda:self.t
        q.pause=lambda seconds:setattr(self,"t",self.t+seconds)
        q.identity=q.owner();q._owner=V["DetailOwner"](self.pid,self.window)
        q.inspect,q.stock_key=V["direct_detail"](tv,q._owner,self.controls)
        return q

def full(g,q):return q.full_episode(q.identity,label)
def flag(g,q):return q.focus_current_flag(q.identity,0)
def backflag(g,q):
    g.playing=True;q.in_full=True
    assert q.normal_back_to_detail(q.identity)
    return flag(g,q)

def exercise(role,kind,op,keys,error=None,result=None):
    g=Guest(role,kind);q=g.driver();out=None;err=None
    if kind=="owner_before":g.pid="456"
    if kind=="deadline_before":g.t=760.
    try:out=op(g,q)
    except (Refused,O["Stop"]) as ex:err=str(ex)
    assert (g.keys,err,out)==(keys,error,result),(role,kind,g.keys,err,out,keys,error,result)
    return g

if a.expect_old:
    for op in (full,flag):exercise("video","normal",op,[],"VOD_NO_OWNED_DETAIL_FOCUS")
    exercise("video","normal",backflag,["BACK"],"VOD_NO_OWNED_DETAIL_FOCUS")
    exercise("episode","normal",full,["DPAD_CENTER"],result=True)
    print("V04_PREVIEW_EXACT_OLD 3 ordinary preview paths refused before navigation; existing episode passes")
else:
    D="DPAD_DOWN"; U="DPAD_UP"; C="DPAD_CENTER"
    exercise("video","normal",full,[D,D,C],result=True)
    exercise("flag","normal",full,[D,C],result=True)
    exercise("episode","normal",full,[C],result=True)
    exercise("video","normal",flag,[D],result=True)
    exercise("episode","normal",flag,[U],result=True)
    exercise("flag","normal",flag,[],result=True)
    exercise("video","normal",backflag,["BACK",D],result=True)
    exercise("video","preview_changed",full,[],"VOD_DETAIL_PREVIEW_CHANGED")
    exercise("video","lost_focus",full,[D],"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED")
    exercise("video","wrong_row",full,[D],"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED")
    exercise("video","does_not_move",full,[D],"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED")
    exercise("video","different_window",full,[D],"VOD_DETAIL_OWNER_CHANGED_WINDOW")
    exercise("video","no_ack",full,[D],"VOD_DETAIL_KEY_ACK_UNAVAILABLE")
    exercise("video","owner_before",full,[],"V04_STOCK_OWNER_CHANGED")
    exercise("video","deadline_before",full,[],"V04_STOCK_OWNER_CHANGED")
    exercise("video","wrong_line",flag,[],"V04_FLAG_RESTORED_SELECTION_UNWITNESSED")
    exercise("video","wrong_line_after",flag,[D],"VOD_NO_OWNED_DETAIL_FOCUS")
    print("V04_PREVIEW_EXACT_STOCK_NAVIGATION 17/17; true controller/stock helpers, fake Android; no retry or guessed activation")

# Probe failures deliberately use Activity.RESULT_CANCELED and are not shapes.
if not a.expect_old:
    def packet(code, allow=False, rc=0):
        outcome="WITNESSED" if allow else "NO_MATCH"
        number="-1" if allow else "0"
        return SimpleNamespace(returncode=rc,stdout=("INSTRUMENTATION_STATUS: probe="+code+"\n"
            "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal="+outcome+"\n"
            "INSTRUMENTATION_CODE: "+number+"\n"))
    assert stock["flag_payload"](packet("V04_LINE_STRIP_READY;1;1",True))=="V04_LINE_STRIP_READY;1;1"
    checks=[(packet(x),x) for x in stock["FLAG_READ_REFUSALS"]]
    checks.extend((packet(code,allow,rc),"V04_FLAG_READ_WIRE_UNWITNESSED") for code,allow,rc in (
        ("V04_FLAG_READ_ROOT",True,0),("V04_FLAG_READ_ROOT_NOT_RETURNED",True,0),
        ("V04_FLAG_READ_ROOT_LOST_ON_READBACK",True,0),("V04_FLAG_READ_ROOT_WINDOW_ID",True,0),
        ("V04_FLAG_READ_ROOT_PACKAGE",True,0),("V04_FLAG_READ_ROOT_NOT_VISIBLE",True,0),
        ("V04_FLAG_READ_ROOT_DISABLED",True,0),
        ("V04_FLAG_READ_ROOT_NOT_RETURNED:x",False,0),("V04_FLAG_READ_UNKNOWN",False,0),
        ("V04_LINE_STRIP_READY;1;1",False,0),("V04_FLAG_READ_ROOT",False,1),
        ("V04_FLAG_READ_ROOT synthetic trailer",False,0)))
    for value,want in checks:
        try:stock["flag_payload"](value)
        except O["Stop"] as e:assert str(e)==want
        else:raise AssertionError("diagnostic proc considered a shape")
    exercise("video","cell_set_probe",flag,[],"V04_FLAG_READ_CELL_SET")
    print(f"V04_FLAG_FINITE_WIRE {len(checks)+2}/{len(checks)+2}, no unowned flag key or invalid PASS")
