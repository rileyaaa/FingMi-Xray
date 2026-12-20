"""Test-only finite receipts for disposable Android L06; no I/O or guest mutations.

The future runner must use the exact stock APK and public GUI for all
samples. This module deliberately cannot establish Android identity by itself.
"""
from dataclasses import dataclass
import math

ATLAS=(("Atlas One Current","Atlas One Next"),("Atlas Two Current","Atlas Two Next"))
PAGE=("/clip0.mp4","/clip1.mp4")
XML="/atlas-guide.xml"
# A's current guide may already be visible before its prior-day request
# stalls; waiting on A's only guide body while requiring A's rows is circular.
PROGRAMME=("/day/atlas-593-one/previous","/day/atlas-593-two/today")
MAX_ACTIVE=510


def clock(*ticks):
    return all(type(t) in (int,float) and math.isfinite(t) and t>=0 for t in ticks)


@dataclass(frozen=True)
class Read:
    at:float
    pid:int
    window:str
    station:int
    pos:int
    active:bool
    rows:tuple


def visible(pair,station,cut,deadline):
    # Two different observations of the same owned full-screen guide. Root
    # and exact UI-row structure are verified by the Android witness upstream.
    if type(pair) is not tuple or len(pair)!=2 or any(type(read) is not Read for read in pair):
        return False
    a,b=pair
    return (clock(a.at,b.at,cut,deadline) and cut<a.at<b.at<deadline and .16<=b.at-a.at<=4
            and a.pid==b.pid and type(a.pid) is int and a.pid>0 and a.window==b.window and a.window!=""
            and type(a.station) is int and type(b.station) is int and a.station==b.station==station
            and a.active is True and b.active is True and a.rows==b.rows==ATLAS[station]
            and type(a.pos) is int and type(b.pos) is int and 0<=a.pos<b.pos
            and 200<=b.pos-a.pos<=int(1000*(b.at-a.at))+1100)


@dataclass(frozen=True)
class Transfer:
    path:str
    start:float
    end:float
    outcome:str  # COMPLETE (exact HEAD/partial disallowed), DISCONNECTED, FAILED


def ordered(tr):
    return clock(tr.start,tr.end) and tr.start<=tr.end


def in_range(start,end,cut,deadline):
    return clock(start,end,cut,deadline) and cut<start<=end<deadline


def one_fresh(events,path,cut,deadline,outcome="COMPLETE"):
    rows=tuple(v for v in events if v.path==path and v.outcome==outcome and
               in_range(v.start,v.end,cut,deadline))
    return rows[0] if len(rows)==1 else None


@dataclass(frozen=True)
class WholeBody:
    # All spans are only recorded after the instrumented local HTTP writer
    # returned successfully for this request on the same fixed fixture.
    path:str
    started:float
    finished:float
    first:int
    after:int
    total:int


def complete_cold_body(spans,path,after,before,expected):
    if not (type(spans) is tuple and len(spans)<=128 and clock(after,before) and after<before
            and type(expected) is int and 0<expected<=6*1024*1024):
        return False
    values=tuple(x for x in spans if isinstance(x,WholeBody) and x.path==path)
    chunks=[]
    for x in values:
        if not clock(x.started,x.finished) or x.started>x.finished or type(x.first) is not int or type(x.after) is not int or type(x.total) is not int:
            return False
        if x.total!=expected or not 0<=x.first<x.after<=expected:return False
        if after<x.started<=x.finished<before:chunks.append((x.first,x.after))
    if not 1<=len(chunks)<=64:return False
    delivered=0
    for low,high in sorted(chunks):
        if low>delivered:return False
        delivered=max(delivered,high)
    return delivered==expected


def cold_reason(*,warm,cold,warm_start,quit_at,relaunch_at,normal_exit_at,xml_gets,receipt,deadline,
                spans=None,media_size=None):
    """A single finite reason, never a path, raw event list, PID or timestamp."""
    if not (clock(warm_start,quit_at,relaunch_at,normal_exit_at,deadline) and
            warm_start<quit_at<relaunch_at<normal_exit_at<deadline and deadline-warm_start<=MAX_ACTIVE):
        return "GUIDE_CACHE_OWNED_CLOCK_ORDER"
    if not visible(warm,0,warm_start,quit_at):return "GUIDE_CACHE_WARM_POSITION_PAIR"
    if not visible(cold,0,relaunch_at,normal_exit_at):return "GUIDE_CACHE_COLD_POSITION_PAIR"
    if warm[0].pid==cold[0].pid:return "GUIDE_CACHE_NEW_PID_MISSING"
    if any(t.path==XML and t.start>=relaunch_at for t in xml_gets):
        # A failed or partial request is still a fetch attempt. A HEAD is
        # also treated as an attempt by the fixture; no alternate counting.
        return "GUIDE_CACHE_COLD_XML_REQUEST_ATTEMPT"
    if (len(xml_gets)!=1 or xml_gets[0].path!=XML or xml_gets[0].outcome!="COMPLETE" or
            not in_range(xml_gets[0].start,xml_gets[0].end,warm_start,warm[0].at)):
        return "GUIDE_CACHE_WARM_XML_LEDGER_AMBIGUOUS"
    if spans is None:
        complete=one_fresh(receipt,PAGE[0],relaunch_at,cold[0].at) is not None
    else:
        complete=complete_cold_body(spans,PAGE[0],relaunch_at,cold[0].at,media_size)
    if not complete:return "GUIDE_CACHE_COLD_MEDIA_COVERAGE_MISSING"
    return "COLD_GUIDE_VISIBLE_WITH_NO_XML_GET"


