"""N04 read-only Android 11 memory summary witness. No raw dumps or process changes."""
from dataclasses import dataclass
import re

PKG="com.fongmi.android.tv"
APP_HEAD="Applications Memory Usage (in Kilobytes):"
PID=re.compile("[1-9][0-9]{1,8}")
LOCK=re.compile("[a-f0-9]{1,16}")
RECORD=re.compile(r"[A-Za-z0-9_.: -]{1,128}")
HEADER=re.compile(r"^\*\* MEMINFO in pid ([1-9][0-9]{1,8}) \[([^\]\n]{1,150})\] \*\*$")
TIME=re.compile(r"^Uptime: ([1-9][0-9]{1,13}) Realtime: ([1-9][0-9]{1,13})$")
COLUMNS=re.compile(r"^ +Pss\(KB\) +Rss\(KB\) *$")
TOTAL=re.compile(r"^ +TOTAL PSS: +([1-9][0-9]{0,7}) +TOTAL RSS: +([1-9][0-9]{0,7}) +TOTAL SWAP (PSS:|\(KB\):) +(0|[1-9][0-9]{0,7}) *$")
SLOTS=(("play_30",29_000,35_000),("play_120",119_000,125_000),("play_210",209_000,215_000))
SESSION="Atlas593"
class Rejected(ValueError):pass

def positive(x):return type(x) is int and x>0
def pid_ok(pid):return type(pid) is str and PID.fullmatch(pid) and int(pid)<2**31
def token(s):return type(s) is str and LOCK.fullmatch(s)
def allowed_command(api,pid):
    if type(api) is not int or api!=30 or not pid_ok(pid):raise Rejected("N04_MEMORY_SCOPE")
    return ("dumpsys","meminfo","-s","--local",pid)
@dataclass(frozen=True)
class Summary:
    realtime:int
    pss_kb:int
    rss_kb:int
@dataclass(frozen=True)
class State:
    pid:str
    window:str
    record:str
    name:str
    guest:int
    presentation:str
    service_released:bool

def unique(vals):
    return vals[0] if len(vals)==1 else None

def parse(api,pid,raw,*,before,after):
    allowed_command(api,pid)
    if not (positive(before) and positive(after) and 0<after-before<=3000
            and type(raw) is str and 120<len(raw)<=4096 and raw.isascii()
            and all(32<=ord(c)<=126 or c in "\n\r\t" for c in raw)):
        raise Rejected("N04_MEMORY_ENVELOPE")
    L=raw.splitlines()
    if L[0]!=APP_HEAD or L.count(APP_HEAD)!=1:raise Rejected("N04_MEMORY_ENVELOPE")
    t=unique([v for s in L if (v:=TIME.fullmatch(s))]); H=[(i,s) for i,s in enumerate(L) if s.startswith("** MEMINFO")]
    if t is None or not before<=int(t[2])<=after or int(t[1])>int(t[2]) or len(H)!=1:
        raise Rejected("N04_MEMORY_SCOPE")
    h=HEADER.fullmatch(H[0][1])
    if h is None or (h[1],h[2])!=(pid,PKG):raise Rejected("N04_MEMORY_SCOPE")
    A=[i for i,s in enumerate(L) if s==" App Summary"]
    if len(A)!=1 or not H[0][0]<A[0]<len(L)-2 or COLUMNS.fullmatch(L[A[0]+1]) is None:
        raise Rejected("N04_MEMORY_SUMMARY")
    hits=[(i,s) for i,s in enumerate(L) if s.lstrip().startswith("TOTAL PSS:")]
    if len(hits)!=1 or hits[0][0]<=A[0]+1:raise Rejected("N04_MEMORY_SUMMARY")
    total=TOTAL.fullmatch(hits[0][1])
    if total is None:raise Rejected("N04_MEMORY_SUMMARY")
    # Local-only Object/SQL counters are zero placeholders in AOSP; never export or infer them.
    return Summary(int(t[2]),int(total[1]),int(total[2]))

class Trace:
    """Only for same-run verified API30 APK; three during playback and optional same-PID Home."""
    def __init__(self,first,home_window):
        if (type(first) is not State or not pid_ok(first.pid) or not token(first.window)
                or not (type(first.record) is str and RECORD.fullmatch(first.record)) or first.name!=SESSION or first.presentation!="PLAYING"
                or first.service_released is not False or not positive(first.guest)
                or not token(home_window) or first.window==home_window):
            raise Rejected("N04_MEMORY_OWNER")
        self.start=first
        self.home=home_window
        self.rows={}
        self.play_keys=tuple(k for k,_,_ in SLOTS)
        self.official_release_tick=None
    def ready(self,now):
        if not positive(now) or self.official_release_tick is not None or len(self.rows)>=len(SLOTS):
            return None
        name,lo,hi=SLOTS[len(self.rows)]
        return name if lo<=now-self.start.guest<=hi else None
    def add_play(self,pre,post,raw):
        if type(pre) is not State or type(post) is not State or not (k:=self.ready(pre.guest)):
            raise Rejected("N04_MEMORY_ORDER")
        owner=(self.start.pid,self.start.window,self.start.record,SESSION,"PLAYING",False)
        if any((x.pid,x.window,x.record,x.name,x.presentation,x.service_released)!=owner or x.service_released is not False
               for x in (pre,post)):
            raise Rejected("N04_MEMORY_OWNER")
        s=parse(30,self.start.pid,raw,before=pre.guest,after=post.guest)
        if post.guest-self.start.guest>SLOTS[len(self.rows)][2]+1000:raise Rejected("N04_MEMORY_ORDER")
        self.rows[k]=s
    def released(self,after_normal_back):
        # Provided only after the unmodified N04 release guard has seen two complete no-session/no-service readings.
        if (tuple(self.rows)!=self.play_keys or not positive(after_normal_back) or
                self.official_release_tick is not None or not 238_000<=after_normal_back-self.start.guest<=270_000):
            raise Rejected("N04_MEMORY_ORDER")
        self.official_release_tick=after_normal_back
    def add_home(self,pre,post,raw):
        owner=(self.start.pid,self.home,"","","HOME",True)
        t=self.official_release_tick
        if t is None or "home_release" in self.rows or not all(type(x) is State and
                (x.pid,x.window,x.record,x.name,x.presentation,x.service_released)==owner and x.service_released is True
                and positive(x.guest) and t<=x.guest<=t+4000 for x in (pre,post)):
            raise Rejected("N04_MEMORY_OWNER")
        self.rows["home_release"]=parse(30,self.start.pid,raw,before=pre.guest,after=post.guest)
    def export(self):
        keys=tuple(self.rows)
        if self.official_release_tick is None or keys not in (self.play_keys,self.play_keys+("home_release",)):
            return None
        return {k:(v.pss_kb,v.rss_kb) for k,v in self.rows.items()}

def bounded_log(value):
    """Optional synthetic-only stdout two-number summaries; no dump, clock or PID."""
    expected=tuple(v[0] for v in SLOTS)
    if type(value) is not dict or tuple(value) not in (expected,expected+("home_release",)):
        return "N04_OWNED_MEMORY_NOT_WITNESSED"
    cells=[]
    for key,pair in value.items():
        if type(pair) is not tuple or len(pair)!=2 or any(type(n) is not int or not 1<=n<=99_999_999 for n in pair):
            return "N04_OWNED_MEMORY_NOT_WITNESSED"
        cells.append(f"{key}:{pair[0]}/{pair[1]}")
    return "N04_OWNED_MEMORY_KB "+" ".join(cells)
