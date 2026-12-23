"""Local test candidate for normal TV source selection; no install, sign or CI."""
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock
import math
import re
import time

PARTS=("A_REQUEST_PENDING","NEW_B_CATALOGUE_ACCEPTED","B_POST_A_SETTLEMENT_CATALOGUE")
APP="com.fongmi.android.tv"
SCHEMA={"A_CONFIG","A_OPTION","A_HOME","A_CATEGORY","B_CONFIG","B_HOME","B_CATEGORY"}
TARGETS={"north":"Atlas North TV","south":"Atlas South TV"}
DISPLAY_TIMEOUT=46.0
class Refused(ValueError):pass
def need(ok,code):
    if not ok:raise Refused("TV_ORDINARY_SOURCE_"+code)
@dataclass(frozen=True)
class Result:
    kind:str
    begin:float
    end:float|None=None
    closed:bool=False
    b_header:bool=False

class Ledger:
    """Only fixed facts; server-closed, body-flushed and App read are distinct."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.open=Event();self.resume=Event()
        self.lock=Lock();self.rows=[]
    def begin(self,kind,*,b_header=False):
        with self.lock:
            need(kind in SCHEMA and type(b_header) is bool and len(self.rows)<36,"FIXTURE_SCOPE")
            index=len(self.rows)
            self.rows.append(Result(kind,self.clock(),b_header=b_header))
            if kind=="A_OPTION":self.open.set()
        return index
    def complete(self,i,*,closed):
        with self.lock:
            row=self.rows[i]
            need(row.end is None and type(closed) is bool and self.clock()>=row.begin,"FIXTURE_ORDER")
            self.rows[i]=Result(row.kind,row.begin,self.clock(),closed,row.b_header)
    def no_old_catalogue_after(self,gate):
        with self.lock:
            return not any(r.kind in ("A_HOME","A_CATEGORY") and r.begin>=gate for r in self.rows)
    def observed(self,kind,start,end,*,settled=True,owned_header=False):
        with self.lock:
            rows=[r for r in self.rows if r.kind==kind and start<r.begin<=end]
            if len(rows)!=1:return None
            row=rows[0]
            if not settled:return row if row.end is None else None
            if row.end is None or not row.begin<=row.end<=end:return None
            if owned_header and (row.closed or not row.b_header):return None
            if kind!="A_OPTION" and row.closed:return None
            return row

def actionless_progress(nodes):
    """Android public AccessibilityNodeInfo snapshot, no fabricated controls."""
    if not isinstance(nodes,(tuple,list)) or not 1<=len(nodes)<=14:return False
    views=[n for n in nodes if n.get("package")==APP and n.get("visible-to-user","true")=="true"]
    bars=[n for n in views if n.get("class") in ("android.widget.ProgressBar",
                          "com.google.android.material.progressindicator.CircularProgressIndicator")]
    if len(bars)!=1 or len(views)!=len(nodes):return False
    return not any(n.get("clickable")=="true" or n.get("checkable")=="true"
                   or n.get("class","").endswith("EditText") for n in views)

class Normal:
    """Host side of the stock route. D-pad only on currently owned views."""
    def __init__(self,g,vod):
        self.g,self.v,self.d=g,vod,g.d
        self.setting=None
    def select(self,name,original,*,from_settings=False):
        g,d,v=self.g,self.d,self.v
        need(set((name,original))==set(TARGETS),"SELECTION_NAMES")
        if not from_settings:
            need(self.setting is None,"DUPLICATE_ENTRY")
            g.menu(TARGETS[original],"setting")
            self.setting=d.screen("SettingActivity")
        need(self.setting is not None and d.owns(APP,"SettingActivity")==self.setting,"SETTING_OWNER")
        def role(n):return v["belongs"](n,"vodHistory")
        d.click(role,cls="SettingActivity",anchor=self.setting)
        def available():
            z=d.snapshot(APP,"SettingActivity")
            if z is None or z.owner==self.setting or d.owns(APP,"SettingActivity")!=z.owner:return None
            grid=v["resource"](z.nodes,"recycler")
            if grid is None:return None
            old=v["exact_text"](grid.iter("node"),"text",{TARGETS[original]})
            pos=v["scoped_pick"](grid,"text",{TARGETS[name]},())
            return (z.owner,pos.shape) if old is None and pos is not None else None
        own,_=g.stable(available,"OWNED_TARGET")
        d.click(lambda x:v["belongs"](x,"text") and x.get("text")==TARGETS[name],
                cls="SettingActivity",anchor=own)
        return self.setting
    def dismiss_progress_once(self,setting):
        need(setting==self.setting,"ORIGINAL_SETTINGS")
        def view():
            s=self.d.snapshot(APP,"SettingActivity")
            if s is None or s.owner==setting:return None
            return s.owner if actionless_progress(s.nodes) and self.d.owns(APP,"SettingActivity")==s.owner else None
        got=self.g.stable(view,"OWNED_PROGRESS",4)
        need(view()==got and got!=setting,"PROGRESS_CHANGED")
        self.d.key(got,"BACK")
        self.g.stable(lambda:setting if self.d.owns(APP,"SettingActivity")==setting else None,"SETTINGS_RETURN",4)
    def confirm_warm_b(self,setting):
        need(setting==self.setting,"ORIGINAL_SETTINGS")
        self.g.end_settings(setting,"south")
    def proceed_category_b(self):
        self.g.menu(TARGETS["south"],"vod")
        self.d.screen("VodActivity")
    def exit_same_owner(self):
        self.d.back(self.d.screen("VodActivity"))
        return self.g.home("south")

def flow(driver,wire,wait,report,deadline):
    """A/B are already verified+seeded, stock B Home is current; only measure the new contention."""
    now=wire.clock
    need(type(deadline) is float and math.isfinite(deadline) and 90<=deadline-now()<=1120,"BUDGET")
    start=now()
    try:
        settings=driver.select("north","south")
        a=wait(lambda:wire.observed("A_OPTION",start,now(),settled=False),"A_PENDING",8)
        cut=min(a.begin+DISPLAY_TIMEOUT,deadline-30)
        # The client can consume the complete socket body before the fixture
        # worker records its own flush. Await that actual record inside the
        # existing active cut, preserving A's pending request throughout.
        def a_ready():
            need(now()<cut and wire.observed("A_OPTION",start,now(),settled=False) is not None,
                 "UNIQUE_A_NOT_PENDING")
            return wire.observed("A_CONFIG",start,now())
        need(now()<cut,"UNIQUE_A_NOT_PENDING")
        wait(a_ready,"TV_ORDINARY_SOURCE_UNIQUE_A_NOT_PENDING",min(2.0,cut-now()))
        need(a_ready() is not None and a.end is None,"UNIQUE_A_NOT_PENDING")
        report(PARTS[0])
        need(now()+15<cut,"ACTIVE_WINDOW_TOO_SHORT")
        # Never use a generic Back if the active progress window is unproved.
        def still():
            need(now()<cut and wire.observed("A_OPTION",start,now(),settled=False) is not None,"A_NOT_PENDING")
        still();driver.dismiss_progress_once(settings);still()
        choose=now()
        driver.select("south","north",from_settings=True);still()
        driver.confirm_warm_b(settings);still()
        def b_ready():
            still()
            config=wire.observed("B_CONFIG",choose,now())
            home=wire.observed("B_HOME",choose,now(),owned_header=True)
            return (config,home) if config is not None and home is not None else None
        # At most two seconds for the fixture's post-flush bookkeeping, not
        # another UI action or an extension of the stale-source hold window.
        wait(b_ready,"TV_ORDINARY_SOURCE_B_NOT_ACCEPTED",min(2.0,cut-now()))
        need(b_ready() is not None,"B_NOT_ACCEPTED")
        still();report(PARTS[1])
        wire.resume.set()
        effect=wait(lambda:wire.observed("A_OPTION",start,now()),"A_SETTLEMENT",7)
        need(effect.end is not None and effect.end>choose,"A_SETTLED_TOO_EARLY")
        # A reset or cancelled transport is not evidence that the old body
        # reached its consumer. Preserve the earlier B evidence only.
        need(not effect.closed,"A_OLD_BODY_NOT_DELIVERED")
        gate=now()
        driver.proceed_category_b()
        checked=wait(lambda:wire.observed("B_CATEGORY",gate,now(),owned_header=True),"B_CATEGORY",10)
        need(checked.end>effect.end and driver.exit_same_owner() and wire.no_old_catalogue_after(choose) and now()<=deadline-20,"B_CLEAN_HOME")
        report(PARTS[2])
        return True
    finally:
        wire.resume.set()
