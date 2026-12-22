"""Attach the guarded normal VIEW controls to the exact stock test actor."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"private_snapshot.py"))
E=runpy.run_path(str(HERE/"compact_entry.py"))
B=runpy.run_path(str(HERE/"compact_release.py"))

class Ordinary:
    def __init__(self,entry,controls):
        self.e=entry
        self.controls=controls
        self.keys=[]
    def clock(self):return self.e.clock()
    def sleep(self,d):return self.e.sleep(d)
    def now_own(self):
        a=self.e.owner
        if a is None:return None
        return a if self.e.window_at("VideoActivity",a.pid,a.video) else None
    def same_player(self,a):
        if a!=self.now_own() or a is None:return False
        p=self.e.sample(a.pid,a.video)
        return p is not None and p.owner==a.record and p.record_tag==a.tag and self.now_own()==a
    def fullscreen_state(self):
        r=self.controls("OWNED_FULLSCREEN",timeout=4)
        if getattr(r,"verified",None) is True and getattr(r,"reason",None)=="VERIFIED":
            return "FULL"
        if getattr(r,"verified",None) is False and getattr(r,"reason",None)=="OWNED_FULLSCREEN_NOT_READY":
            return "NOT_FULL"
        return "UNAVAILABLE"
    def owned_fullscreen(self):
        return self.fullscreen_state()=="FULL"
    def compact_focus(self,a,until):
        if until<=self.clock()+3 or self.keys or not self.same_player(a):return "OWNER_CHANGED"
        component="org.fingmi593.wholeproof/.WholeProof"
        reply=self.e.cmd("am","instrument","-w","-r","-e","mode",E["MODE"],component,
                         timeout=min(4.,until-self.clock()),check=False)
        if self.clock()>=until or not self.same_player(a):return "OWNER_CHANGED"
        return E["compact_packet"](reply)
    def post_back_focus(self,a,until):
        # Separate exact entrance and after-first-Back admission. The original
        # entrance helper still rejects any preceding key. This branch uses
        # the same pre-existing read-only mode and unchanged helper signature.
        if (self.keys[-1:]!=["BACK"] or self.keys.count("BACK")!=1
                or until<=self.clock()+4 or not self.same_player(a) or until<=self.clock()+3):
            return "OWNER_CHANGED"
        component="org.fingmi593.wholeproof/.WholeProof"
        raw=self.e.cmd("am","instrument","-w","-r","-e","mode",E["MODE"],component,
                       timeout=min(4.,until-self.clock()),check=False)
        if self.clock()>=until or not self.same_player(a):
            return "OWNER_CHANGED"
        return E["compact_packet"](raw)
    def private_xml(self,until):
        cap=self.e.deadline
        read=min(self.clock()+16,cap-13,until)
        if read-self.clock()<4:return None
        return P["sample"](self.e.tv["shell"],self.now_own,read,cleanup_deadline=min(cap-1,read+12),now=self.clock)
    def key(self,a,key,until=None):
        if not self.same_player(a):return False
        timeout=4. if until is None else min(4.,until-self.clock())
        if timeout<.25:return False
        s=self.e.cmd("input","dpad","keyevent","KEYCODE_"+key,timeout=timeout,check=False)
        self.keys.append(key)
        return s.returncode==0 and s.stdout==""
    def center(self,a):
        if "DPAD_CENTER" in self.keys or "BACK" in self.keys:return False
        return self.key(a,"DPAD_CENTER")
    def back(self,a,until=None):
        if self.keys.count("BACK")>=2:return False
        return self.key(a,"BACK",until)
    def confirm_fullscreen(self,a,deadline):
        until=min(deadline-1,self.clock()+7)
        while self.clock()<until:
            if not self.same_player(a):return False
            state=self.fullscreen_state()
            if state=="UNAVAILABLE":return False
            if state=="FULL" and self.same_player(a):return self.clock()<until
            self.sleep(.4)
        return False
    def complete_home(self,a):
        return bool(self.e.window_at("HomeActivity",a.pid,a.home) and self.e.no_playback()
                    and self.e.window_at("HomeActivity",a.pid,a.home))
    def stopped_on_same_home(self,a):
        if not self.complete_home(a):return False
        start=self.clock()
        self.sleep(.35)
        return self.complete_home(a) and .30<=self.clock()-start<=4
    def wait_exact_home_release(self,a,deadline):
        until=min(deadline-1,self.clock()+13)
        while self.clock()<until:
            if self.stopped_on_same_home(a):return self.clock()<until
            self.sleep(.38)
        return False
    def enter(self,a,deadline):
        return E["enter"](self,a,deadline)
    def exit(self,a,deadline):
        def bounded(stage,operation,*args):
            try:return operation(*args)
            except self.e.tv["Stop"] as exc:
                if str(exc)!="ADB_SHELL_TIMEOUT":raise
                raise ValueError("P06_VIEW_EXIT_"+stage+"_ADB_TIMEOUT") from None
        return B["walk"](self,a,deadline,step=bounded)

ARRIVED=frozenset(("ALREADY_FULL","VIEW_FULLSCREEN_WITNESSED"))
ENTRY_REASONS=frozenset(("BEFORE_FULL_OWNER","FULL_OWNER_CHANGED","VIEW_COMPACT_FOCUS_UNWITNESSED",
                         "VIEW_COMPACT_FOCUS_CHANGED","VIEW_COMPACT_PREKEY_CHANGED",
                         "VIEW_CENTER_ACK_UNWITNESSED","VIEW_FULLSCREEN_NOT_WITNESSED","FULLSCREEN_HELPER_UNAVAILABLE",
                         *("COMPACT_DIRECT_"+x for x in (*E["REFUSALS"],"PROTOCOL"))))
EXIT_REASONS=frozenset(("NOT_ARMED","FIRST_ACK_UNWITNESSED","DIRECT_HOME_RELEASED","COMPACT_HOME_RELEASED","DETAIL_CHANGED",
                        "SECOND_ACK_UNWITNESSED","SECOND_RELEASE_UNWITNESSED","DETAIL_UNWITNESSED"))
def entry_reason(code):
    return "P06_"+code if code in ENTRY_REASONS and code.startswith("VIEW_") else ("P06_VIEW_"+code if code in ENTRY_REASONS else "P06_VIEW_SURFACE_REFUSED")
def exit_reason(code):
    return code if code in EXIT_REASONS else "RELEASE_REFUSED"
