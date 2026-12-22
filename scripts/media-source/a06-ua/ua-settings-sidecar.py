"""Pure A06 stock User-Agent editor observer. Normal app UI only, no device setup."""
from dataclasses import dataclass,field
import re
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
PLAYER="SettingPlayerActivity"
ROUTE=("engine","output","subtitleServices","adblock","buffer","ua")
FIELD="text";TITLE="User-Agent"
TYPED="AtlasUA593";DISCARDED="AtlasCancel593"
SYNTHETIC=frozenset(("",TYPED,DISCARDED))
PID=re.compile(r"[1-9][0-9]{0,9}")
WINDOW=re.compile(r"[a-f0-9]{1,16}")
RECT=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]")
RESULTS=("UA_DISCARD_CANCELLED","UA_EXPLICITLY_SAVED","UA_NEW_PID_RESTORED","UA_EXPLICITLY_CLEARED")

def need(ok,code):
    if not ok:raise ValueError(code)

@dataclass(frozen=True)
class Snapshot:
    window:str
    pid:str
    activity:str
    xml:str=field(repr=False)

@dataclass(frozen=True)
class Read:
    window:str
    pid:str
    focus:str
    modal:bool
    value:str=field(default="",repr=False)
    boxes:tuple=field(default=(),repr=False)

def box(node):
    match=RECT.fullmatch(node.get("bounds",""))
    if not match:return None
    a,b,c,d=map(int,match.groups())
    return (a,b,c,d) if 0<=a<c<=4096 and 0<=b<d<=4096 else None

def observe(s):
    if (type(s) is not Snapshot or s.activity!=PLAYER or not PID.fullmatch(s.pid) or not WINDOW.fullmatch(s.window)
            or type(s.xml) is not str or not 0<len(s.xml)<=100000 or "<!" in s.xml):
        return None
    try:tree=ET.fromstring(s.xml)
    except ET.ParseError:return None
    if (tree.tag!="hierarchy" or len(tree)!=1 or tree[0].tag!="node" or tree[0].get("package")!=PKG):
        return None
    nodes=list(tree.iter("node"))
    if len(nodes)>500 or any(n.get("focused")=="true" and n.get("package")!=PKG for n in nodes):return None
    app=[n for n in nodes if n.get("package")==PKG]
    def roles(names):
        each={name:[n for n in app if n.get("resource-id")==PKG+":id/"+name] for name in names}
        return ({} if any(len(ns)>1 for ns in each.values()) else
                {name:ns[0] for name,ns in each.items() if ns and box(ns[0]) is not None})
    def focus(which,allowed):
        live=[n for n in app if n.get("focused")=="true"]
        if len(live)!=1 or live[0].get("enabled")!="true" or live[0].get("focusable")!="true":return None
        return next((r for r in allowed if which.get(r) is live[0]),None)
    editor=roles((FIELD,"positive","negative","phone"))
    if editor:
        if set(editor)!={FIELD,"positive","negative","phone"} or any(n.get("enabled")!="true" for n in editor.values()):
            return None
        field_=editor[FIELD]
        if field_.get("class")!="android.widget.EditText" or field_.get("password")!="false":return None
        if (editor["positive"].get("text"),editor["negative"].get("text")) not in (("OK","Cancel"),("確定","取消"),("确定","取消")):
            return None
        f=focus(editor,(FIELD,"positive","negative"))
        if f is None:return None # never tap or activate the QR/phone button
        tb,pb,nb,phb=(box(editor[k]) for k in (FIELD,"positive","negative","phone"))
        if not(tb[3]<=min(pb[1],nb[1],phb[1]) and phb[2]<=pb[0]<pb[2]<=nb[0]
                  and min(pb[3],nb[3])-max(pb[1],nb[1])>=4):return None
        val=field_.get("text","")
        if val==TITLE:val=""
        if val not in SYNTHETIC:return None
        return Read(s.window,s.pid,f,True,val,(tb,pb,nb,phb))
    if any(n.get("resource-id","") in (PKG+":id/text",PKG+":id/positive",PKG+":id/negative",PKG+":id/phone") for n in app):
        return None
    watched=roles(ROUTE)
    f=focus(watched,ROUTE)
    if f is None or watched[f].get("clickable")!="true":return None
    return Read(s.window,s.pid,f,False)

