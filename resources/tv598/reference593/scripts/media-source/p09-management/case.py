"""One normal P09 TV case, with disposable same-job APK/receipt admission."""
from dataclasses import dataclass
from pathlib import Path
import math
import re
import runpy
import socket
import time

HERE=Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/"remote.py")); F=runpy.run_path(str(HERE/"fixture.py"))
ABI="arm64-v8a"
CASE="P09_COMMENT_MANAGEMENT"
PHASES=("P09_DEFAULT_THREE_WITNESSED","P09_ONE_TOP_ROW_WITNESSED","P09_TOP_OFF_BOTTOM_KEPT",
        "P09_SAME_EPISODE_REOPENED_OFF","P09_REOPENED_ONE_ROW_PERSISTED","P09_NORMAL_DEFAULTS_AND_RELEASE")
MIN_ACTIVE=650.
CLEAN=74.
OUTER=1120.
WIN=re.compile(r"[a-fA-F0-9]{1,16}")
HEX=re.compile(r"[a-f0-9]{64}")
PHOTO=re.compile(r"P09_MGMT_PIXEL_(0|[1-9][0-9]{0,2})_(CLEAR|FULL|ONE|TOP_OFF)")
STAMP=r"(?:0|[1-9][0-9]{0,11})"
EXPOSURE=re.compile(r"(P09_MGMT_PIXEL_(?:0|[1-9][0-9]{0,2})_(?:CLEAR|FULL|ONE|TOP_OFF)),("+STAMP+r"),("+STAMP+r")")
PAIR_PREFIX="P09_MGMT_PAIR;"


def need(x,why):
    if not x:raise R["Stop"](why)

