"""Host planner for the existing stock scale row. No ADB, instrumentation or keys by itself."""
from dataclasses import dataclass,replace
import math,re
from xml.etree import ElementTree as E

PREFIX="com.fongmi.android.tv"
ORDER=tuple(["next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat","speed","scale","text","audio","video","danmaku","edition","chapter","disc_menu","opening","ending"])
BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]\Z")
NAMES=("Original","Fill","Zoom")

@dataclass(frozen=True)
class Owner:
    activity_record:str
    wms_window:str
    root:str
    video_session:str
    pid:int
    title:str
    state:str

@dataclass(frozen=True)
class Leaf:
    role:str
    rect:tuple
    input_focus:bool
    enabled:bool
    label:str

@dataclass(frozen=True)
class Rail:
    owner:Owner
    children:tuple
    rect:tuple

def need(ok,label):
    if not ok:raise ValueError(label)

def rect(n):
    m=BOX.fullmatch(n.get("bounds",""))
    if m is None:return None
    x,y,r,b=map(int,m.groups())
    return (x,y,r,b) if x<r and y<b else None

def read(owner,xml):
    need(type(owner) is Owner and owner.pid>0 and owner.state in ("PAUSED","PLAYING")
         and all(type(y) is str and 0<len(y)<=128 for y in (owner.title,owner.root,owner.wms_window,
                                                            owner.video_session,owner.activity_record))
         and type(xml) is str and 20<=len(xml)<=130000 and "<!" not in xml,"P05_COLD_OWNER_OR_UI")
    try:tree=E.fromstring(xml)
    except E.ParseError:raise ValueError("P05_COLD_UI_FORMAT") from None
    need(tree.tag=="hierarchy" and len(tree)==1 and tree[0].tag=="node","P05_COLD_UI_ROOT")
    nodes=tuple(tree.iter("node"))
    # Tied to the app VideoActivity by Owner evidence from the caller, not
    # inferred from an editable XML label or this synthetic package string.
    need(1<=len(nodes)<=1100 and all(n.get("package")==PREFIX for n in nodes),"P05_COLD_UI_PACKAGE")
    fromid=lambda n,role:n.get("resource-id")==PREFIX+":id/"+role
    action=[n for n in nodes if fromid(n,"action")]
    need(bool(action),"P05_COLD_ACTION_ABSENT")
    need(len(action)==1,"P05_COLD_ACTION_DUPLICATE")
    strip=action[0];outer=rect(strip)
    need(outer is not None and outer[2]-outer[0]>=80,"P05_COLD_ACTION_GEOMETRY")
    focus=[n for n in nodes if n.get("focused")=="true"]
    need(len(focus)==1,"P05_COLD_ACTION_FOCUS")
    children=[];last=-1;edge=outer[0]
    for n in strip.iter("node"):
        rid=n.get("resource-id","")
        if not rid.startswith(PREFIX+":id/") or rid.split("/")[-1] not in ORDER:continue
        name=rid.split("/")[-1];i=ORDER.index(name);r=rect(n)
        if r is None or n.get("visible-to-user")=="false":continue
        need(last<i and outer[0]<=edge<=r[0]<r[2]<=outer[2]
             and outer[1]<=r[1]<r[3]<=outer[3],"P05_COLD_ACTION_GEOMETRY")
        need(n.get("clickable")=="true" and n.get("focusable")=="true","P05_COLD_ACTION_NOT_ACTIONABLE")
        children.append(Leaf(name,r,n is focus[0],n.get("enabled")=="true",n.get("text","")))
        last=i;edge=r[2]
    need(1<=len(children)<=len(ORDER) and sum(bool(n.input_focus and n.enabled) for n in children)==1,
         "P05_COLD_ACTION_FOCUS")
    return Rail(owner,tuple(children),outer)

def pick(rail,mode):
    selected=next(x for x in rail.children if x.input_focus)
    if selected.role=="scale":
        if selected.label!=mode:raise ValueError("P05_COLD_CURRENT_SCALE")
        return None
    target=ORDER.index("scale")
    direction=1 if ORDER.index(selected.role)<target else -1
    i=rail.children.index(selected)+direction
    need(0<=i<len(rail.children),"P05_COLD_ADJACENT_SCALE")
    dest=rail.children[i]
    need(dest.enabled and (target-ORDER.index(dest.role))*direction>=0,"P05_COLD_ADJACENT_SCALE")
    return ("RIGHT" if direction==1 else "LEFT",dest.role)

