"""Private stock dual-subtitle proof adapter. Parses only an explicit, finite synthetic test receipt."""
from dataclasses import dataclass
import math
import re

START_CUE_MS, STOP_CUE_MS = 18_000, 140_000
MAX_RUN_MS, MAX_SHUTTER_MS, MIN_PAIR_GAP, MAX_PAIR_GAP = 4_600, 900, 280, 3_450
MODES = {"DEFAULT": "LOWER_ONLY", "SELECT": "BOTH", "OFF": "LOWER_ONLY"}
WIRE = re.compile(r"DUAL_SYNTHETIC_PAIR;(BOTH|LOWER_ONLY);([1-9][0-9]{0,12}),([1-9][0-9]{0,12}),([1-9][0-9]{0,12}),([1-9][0-9]{0,12})")

@dataclass(frozen=True)
class Pair:
    kind: str
    start: int
    first_end: int
    second_start: int
    end: int

@dataclass(frozen=True)
class Sample:
    lower: int
    upper: int
    host: float
    media: object

def parse(result,mode):
    if type(mode) is not str or mode not in MODES:
        return None
    stdout = getattr(result, "stdout", None)
    if getattr(result, "returncode", None) != 0 or type(stdout) is not str or not stdout.isascii() or len(stdout) > 256:
        return None
    rows = stdout.splitlines()
    if len(rows) != 4 or rows[1:] != [
        "INSTRUMENTATION_STATUS_CODE: 1",
        "INSTRUMENTATION_RESULT: signal=WITNESSED",
        "INSTRUMENTATION_CODE: -1",
    ]:
        return None
    prefix = "INSTRUMENTATION_STATUS: probe="
    if not rows[0].startswith(prefix):
        return None
    hit = WIRE.fullmatch(rows[0][len(prefix):])
    if hit is None or hit[1] != MODES[mode]:
        return None
    a,b,c,d = map(int, hit.groups()[1:])
    if not (0 <= b-a <= MAX_SHUTTER_MS and MIN_PAIR_GAP <= c-b <= MAX_PAIR_GAP and
            0 <= d-c <= MAX_SHUTTER_MS and 0 < d-a < MAX_RUN_MS):
        return None
    return Pair(hit[1],a,b,c,d)

def in_phase(before, after, start, edge):
    if not 0 <= edge-start <= 3300:
        return False
    if not (0 <= start-before.updated <= 4000 and before.updated <= after.updated <= edge+10 and
            abs(after.position-before.position-(after.updated-before.updated)) <= 750):
        return False
    low = before.position + start-before.updated-750
    high = before.position + edge+10-before.updated+750
    return START_CUE_MS <= low <= high <= STOP_CUE_MS

OWNER_REASONS=frozenset({"OWNER_ENTRY_MISSING","OWNER_ENTRY_CHANGED","OWNER_ENTRY_GEOMETRY",
                         "OWNER_BEFORE_SHUTTER","OWNER_AFTER_SHUTTER"})
OPTICAL=frozenset({"OWNERSHIP","CLOCK","CAPTURE","GLYPH"})|OWNER_REASONS
REASONS=frozenset({"OPTICAL_OWNER","OPTICAL_CLOCK","OPTICAL_CAPTURE","OPTICAL_GLYPH","OPTICAL_WIRE",
                   "CLOCK_SHAPE","CLOCK_OWNER","CLOCK_ORDER","CLOCK_BRACKET","CLOCK_CUE_WINDOW","CLOCK_PUBLICATION"})|frozenset("OPTICAL_"+r for r in OWNER_REASONS)

def optical_reluctance(result):
    raw=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)!=0 or type(raw) is not str or not raw.isascii() or len(raw)>256:
        return "OPTICAL_WIRE"
    for reason in OPTICAL:
        if raw.splitlines()==["INSTRUMENTATION_STATUS: probe=P08_DUAL_OPTICAL_"+reason+"_UNWITNESSED",
                              "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=NO_MATCH",
                              "INSTRUMENTATION_CODE: 0"]:
            return "OPTICAL_OWNER" if reason=="OWNERSHIP" else "OPTICAL_"+reason
    return "OPTICAL_WIRE"

def correlation_reason(mode, pair, series, *, codec, base, pid, uid, cutoff_ms):
    if (type(mode) is not str or mode not in MODES or type(pair) is not Pair or MODES[mode] != pair.kind or
        type(series) is not tuple or not 4 <= len(series) <= 24 or
        type(pid) is not int or pid <= 0 or type(uid) is not int or not 10000 <= uid <= 19999 or
        type(cutoff_ms) is not int or not 0 < pair.start <= pair.first_end < pair.second_start <= pair.end < cutoff_ms or
        not (pair.first_end-pair.start <= MAX_SHUTTER_MS and MIN_PAIR_GAP <= pair.second_start-pair.first_end <= MAX_PAIR_GAP
             and pair.end-pair.second_start <= MAX_SHUTTER_MS and pair.end-pair.start < MAX_RUN_MS)):
        return "CLOCK_SHAPE"
    if not codec["scope"](base,pid) or base.owner != (pid,uid,0):
        return "CLOCK_OWNER"
    for x in series:
        if (type(x) is not Sample or type(x.host) is not float or not math.isfinite(x.host) or x.host < 0 or
            type(x.lower) is not int or type(x.upper) is not int or
            not 0 <= x.lower <= x.upper < cutoff_ms or x.upper-x.lower > 1200 or
            not codec["scope"](x.media,pid) or x.media.owner != (pid,uid,0) or not codec["same"](base,x.media)):
            return "CLOCK_OWNER"
    if any(a.upper>b.lower or a.host>=b.host or a.media.updated>b.media.updated or a.media.position>b.media.position
           for a,b in zip(series,series[1:])):
        return "CLOCK_ORDER"
    ranks=[]
    for a,b in ((pair.start,pair.first_end),(pair.second_start,pair.end)):
        left=next((x for x in reversed(series) if x.upper<=a),None)
        right=next((x for x in series if x.lower>=b),None)
        if left is None or right is None or not (0<=a-left.upper<=1600 and 0<=right.lower-b<=1600):
            return "CLOCK_BRACKET"
        if not in_phase(left.media,right.media,a,right.upper):
            return "CLOCK_CUE_WINDOW"
        ranks.append((left,right))
    early,late=ranks[0][1],ranks[1][1]
    return None if codec["distinct_clock"](early.media,late.media,late.host-early.host,max_elapsed=5.) else "CLOCK_PUBLICATION"

def correlate(mode, pair, series, **kw):
    return correlation_reason(mode,pair,series,**kw) is None

def proof_reason(mode,result,series,**kw):
    parsed=parse(result,mode)
    return optical_reluctance(result) if parsed is None else correlation_reason(mode,parsed,series,**kw)
