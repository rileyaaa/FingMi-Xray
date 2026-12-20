"""Isolated stock TV L05 acceptance. No CLI, no run dispatch, no artifacts; caller attests both APKs."""
from dataclasses import dataclass
from contextlib import contextmanager
from pathlib import Path
import re
import socket
import math
import runpy
import time

DIR=Path(__file__).resolve().parent
FIX=runpy.run_path(str(DIR/"fixture.py"))
V=runpy.run_path(str(DIR.parent/"tv-ci-vod.py"))
REL=runpy.run_path(str(DIR/"release.py"))
PROOF=runpy.run_path(str(DIR.parent/"tv-ci-media-proof.py"))
PROOF["parse"].__globals__["LABELS"]=frozenset(FIX["NAMES"].values())
PKG=V["PKG"]
PROBE="org.fingmi593.l05proof/.L05Probe"
MEDIA=FIX["MEDIA"]
TITLES=FIX["NAMES"]
ACTIVE=725
RESERVE=65
GROUP={"K":1,"N":2,"S":4,"B":8}
ROW={"T11":1,"A12":2,"T21":4,"S22":8,"T31":16,"B32":32}
FINISHED=("GROUPS_SAME_NAME_BOTH_PLAY","MERGED_FAVORITE_ENTRY_PLAY",
          "WARM_LAST_SOURCE_EXACT","COLD_LAST_AND_KEEP_READBACK",
          "CANCEL_TWIN_PRESERVES_ANCHOR","PROVIDER_SWITCH_OWN_PLAY",
          "ORIGINAL_PROVIDER_LAST_NOT_OVERWRITTEN","NORMAL_EXIT_RELEASE")
KEYS=frozenset(("DPAD_LEFT","DPAD_RIGHT","DPAD_UP","DPAD_DOWN","DPAD_CENTER","MENU","BACK"))
ACTIVATION_REFUSALS=frozenset((
    "L05_ACTIVATION_TARGET_CHANGED","L05_ACTIVATION_ROLE_REFUSED","L05_ACTIVATION_LAST_FRAME_CHANGED",
    "L05_ACTIVATION_LONG_TIMEOUT_RANGE","L05_ACTIVATION_KEY_NOT_ACKNOWLEDGED","L05_ACTIVATION_SURFACE_NOT_STABLE",
    "L05_ACTIVATION_WINDOW_UNWITNESSED","L05_ACTIVATION_ROOT_CHANGED","L05_ACTIVATION_SETTLE_DEADLINE",
    "L05_ACTIVATION_SHAPE_INCOMPLETE","L05_ACTIVATION_WINDOWS_EMPTY","L05_ACTIVATION_WINDOW_LOST",
    "L05_ACTIVATION_WINDOW_LIST_REFUSED","L05_ACTIVATION_WINDOW_CONFLICT","L05_ACTIVATION_WINDOW_NOT_FOCUSED",
    "L05_ACTIVATION_WINDOW_ROOT_ABSENT","L05_ACTIVATION_WINDOW_ROOT_SCOPE",
    "L05_ACTIVATION_WINDOW_BAD_BOUNDS","L05_ACTIVATION_WINDOW_TREE_REFUSED"))
WINDOW=re.compile(r"(?m)^[ \t]*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "+
                  re.escape(PKG)+r"/(?:(?:"+re.escape(PKG)+r")?\.ui\.activity\.)(HomeActivity|LiveActivity|SettingActivity)\}[ \t]*$")
PID=re.compile(r"[1-9][0-9]{0,9}")

APP_COMPONENT=re.compile(re.escape(PKG)+r"/(?:com[.]fongmi[.]android[.]tv)?[.]ui[.]activity[.]LiveActivity")
WMS_FOCUS=re.compile(r"^\s*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 ([^{}\r\n]{1,200})\}\s*$")
WMS_WINDOW=re.compile(r"^\s*Window #\d{1,4} Window\{([a-fA-F0-9]{1,16}) u0 ([^{}\r\n]{1,200})\}:\s*$")
WMS_OWNER=re.compile(r"^\s*mOwnerUid=([1-9][0-9]{0,9}) showForAllUsers=false package=([a-zA-Z0-9_.]+) appop=[^\r\n]{1,120}\s*$")
WMS_ACTIVITY=re.compile(r"^    mActivityRecord=ActivityRecord\{([a-fA-F0-9]{1,16}) u0 ([A-Za-z0-9_.$/]+) t([0-9]{1,10})\}\s*$")
WMS_DISPLAY=re.compile(r"^    mDisplayId=0 .+$")
WMS_TOP=re.compile(r"^  mTopFocusedDisplayId=([0-9]{1,5})$")
WMS_WINDOWS="WINDOW MANAGER WINDOWS (dumpsys window windows)"
WMS_DISPLAYS="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
WMS_TOKENS="WINDOW MANAGER TOKENS (dumpsys window tokens)"