def probe(initial,expected,*,change,sample,key,wait,deadline,clock,
          initial_witness=None, with_rail=False):
    """Plan one relay at a time; after cold recognition no Scale CENTER is allowed.

    'sample' must deliver real owned WMS/root and matching session read alongside
    the live UI XML. There is no command sender or device access in this module.
    Caller opens the ordinary rail once using its separately verified stock gate.
    """
    need(type(change) is bool and expected in NAMES and type(deadline) is float
         and math.isfinite(deadline) and 2<=deadline-clock()<=35,"P05_COLD_PROBE_SCOPE")
    def one():
        need(clock()<deadline,"P05_COLD_UI_TIME")
        who,xml=sample()
        need(who==initial and clock()<deadline,"P05_COLD_OWNER_CHANGED")
        return read(who,xml)
    need(type(with_rail) is bool,"P05_COLD_PROBE_SCOPE")
    def stable(first=None):
        a,b=(one() if first is None else first),one()
        need(a==b and clock()<deadline,"P05_COLD_UI_CHANGED")
        return b
    def transition(before,next,mode):
        def got():
            a,b=one(),one()
            if a!=b or a.rect!=before.rect:return None
            hot=next_leaf(a)
            return a if hot.role==next and (mode is None or hot.label==mode) else None
        return wait(got,"P05_COLD_KEY_EFFECT_UNWITNESSED",min(5.,deadline-clock()))
    def next_leaf(rail):
        return next(x for x in rail.children if x.input_focus)
    first=None
    if initial_witness is not None:
        need(type(initial_witness) is tuple and len(initial_witness)==3,"P05_COLD_FIRST_SEAL")
        who,xml,observed=initial_witness
        need(who==initial and type(observed) is float and 0<=clock()-observed<=.65,
             "P05_COLD_FIRST_SEAL")
        first=read(who,xml)
    ui=stable(first)
    count=0
    while count<min(15,len(ORDER)):
        step=pick(ui,expected)
        if step is None:
            if not change:return (expected,ui) if with_rail else expected
            need(expected=="Original" and clock()<deadline,"P05_COLD_CHANGE_SCOPE")
            need(key("CENTER") is True,"P05_COLD_KEY_ACK")
            after=transition(ui,"scale","Fill")
            need(type(after) is Rail and clock()<deadline,"P05_COLD_KEY_EFFECT_UNWITNESSED")
            return ("Fill",after) if with_rail else "Fill"
        key_name,dest=step
        need(clock()<deadline and key(key_name) is True,"P05_COLD_KEY_ACK")
        after=transition(ui,dest,None)
        need(type(after) is Rail and clock()<deadline,"P05_COLD_KEY_EFFECT_UNWITNESSED")
        # transition has already taken two matching, post-key owned reads.
        # Actor.key still requires this focus evidence and current owner.
        ui=after
        count+=1
    raise ValueError("P05_COLD_UI_LIMIT")

def showcase():
    root=Owner("activity11","win10","rootA","MediaSessionA",593,"Atlas cold", "PAUSED")
    def board(focus,mode,*,tweak=None):
        h=E.Element("hierarchy")
        p=E.SubElement(h,"node",package=PREFIX)
        strip=E.SubElement(p,"node",package=PREFIX,**{"resource-id":PREFIX+":id/action","bounds":"[0,10][270,46]"})
        for i,r in enumerate(("speed","scale","text")):
            x=90*i
            E.SubElement(strip,"node",package=PREFIX,**{"resource-id":PREFIX+":id/"+r,
                  "bounds":f"[{x},10][{x+90},46]","clickable":"true","focusable":"true","enabled":"true",
                 "focused":str(r==focus).lower(),"text":mode if r=="scale" else r})
        if tweak:tweak(strip)
        return E.tostring(h,encoding="unicode")
    class Fixture:
        def __init__(self,case,f):
            self.fault=case;self.mode=f;self.focus="speed";self.actions=[]
            if case=="from-right":self.focus="text"
        def sample(self):
            who=replace(root,root="new-root") if self.fault=="swap-owner" and self.actions else root
            def tweak(p):
                if self.fault=="decoy":p[1].set("resource-id",PREFIX+":id/speed")
                if self.fault=="wide":p[1].set("bounds","[50,10][180,46]")
                if self.fault=="focus":p[0].set("focused","false")
                if self.fault=="disabled":p[1].set("enabled","false")
            return who,board(self.focus,self.mode,tweak=tweak)
        def key(self,k):
            self.actions.append(k)
            if self.fault=="nack":return False
            if self.fault=="unchanged":return True
            if k=="CENTER":self.mode="Fill"
            else:self.focus="scale"
            return True
        def wait(self,fn,msg,lim):
            for i in range(3):
                v=fn()
                if v:return v
            raise ValueError(msg)
        def run(self,start,write):
            return probe(root,start,change=write,sample=self.sample,key=self.key,wait=self.wait,deadline=26.0,clock=lambda:15.)
    good=(("warm","Original",True,"Fill",["RIGHT","CENTER"]),
          ("cold","Fill",False,"Fill",["RIGHT"]),("from-right","Fill",False,"Fill",["LEFT"]))
    for n,k,c,v,keys in good:
        f=Fixture(n,k);assert f.run(k,c)==v and f.actions==keys
    bad=(("decoy","Fill",False,[]),("wide","Fill",False,[]),("focus","Fill",False,[]),
         ("disabled","Fill",False,[]),("nack","Fill",False,["RIGHT"]),
         ("swap-owner","Fill",False,["RIGHT"]),("unchanged","Fill",False,["RIGHT"]),
         ("mode-change-mismatch","Zoom",True,["RIGHT"]),("cold-mismatch","Original",False,["RIGHT"]))
    for n,k,c,keys in bad:
        f=Fixture(n,k)
        try: res=f.run("Fill" if n=="cold-mismatch" else k,c)
        except ValueError:assert f.actions==keys,(n,f.actions,keys)
        else:raise AssertionError((n,res))
    print("P05_NORMAL_DPAD_SCALE_HOST 12/12; cold reads never send CENTER; no Android")