def cold_cache(**observed):
    result=cold_reason(**observed)
    return result if result=="COLD_GUIDE_VISIBLE_WITH_NO_XML_GET" else None


LATE_RESULTS=("OLD_BODY_FINISHED_B_RETAINED","OLD_CONNECTION_CLOSED_B_RETAINED")


MAX_COMPLETE_B_BODIES=4


def late_media_state(spans,cut,before,expected):
    """Prove the fixed object, not a particular number of requests for it."""
    if (type(spans) is not tuple or len(spans)>128 or not clock(cut,before) or cut>=before
            or type(expected) is not int or not 0<expected<=6*1024*1024):return "AMBIGUOUS"
    rows=tuple(x for x in spans if type(x) is WholeBody and x.path==PAGE[1])
    if not rows:return "NO_COMPLETED_B_SPAN"
    if not any(in_range(x.started,x.finished,cut,before) for x in rows):return "NO_FRESH_B_SPAN"
    if not complete_cold_body(spans,PAGE[1],cut,before,expected):return "INCOMPLETE_B_COVERAGE"
    whole=sum(x.first==0 and x.after==expected and in_range(x.started,x.finished,cut,before) for x in rows)
    if whole>MAX_COMPLETE_B_BODIES:
        return "EXCESS_REPEATED_B_FULL_BODIES"
    # The isolated fixture serves the same immutable bytes for this one path.
    # Count the repeated transfer separately, never as another playback or EPG proof.
    return "REPEATED_IDENTICAL_B_FULL_BODIES" if whole>1 else "COMPLETE"


def late_media_coverage(spans,cut,before,expected):
    """A complete fixed B clip may arrive in ordinary HTTP range requests."""
    return late_media_state(spans,cut,before,expected) in ("COMPLETE","REPEATED_IDENTICAL_B_FULL_BODIES")


def late_reason(*,old_station_visible,b_before,b_after,switch_at,unblock_at,guide,media,deadline,
                spans=None,media_size=None):
    """A finite late-guide decision, without exposing times, UI or bodies."""
    if not (clock(switch_at,unblock_at,deadline) and switch_at<unblock_at<deadline and deadline-switch_at<=MAX_ACTIVE):
        return "GUIDE_LATE_LEDGER_CLOCK_ORDER"
    if not visible(old_station_visible,0,max(0,switch_at-60),switch_at):
        return "GUIDE_LATE_LEDGER_OLD_POSITION"
    if not visible(b_before,1,switch_at,unblock_at):
        return "GUIDE_LATE_LEDGER_B_BEFORE_POSITION"
    if not visible(b_after,1,unblock_at,deadline):
        return "GUIDE_LATE_LEDGER_B_AFTER_POSITION"
    if not (old_station_visible[0].pid==b_before[0].pid==b_after[0].pid and
            old_station_visible[0].window==b_before[0].window==b_after[0].window):
        return "GUIDE_LATE_LEDGER_OWNER_CHANGED"
    if not 0<b_after[0].pos-b_before[-1].pos<=int(1000*(b_after[0].at-b_before[-1].at))+1100:
        return "GUIDE_LATE_LEDGER_CROSS_SAMPLE_POSITION"
    complete=(one_fresh(media,PAGE[1],switch_at,b_before[0].at) is not None if spans is None else
              late_media_coverage(spans,switch_at,b_before[0].at,media_size))
    if not complete:return "GUIDE_LATE_B_MEDIA_COVERAGE_MISSING"
    fresh=one_fresh(guide,PROGRAMME[1],switch_at,b_before[0].at)
    if not fresh:return "GUIDE_LATE_LEDGER_B_PROGRAMME_FRESHNESS"
    before=tuple(t for t in guide if t.path==PROGRAMME[0] and ordered(t) and
                 t.start<switch_at and unblock_at<=t.end<b_after[0].at and
                 t.outcome in ("COMPLETE","DISCONNECTED"))
    if len(before)!=1:return "GUIDE_LATE_LEDGER_OLD_RESPONSE_CARDINALITY"
    if any(t.path==PROGRAMME[1] and t is not fresh for t in guide):
        # A B refresh may make the B rows correct again. It cannot prove that
        # the old A response left them intact, even if the refresh failed.
        return "GUIDE_LATE_LEDGER_B_PROGRAMME_REFETCHED"
    return LATE_RESULTS[0] if before[0].outcome=="COMPLETE" else LATE_RESULTS[1]


def late_switch(**observed):
    result=late_reason(**observed)
    return result if result in LATE_RESULTS else None