def modal_token(raw,parent):
    # Android 11 dumpsys -a starts with optional stale ANR snapshots. Read
    # only the live display and live window blocks; use the window tag only
    # to tie the focused token to its block, never as provider-dialog identity.
    if type(raw) is not str or not 0<len(raw)<=700000 or "\0" in raw or not re.fullmatch(r"[a-fA-F0-9]{1,16}",parent):
        return None
    rows=raw.splitlines()
    # Select the last live, ordered display/tokens/windows group. More than
    # one candidate live WINDOW section is ambiguous, not a usable dialog.
    header=V["one"](i for i,l in enumerate(rows) if l==WMS_WINDOWS)
    if header is None:return None
    displays=max((i for i,l in enumerate(rows[:header]) if l==WMS_DISPLAYS),default=-1)
    tokens=max((i for i,l in enumerate(rows[:header]) if l==WMS_TOKENS),default=-1)
    if not 0<=displays<tokens<header:return None
    act=V["one"](m for l in rows[displays+1:tokens] if (m:=WMS_FOCUS.fullmatch(l)))
    if act is None or act[1]==parent or act[2].endswith(" EXITING"):return None
    live=[]
    for line in rows[header+1:]:
        if line.startswith("WINDOW MANAGER "):break
        live.append(line)
    top=V["one"](m for l in live if (m:=WMS_TOP.fullmatch(l)))
    if top is None or top[1]!="0":return None
    entries=[(j,m) for j,l in enumerate(live) if (m:=WMS_WINDOW.fullmatch(l))]
    def owned(token,tag=None):
        result=V["one"]((j,m) for j,m in entries if m[1]==token)
        if result is None or (tag is not None and result[1][2]!=tag):return None
        j,_=result
        end=next((i for i in range(j+1,len(live)) if live[i] and not live[i].startswith("    ")),len(live))
        block=live[j+1:end]
        if len(block)>170:return None
        uid=V["one"](m for l in block if (m:=WMS_OWNER.fullmatch(l)))
        record=V["one"](m for l in block if (m:=WMS_ACTIVITY.fullmatch(l)))
        display=V["one"](l for l in block if l.lstrip().startswith("mDisplayId="))
        if (uid is None or not 10000<=int(uid[1])<=19999 or uid[2]!=PKG or record is None or
            APP_COMPONENT.fullmatch(record[2]) is None or display is None or WMS_DISPLAY.fullmatch(display) is None):
            return None
        return uid[1],record[1],record[3]
    a,b=owned(parent),owned(act[1],act[2])
    return act[1] if a is not None and a==b else None


@dataclass(frozen=True)
class View:
    state:str
    focus:str
    group:str
    groups:int
    rows:int
    played:int
    def wire(self):
        return ",".join(map(str,(self.state,self.focus,self.group,self.groups,self.rows,self.played)))


def packet(result,wanted="READ"):
    out=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)!=0 or type(out) is not str or len(out)>280 or not out.isascii():
        return None
    lines=out.splitlines()
    if len(lines)!=2:return None
    prefix="INSTRUMENTATION_RESULT: l05="
    if not lines[0].startswith(prefix):return None
    wire=lines[0][len(prefix):]
    if wanted in ("LONG","SELECT"):
        ack="L05_LONG_DISPATCHED" if wanted=="LONG" else "L05_SHORT_DISPATCHED"
        if lines[1]=="INSTRUMENTATION_CODE: 0" and wire in ACTIVATION_REFUSALS:return wire
        return True if lines[1]=="INSTRUMENTATION_CODE: -1" and wire==ack else None
    if lines[1]!="INSTRUMENTATION_CODE: -1":return None
    m=re.fullmatch(r"L05_1;([A-Z]+),([A-Z0-9]+),([A-Z]),(0|[1-9][0-9]?),(0|[1-9][0-9]?),(0|[1-9][0-9]?)",wire)
    if not m:return None
    state,focus,group=m[1],m[2],m[3]
    g,rows,played=map(int,m.groups()[3:])
    obj=View(state,focus,group,g,rows,played)
    if state in ("FULL","INFO","RAIL","SOURCE"):
        good = (focus=="VIDEO" if state in ("FULL","INFO") else
                focus in ("CONFIG","HOME","OTHER") if state=="RAIL" else focus in ("PA","PB"))
        return obj if good and group=="X" and g==(3 if state=="SOURCE" else 0) and rows==played==0 else None
    if state!="DRAWER" or group not in GROUP or g not in (7,9) or not (g&GROUP[group]):return None
    if (focus!="G"+group and not (focus in ROW and rows&ROW[focus])) or played not in (0,*ROW.values()) or played&~rows:
        return None
    known={"N":3,"S":12,"B":48}
    return obj if ((rows==known[group]) if group in known else rows&~(3 if g==7 else 48)==0) else None



