"""N04 bounded ordinary playback resource follow-up. No process introspection beyond meminfo.

The present module is a local candidate. Only the established attested case
may supply an owned disposable package and normal player/release witnesses.
Never print process IDs, app dumps, raw samples, paths, or unbounded output.
"""
from dataclasses import dataclass, field
import re
from statistics import median

PKG = "com.fongmi.android.tv"
M = 1024
MAX_MEM = 12*1024*M
MAX_TEXT = 30000
HEADER = re.compile(r"(?m)^\*\* MEMINFO in pid ([1-9][0-9]{0,9}) \[([^\]\r\n]+)\] \*\*[ \t]*$")
TOTAL = re.compile(r"^\s*TOTAL PSS:\s*(\d{1,8})\s+TOTAL RSS:\s*(\d{1,8})\s+TOTAL SWAP (PSS|\(KB\)):\s*(\d{1,8})\s*$")
NATIVE = re.compile(r"^\s*Native Heap:\s*(\d{1,8})\s+(\d{1,8})\s*$")
EMPTY = "N04_RESOURCE_WITNESS_INCOMPLETE"
NOISE = "N04_SETTLED_HOSTED_TREND_NOT_DISTINGUISHABLE"
BAND = "N04_BOUNDED_HOSTED_SAMPLE_NO_UPWARD_TREND"
GROW = "N04_PERSISTENT_HOSTED_UPWARD_TREND"


@dataclass(frozen=True)
class Summary:
    pss: int
    rss: int
    swap_kind: str
    swap: int
    native_pss: int


def extract(raw,pid):
    if (type(raw) is not str or not 128<=len(raw)<=MAX_TEXT or "\0" in raw or
            type(pid) is not str or re.fullmatch("[1-9][0-9]{0,9}",pid) is None):
        return None
    found=list(HEADER.finditer(raw))
    if len(found)!=1 or found[0].groups()!=(pid,PKG):
        return None
    lines=raw[found[0].end():].splitlines()
    if sum(x.strip()=="App Summary" for x in lines)!=1:
        return None
    summary=lines[1+next(i for i,x in enumerate(lines) if x.strip()=="App Summary"):]
    got=[(i,m) for i,x in enumerate(summary) if (m:=TOTAL.fullmatch(x))]
    nat=[(i,m) for i,x in enumerate(summary) if (m:=NATIVE.fullmatch(x))]
    if len(got)!=1 or len(nat)!=1 or not 0<=nat[0][0]<got[0][0]:
        return None
    pss,rss,kind,swap=got[0][1].groups()
    allocate,rs=nat[0][1].groups()
    p,rr,sw,n,nr=map(int,(pss,rss,swap,allocate,rs))
    if not (0<p<=MAX_MEM and 0<rr<=MAX_MEM and 0<=n<=p and 0<=nr<=rr and 0<=sw<=MAX_MEM):
        return None
    return Summary(p,rr,kind,sw,n)


def bounded_summary(m):
    return (type(m) is Summary and all(type(v) is int for v in (m.pss,m.rss,m.swap,m.native_pss)) and
            m.swap_kind in ("PSS","(KB)") and 0<m.pss<=MAX_MEM and 0<m.rss<=MAX_MEM and
            0<=m.swap<=MAX_MEM and 0<=m.native_pss<=m.pss)


@dataclass(frozen=True)
class Owner:
    pid: str
    home_window: str
    abi: str="arm64-v8a"
    api: int=30


@dataclass(frozen=True)
class Point:
    owner: Owner
    uptime_ms: int
    mem: Summary
    home: bool
    no_player: bool


@dataclass(frozen=True)
class Release:
    generation: int
    owner: Owner
    playing_verified: bool
    new_body_verified: bool
    ordinary_back: bool
    no_player: bool
    minimum_dwell_ms: int
    released_ms: int


@dataclass
class Order:
    owner: Owner
    warmup_ms: int
    previous: int=0
    current: int=0
    failure: bool=False
    buckets: list=field(default_factory=lambda:[[] for _ in range(5)])

    def __post_init__(self):
        self.previous=self.warmup_ms
        if (self.owner.api!=30 or self.owner.abi!="arm64-v8a" or
            re.fullmatch("[1-9][0-9]{0,9}",self.owner.pid) is None or
            re.fullmatch("[0-9A-Fa-f]{1,16}",self.owner.home_window) is None or
            type(self.warmup_ms) is not int or self.warmup_ms<1):
            self.failure=True

    def point(self,p):
        if (self.failure or type(p) is not Point or p.owner!=self.owner or p.home is not True or
            p.no_player is not True or not bounded_summary(p.mem) or type(p.uptime_ms) is not int):
            self.failure=True;return False
        t=self.buckets[self.current]
        if not (not t or 300<=p.uptime_ms-t[-1].uptime_ms<=9000):
            self.failure=True;return False
        # All readings occur after the normal Back/release and a short quiet
        # window; don't turn streaming-time allocation into retained memory.
        if not (1200<=p.uptime_ms-self.previous<=16000 and len(t)<3):
            self.failure=True;return False
        t.append(p)
        return True

    def cycle(self,r):
        if (self.failure or type(r) is not Release or r.owner!=self.owner or
            self.current>=4 or self.current+1!=r.generation or len(self.buckets[self.current])!=3 or
            not all(b is True for b in (r.playing_verified,r.new_body_verified,r.ordinary_back,r.no_player)) or
            type(r.minimum_dwell_ms) is not int or not 18000<=r.minimum_dwell_ms<=65000 or
            type(r.released_ms) is not int or
            not (r.minimum_dwell_ms<=r.released_ms-self.buckets[self.current][-1].uptime_ms<=105000)):
            self.failure=True;return False
        self.current+=1
        self.previous=r.released_ms
        return True

    def classify(self):
        if self.failure or self.current!=4 or any(len(row)!=3 for row in self.buckets):
            return EMPTY
        rows=[[p.mem for p in row] for row in self.buckets]
        if len({p.swap_kind for row in rows for p in row})!=1:
            return NOISE
        swaps=[p.swap for row in rows for p in row]
        if max(swaps)-min(swaps)>8*M:
            return NOISE
        # Unknown sustained growth isn't a leak. Treat more than 8 MiB
        # within any settled triplet, or a dominant swing, as inconclusive.
        ps=[[p.pss for p in row] for row in rows]
        rss=[[p.rss for p in row] for row in rows]
        noise=max(max(x)-min(x) for x in ps)
        rnoise=max(max(x)-min(x) for x in rss)
        if noise>8*M or rnoise>16*M:
            return NOISE
        means=[int(median(x)) for x in ps]
        rssmid=[int(median(x)) for x in rss]
        deltas=[b-a for a,b in zip(means,means[1:])]
        d=means[-1]-means[0]
        rd=rssmid[-1]-rssmid[0]
        if (all(x>=max(2*M,noise) for x in deltas) and d>=max(24*M,3*noise) and
            rd>=max(16*M,rnoise)):
            return GROW
        if max(means)-min(means)<=max(12*M,3*noise) and max(rssmid)-min(rssmid)<=max(22*M,3*rnoise):
            return BAND
        return NOISE
