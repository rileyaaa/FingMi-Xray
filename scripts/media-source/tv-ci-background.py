"""Owned TV-only lifetime acceptance, on the isolated API30 synthetic fixture."""
from dataclasses import dataclass
from pathlib import Path
import math
import re
import runpy
import socket
import time

VOD=runpy.run_path(str(Path(__file__).with_name("tv-ci-vod.py")))
PKG=VOD["PKG"]
COMP=r"[A-Za-z][A-Za-z0-9_.]{1,127}/\.?[A-Za-z][A-Za-z0-9_.$]{0,160}"
ACT=r"ActivityRecord\{([a-fA-F0-9]{1,16}) u0 ("+COMP+r") t([1-9][0-9]{0,8})\}"
HIST=re.compile(r"(?m)^[ \t]*\*[ \t]+Hist #[0-9]{1,4}:[ \t]+"+ACT+r"[ \t]*$")
RESUMED=re.compile(r"(?m)^[ \t]*(?:mResumedActivity|ResumedActivity|topResumedActivity):[ \t]+"+ACT+r"[ \t]*$")
WINDOW=re.compile(r"^[ \t]*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 ("+COMP+r")\}[ \t]*$")
SERVICE=PKG+"/.service.PlaybackService"
SERVICE_HEAD="ACTIVITY MANAGER SERVICES (dumpsys activity services)"
SERVICE_RECORD=re.compile(r"(?m)^[ \t]*\*[ \t]+ServiceRecord\{([a-fA-F0-9]{1,16}) u0 ("+COMP+r")\}[ \t]*$")
ABSENT=object()
OTHER_ITEM=object()
AMBIGUOUS=object()
MAX_DUMP=1024*1024
HOME=PKG+"/.ui.activity.HomeActivity"
VIDEO=PKG+"/.ui.activity.VideoActivity"
CATALOG=PKG+"/.ui.activity.VodActivity"
SETTING=PKG+"/.ui.activity.SettingActivity"
PLAYER=PKG+"/.ui.activity.SettingPlayerActivity"
SETTINGS_NAMES={"Player setting","播放設定","播放设置"}
SETTING_NAMES={"Background play","背景播放","后台播放"}
SWITCHES={"Off":False,"關":False,"关":False,"On":True,"開":True,"开":True}
ROOT_MOVES={"vod":{"live","wall","player"},"live":{"wall","player"},"wall":{"player"}}
PLAYER_MOVES={"engine":{"mpvConf","output"},"mpvConf":{"output"},"output":{"subtitleServices"},
              "subtitleServices":{"adblock"},"adblock":{"background"}}
FIXTURE_HEADROOM=40_000
QUICK_MAX=3.5
ON_RETURN_SECONDS=8.0
ON_RETURN_READ_LIMIT=12

# Read-only stationary shell transaction, on the same isolated API30 guest.
# Preserve every original pre/post PID, ActivityRecord and Window sample;
# reduce only the host-to-ADB dispatch latency between the same reads.
OFF_RETURN_FRAMES = (
    ("PID_BEFORE", "pidof com.fongmi.android.tv"),
    ("ACTIVITY_BEFORE", "dumpsys activity activities"),
    ("WINDOW_BEFORE", "dumpsys window"),
    ("MEDIA", "dumpsys media_session"),
    ("SERVICE", "dumpsys activity services com.fongmi.android.tv/.service.PlaybackService"),
    ("PID_AFTER", "pidof com.fongmi.android.tv"),
    ("ACTIVITY_AFTER", "dumpsys activity activities"),
    ("WINDOW_AFTER", "dumpsys window"),
)
OFF_RETURN_PREFIX = "F593_BG_OFF_SAMPLE_"
OFF_RETURN_END = OFF_RETURN_PREFIX + "END"
OFF_RETURN_SCRIPT = "set -e\n" + "".join(
    f"printf '\\n%s\\n' '{OFF_RETURN_PREFIX}{name}'\n{command}\n"
    for name, command in OFF_RETURN_FRAMES
) + f"printf '\\n%s\\n' '{OFF_RETURN_END}'"


# Scope the new timing read to the existing core convergence lane only.
OFF_RETURN_FOCUSED_FRAMES = (
    ("PID_BEFORE", "pidof com.fongmi.android.tv"),
    ("ACTIVITY_BEFORE", "dumpsys activity activities"),
    ("WINDOW_BEFORE", "dumpsys window displays"),
    ("MEDIA_CLOCK_BEFORE", "cat /proc/uptime"),
    ("MEDIA", "dumpsys media_session"),
    ("MEDIA_CLOCK_AFTER", "cat /proc/uptime"),
    ("SERVICE", "dumpsys activity services com.fongmi.android.tv/.service.PlaybackService"),
    ("PID_AFTER", "pidof com.fongmi.android.tv"),
    ("ACTIVITY_AFTER", "dumpsys activity activities"),
    ("WINDOW_AFTER", "dumpsys window displays"),
)
OFF_RETURN_FOCUSED_SCRIPT = "set -e\n" + "".join(
    f"printf '\\n%s\\n' '{OFF_RETURN_PREFIX}{name}'\n{command}\n"
    for name, command in OFF_RETURN_FOCUSED_FRAMES
) + f"printf '\\n%s\\n' '{OFF_RETURN_END}'"