class Driver:
    def __init__(self,tv,ops,book,deadline,record):
        self.tv,self.ops,self.book,self.deadline,self.record=tv,ops,book,deadline,record
        self.sh,self.req=tv["shell"],tv["require"]
        self.modal_parent=None
    def budget(self,seconds=12):
        self.req(self.deadline-time.monotonic()>=seconds,"L05_ACTIVE_BUDGET_EXHAUSTED")
    def own(self,kind=None):
        self.budget(8)
        raw=self.sh("dumpsys","window",timeout=4)
        selected=[t for t in raw.splitlines() if t.lstrip().startswith("mCurrentFocus=")]
        match=WINDOW.fullmatch(selected[0]) if len(selected)==1 else None
        if match is None or (kind and match[2]!=kind):return None
        pid=self.sh("pidof",PKG,timeout=4)
        return (int(pid),match[1],match[2]) if isinstance(pid,str) and PID.fullmatch(pid) else None
    def dialog(self,parent):
        self.budget(10)
        raw=self.sh("dumpsys","window","-a",timeout=5)
        token=modal_token(raw,parent[1])
        pid=self.sh("pidof",PKG,timeout=4)
        if token is not None and pid==str(parent[0]):
            return parent[0],token,"LiveSourceDialog"
        return None
    def owner(self,expected):
        if expected[2]=="LiveSourceDialog":
            self.req(self.modal_parent is not None and self.dialog(self.modal_parent)==expected,
                     "L05_PROVIDER_DIALOG_OWNER_CHANGED")
        else:self.req(self.own()==expected,"L05_WINDOW_OR_PID_CHANGED")
    def wait(self,fn,why,limit=12):
        self.budget(12)
        end=min(time.monotonic()+limit,self.deadline-8)
        def before_cut():
            if time.monotonic()>=end:return None
            answer=fn()
            return answer if time.monotonic()<end else None
        return self.tv["wait"](before_cut,why,max(.1,end-time.monotonic()))
    def key(self,owner,name):
        self.budget(16)
        self.owner(owner)
        self.req(name in KEYS,"L05_KEY_UNSCOPED")
        at=time.monotonic()
        V["dpad_key"](self.tv,name,"L05_DPAD_NOT_ACKNOWLEDGED")
        return at
    def view(self,owner,*,kind="READ",seen=None):
        self.budget(15)
        self.owner(owner)
        args=("-e","expect",seen.wire()) if seen is not None else ()
        out=self.sh("am","instrument","-w","-r","-e","mode",kind,*args,PROBE,timeout=7,check=False)
        self.owner(owner)
        return packet(out,kind)
    def shape(self,owner,mode,criterion=lambda _:True,limit=15):
        def witnessed():
            got=self.view(owner)
            return got if got and got.state in mode and criterion(got) else None
        return self.wait(witnessed,"L05_"+mode[0]+"_UNWITNESSED",limit)
    def root(self,owner):
        return self.shape(owner,("FULL","INFO"))
    def open_drawer(self,owner):
        ready=self.view(owner)
        if ready and ready.state=="DRAWER":return ready
        self.root(owner)
        self.key(owner,"DPAD_CENTER")
        return self.shape(owner,("DRAWER",))
    def group(self,owner,wanted):
        self.req(wanted in GROUP,"L05_GROUP_UNSCOPED")
        s=self.open_drawer(owner)
        order=("K","N","S") if s.groups==7 else ("K","B")
        self.req(wanted in order,"L05_GROUP_NOT_IN_THIS_PROVIDER")
        if s.group==wanted:return s
        if s.focus in ROW:
            self.key(owner,"DPAD_LEFT")
            s=self.shape(owner,("DRAWER",),lambda v:v.focus=="G"+s.group)
        for _ in range(len(order)-1):
            if s.group==wanted:return s
            self.req(s.focus=="G"+s.group,"L05_GROUP_FOCUS_CHANGED")
            a,b=order.index(s.group),order.index(wanted)
            expected=order[a+(1 if b>a else -1)]
            self.key(owner,"DPAD_DOWN" if b>a else "DPAD_UP")
            s=self.shape(owner,("DRAWER",),lambda v:v.group==expected and v.focus=="G"+expected)
        self.req(s.group==wanted,"L05_GROUP_NAVIGATION_LIMIT")
        return s
    def row(self,owner,wanted,name):
        s=self.group(owner,wanted)
        self.req(s.rows&ROW[name]!=0,"L05_INTENDED_CHANNEL_ABSENT")
        if s.focus.startswith("G"):
            self.req(s.focus=="G"+wanted,"L05_CHANNEL_WRONG_GROUP")
            self.key(owner,"DPAD_RIGHT")
            s=self.shape(owner,("DRAWER",),lambda v:v.group==wanted and v.focus in ROW)
        if s.focus!=name:
            ordered=[k for k in ROW if s.rows&ROW[k]]
            i,j=ordered.index(s.focus),ordered.index(name)
            self.req(abs(j-i)==1,"L05_CHANNEL_FOCUS_NOT_ADJACENT")
            self.key(owner,"DPAD_DOWN" if j>i else "DPAD_UP")
            s=self.shape(owner,("DRAWER",),lambda v:v.group==wanted and v.focus==name)
        self.req(s.state=="DRAWER" and s.group==wanted and s.focus==name and s.rows&ROW[name]!=0,
                 "L05_CHANNEL_TARGET_MOVED")
        return s
    def dispatch_row(self,owner,target,kind):
        # App hides the drawer after 5s without a normal key. One scoped
        # helper rechecks the captured shape, root and window, then sends
        # exactly one stock input pair. Do not consume a separate host READ
        # between focus and input or reopen/retry if its guard is refused.
        self.req(kind in ("LONG","SELECT") and target.state=="DRAWER" and target.focus in ROW,
                 "L05_CHANNEL_ACTION_SCOPE")
        edge=time.monotonic()
        code="L05_LONG_OK_NOT_ACKNOWLEDGED" if kind=="LONG" else "L05_TUNE_OK_NOT_ACKNOWLEDGED"
        result=self.view(owner,kind=kind,seen=target)
        self.req(result is True,result if result in ACTIVATION_REFUSALS else code)
        return edge
    def toggle(self,owner,group,name):
        self.dispatch_row(owner,self.row(owner,group,name),"LONG")
    def playback(self,owner,k,cut,previous=None):
        first=None
        capture=0.0
        def progress():
            nonlocal first,capture
            self.owner(owner)
            now=time.monotonic()
            if not self.book.whole(MEDIA[k],cut,now):return None
            read=PROOF["parse"](self.sh("dumpsys","media_session",timeout=5),TITLES[k])
            self.owner(owner)
            if not (PROOF["same_control_target"](read) and read.active is True and
                    read.owner is not None and read.owner[0]==owner[0] and read.owner[2]==0 and read.updated and
                    read.record_tag and read.position is not None):
                return None
            if previous is not None and read.updated<=previous.updated:return None
            now=time.monotonic()
            if first is None:
                # The leg needs newly started playback, not an old same-title
                # station continuing after a panel-only nav / an already played file.
                self.req(read.position<=7500,"L05_NEW_STATION_POSITION_UNWITNESSED")
                first,capture=read,now
                return None
            self.req((read.owner,read.record_tag)==(first.owner,first.record_tag),"L05_MEDIA_RECORD_CHANGED")
            v=PROOF["publication_pair"](first,read,now-capture)
            self.req(v!="POSITION_MOVED_BACK","L05_MEDIA_REWOUND")
            return read if v=="POSITION_ADVANCED" else None
        return self.wait(progress,"L05_FRESH_MEDIA_AND_CLOCK_UNWITNESSED",23)
    def unchanged(self,owner,previous,k,forbidden,cut):
        anchor=None
        self.req(not self.book.started(MEDIA[forbidden],cut),"L05_STATION_FETCHED_BEFORE_ACTIVATION")
        def pair():
            nonlocal anchor
            self.owner(owner)
            body=self.sh("dumpsys","media_session",timeout=5)
            self.owner(owner)
            self.req(not self.book.started(MEDIA[forbidden],cut),"L05_BROWSING_STARTED_STATION")
            p=PROOF["parse"](body,TITLES[k])
            if not (p.owner==previous.owner and p.record_tag==previous.record_tag and p.active is True and
                    PROOF["same_control_target"](p) and p.updated is not None and p.updated>=previous.updated):
                return None
            now=time.monotonic()
            if anchor is None:
                anchor=p,now
                return None
            a,stamp=anchor
            return p if PROOF["publication_pair"](a,p,now-stamp)=="POSITION_ADVANCED" else None
        return self.wait(pair,"L05_BROWSING_CLOCK_NOT_WITNESSED",16)
    def selected(self,owner,group,name,*,close):
        got=self.open_drawer(owner)
        self.req(got.group==group and got.played==ROW[name],"L05_ACTUAL_SELECTED_STATION_UNWITNESSED")
        if close:
            self.key(owner,"BACK")
            self.root(owner)
    def tune(self,owner,group,name,k,previous):
        s=self.row(owner,group,name)
        # Clicking an already selected path may enter guide. Never guess it is tuning.
        self.req(not (s.played&ROW[name]),"L05_TARGET_ALREADY_PLAYING")
        edge=self.dispatch_row(owner,s,"SELECT")
        p=self.playback(owner,k,edge,previous)
        self.root(owner)
        self.selected(owner,group,name,close=True)
        return p
    def provider(self,owner,want):
        self.root(owner)
        self.key(owner,"MENU")
        rail=self.shape(owner,("RAIL",))
        if rail.focus=="CONFIG":
            self.key(owner,"DPAD_RIGHT")
            rail=self.shape(owner,("RAIL",),lambda v:v.focus=="HOME")
        self.req(rail.focus=="HOME","L05_PROVIDER_CONTROL_NO_FOCUS")
        self.key(owner,"DPAD_CENTER")
        self.modal_parent=owner
        try:
            modal=self.wait(lambda:self.dialog(owner),"L05_PROVIDER_DIALOG_OWNER",12)
            s=self.shape(modal,("SOURCE",))
            if s.focus!=want:
                self.key(modal,"DPAD_DOWN" if want=="PB" else "DPAD_UP")
                s=self.shape(modal,("SOURCE",),lambda v:v.focus==want)
            self.req(s.focus==want and self.view(modal)==s,"L05_PROVIDER_SELECTION_MOVED")
            at=self.key(modal,"DPAD_CENTER")
        finally:
            self.modal_parent=None
        self.wait(lambda:self.own("LiveActivity")==owner,"L05_PROVIDER_DID_NOT_RETURN_TO_OWNER",14)
        return at
    def release_snapshot(self,home,until):
        def dump(*args):
            left=until-time.monotonic()
            if left<.15:return None
            try:
                out=self.sh("dumpsys",*args,timeout=min(3,left),check=False)
            except self.tv["Stop"]:
                return None
            return out.stdout if getattr(out,"returncode",None)==0 and type(getattr(out,"stdout",None)) is str else None
        if time.monotonic()>=until:return "PAIR_UNWITNESSED"
        self.owner(home)
        raw=dump("media_session")
        status=REL["session_status"](raw,home[0],PROOF["parse"])
        if status=="RELEASED":
            status=REL["service_status"](dump("activity","services",REL["COMPONENT"]))
        self.owner(home)
        return status if time.monotonic()<until else "PAIR_UNWITNESSED"

    def exit_live(self,owner):
        initial=self.view(owner)
        if initial and initial.state in ("DRAWER","INFO","RAIL"):
            self.key(owner,"BACK")
        full=self.shape(owner,("FULL",))
        self.req(self.view(owner)==full,"L05_EXIT_PLAYER_SHAPE_MOVED")
        self.key(owner,"BACK")
        home=self.wait(lambda:self.own("HomeActivity"),"L05_HOME_NOT_RETURNED",14)
        self.req(home[0]==owner[0],"L05_NORMAL_EXIT_RESTARTED_APP")
        pair=REL["Pair"]()
        nested_end=min(time.monotonic()+12.,self.deadline-8)
        reason="PAIR_UNWITNESSED"
        def released():
            nonlocal reason
            status=self.release_snapshot(home,nested_end)
            # A timed-out final poll must not hide a previous concrete boundary.
            if status!="PAIR_UNWITNESSED":
                reason=status if status!="RELEASED" else "PAIR_UNWITNESSED"
            def late(cut):
                nonlocal reason
                media=self.book.release_activity(cut)
                if media!="QUIET":reason=media
                return media!="QUIET"
            return pair.observe(status,time.monotonic(),late)
        try:
            self.wait(released,"L05_EXIT_PAIR_DEADLINE",12)
        except self.tv["Stop"] as e:
            if str(e)!="L05_EXIT_PAIR_DEADLINE":raise
            self.req(False,"L05_EXIT_"+reason)
        return home
    def enter(self,home):
        self.owner(home)
        # Adapter supplied by the existing TV setup. The cut is at the one
        # normally dispatched Centre on a repeatedly witnessed Live card.
        edge=self.ops["enter_live"](home,self.deadline)
        self.req(type(edge) in (int,float) and time.monotonic()-30<edge<=time.monotonic(),"L05_ENTRY_KEY_NOT_ACKNOWLEDGED")
        owner=self.wait(lambda:self.own("LiveActivity"),"L05_LIVE_NOT_OPEN",16)
        self.req(owner[0]==home[0] and owner!=home,"L05_ENTRY_RESTARTED_APP")
        return owner,edge
    def run(self,origin,book,*,tail,keep_only):
        initial=self.ops["configure_live"](origin+"/catalog.json",book,self.deadline)
        self.req(type(initial) is tuple and self.own("HomeActivity")==initial,"L05_CONFIG_DID_NOT_RETURN_HOME")
        owner,edge=self.enter(initial)
        self.wait(lambda:book.whole("/provider-a.json",0),"L05_FIRST_PROVIDER_BODY",15)
        p=self.playback(owner,"N",edge)
        self.selected(owner,"N","T11",close=False)
        self.toggle(owner,"N","A12")
        if tail:
            # Clean-room seed only: same source A, one kept anchor, the South
            # twin playing and marked. Do not reproduce the previous round's
            # two assertions or publish those stages again.
            p=self.tune(owner,"S","T21","S",p)
            self.toggle(owner,"S","T21")
        else:
            p=self.group_and_favorite(owner,p)
        return self.finish_tail(owner,p,tail=tail,keep_only=keep_only)

    def group_and_favorite(self,owner,p):
        # Take a fresh warm sample before panel navigation, not the start-of-play sample.
        self.owner(owner)
        p=PROOF["parse"](self.sh("dumpsys","media_session",timeout=5),"Atlas Twin")
        self.owner(owner)
        self.req(PROOF["same_control_target"](p) and p.owner and p.owner[0]==owner[0] and p.record_tag and p.updated is not None and p.position is not None,
                 "L05_NORTH_NOT_PLAYING_BEFORE_GROUP_NAV")
        nav=time.monotonic()
        self.group(owner,"S")
        p=self.unchanged(owner,p,"N","S",nav)
        p=self.tune(owner,"S","T21","S",p)
        self.record(FINISHED[0])

        self.toggle(owner,"S","T21")
        keep=self.group(owner,"K")
        self.req(keep.rows==3 and keep.groups==7,"L05_MERGED_KEEP_AND_ANCHOR_UNWITNESSED")
        p=self.tune(owner,"K","T11","N",p)
        self.record(FINISHED[1])
        return self.tune(owner,"S","T21","S",p)

    def finish_tail(self,owner,p,*,tail,keep_only):
        self.req(p.owner is not None and p.owner[0]==owner[0] and p.status=="PLAYING",
                 "L05_TAIL_SEED_NOT_PLAYING")
        if tail:print("L05_TAIL_SEED_READY_UNSCORED",flush=True)
        home=self.exit_live(owner)
        owner,edge=self.enter(home)
        p=self.playback(owner,"S",edge)
        self.selected(owner,"S","T21",close=True)
        if not keep_only:self.record(FINISHED[2])

        home=self.exit_live(owner)
        new=self.ops["cold_stock_home"](home,self.deadline)
        self.req(type(new) is tuple and new[0]!=home[0] and self.own("HomeActivity")==new,"L05_COLD_PID_NOT_NEW")
        owner,edge=self.enter(new)
        p=self.playback(owner,"S",edge)
        self.selected(owner,"S","T21",close=False)
        keep=self.group(owner,"K")
        self.req(keep.rows==3,"L05_COLD_KEEP_NOT_RESTORED")
        if keep_only:print("L05_KEEP_SEED_READY_UNSCORED",flush=True)
        else:self.record(FINISHED[3])
        self.toggle(owner,"K","T11")
        keep=self.group(owner,"K")
        self.req(keep.rows==ROW["A12"],"L05_KEEP_CANCEL_REMOVED_OTHER_STATION")
        p=self.tune(owner,"K","A12","A",p)
        self.record(FINISHED[4])
        p=self.tune(owner,"S","T21","S",p)

        b=self.provider(owner,"PB")
        self.wait(lambda:self.book.whole("/provider-b.json",b),"L05_NEW_PROVIDER_BODY_MISSING",15)
        p=self.playback(owner,"B",b,p)
        s=self.open_drawer(owner)
        self.req(s.group=="B" and s.groups==9 and s.rows==48 and s.played==ROW["T31"],"L05_NEW_PROVIDER_WRONG_GROUP")
        self.key(owner,"BACK")
        self.root(owner)
        self.record(FINISHED[5])
        a=self.provider(owner,"PA")
        # Parser is permitted to cache A's already loaded catalog in this
        # process. The *media* must be newly transferred after the source key.
        self.playback(owner,"S",a,p)
        self.selected(owner,"S","T21",close=False)
        keep=self.group(owner,"K")
        self.req(keep.rows==ROW["A12"],"L05_CANCEL_REAPPEARED_AFTER_PROVIDER_RETURN")
        self.record(FINISHED[6])
        self.exit_live(owner)
        self.record(FINISHED[7])


