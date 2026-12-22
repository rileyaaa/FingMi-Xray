"""Private tester candidate: actual short OK removes only one synthetic history card."""
import hashlib
import math
from pathlib import Path
import runpy
import time
import types
import sys

PIN="162decf770ce049b7b4f5d0cb9b77344a559523c"
STEPS=("A04_SHORT_OK_REMOVED_FOCUSED_HISTORY_ONLY","A04_SINGLE_DELETE_PERSISTED_AFTER_COLD_REOPEN")
def require(ok,why):
    if not ok:raise ValueError(why)

def replace(src,a,b):
    require(src.count(a)==1,"A04_ONE_ENTRY_EXACT_ANCHOR")
    return src.replace(a,b,1)

def project(stock):
    source=Path(stock);raw=source.read_bytes()
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==PIN,"A04_ONE_ENTRY_STOCK_PIN")
    src=raw.decode()
    a=src.index("def read(vod,nodes):");b=src.index("def centered_growth(",a)
    old=src[a:b]
    reader=old.replace("def read(vod,nodes):","def one_survivor(vod,nodes,names):")
    reader=reader.replace("NAMES","names")
    reader=replace(reader,"[0,0],[1,1]","[0],[1]")
    reader=replace(reader,"delete_markers==[1,1]","delete_markers==[1]")
    reader=replace(reader,'    if vod["bounds"](picked[0])[2]>vod["bounds"](picked[1])[0]:return None\n','')
    # After removing the selected card, the ordinary Leanback grid may
    # move input focus to another owned row. For passive survivor reading
    # only, don't equate that with a missing History. Never allow an
    # unrelated window, hidden/disabled control or another History child.
    reader=replace(reader,
        '    if bar is None and any(n not in picked for n in selected):return None',
        """    outsiders=[n for n in selected if n not in picked]
    for n in outsiders:
        if (n.get("package")!=vod["PKG"] or not vod["visible"](n) or
                any(n.get(flag)!="true" for flag in ("enabled","focusable","focused")) or
                n in set(row.iter("node"))):return None
        in_grid=n in set(grid.iter("node")) and vod["in_rect"](vod["bounds"](grid),vod["bounds"](n))
        in_bar=toolbar is not None and n in set(toolbar.iter("node")) and vod["in_rect"](bar,vod["bounds"](n))
        if not (in_grid or in_bar):return None""")
    return src+reader

def read_one(stock):
    source=Path(stock); code=project(source)
    module=types.ModuleType("a04_single_entry_private")
    sys.modules[module.__name__]=module
    module.__file__=str(source)
    try:exec(compile(code,str(source),"exec"),module.__dict__)
    finally:del sys.modules[module.__name__]
    return module.__dict__

def execute(q,vod,before,snap,key,reopen,phase,*,fresh_media_released,scratch_only,deadline,wait,clock=time.monotonic,observe=lambda _tag:None):
    """No guest actions before exact normal history ownership. Reopen requires a new process, not clearing."""
    require(scratch_only is True and fresh_media_released is True and type(deadline) is float
            and math.isfinite(deadline) and 95<=deadline-clock()<=1120 and type(before) is tuple
            and len(before)==2,"A04_ONE_ENTRY_SCOPE")
    old,s=before
    require(type(old) is tuple and len(old)>=3 and isinstance(old[0],str) and old[0].isdigit() and
            type(s) is q["History"] and s.remove and s.focus in q["NAMES"] and len(s.cells)==2 and s.bar is None,
            "A04_ONE_ENTRY_EDITOR")
    removal=s.focus
    survivor=tuple(x for x in q["NAMES"] if x!=removal)
    stage="BEFORE_CENTER"
    def row(owner,*,full):
        if deadline-clock()<5.:raise ValueError("A04_ONE_ENTRY_ACTIVE_CUT")
        try:
            out=snap()
        except Exception as exc:
            if str(exc)=="ADB_SHELL_TIMEOUT":
                raise ValueError("A04_SHORT_"+stage+"_UI_TIMEOUT") from None
            raise
        require(out is not None and out[0]==owner,"A04_ONE_ENTRY_OWNER_CHANGED")
        nodes=out[1]
        if full:return q["read"](vod,nodes)
        if any(vod["belongs"](n,"name") and vod["visible"](n) and n.get("text")==removal for n in nodes):
            return None
        return q["one_survivor"](vod,nodes,survivor)
    require(row(old,full=True)==s and row(old,full=True)==s,"A04_ONE_ENTRY_EDITOR_CHANGED")
    try:
        key("DPAD_CENTER")
    except Exception as exc:
        if str(exc)=="ADB_SHELL_TIMEOUT":
            raise ValueError("A04_SHORT_CENTER_ACK_UNWITNESSED") from None
        raise
    observe("CENTER_ACK")
    stage="IN_EDITOR"
    def stable(owner,*,deleted_badge,code):
        last=None
        def two():
            nonlocal last
            v=row(owner,full=False)
            if v is None or v.remove is not deleted_badge:
                last=None;return None
            matched=v==last
            last=v
            return v if matched else None
        got=wait(two,code,18)
        require(got is not None and row(owner,full=False)==got,code)
        return got
    after=stable(old,deleted_badge=True,code="A04_ONE_ENTRY_NOT_WITNESSED")
    # Press Back only to leave the existing editor and capture ordinary history;
    # do not long-click the remaining card (that is a different bulk operation).
    require(len(after.cells)==1 and after.grid_id==s.grid_id and after.grid_kind==s.grid_kind,
            "A04_ONE_ENTRY_WRONG_LIST")
    observe("EXACT_WARM_SURVIVOR_IN_EDITOR")
    key("BACK")
    observe("BACK_ACK")
    stage="AFTER_BACK"
    stable(old,deleted_badge=False,code="A04_ONE_ENTRY_EDITOR_NOT_RELEASED")
    observe("EXACT_WARM_SURVIVOR_AFTER_BACK")
    phase(STEPS[0])
    require(deadline-clock()>=37.,"A04_ONE_ENTRY_REOPEN_BUDGET")
    new=reopen(old)
    require(type(new) is tuple and len(new)==len(old) and isinstance(new[0],str) and new[0].isdigit() and
            new[0]!=old[0],"A04_ONE_ENTRY_NOT_A_COLD_PROCESS")
    observe("NEW_OWNED_HOME")
    stage="COLD_HOME"
    again=stable(new,deleted_badge=False,code="A04_ONE_ENTRY_NOT_PERSISTED")
    require(len(again.cells)==1 and again.grid_id==s.grid_id and again.grid_kind==s.grid_kind and
            deadline-clock()>0,"A04_ONE_ENTRY_COLD_LIST_CHANGED")
    observe("EXACT_COLD_SURVIVOR")
    phase(STEPS[1])
    return True