def split_off_return(raw,*,focused=False):
    if type(raw) is not str or not 0 < len(raw) <= 5 * MAX_DUMP or "\0" in raw:
        return None
    frames=OFF_RETURN_FOCUSED_FRAMES if focused else OFF_RETURN_FRAMES
    order = [OFF_RETURN_PREFIX + name for name, _ in frames] + [OFF_RETURN_END]
    markers = [(i, line) for i, line in enumerate(raw.splitlines()) if line.startswith(OFF_RETURN_PREFIX)]
    lines = raw.splitlines()
    if [x[1] for x in markers] != order or any(lines[:markers[0][0]]) or markers[-1][0] != len(lines)-1:
        return None
    packets = tuple("\n".join(lines[a[0]+1:b[0]]).strip("\n") for a,b in zip(markers,markers[1:]))
    return packets if all(bounded(packet) for packet in packets) else None


def component(raw):
    if re.fullmatch(COMP,raw) is None:
        return None
    package,n=raw.split("/",1)
    return f"{package}/{package+n if n.startswith('.') else n}"


def bounded(raw):
    return isinstance(raw,str) and 0<len(raw)<=MAX_DUMP and "\0" not in raw


@dataclass(frozen=True)
class Record:
    token: str
    component: str
    task: int


def activity_records(raw):
    if not bounded(raw) or "ACTIVITY MANAGER ACTIVITIES" not in raw:
        return None,()
    def clean(m):
        return Record(m[1].lower(),component(m[2]),int(m[3]))
    active={clean(m) for m in RESUMED.finditer(raw)}
    hist=tuple(clean(m) for m in HIST.finditer(raw))
    return (next(iter(active)) if len(active)==1 else None),hist


def window_owner(raw):
    if not bounded(raw):
        return None
    lines=[line for line in raw.splitlines() if line.lstrip().startswith("mCurrentFocus=")]
    row=WINDOW.fullmatch(lines[0]) if len(lines)==1 else None
    return (row[1].lower(),component(row[2])) if row else None


def live_default_window_owner(raw):
    # API30 WMS displays invokes the same live RootWindowContainer dump used by
    # the full dump, without its historical ANR/policy/window listings.
    if not bounded(raw): return None
    lines=raw.splitlines()
    if lines[0].strip()!="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)": return None
    displays=[(i,line.strip()) for i,line in enumerate(lines) if line.lstrip().startswith("Display:")]
    if len(displays)!=1 or re.fullmatch(r"Display: mDisplayId=0 stacks=[0-9]{1,6}(?: mSingleTaskInstance)?",displays[0][1]) is None:
        return None
    owners=[i for i,line in enumerate(lines) if line.lstrip().startswith("mCurrentFocus=")]
    return window_owner(raw) if len(owners)==1 and owners[0]>displays[0][0] else None