def isolated_loopback():
    try:
        return {name for _,name in socket.if_nameindex()}=={"lo"}
    except OSError:
        return False


def run(tv,ops,clips,report,*,abi,verified,deadline,cleanup_deadline,tail=False,keep_only=False):
    req=tv["require"]
    req(type(tail) is bool and type(keep_only) is bool and (tail or not keep_only) and abi=="arm64-v8a" and verified is True and type(deadline) in (int,float)
        and type(cleanup_deadline) in (int,float) and math.isfinite(cleanup_deadline)
        and ACTIVE<=deadline-time.monotonic()<=930 and RESERVE<=cleanup_deadline-deadline<=135,
        "L05_DISPOSABLE_SCOPE_OR_BUDGET")
    req(isolated_loopback(),"L05_LOOPBACK_NAMESPACE_REQUIRED")
    req(frozenset(ops)=={"configure_live","enter_live","cold_stock_home","mirror"},"L05_STOCK_ADAPTER_UNVERIFIED")
    req(tv["shell"]("getprop","ro.kernel.qemu",timeout=4)=="1" and
        tv["shell"]("getprop","ro.build.version.sdk",timeout=4)=="30","L05_API30_SCOPE")
    expected=FINISHED[4:] if keep_only else FINISHED[2:] if tail else FINISHED
    stages=[]
    def record(code):
        req(time.monotonic()<deadline and tuple(stages)==expected[:len(stages)] and
            len(stages)<len(expected) and code==expected[len(stages)],"L05_STAGE_ORDER")
        stages.append(code)
        if code!=FINISHED[-1]:report(code)
    with FIX["serve"](clips,ops["mirror"]) as (origin,book):
        Driver(tv,ops,book,deadline,record).run(origin,book,tail=tail,keep_only=keep_only)
    req(time.monotonic()<cleanup_deadline and tuple(stages)==expected,"L05_CLEANUP_OR_EVIDENCE_UNWITNESSED")
    report(FINISHED[-1])
    return True