def at(driver,want,*,pid,window=None,modal,first=None):
    def get():
        result=observe(driver.snapshot())
        if result is None:return None
        need(result.pid==pid and (window is None or result.window==window),"A06_UA_OWNER_CHANGED")
        return result if result.modal==modal and result.focus==want and (first is None or result==first) else None
    one=driver.wait(get,"A06_UA_OWNED_FOCUS_NOT_READ",8)
    need(one is not None and get()==one,"A06_UA_FOCUS_NOT_STABLE")
    return one

def fresh_modal(driver,pid,base):
    # A normal toolbar supplies exactly those pads; this is read-only until
    # each declared adjacent newly focused role is definitively observed.
    base=at(driver,base.focus,pid=pid,window=base.window,modal=False,first=base)
    for idx in range(ROUTE.index(base.focus)+1,len(ROUTE)):
        driver.key(base,"DPAD_DOWN")
        base=at(driver,ROUTE[idx],pid=pid,window=base.window,modal=False)
    driver.key(base,"DPAD_CENTER")
    editor=at(driver,FIELD,pid=pid,modal=True)
    need(editor.window!=base.window,"A06_UA_DIALOG_NOT_NEW")
    return base,editor

def close(driver,pid,base,editor,*,discard=False):
    # Framework regular dialog closes on its own button. Preserve same PID,
    # fixed geometry and verified value until the final Center.
    driver.key(editor,"DPAD_DOWN")
    confirm=at(driver,"positive",pid=pid,window=editor.window,modal=True)
    need((editor.boxes,editor.value)==(confirm.boxes,confirm.value),"A06_UA_DIALOG_CHANGED")
    if discard:
        driver.key(confirm,"DPAD_RIGHT")
        cancel=at(driver,"negative",pid=pid,window=editor.window,modal=True)
        need((cancel.boxes,cancel.value)==(editor.boxes,editor.value),"A06_UA_DIALOG_CHANGED")
        confirm=cancel
    driver.key(confirm,"DPAD_CENTER")
    return at(driver,"ua",pid=pid,window=base.window,modal=False)

def journey(driver,pid,report):
    need(type(pid) is str and PID.fullmatch(pid) and callable(report),"A06_UA_SCOPED_INPUT")
    base=at(driver,"engine",pid=pid,modal=False)
    base,editor=fresh_modal(driver,pid,base)
    need(editor.value=="","A06_UA_INITIAL_NOT_EMPTY")
    driver.type(editor,DISCARDED)
    edited=at(driver,FIELD,pid=pid,window=editor.window,modal=True)
    need(edited.value==DISCARDED and edited.boxes==editor.boxes,"A06_UA_EDITOR_VALUE_NOT_READ")
    base=close(driver,pid,base,edited,discard=True)
    base,editor=fresh_modal(driver,pid,base)
    need(editor.value=="","A06_UA_CANCEL_PERSISTED")
    report(RESULTS[0])
    driver.type(editor,TYPED)
    changed=at(driver,FIELD,pid=pid,window=editor.window,modal=True)
    need(changed.value==TYPED and changed.boxes==editor.boxes,"A06_UA_EDITOR_VALUE_NOT_READ")
    base=close(driver,pid,base,changed)
    base,editor=fresh_modal(driver,pid,base)
    need(editor.value==TYPED,"A06_UA_EXPLICIT_SAVE_NOT_READ")
    base=close(driver,pid,base,editor,discard=True)
    report(RESULTS[1])
    # Outer caller must use known stock Launcher after verified disappearance
    # of the old PID; this pure adapter cannot request force-stop or permissions.
    other=driver.cold_player(base)
    need(type(other) is str and PID.fullmatch(other) and other!=pid,"A06_UA_NEW_PID_NOT_READ")
    base=at(driver,"engine",pid=other,modal=False)
    base,editor=fresh_modal(driver,other,base)
    need(editor.value==TYPED,"A06_UA_RESTORE_NOT_READ")
    report(RESULTS[2])
    driver.clear(editor) # fixed synthetic value already verified; no arbitrary data
    empty=at(driver,FIELD,pid=other,window=editor.window,modal=True)
    need(empty.value=="" and empty.boxes==editor.boxes,"A06_UA_CLEAR_NOT_READ")
    base=close(driver,other,base,empty)
    base,editor=fresh_modal(driver,other,base)
    need(editor.value=="","A06_UA_CLEAR_NOT_COMMITTED")
    close(driver,other,base,editor,discard=True)
    report(RESULTS[3])
    return True