def packet(mode,result):
    """Only exact four-line instrumentation status, never raw UI, pictures or logcat."""
    if (mode not in (R["UI"],R["PIXEL"],R["PIXEL_PAIR"]) or result.returncode!=0 or
            type(result.stdout) is not str or len(result.stdout)>5600):return ""
    rows=result.stdout.splitlines()
    if len(rows)!=4 or rows[1:]!=["INSTRUMENTATION_STATUS_CODE: 1",
              "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:return ""
    prefix="INSTRUMENTATION_STATUS: probe="
    if not rows[0].startswith(prefix):return ""
    raw=rows[0][len(prefix):]
    if mode==R["UI"]:return raw if R["expect_packet"](raw) else ""
    if mode==R["PIXEL_PAIR"]:return raw if exposures(raw) is not None else ""
    return raw if PHOTO.fullmatch(raw) else ""

def exposures(raw):
    if type(raw) is not str or not raw.startswith(PAIR_PREFIX) or len(raw)>220:return None
    fields=raw[len(PAIR_PREFIX):].split(";")
    if len(fields)!=2:return None
    matches=[EXPOSURE.fullmatch(x) for x in fields]
    if not all(matches):return None
    return tuple((m[1],int(m[2]),int(m[3])) for m in matches)

PIXEL_REFUSALS={
    "P09_MGMT_PIXEL_SURFACE":"SURFACE", "P09_MGMT_PIXEL_OWNER":"OWNER",
    "P09_MGMT_PIXEL_GEOMETRY":"GEOMETRY", "P09_MGMT_PIXEL_CLOCK":"FRAME_CLOCK",
    "P09_MGMT_PIXEL_GLYPH":"GLYPH", "P09_MGMT_PIXEL_PAIR_TIME":"PAIR_TIME",
    "P09_MGMT_PIXEL_SLOT":"SLOT_MISSED"
}

def diagnose(result,raw,accepted,expected):
    # A separate finite observation; never used to accept a picture or
    # alter the live playback/owner/cache predicates or the score.
    if accepted is not None:return "CORRELATED_SINGLE"
    if type(raw) is str and PHOTO.fullmatch(raw):
        return "KIND_SEEN_TIME_OR_OWNER_UNWITNESSED" if PHOTO.fullmatch(raw)[2]==expected else "OTHER_KIND"
    data=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)==0 and type(data) is str and len(data)<=390 and data.isascii():
        rows=data.splitlines()
        prefix="INSTRUMENTATION_STATUS: probe="
        if len(rows)==4 and rows[0].startswith(prefix) and rows[1:]==["INSTRUMENTATION_STATUS_CODE: 1",
                "INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
            return PIXEL_REFUSALS.get(rows[0][len(prefix):],"WIRE")
    return "WIRE"

def summarize_facts(facts):
    table=("PAIR_DIFFERENT_CUE","PAIR_NO_ADVANCING_FRAME","CORRELATED_SINGLE_MEDIA_CLOCK",
           "CORRELATED_SINGLE_OUTSIDE_CUE","CORRELATED_SINGLE_OTHER_KIND","CORRELATED_SINGLE",
           "KIND_SEEN_TIME_OR_OWNER_UNWITNESSED","OUTSIDE_CUE","GLYPH","OTHER_KIND",
           "PAIR_TIME_OR_OWNER","SLOT_OUTSIDE","SLOT_MISSED","PAIR_TIME","FRAME_CLOCK","GEOMETRY","OWNER",
           "SURFACE","NO_CUE_SLOT","NO_STOCK_CLOCK","WIRE")
    # Report the furthest reached event, not its frequency or device data.
    return next((x for x in table if x in facts),"NO_SAMPLE")

@dataclass(frozen=True)
class Optical:
    at:int
    updated:int
    second:int
    bucket:int
    kind:str
    owner:tuple
    initial_tick:int
    final_tick:int

def visible_kind(raw,before,after,t0,t1,owner,expected,codec):
    if (type(raw) is not str or (m:=PHOTO.fullmatch(raw)) is None or m[2]!=expected
        or type(owner) is not tuple or len(owner)!=2 or not all(type(v) is str for v in owner)
        or R["PID"].fullmatch(owner[0]) is None or WIN.fullmatch(owner[1]) is None
        or not codec["scope"](before,int(owner[0])) or not codec["scope"](after,int(owner[0]))
        or not codec["same"](before,after) or type(t0) is not int or type(t1) is not int
        or not 0<=t1-t0<=2100 or not 0<=t0-before.updated<=4400
        or not before.updated<=after.updated<=t1+20 or
        abs(after.position-before.position-(after.updated-before.updated))>650):return None
    return against_playback(int(m[1]),before,after,t0,t1,owner,expected)

def inside_occurrence(sec,expected):
    if sec>=F["SECONDS"]-4:return None
    w,index=divmod(sec-F["FIRST"],F["SPACING"])
    length,pulses=F["PULSE_SECONDS"],F["PULSES"]
    # Preserve 1–3 seconds strictly inside a single ordinary 5-second
    # occurrence and never pair adjacent repeated comments. More distinct
    # opportunities are supplied by the authored XML, not looser clocks.
    epoch=w*(pulses+1)
    if expected=="CLEAR":
        if w<0:
            if not 0<=sec<=3:return None
        elif not length*pulses+1<=index<=F["SPACING"]-2:return None
        epoch+=pulses
    else:
        pulse,inner=divmod(index,length)
        if w<0 or pulse>=pulses or not 1<=inner<=3:return None
        epoch+=pulse
    return epoch

@dataclass(frozen=True)
class CueSlot:
    first_allowed:int
    last_allowed:int
    bucket:int


def plan_cue_slot(before,g0,expected):
    # Scheduling, not evidence: use the same playing publication and guest clock
    # that the independent pair proof will corroborate after both shutters.
    if (expected not in ("FULL","ONE","TOP_OFF") or type(g0) is not int or
            type(before.updated) is not int or type(before.position) is not int or
            before.updated<1 or before.position<0 or not 0<=g0-before.updated<=3000):
        return None
    for t in range(F["FIRST"],F["SECONDS"]-F["PULSE_SECONDS"]*F["PULSES"],F["SPACING"]):
        for i in range(F["PULSES"]):
            onset=t+i*F["PULSE_SECONDS"]
            base=before.updated-before.position+1000*onset
            # First shutter inside 1.15–1.75 s. Leave room for ~1.05 s between
            # shutters, UI work, and the original maximum publication age.
            lo=max(base+1150,g0+600);hi=min(base+1750,g0+2800,before.updated+2950)
            if hi-lo>=250 and hi<10**12:
                return CueSlot(lo,hi,inside_occurrence(onset+1,expected))
    return None


def against_playback(sec,before,after,t0,t1,owner,expected):
    epoch=inside_occurrence(sec,expected)
    if epoch is None:return None
    lo=before.position+t0-before.updated
    hi=before.position+t1-before.updated
    post=after.position+t1-after.updated
    # Painted exact frame seconds must agree with both independent guest
    # uptime/MediaSession clocks. A stale playback label is not an image.
    if not (lo-650<=(sec+1)*1000 and sec*1000<=hi+650 and abs(hi-post)<=650):return None
    return Optical(after.position,after.updated,sec,epoch,expected,(owner,before.owner,before.record_tag),t0,t1)

def two(a,b):
    return (type(a) is Optical and type(b) is Optical and a.owner==b.owner and a.kind==b.kind and
            a.bucket==b.bucket and 1<=b.second-a.second<=2 and 400<=b.initial_tick-a.final_tick<=3000 and
            a.updated<=b.updated and a.at<=b.at)

def paired_observation(raw,before,after,start,end,owner,expected,codec):
    # Equivalent to the original two correlated shutters except for one
    # continuous read-only helper connection. MediaSession still comes
    # independently from the host. The second publication may post after
    # the first picture, but must be inside the outer elapsed guest window.
    measures=exposures(raw)
    if (measures is None or type(start) is not int or type(end) is not int
        or not 0<start<=end or end-start>6000
        or type(owner) is not tuple or len(owner)!=2 or not all(type(v) is str for v in owner)
        or R["PID"].fullmatch(owner[0]) is None or WIN.fullmatch(owner[1]) is None
        or not codec["scope"](before,int(owner[0])) or not codec["scope"](after,int(owner[0]))
        or not codec["same"](before,after) or not before.updated<=after.updated<=end+20
        or abs(after.position-before.position-(after.updated-before.updated))>650):
        return None,"PAIR_TIME_OR_OWNER"
    (_,a,b),(_,c,d)=measures
    # /proc/uptime is read in centiseconds; allow only its 0–9 ms truncation
    # at the post-shutter outer bound, not a weaker per-picture clock proof.
    if (not start<=a<=b<c<=d<=end+9 or d-a>4200 or not 400<=c-b<=3000
        or any(not 0<=y-x<=2100 or not 0<=x-before.updated<=4400 for _,x,y in measures)):
        return None,"PAIR_TIME_OR_OWNER"
    shots=[]
    rejects=[]
    for raw_photo,opening,closing in measures:
        p=PHOTO.fullmatch(raw_photo)
        n=int(p[1])
        if p[2]!=expected:
            shots.append(None);rejects.append("OTHER_KIND")
        elif inside_occurrence(n,expected) is None:
            shots.append(None);rejects.append("OUTSIDE_CUE")
        else:
            v=against_playback(n,before,after,opening,closing,owner,expected)
            shots.append(v);rejects.append("NONE" if v is not None else "MEDIA_CLOCK")
    if two(*shots):return shots[1],"CORRELATED_PAIR"
    if all(x is not None for x in shots):
        one,last=shots
        if one.bucket!=last.bucket:return None,"PAIR_DIFFERENT_CUE"
        if not 1<=last.second-one.second<=2:return None,"PAIR_NO_ADVANCING_FRAME"
        return None,"PAIR_TIME_OR_OWNER"
    if any(x is not None for x in shots):
        return None,"CORRELATED_SINGLE_"+next(x for x in rejects if x!="NONE")
    if "MEDIA_CLOCK" in rejects:return None,"KIND_SEEN_TIME_OR_OWNER_UNWITNESSED"
    if "OUTSIDE_CUE" in rejects:return None,"OUTSIDE_CUE"
    return None,"OTHER_KIND"


def stages(stock,ui,reset,scene,report):
    """Single coherent TV journey: two Activity/window lifetimes, never two sources."""
    reset1=reset()
    a=stock.start(reset1)
    need(reset1==1 and scene.passed(1),"P09_MGMT_FIRST_WIRE")
    stock.see(a,"CLEAR")
    stock.see(a,"FULL")
    report(PHASES[0])
    ui.density(a,0,1);stock.see(a,"ONE")
    report(PHASES[1])
    ui.top(a,True,False);stock.see(a,"TOP_OFF")
    report(PHASES[2])
    stock.exit(a)
    reset2=reset()
    b=stock.start(reset2)
    need(reset2==2 and b[0]==a[0] and b[1]!=a[1] and scene.passed(2),"P09_MGMT_NOT_FRESH_REOPEN")
    stock.see(b,"TOP_OFF")
    ui.top(b,False,False)
    report(PHASES[3])
    ui.top(b,False,True)
    ui.density(b,1,1)
    stock.see(b,"ONE")
    report(PHASES[4])
    ui.density(b,1,0)
    stock.see(b,"FULL")
    stock.exit(b)
    report(PHASES[5])
    return True

class Stock:
    """Normal catalog, ordinary card/episode keys, and existing full-provider proofs."""
    def __init__(self,tv,vod,proof,codec,controls,signal,settings,driver,fixture,media_j,scene,origin,cut,
                 released,service_observation,clock):
        self.tv,self.v,self.p,self.c=tv,vod,proof,codec
        self.ctrl,self.signal,self.settings,self.driver=controls,signal,settings,driver
        self.media_j,self.scene,self.origin,self.cut,self.clock=media_j,scene,origin,cut,clock
        self.released,self.service_observation=released,service_observation
        self.pid=tv["shell"]("pidof",R["NAME"],timeout=3)
        need(type(self.pid) is str and R["PID"].fullmatch(self.pid),"P09_MGMT_PRODUCT_PROCESS")
        self.bucket=None;self.video=None;self.details=None
    def left(self,secs):
        need(self.cut-self.clock()>secs,"P09_MGMT_STOCK_DEADLINE")
    def window(self,activity="VideoActivity"):
        self.left(4)
        if self.tv["shell"]("pidof",R["NAME"],timeout=3)!=self.pid:return None
        token=self.v["current_window"](self.tv,activity)
        if not token or self.tv["shell"]("pidof",R["NAME"],timeout=3)!=self.pid:return None
        return self.pid,token
    def capped_wait(self,call,reason,seconds):
        self.left(4)
        end=min(self.cut-3,self.clock()+seconds)
        def p():
            if self.clock()>=end:return None
            n=call()
            return n if self.clock()<end else None
        return self.tv["wait"](p,reason,max(.01,end-self.clock()))
    def full(self):
        self.left(5)
        return bool(self.ctrl("OWNED_FULLSCREEN",timeout=4))
    def ui(self):
        self.left(6)
        return packet(R["UI"],self.signal(R["UI"],timeout=5))
    def key(self,key):
        self.left(6)
        if key=="MENU":
            # standard app menu event; no hidden API or coordinate fallback
            return self.v["dpad_key"](self.tv,"MENU","P09_MGMT_MENU_UNACKNOWLEDGED")
        return self.v["dpad_key"](self.tv,key,"P09_MGMT_KEY_UNACKNOWLEDGED")
    def owned_read(self,a):
        if self.window()!=a:return None
        parsed=self.v["observed_episode"](self.tv["shell"]("dumpsys","media_session",timeout=4),
                    self.v["EPISODES"][0],self.p)
        return parsed if self.window()==a and self.c["scope"](parsed,int(self.pid)) else None
    def start(self,r):
        self.left(38)
        if r==1:
            device=self.v["show_catalog"](self.tv,self.origin,self.media_j,lambda _:None,
                         before_catalog=lambda:self.settings["arm"](self.tv,self.driver,lambda _:None))
            a=(device.pid,device.window)
        elif r==2:
            need(self.bucket is not None and self.window("VodActivity")==self.bucket and self.video is not None,
                 "P09_MGMT_CATEGORY_NOT_RETAINED")
            def card():
                if self.window("VodActivity")!=self.bucket:return None
                status,v=self.v["category_card"](self.tv["ui"]())
                return v if status=="READY" and self.window("VodActivity")==self.bucket else None
            at=self.capped_wait(card,"P09_MGMT_RETURN_CATALOGUE_CARD",14)
            need(at==card() and at.focus in ("card","tab"),"P09_MGMT_RETURN_CATALOGUE_FOCUS")
            if at.focus=="tab":
                self.key("DPAD_DOWN")
                at=self.capped_wait(lambda:(s if (s:=card()) and s.focus=="card" and s.layout==at.layout else None),
                                    "P09_MGMT_RETURN_CARD_FOCUS",9)
            need(at==card(),"P09_MGMT_RETURN_CARD_MOVED")
            gate=self.clock()
            self.key("DPAD_CENTER")
            old=self.video
            a=self.capped_wait(lambda:(s if (s:=self.window()) is not None and s[0]==old[0] and s[1]!=old[1] else None),
                               "P09_MGMT_SAME_EPISODE_NEW_WINDOW",15)
            self.capped_wait(lambda:self.media_j.newly_completed("detail",gate) and self.window()==a,
                             "P09_MGMT_NEW_DETAIL_BODY",12)
            device=self.v["DetailOwner"](*a)
        else:raise R["Stop"]("P09_MGMT_REOPEN_SCOPE")
        need(a[0]==self.pid and self.window()==a,"P09_MGMT_DETAIL_OWNER")
        inspect,key=self.v["direct_detail"](self.tv,device,self.ctrl)
        self.details=inspect
        def present():
            if self.window()!=a:return None
            b=self.owned_read(a)
            if b is not None and self.full():return ("already",)
            d=inspect()
            return ("detail",d) if d is not None else None
        initial=self.capped_wait(present,"P09_MGMT_STOCK_PLAY_ENTRY",17)
        if initial[0]=="detail":
            self.v["prime_detail"](self.tv,initial[1],inspect,key,lambda _:None)
            self.v["choose_dpad"]({**self.tv,"key":key},inspect,"episode",{self.v["EPISODES"][0]})
            key("DPAD_CENTER")
            def confirm():
                if self.window()!=a or self.owned_read(a) is None:return None
                if self.full():return ("full",)
                d=inspect()
                if d is not None and d.focus is not None and d.focus[:2]==("episode",self.v["EPISODES"][0]):
                    return ("detail-playing-exact",d)
                return None
            shown=self.capped_wait(confirm,"P09_MGMT_FULLSCREEN_NOT_WITNESSED",17)
            if shown[0]!="full":
                # Stock shouldEnterFullscreen: a click on the exact episode
                # already PLAYING in detail enters full screen. This is a new
                # observed transition, not a retry of an unknown first key.
                need(shown[1]==inspect() and self.owned_read(a) is not None,"P09_MGMT_FULLSCREEN_SELECTED_OWNER")
                key("DPAD_CENTER")
                self.capped_wait(lambda:self.full() and self.owned_read(a) is not None,
                                 "P09_MGMT_FULLSCREEN_SELECTED_NOT_ENTERED",12)
        self.capped_wait(lambda:self.scene.passed(r) and self.owned_read(a) is not None,
                         "P09_MGMT_MEDIA_AND_COMMENT_BODY",20)
        self.video=a
        return a
    def see(self,a,expected):
        self.left(22)
        observations=set()
        def one():
            before=self.owned_read(a)
            if before is None:
                observations.add("NO_STOCK_CLOCK")
                return None
            g0=self.c["guest_tick"](self.tv["shell"])
            self.left(8)
            slot=plan_cue_slot(before,g0,expected) if expected!="CLEAR" else None
            if expected!="CLEAR" and slot is None:
                observations.add("NO_CUE_SLOT")
                return None
            kwargs={"slot":(slot.first_allowed,slot.last_allowed)} if slot is not None else {}
            wire=self.signal(R["PIXEL_PAIR"],timeout=6,**kwargs)
            raw=packet(R["PIXEL_PAIR"],wire)
            g1=self.c["guest_tick"](self.tv["shell"])
            after=self.owned_read(a)
            if not raw:
                observations.add(diagnose(wire,"",None,expected))
                return None
            witness,fact=paired_observation(raw,before,after,g0,g1,a,expected,self.c)
            if slot is not None:
                opening=exposures(raw)[0][1]
                if not slot.first_allowed<=opening<=slot.last_allowed or (
                        witness is not None and witness.bucket!=slot.bucket):
                    observations.add("SLOT_OUTSIDE")
                    return None
            observations.add(fact)
            return witness
        stop="P09_MGMT_OPTICAL_"+expected
        try:return self.capped_wait(one,stop,21 if expected=="CLEAR" else 28)
        except (self.tv["Stop"],R["Stop"]) as exc:
            if str(exc)==stop and expected in ("CLEAR","FULL","ONE","TOP_OFF"):
                print("P09_MGMT_OPTICS_OBSERVATION_"+expected+"_"+summarize_facts(observations),flush=True)
            raise
    def exit(self,a):
        self.left(37)
        need(self.window()==a and self.full() and self.window()==a,"P09_MGMT_EXIT_FULLSCREEN")
        self.key("BACK")
        d=self.capped_wait(self.details,"P09_MGMT_EXIT_DETAIL",10)
        need(self.window()==a and d==self.details() and self.v["EPISODES"][0] in d.order,"P09_MGMT_EXIT_DETAIL_OWNER")
        self.key("BACK")
        b=self.capped_wait(lambda:self.window("VodActivity"),"P09_MGMT_EXIT_CATALOGUE",10)
        previous=None
        def absence():
            nonlocal previous
            need(self.window("VodActivity")==b,"P09_MGMT_EXIT_CATALOGUE_OWNER")
            sh=self.tv["shell"]
            if not self.released(sh("dumpsys","media_session",timeout=4),0) or self.service_observation(
                    sh("dumpsys","activity","services",R["NAME"]+"/.service.PlaybackService",timeout=4))!="SERVICE_NOT_LISTED":
                previous=None;return None
            need(self.window("VodActivity")==b,"P09_MGMT_EXIT_CATALOGUE_OWNER")
            now=self.clock()
            if previous is None or now-previous>10.:previous=now;return None
            return True if now-previous>=.5 else None
        self.capped_wait(absence,"P09_MGMT_SESSION_AND_SERVICE_RELEASE",16)
        self.bucket=b

def entry(tv,vod,proof,codec,controls,signal,settings,storage,v06,*,version,apk_sha,mkv,deadline,emit,clock=time.monotonic):
    """Call under existing disposable API30 package gate, not a new launcher."""
    receipt=tv["REPORT"]
    got=receipt.load();tests=got.get("tests",{});arm=tests.get(ABI,{})
    now=clock()
    need(type(deadline) is float and math.isfinite(deadline) and MIN_ACTIVE+CLEAN<=deadline-now<=OUTER,
         "P09_MGMT_PRESTART_BUDGET")
    need(type(version) is int and got.get("v")==version and got.get("identity")==receipt.who and
         receipt.who.get("attempt")=="1" and receipt.who.get("job")=="android-test" and
         got.get("phase")=="ANDROID_READY" and got.get("final") is None and set(tests)=={ABI} and arm.get("install")=="VERIFIED" and
         type(apk_sha) is str and HEX.fullmatch(apk_sha) and arm.get("apk_sha256")==apk_sha and
         arm.get("cases")=={CASE:"STARTED"} and {n for _,n in socket.if_nameindex()}=={"lo"} and
         callable(controls) and callable(signal) and callable(emit),"P09_MGMT_RECEIPT_SCOPE")
    need(tv["shell"]("getprop","ro.build.version.sdk",timeout=3)=="30","P09_MGMT_ANDROID11_ONLY")
    end=deadline-CLEAN
    mp4=F["sealed_movie"]()
    need(end-clock()>MIN_ACTIVE-40,"P09_MGMT_FIXTURE_BUDGET")
    seen=[]
    def phase(tag):
        need(clock()<end and len(seen)<len(PHASES) and tag==PHASES[len(seen)],"P09_MGMT_PHASE_ORDER")
        seen.append(tag);emit(tag)
    orig_shell,orig_wait=tv["shell"],tv["wait"]
    def bounded_shell(*a,timeout=20,**kw):
        left=end-clock()
        need(left>.3,"P09_MGMT_CASE_DEADLINE")
        x=orig_shell(*a,timeout=min(timeout,left-.1),**kw)
        need(clock()<end,"P09_MGMT_CASE_DEADLINE")
        return x
    def bounded_wait(fn,why,t=20):
        left=end-clock()
        need(left>.3,"P09_MGMT_CASE_DEADLINE")
        def observe():
            need(clock()<end,"P09_MGMT_CASE_DEADLINE")
            x=fn()
            need(clock()<end,"P09_MGMT_CASE_DEADLINE")
            return x
        return orig_wait(observe,why,min(t,left-.1))
    confined={**tv,"shell":bounded_shell,"wait":bounded_wait}
    # Existing gateway retains only owner-specific adb reverse cleanup with
    # the caller's outer cleanup deadline. No input after the active cut.
    with F["catalogue"](vod,mkv,mp4,clock) as (origin,port,journal,specific):
        with v06["reverse"](tv,port):
            d=storage["Driver"](confined,end)
            s=Stock(confined,vod,proof,codec,controls,signal,settings,d,F,journal,specific,origin,end,
                    v06["RELEASE"]["complete_stack_absent"],v06["service_observation"],clock)
            ui=R["Remote"](s.window,s.ui,s.key,s.full,s.capped_wait,deadline=end,clock=clock)
            ok=stages(s,ui,specific.arm,specific,phase)
    need(ok is True and tuple(seen)==PHASES and clock()<deadline,"P09_MGMT_CLEANUP_OR_CASE_INCOMPLETE")
    return True