def stock_ops(tv,start_home,*,cleanup_adb=None,recheck_stock=None):
    """Local adapter to existing normal TV fixture primitives. No APK installs/key access."""
    req,sh=tv["require"],tv["shell"]
    def reader(deadline):
        return Driver(tv,{},None,deadline,lambda _:None)

    def card(desired,home,deadline):
        d=reader(deadline)
        def read():
            d.owner(home)
            ns=tv["ui"]()
            d.owner(home)
            title=V["resource"](ns,"title")
            text=None if title is None else title.get("text")
            if not text or len(text)>80:return None
            return V["home_state"](ns,source=text)
        s=d.wait(read,"L05_HOME_FUNCTION_ROW_MISSING",18)
        req(desired in s.roles,"L05_HOME_FUNCTION_ABSENT")
        if s.focus not in s.roles:
            V["acquire_home_vod"](tv,read,lambda:d.owner(home),lambda _:None)
        s=d.wait(read,"L05_HOME_FUNCTION_FOCUS_MISSING",12)
        for _ in range(len(s.roles)):
            req(s.focus in s.roles,"L05_HOME_FUNCTION_FOCUS_MISSING")
            now=read()
            req(now and (now.roles,now.focus)==(s.roles,s.focus),"L05_HOME_FOCUS_CHANGED")
            if s.focus==desired:
                return d.key(home,"DPAD_CENTER")
            p,q=s.roles.index(s.focus),s.roles.index(desired)
            want=s.roles[p+(1 if q>p else -1)]
            d.key(home,"DPAD_RIGHT" if q>p else "DPAD_LEFT")
            s=d.wait(lambda:(x if (x:=read()) and x.roles==s.roles and x.focus==want else None),
                     "L05_HOME_NEIGHBOR_UNWITNESSED",10)
        raise tv["Stop"]("L05_HOME_FUNCTION_STEP_LIMIT")

    def configure_live(url,book,deadline):
        req(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}/catalog[.]json",url) is not None,
            "L05_CONFIG_ADDRESS_UNSCOPED")
        d=reader(deadline)
        home=d.wait(lambda:d.own("HomeActivity"),"L05_SETUP_HOME_MISSING",15)
        card("setting",home,deadline)
        settings=d.wait(lambda:d.own("SettingActivity"),"L05_SETUP_SETTINGS_UNWITNESSED",15)
        req(settings[0]==home[0],"L05_SETUP_PID_CHANGED")
        # Existing package-owned normal Settings/editor primitives. For the
        # text setup only, a tap on the exact EditText brings up its input.
        tv["open_option"]("live")
        before=tv["playlist_entry"]("L05_BEFORE_INPUT")
        empty={"","Please enter the config…","請輸入配置…","请输入配置…"}
        req(before.get("text","") in empty,"L05_FIXTURE_EDITOR_NOT_FRESH")
        tv["tap"](before)
        sh("input","text","h",timeout=5)
        req(tv["playlist_entry"]("L05_SCHEME").get("text")=="http://","L05_EDITOR_SCHEME_NOT_OWNED")
        sh("input","text",url[7:],timeout=5)
        req(tv["playlist_entry"]("L05_AFTER_INPUT").get("text")==url,"L05_EDITOR_ADDRESS_NOT_CONFIRMED")
        now=time.monotonic()
        tv["open_option"]("positive")
        d.wait(lambda:book.whole("/catalog.json",now),"L05_SETTINGS_CATALOG_UNDELIVERED",16)
        d.wait(lambda:d.own("SettingActivity")==settings,"L05_EDITOR_DID_NOT_CLOSE",10)
        d.key(settings,"BACK")
        d.wait(lambda:d.own("HomeActivity")==home,"L05_SETTINGS_HOME_CHANGED",12)
        return home

    def cold(home,deadline):
        d=reader(deadline)
        d.owner(home)
        # Cold launch may not create its own proof of the preceding normal exit.
        req(d.release_snapshot(home,min(time.monotonic()+8.,deadline-8))=="RELEASED",
            "L05_COLD_BEFORE_RELEASE_UNWITNESSED")
        d.owner(home)
        if recheck_stock is not None:req(recheck_stock(),"L05_COLD_STOCK_IDENTITY_CHANGED")
        out=sh("am","force-stop",PKG,timeout=7,check=False)
        req(out.returncode==0 and out.stdout.strip()=="","L05_STOCK_STOP_UNCONFIRMED")
        d.wait(lambda: sh("pidof",PKG,timeout=3,check=False).returncode==1,
               "L05_OLD_PROCESS_NOT_REMOVED",8)
        start_home()
        new=d.wait(lambda:d.own("HomeActivity"),"L05_COLD_HOME_MISSING",15)
        req(new[0]!=home[0],"L05_COLD_PID_NOT_NEW")
        if recheck_stock is not None:req(recheck_stock(),"L05_COLD_STOCK_IDENTITY_CHANGED")
        return new

    @contextmanager
    def mirror(port):
        req(type(port) is int and 1024<=port<=65535,"L05_REVERSE_PORT_INVALID")
        adb=tv["adb"]
        target="tcp:"+str(port)
        final_adb=adb if cleanup_adb is None else cleanup_adb
        def snapshot(call):
            raw=call("reverse","--list",timeout=5)
            req(type(raw) is str and len(raw)<=300,"L05_REVERSE_READ_UNWITNESSED")
            return tuple(tuple(x.split()) for x in raw.splitlines() if x.strip())
        def exact(rows):
            return len(rows)==1 and len(rows[0]) in (2,3) and rows[0][-2:]==(target,target)
        req(not snapshot(adb),"L05_REVERSE_ALREADY_PRESENT")
        owned=False
        try:
            ack=adb("reverse","--no-rebind",target,target,timeout=7,check=False)
            owned=ack.returncode==0
            req(owned and exact(snapshot(adb)),"L05_REVERSE_CREATE_UNWITNESSED")
            yield
        finally:
            if owned:
                rows=snapshot(final_adb)
                req(not rows or exact(rows),"L05_REVERSE_OWNERSHIP_LOST")
                if rows:
                    ack=final_adb("reverse","--remove",target,timeout=7,check=False)
                    req(ack.returncode==0 and not snapshot(final_adb),"L05_REVERSE_CLEANUP_UNWITNESSED")
    return {"configure_live":configure_live,"enter_live":lambda owner,deadline:card("live",owner,deadline),
            "cold_stock_home":cold,"mirror":mirror}


def run_stock(tv,clips,report,*,start_home,abi,verified,deadline,cleanup_deadline,
              cleanup_adb=None,recheck_stock=None,tail=False,keep_only=False):
    return run(tv,stock_ops(tv,start_home,cleanup_adb=cleanup_adb,recheck_stock=recheck_stock),clips,report,abi=abi,verified=verified,
               deadline=deadline,cleanup_deadline=cleanup_deadline,tail=tail,keep_only=keep_only)