def uptime_ms(raw):
    m=re.fullmatch(r"([0-9]{1,9})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw.strip()) if isinstance(raw,str) and len(raw)<=80 else None
    return int(m[1])*1000+int(m[2])*10 if m is not None else None


def guest_media_span(before,after,media):
    lo,hi=uptime_ms(before),uptime_ms(after)
    if lo is None or hi is None or not 0<=hi-lo<=500 or getattr(media,"updated",None) is None or not 0<=media.updated<=hi+9:
        return None
    return lo,hi+9


def launcher_from_resolution(raw):
    if not bounded(raw) or len(raw)>4096:
        return None
    hits=[component(s) for s in raw.splitlines() if component(s)]
    return hits[0] if len(hits)==1 and not hits[0].startswith(PKG+"/") else None


def service_state(raw):
    if not bounded(raw) or raw.splitlines()[0].strip()!=SERVICE_HEAD:
        return None
    hits=list(SERVICE_RECORD.finditer(raw))
    if not hits:
        return ABSENT if sum(line.strip()=="(nothing)" for line in raw.splitlines())==1 and "ServiceRecord{" not in raw else None
    if len(hits)!=1 or component(hits[0][2])!=component(SERVICE):
        return None
    pid=re.findall(r"(?m)^[ \t]*app=ProcessRecord\{[0-9a-fA-F]{1,16} ([1-9][0-9]{0,9}):"+
                   re.escape(PKG)+r"/u0a[0-9]{1,8}\}[ \t]*$",raw[hits[0].end():])
    return (hits[0][1].lower(),pid[0]) if len(pid)==1 else None


def is_playing(proof,sample):
    return (sample is not None and proof["same_control_target"](sample) and
            sample.position is not None and sample.updated is not None)


def episode_read(proof,raw):
    if (not bounded(raw) or raw.splitlines()[0].strip()!="MEDIA SESSION SERVICE (dumpsys media_session)"
            or raw.splitlines().count("User Records:")!=1):
        return None
    packages=list(proof["PACKAGE_LINE"].finditer(raw))
    found=[i for i,line in enumerate(packages) if line[1].strip()==PKG]
    if not found:
        return ABSENT
    if len(found)!=1:
        return AMBIGUOUS
    i=found[0]
    last=packages[i+1].start() if i+1<len(packages) else len(raw)
    block=raw[packages[i].end():last]
    labels=re.findall(r"(?m)^[ \t]*metadata:[^\n]*?\bdescription=([^\r\n]*)\r?$",block)
    if len(labels)!=1:
        return None
    fields=[token.strip() for token in labels[0].split(",")]
    if not fields or fields[0]!=VOD["SHOW"] or set(fields[1:])&set(VOD["EPISODES"])!={VOD["EPISODES"][1]}:
        return OTHER_ITEM
    result=proof["parse"](raw,VOD["SHOW"])
    return result if result.owner is not None and result.owner[2]==0 and result.record_tag and result.active is True else None


@dataclass(frozen=True)
class SettingSample:
    role: str
    view: tuple
    value: bool|None


def settings_snapshot(nodes, routes, target):
    item=VOD["resource"](nodes,target)
    if item is None or item.get("enabled")!="true" or item.get("clickable")!="true":
        return None
    anchors=VOD["bounds"](item)
    here=VOD["one"](n for n in nodes if n.get("focused")=="true")
    if here is None or here.get("enabled")!="true" or here.get("focusable")!="true":
        return None
    role=next((name for name in (*routes,target) if VOD["resource"](nodes,name) is here),None)
    rect=VOD["bounds"](here)
    if role is None or rect is None:
        return None
    labels=SETTING_NAMES if target=="background" else SETTINGS_NAMES
    if VOD["one"](n for n in item.iter("node") if n.get("package")==PKG and VOD["visible"](n)
                    and n.get("text") in labels) is None:
        return None
    value=None
    if target=="background":
        state=VOD["resource"](item.iter("node"),"backgroundText")
        if state is None or not VOD["in_rect"](anchors,VOD["bounds"](state)) or state.get("text") not in SWITCHES:
            return None
        value=SWITCHES[state.get("text")]
    return SettingSample(role,(anchors,rect),value)


def move_focus(tv, inspect, verify, routes, target):
    req=tv["require"]
    got=tv["wait"](inspect,"BG_SETTING_FOCUS_UNAVAILABLE",7)
    for _ in range(len(routes)+1):
        req(inspect()==got,"BG_SETTING_LAYOUT_CHANGED")
        if got.role==target:
            return got
        req(got.role in routes,"BG_SETTING_FOCUS_UNAVAILABLE")
        verify()
        key="DPAD_RIGHT" if got.role=="adblock" else "DPAD_DOWN"
        VOD["dpad_key"](tv,key,"BG_SETTING_KEY_ACK")
        now=tv["wait"](lambda: (s if (s:=inspect()) is not None and s.role!=got.role else None),
                       "BG_SETTING_MOVE_UNWITNESSED",3)
        req(now.role in routes[got.role] and now.value==got.value and now.view[0]==got.view[0],
            "BG_SETTING_MOVE_UNWITNESSED")
        got=now
    raise tv["Stop"]("BG_SETTING_MOVE_BOUND")


def set_background(tv,pid,enabled):
    req,sh,wait=tv["require"],tv["shell"],tv["wait"]
    def current(activity):
        win=window_owner(sh("dumpsys","window",timeout=5))
        return win if win and win[1]==component(activity) and sh("pidof",PKG,timeout=5)==pid else None
    def scope(activity,token):
        req(current(activity)==token,"BG_SETTING_OWNER_CHANGED")
    def witness(activity,routes,target):
        token=wait(lambda:current(activity),"BG_SETTING_OWNER_UNAVAILABLE",9)
        def verify():
            scope(activity,token)
        def inspect():
            verify()
            result=settings_snapshot(tv["ui"](),routes,target)
            verify()
            return result
        return token,verify,inspect
    tv["settings"]()
    setting,verify,inspect=witness(SETTING,ROOT_MOVES,"player")
    move_focus(tv,inspect,verify,ROOT_MOVES,"player")
    verify()
    VOD["dpad_key"](tv,"DPAD_CENTER","BG_SETTING_KEY_ACK")
    player,verify,inspect=witness(PLAYER,PLAYER_MOVES,"background")
    selected=move_focus(tv,inspect,verify,PLAYER_MOVES,"background")
    req(type(selected.value) is bool,"BG_SETTING_VALUE_UNKNOWN")
    if selected.value!=enabled:
        verify()
        VOD["dpad_key"](tv,"DPAD_CENTER","BG_SETTING_KEY_ACK")
        selected=wait(lambda: (s if (s:=inspect()) is not None and s.value==enabled else None),
                      "BG_SETTING_CHANGE_UNWITNESSED",6)
    req(selected.role=="background" and selected.value is enabled and inspect()==selected,
        "BG_SETTING_CHANGE_UNWITNESSED")
    scope(PLAYER,player)
    VOD["dpad_key"](tv,"BACK","BG_SETTING_KEY_ACK")
    wait(lambda:current(SETTING)==setting,"BG_SETTINGS_BACK_UNWITNESSED",8)
    scope(SETTING,setting)
    VOD["dpad_key"](tv,"BACK","BG_SETTING_KEY_ACK")
    wait(lambda:current(HOME),"BG_HOME_BACK_UNWITNESSED",8)


@dataclass(frozen=True)
class Point:
    media: object
    at: float
    wire: tuple | None = None
    witness_window: str | None = None
    guest_wire: tuple | None = None


def off_gap_fact(anchor,intermediate,current):
    # Only a bounded descriptive result. These guest-clock samples never
    # relax the original ownership, time or progress guard.
    points=[anchor,*intermediate,current]
    spans=[p.guest_wire for p in points]
    if any(span is None for span in spans) or any(a[1]>b[0] for a,b in zip(spans,spans[1:])):
        return "OFF_GAP_GUEST_CLOCK_UNWITNESSED"
    edge=anchor.media.updated
    fresh=[p for p in intermediate if 0<p.media.updated-edge<=6000]
    if fresh:
        # Distinguish a second startup event from a later stationary
        # publication. Never project elapsed time into a player position.
        last=fresh[-1]
        if last.media.updated-edge<200:
            return "OFF_GAP_STARTUP_ONLY"
        if last.at-anchor.at<0.2:
            return "OFF_GAP_HOST_PAIR_TOO_CLOSE"
        delta=last.media.position-anchor.media.position
        if delta==0:
            return "OFF_GAP_LATER_POSITION_UNCHANGED"
        if 0<delta<250:
            return "OFF_GAP_LATER_PROGRESS_BELOW_250MS"
        return "OFF_GAP_INTERMEDIATE_PUBLICATION_OBSERVED"
    if any(p.media.updated==edge and lo>=edge+3250 and hi<edge+6000
           for p,(lo,hi) in zip(intermediate,spans[1:-1])):
        return "OFF_GAP_NOMINAL_WINDOW_STILL_OLD"
    return "OFF_GAP_INTERMEDIATE_SAMPLE_UNWITNESSED"


class WarmPublications:
    """Collect an ON-return publication pair without moving past an observed rewind."""
    TRANSIENT=("BUFFERING","CONNECTING")

    def __init__(self,before,proof,require,edge):
        self.before=self.latest=before
        self.proof,self.req,self.edge=proof,require,edge
        self.playing_anchor=None
        self.first_playing_seen=False
        self.coalesced=False
        self.transient=False
        self.pending="BG_ON_RETURN_NO_PUBLICATION"

    def sample(self,point):
        if point is None:
            return None
        req=self.req
        media=point.media
        last=self.latest.media
        req(media.position is not None and media.updated is not None,"BG_ON_RETURN_POSITION_UNAVAILABLE")
        req(media.status=="PLAYING" or media.status in self.TRANSIENT,"BG_ON_RETURN_STATE_CHANGED")
        req(media.position>=last.position,"BG_ON_RETURN_POSITION_REWOUND")
        req(media.updated>=last.updated and point.at>=self.latest.at,"BG_ON_RETURN_PUBLICATION_REGRESSED")
        new_position=(media.position,media.speed,media.status)
        old_position=(last.position,last.speed,last.status)
        published=media.updated-last.updated
        if published==0:
            req(new_position==old_position,"BG_ON_RETURN_PUBLICATION_CONTRADICTORY")
            return None
        req(published<=6000,"BG_ON_RETURN_PUBLICATION_GAP")
        rate=self.before.media.speed
        req(rate is not None and (media.status!="PLAYING" or media.speed==rate),"BG_ON_RETURN_RATE_CHANGED")
        # Rapid state updates can describe adjacent frames without being a
        # timed pair. Still reject jumps before considering any later sample.
        margin=self.proof["PROGRESS_JITTER_MS"]
        req(media.position-last.position<=math.ceil(published*rate)+margin and
            media.position-self.before.media.position<=math.ceil((media.updated-self.before.media.updated)*rate)+margin,
            "BG_ON_RETURN_POSITION_JUMPED")
        self.latest=point
        if media.status in self.TRANSIENT:
            # Do not join points on either side of a nonplaying publication.
            # The original position edge and all intermediate bounds remain.
            self.playing_anchor=None
            self.transient=True
            self.pending="BG_ON_RETURN_TRANSIENT_NOT_RECOVERED"
            return None
        if not self.first_playing_seen:
            req(self.edge(self.before,point,6500),"BG_ON_RETURN_ORIGINAL_TIME_UNPROVEN")
            self.first_playing_seen=True
        if self.playing_anchor is None:
            self.playing_anchor=point
            self.pending="BG_ON_RETURN_PROGRESS_STALLED"
            return None
        anchor=self.playing_anchor
        total=media.updated-anchor.media.updated
        req(total<=6000,"BG_ON_RETURN_PUBLICATION_GAP")
        if total<200 or point.at-anchor.at<0.2 or media.position-anchor.media.position<250:
            # Keep the first playable anchor. Repeated owned micro-updates
            # neither extend the absolute observation window nor count.
            if total<200 or point.at-anchor.at<0.2:
                self.coalesced=True
                self.pending="BG_ON_RETURN_COALESCENCE_UNRESOLVED"
            else:
                self.pending="BG_ON_RETURN_PROGRESS_STALLED"
            return None
        outcome=self.proof["publication_pair"](anchor.media,media,point.at-anchor.at)
        if outcome=="POSITION_ADVANCED":
            return point
        req(False,{"POSITION_JUMP_IMPLAUSIBLE":"BG_ON_RETURN_POSITION_JUMPED",
                   "POSITION_MOVED_BACK":"BG_ON_RETURN_POSITION_REWOUND",
                   "POSITION_RATE_CHANGED":"BG_ON_RETURN_RATE_CHANGED",
                   "POSITION_PUBLICATION_INVALID":"BG_ON_RETURN_PUBLICATION_CONTRADICTORY",
                   "SAMPLE_TIME_INVALID":"BG_ON_RETURN_PUBLICATION_CLOCK_UNPROVEN"}
                  .get(outcome,"BG_ON_RETURN_PROGRESS_UNCONFIRMED"))



class Lifecycle:
    """One ordinary playback owner. No force-stop, private probes or data reset."""
    def __init__(self,tv,proof,owner,*,clock=time.monotonic,bundled_off_return=False,gap_note=None):
        self.tv,self.proof,self.owner,self.clock=tv,proof,owner,clock
        self.bundled_off_return=bundled_off_return is True
        self.gap_note=gap_note
        self.sh,self.req,self.wait=(tv[key] for key in ("shell","require","wait"))
        self.task,self.record,self.service=None,None,None
        self.launcher=None
        self.return_window=None
        self.witness_window=None
        self.optical=None

    def read_activity(self):
        return activity_records(self.sh("dumpsys","activity","activities",timeout=5))

    def detect(self,scene):
        # On every sample preserve the original process and ActivityRecord/task
        # (including when Google APIs temporarily recreates an accessibility ID).
        self.req(self.sh("pidof",PKG,timeout=5)==self.owner.pid,"BG_PID_REPLACED")
        active,hist=self.read_activity()
        if active is None:
            return None
        window=window_owner(self.sh("dumpsys","window",timeout=5))
        return self.detect_captured(scene, active, hist, window)

    def detect_captured(self,scene,active,hist,window):
        if active is None or window is None or window[1]!=active.component:
            return None
        exact=[record for record in hist if record.component==component(VIDEO)]
        if scene=="stopped":
            return active if not exact and active.component==component(CATALOG) and active.task==self.task.task else None
        if self.task is not None:
            self.req(exact==[self.task],"BG_ACTIVITY_REPLACED")
        elif exact!=[active] or active.component!=component(VIDEO):
            return None
        if scene=="foreground":
            if active!=(self.task or active) or window[1]!=component(VIDEO):
                return None
            if self.return_window is not None:
                self.req(window[0]==self.return_window,"BG_ON_RETURN_WINDOW_CHANGED")
            self.witness_window=window[0]
            return active
        return active if scene=="launcher" and active.component==self.launcher else None

    def optical_launch_pid(self):
        # The caller just verified the original paused Activity in its
        # launcher task. Merely attest that same PID before arming.
        pid=self.sh("pidof",PKG,timeout=0.8)
        return pid if pid==self.owner.pid else None

    def optical_owner(self):
        win=window_owner(self.sh("dumpsys","window",timeout=0.8))
        pid=self.sh("pidof",PKG,timeout=0.8)
        return (win,pid) if win is not None and win[1]==component(VIDEO) and pid==self.owner.pid else None

    def read(self,scene,*,enroll=False):
        self.req(self.detect(scene),"BG_SURFACE_UNWITNESSED")
        began=round(self.clock()*1000) if self.optical is not None and scene=="foreground" else None
        clock_window=self.witness_window if began is not None else None
        raw=self.sh("dumpsys","media_session",timeout=5)
        wire=(began,round(self.clock()*1000)) if began is not None else None
        point=episode_read(self.proof,raw)
        held=service_state(self.sh("dumpsys","activity","services",SERVICE,timeout=5))
        self.req(self.detect(scene),"BG_SURFACE_CHANGED")
        return self.session_captured(scene,point,held,enroll=enroll,wire=wire,clock_window=clock_window)

    def read_off_return_bundle(self,cut):
        # The wire carries only the regular shell replies already read by this
        # fixture, never emitted to a log or passed to a player. No keys sent.
        left=cut-self.clock()
        self.req(left>0 and self.record is not None and self.task is not None
                 and self.optical is None,"BG_OFF_BUNDLE_SCOPE")
        focused=self.gap_note is not None
        script=OFF_RETURN_FOCUSED_SCRIPT if focused else OFF_RETURN_SCRIPT
        packets=split_off_return(self.sh("sh","-c",script,timeout=min(5,left)),focused=focused)
        self.req(self.clock()<cut,"BG_OFF_RETURN_BUDGET_EXPIRED")
        self.req(packets is not None,"BG_OFF_BUNDLE_UNWITNESSED")
        before=after=None
        if focused:
            pre_pid,pre_tasks,pre_window,before,media,after,storage,post_pid,post_tasks,post_window=packets
        else:
            pre_pid,pre_tasks,pre_window,media,storage,post_pid,post_tasks,post_window=packets
        owner_from_window=live_default_window_owner if focused else window_owner
        self.req(pre_pid.strip()==self.owner.pid and post_pid.strip()==self.owner.pid,"BG_PID_REPLACED")
        self.req(self.detect_captured("foreground",*activity_records(pre_tasks),owner_from_window(pre_window)),
                 "BG_SURFACE_UNWITNESSED")
        window=self.witness_window
        point=episode_read(self.proof,media)
        held=service_state(storage)
        self.req(self.detect_captured("foreground",*activity_records(post_tasks),owner_from_window(post_window))
                 and self.witness_window==window,"BG_SURFACE_CHANGED")
        return self.session_captured("foreground",point,held,guest_wire=guest_media_span(before,after,point))

    def session_captured(self,scene,point,held,*,enroll=False,wire=None,clock_window=None,guest_wire=None):
        if scene=="stopped":
            return point is ABSENT and held is ABSENT
        if point is None:
            return None
        if point in (ABSENT,OTHER_ITEM):
            self.req(self.record is None,"BG_SESSION_REPLACED")
            return None
        self.req(point is not AMBIGUOUS and point.owner[0]==int(self.owner.pid),"BG_SESSION_REPLACED")
        if held is None:
            return None
        self.req(held is not ABSENT and held[1]==self.owner.pid,"BG_SERVICE_REPLACED")
        ident=(point.owner,point.record_tag)
        if enroll and self.record is None:
            self.record,self.service=ident,held
        self.req((ident,held)==(self.record,self.service),"BG_RECORD_CHANGED")
        return Point(point,self.clock(),wire,clock_window if self.witness_window==clock_window else None,guest_wire)

    def advance(self,scene,*,after=None,accept=lambda _: True,seconds=10,off_return_note=None,quick_off=False):
        anchor=last=None
        coalesced=False
        intermediate=[]
        optical_gap_pair=None
        # A publication gap can be longer than the existing approved private
        # optical sampling window. Retain a *coalesced* early pair only for
        # later diagnosis; it must never satisfy the functional time gate.
        def remember_optical_gap(point):
            nonlocal optical_gap_pair
            if self.optical is None or anchor.wire is None or point.wire is None:
                return
            low=point.wire[0]-anchor.wire[1]
            high=point.wire[1]-anchor.wire[0]
            if (200<=low<=high<=1800 and 0<=point.media.position-anchor.media.position<250
                    and anchor.witness_window==point.witness_window):
                optical_gap_pair=(anchor,point)

        # The rapid OFF return is another normal HOME → Launcher cycle. Observe
        # it through the same bounded transaction without reporting first-return
        # phases twice. None of these reads can repeat or issue a key.
        off_observed=off_return_note is not None or (quick_off and self.bundled_off_return)
        off_limit=self.clock()+seconds if off_observed else None
        def measure():
            nonlocal anchor,last,coalesced
            if off_limit is not None:
                self.req(self.clock()<off_limit,"BG_OFF_RETURN_BUDGET_EXPIRED")
            use_bundle=(off_limit is not None and self.bundled_off_return and scene=="foreground" and self.optical is None)
            point=(self.read_off_return_bundle(off_limit) if use_bundle else self.read(scene,enroll=self.record is None))
            if off_limit is not None:
                self.req(self.clock()<off_limit,"BG_OFF_RETURN_BUDGET_EXPIRED")
            if point is None:
                return None
            if not is_playing(self.proof,point.media):
                if off_observed and anchor is not None:
                    self.req(False,"BG_OFF_RETURN_PLAY_STATE_CHANGED")
                return None
            if after is not None and point.media.updated<=after.media.updated:
                self.req(point.media.updated==after.media.updated and
                         (point.media.position,point.media.speed)==(after.media.position,after.media.speed),
                         "BG_PUBLICATION_REPLACED")
                return None
            if anchor is None:
                # The first new playable state is the return edge. Waiting
                # for a reset-to-zero player to catch up could fake continuity.
                self.req(accept(point),"BG_POSITION_CONTINUITY_UNPROVEN")
                anchor=last=point
                return None
            if off_observed:
                previous, current=last.media,point.media
                self.req(current.updated>=previous.updated,"BG_OFF_RETURN_PUBLICATION_REGRESSED")
                self.req(current.position>=previous.position,"BG_OFF_RETURN_POSITION_REWOUND")
                self.req(current.speed==anchor.media.speed,"BG_OFF_RETURN_RATE_CHANGED")
                publisher_delta=current.updated-previous.updated
                if publisher_delta==0:
                    self.req(current.position==previous.position,"BG_OFF_RETURN_PUBLICATION_CONTRADICTORY")
                    if self.gap_note is not None: intermediate.append(point)
                    remember_optical_gap(point)
                    return None
                elapsed=current.updated-anchor.media.updated
                if elapsed>6000:
                    if self.gap_note is not None:
                        self.gap_note(off_gap_fact(anchor,intermediate,point))
                    if self.optical is not None:
                        self.optical.observe_failure(*(optical_gap_pair or (anchor,point)))
                self.req(elapsed<=6000,"BG_OFF_RETURN_PUBLICATION_GAP")
                if self.gap_note is not None: intermediate.append(point)
                margin=self.proof["PROGRESS_JITTER_MS"]
                bounded_edge=current.position-previous.position<=math.ceil(publisher_delta*current.speed)+margin
                bounded_total=current.position-anchor.media.position<=math.ceil(elapsed*current.speed)+margin
                if not (bounded_edge and bounded_total) and self.optical is not None:
                    self.optical.observe_failure(last if not bounded_edge else anchor,point)
                self.req(bounded_edge and bounded_total,"BG_OFF_RETURN_POSITION_JUMPED")
                last=point
                if elapsed<200 or point.at-anchor.at<0.2 or current.position-anchor.media.position<250:
                    # Keep the first same-position PLAYING edge. A rapid update
                    # may not be a timed pair; never allow a rewind to catch up.
                    coalesced=True
                    remember_optical_gap(point)
                    return None
            proof=self.proof["publication_pair"](anchor.media,point.media,point.at-anchor.at)
            if proof=="POSITION_PUBLICATION_STALE":
                return None
            self.req(proof=="POSITION_ADVANCED","BG_PROGRESS_UNCONFIRMED")
            if coalesced and off_return_note is not None:
                off_return_note("OFF_RETURN_COALESCED_PUBLICATION_RECOVERED")
            return point
        return self.wait(measure,"BG_PLAYBACK_NOT_ADVANCING",seconds)

    def enroll(self):
        self.owner.verify(self.tv,"BG_ORIGINAL_DETAIL_OWNER")
        self.task=self.wait(lambda:self.detect("foreground"),"BG_VIDEO_TASK_UNWITNESSED",6)
        resolved=self.sh("cmd","package","resolve-activity","--brief","--user","0",
                         "-a","android.intent.action.MAIN","-c","android.intent.category.HOME",timeout=5)
        self.launcher=launcher_from_resolution(resolved)
        self.req(self.launcher,"BG_LAUNCHER_UNRESOLVED")
        started=self.advance("foreground")
        self.req(1500<=started.media.position<=FIXTURE_HEADROOM,"BG_FIXTURE_POSITION")
        return started

    def away(self):
        self.req(self.detect("foreground"),"BG_PRE_HOME_UNWITNESSED")
        began=self.clock()
        VOD["dpad_key"](self.tv,"HOME","BG_HOME_KEY_ACK")
        self.wait(lambda:self.detect("launcher"),"BG_LAUNCHER_NOT_RESUMED",8)
        return began

    def back(self,*,quick_since=None):
        self.req(self.detect("launcher"),"BG_PRE_RETURN_UNWITNESSED")
        began=self.clock()
        if quick_since is not None:
            self.req(0<=began-quick_since<=QUICK_MAX,"BG_QUICK_WINDOW_EXCEEDED")
        result=self.sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                       "-f","0x10200000","-n",HOME,timeout=14,check=False)
        raw=result.stdout
        self.req(result.returncode==0 and isinstance(raw,str) and len(raw)<=4096 and
                 re.findall(r"(?m)^Status: (\w+)\r?$",raw)==["ok"] and
                 not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",raw),"BG_NORMAL_RETURN_ACK")
        self.wait(lambda:self.detect("foreground"),"BG_ORIGINAL_TASK_NOT_RESUMED",8)
        return began

    @staticmethod
    def follows(before,point,max_jump=None):
        prior,now=before.media,point.media
        if prior.position is None or now.position is None or prior.updated is None:
            return False
        elapsed=point.at-before.at
        limit=min(elapsed*1000*now.speed+1200,max_jump) if max_jump is not None else elapsed*1000*now.speed+1200
        return (0.2<=elapsed<=18 and now.updated>prior.updated and
                0<=now.position-prior.position<=limit)

    def disabled(self,baseline,report,*,optical=None,manual_followup=None):
        self.away()
        def paused():
            p=self.read("launcher")
            if p is None or p.media.status!="PAUSED" or p.at-baseline.at<0.2:
                return None
            self.req(self.proof["pause_edge"](baseline.media,p.media,p.at-baseline.at),"BG_OFF_PAUSE_EDGE_UNPROVEN")
            return p
        first=self.wait(paused,"BG_OFF_NOT_PAUSED",8)
        def hold():
            point=self.read("launcher")
            if point is None or point.at-first.at<0.8:
                return None
            self.req(self.proof["paused_hold"](first.media,point.media,point.at-first.at),"BG_OFF_POSITION_NOT_HELD")
            return point
        held=self.wait(hold,"BG_OFF_POSITION_NOT_HELD",3)
        report("OFF_PAUSED_HELD")
        self.optical=optical
        try:
            if optical is not None:
                optical.start()
            self.back()
            try:
                restored=self.advance("foreground",after=held,accept=lambda p:self.follows(held,p,5200),
                                      off_return_note=report)
            except self.tv["Stop"] as failed:
                # A user's subsequent manual foreground PAUSE/PLAY is a
                # distinct journey. Never let it replace the original failure
                # or emit successful automatic-return phases.
                if (manual_followup is not None and optical is None
                        and str(failed)=="BG_OFF_RETURN_PUBLICATION_GAP"):
                    try:
                        manual_followup(self)
                    except Exception:
                        pass  # Optional new behavior cannot change the original failure.
                raise
        finally:
            self.optical=None
            if optical is not None:
                optical.finish()
        report("OFF_RESUMED_ORIGINAL_TIME")
        self.req(restored.media.position<=FIXTURE_HEADROOM,"BG_FIXTURE_HEADROOM")
        away=self.away()
        self.back(quick_since=away)
        self.advance("foreground",after=restored,accept=lambda p:self.follows(restored,p,6500),quick_off=True)
        report("OFF_QUICK_RETURN_ORIGINAL")

    def enabled(self,baseline,report):
        self.away()
        continued=self.advance("launcher",after=baseline,accept=lambda p:self.follows(baseline,p))
        report("ON_ADVANCED_IN_LAUNCHER")
        self.return_window=self.owner.window.lower()
        self.back()
        tested=self.on_return(continued)
        if tested.coalesced:
            report("ON_RETURN_COALESCED_PUBLICATION_RECOVERED")
        if tested.transient:
            report("ON_RETURN_TRANSIENT_PUBLICATION_RECOVERED")
        report("ON_RETURNED_ORIGINAL_TIME")

    def on_return(self,before):
        catcher=WarmPublications(before,self.proof,self.req,self.follows)
        until=self.clock()+ON_RETURN_SECONDS
        pulls=0
        def snapshot():
            nonlocal pulls
            pulls+=1
            self.req(pulls<=ON_RETURN_READ_LIMIT and self.clock()<=until,catcher.pending)
            current=self.read("foreground")
            self.req(self.clock()<=until,catcher.pending)
            return catcher.sample(current)
        try:
            self.wait(snapshot,"BG_ON_RETURN_BUDGET_EXPIRED",ON_RETURN_SECONDS)
            return catcher
        except self.tv["Stop"] as reason:
            if str(reason)!="BG_ON_RETURN_BUDGET_EXPIRED":
                raise
            raise self.tv["Stop"](catcher.pending) from None

    def stop(self,controls,report):
        self.req(self.detect("foreground"),"BG_STOP_OWNER_UNWITNESSED")
        view=lambda: controls("VOD_DETAIL",timeout=8)
        a=view(); b=view()
        # Preview identity (both helper registrations genuinely read the exact
        # episode rows) and foreground task are required before a single BACK.
        self.req(a and b and (a.detail.order,a.detail.shape)==(b.detail.order,b.detail.shape) and
                 self.detect("foreground"),"BG_STOP_SURFACE_UNWITNESSED")
        current=self.read("foreground")
        self.req(current is not None and is_playing(self.proof,current.media),"BG_STOP_MEDIA_UNWITNESSED")
        VOD["dpad_key"](self.tv,"BACK","BG_STOP_KEY_ACK")
        self.wait(lambda:self.detect("stopped"),"BG_STOP_CATALOG_UNWITNESSED",8)
        report("NORMAL_BACK_ORIGINAL_CATALOG")
        first=None
        def gone():
            nonlocal first
            if not self.read("stopped"):
                first=None
                return False
            now=self.clock()
            if first is None:
                first=now
            return 0.6<=now-first<=4
        self.wait(gone,"BG_STOP_SERVICE_NOT_RELEASED",10)
        report("NORMAL_BACK_SESSION_SERVICE_RELEASED")


def run(tv,proof,mp4,mkv,report,*,controls,enabled,x14_note=None,bundled_off_return=False,x14_gap_note=None,
        manual_recovery_note=None,manual_recovery_deadline=None):
    """A single independently prepared case. Caller supplies fresh data before entry.

    A direct synthetic route establishes visible lifecycle only. It does not
    cover scoped-worker reaping, physical TV, memory/thread totals, or upgrade.
    """
    req=tv["require"]
    req(type(enabled) is bool and callable(controls),"BG_CASE_SCOPE")
    if bundled_off_return:
        req(bundled_off_return is True and not enabled and x14_note is None and
            {name for _,name in socket.if_nameindex()}=={"lo"},"BG_OFF_BUNDLE_SCOPE")
    if x14_gap_note is not None:
        req(callable(x14_gap_note) and bundled_off_return is True and not enabled and x14_note is None,"BG_OFF_GAP_SCOPE")
    if manual_recovery_note is not None or manual_recovery_deadline is not None:
        req(callable(manual_recovery_note) and type(manual_recovery_deadline) is float
            and math.isfinite(manual_recovery_deadline) and not enabled
            and bundled_off_return is True and x14_gap_note is not None and x14_note is None,
            "BG_MANUAL_FOREGROUND_SCOPE")
    pid=tv["shell"]("pidof",PKG,timeout=5)
    req(re.fullmatch(r"[1-9][0-9]{0,9}",pid),"BG_PID_UNWITNESSED")
    capture=None
    if x14_note is not None:
        req(callable(x14_note) and not enabled and {n for _,n in socket.if_nameindex()}=={"lo"},"BG_OPTICAL_SCOPE")
        side=runpy.run_path(str(Path(__file__).with_name("tv-ci-background-optical.py")))
        marked=side["fixture"]()
        if marked is None:
            x14_note(side["UNAVAILABLE"])
        else:
            mkv=marked
            capture=side["Observation"]
    set_background(tv,pid,enabled)
    report("SETTING_ON_READBACK" if enabled else "SETTING_OFF_READBACK")
    with VOD["catalog_server"](tv,mp4,mkv) as (origin,journal):
        owner=VOD["show_catalog"](tv,origin,journal,lambda _:None)
        req(owner.pid==pid,"BG_PID_REPLACED")
        inspect,key=VOD["direct_detail"](tv,owner,controls)
        first=tv["wait"](inspect,"BG_DETAIL_UNWITNESSED",12)
        VOD["prime_detail"](tv,first,inspect,key,lambda _:None)
        VOD["choose_dpad"]({**tv,"key":key},inspect,"episode",{VOD["EPISODES"][1]})
        path=VOD["MEDIA"][1]
        try:
            gate=journal.gate(path)
        except ValueError:
            raise tv["Stop"]("BG_MEDIA_PRELOADED") from None
        key("DPAD_CENTER")
        tv["wait"](lambda:journal.follows(path,gate),"BG_FRESH_MEDIA_NOT_DELIVERED",18)
        trial=Lifecycle(tv,proof,owner,**({"bundled_off_return":True,"gap_note":x14_gap_note} if bundled_off_return else {}))
        baseline=trial.enroll()
        report("OWNED_SECOND_EPISODE_PLAYING")
        if enabled:
            trial.enabled(baseline,report)
        elif capture is None:
            if manual_recovery_note is None:
                trial.disabled(baseline,report)
            else:
                companion=runpy.run_path(str(Path(__file__).with_name("tv-ci-manual-return-recovery.py")))
                def ordinary_followup(owner):
                    try:
                        outcome=companion["attempt"](owner,controls,manual_recovery_deadline)
                        if outcome not in companion["CODES"]:
                            outcome="MANUAL_RETURN_UNAVAILABLE"
                    except Exception:
                        outcome="MANUAL_RETURN_UNAVAILABLE"
                    manual_recovery_note(outcome)
                trial.disabled(baseline,report,manual_followup=ordinary_followup)
        else:
            trial.disabled(baseline,report,optical=capture(trial.sh,trial.optical_owner,x14_note,lead=trial.optical_launch_pid))
        trial.stop(controls,report)
    return True
