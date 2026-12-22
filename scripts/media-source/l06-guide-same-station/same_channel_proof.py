"""Finite ordinary same-channel guide evidence, independent of transport-close behavior."""
from dataclasses import dataclass
from math import isfinite

ROUTES = ("A_MEDIA", "A_GUIDE", "B_MEDIA", "B_GUIDE")
OUTCOMES = ("COMPLETE", "DISCONNECTED")
STATIONS = ("A", "B")
PROGRAMMES = {"A": ("ATLAS_ONE_CURRENT", "ATLAS_ONE_NEXT"),
              "B": ("ATLAS_TWO_CURRENT", "ATLAS_TWO_NEXT")}
MAX_TRANSFERS = 24

@dataclass(frozen=True)
class Transfer:
    route: str
    ordinal: int
    started: float
    ended: float
    outcome: str
    sent: int
    expected: int

@dataclass(frozen=True)
class Player:
    pid: int
    window: str
    record: str
    station: str
    at: float
    published_ms: int
    position_ms: int
    active: bool

@dataclass(frozen=True)
class Rows:
    pid: int
    window: str
    station: str
    at: float
    titles: tuple[str, str]

@dataclass(frozen=True)
class Exit:
    pid: int
    at: float
    home: bool
    session_absent: bool
    service_absent: bool

def proof(*, transfers, initial, switched_at, b, b_rows, returned_at, a, a_rows, old_released_at, a_after, a_rows_after, back_at, exited):
    """Only proves ordinary stock A->B->A behavior; never infers old decode."""
    if (type(transfers) is not tuple or not 6<=len(transfers)<=MAX_TRANSFERS or
        type(initial) is not Player or type(b_rows) is not Rows or
        type(a_rows) is not Rows or type(a_rows_after) is not Rows or
        any(type(p) is not tuple or len(p)!=2 or any(type(q) is not Player for q in p)
            for p in (b,a,a_after)) or
        type(exited) is not tuple or len(exited)!=2 or any(type(q) is not Exit for q in exited)):
        return "L06_SAME_CHANNEL_SHAPE_UNWITNESSED"
    def bounded(x):
        return type(x) is float and isfinite(x) and x>=0
    if not all(bounded(t) for t in (initial.at,switched_at,b[0].at,b[1].at,b_rows.at,returned_at,
        a[0].at,a[1].at,a_rows.at,old_released_at,a_after[0].at,a_after[1].at,a_rows_after.at,back_at,exited[0].at,exited[1].at)):
        return "L06_SAME_CHANNEL_TIME_UNWITNESSED"
    if not (initial.at < switched_at < b[0].at < b[1].at <= b_rows.at < returned_at <
            a[0].at < a[1].at <= a_rows.at < old_released_at < a_after[0].at < a_after[1].at <=
            a_rows_after.at < back_at < exited[0].at < exited[1].at and exited[1].at-initial.at<=240.):
        return "L06_SAME_CHANNEL_TIME_UNWITNESSED"
    pid,win=initial.pid,initial.window
    if type(pid) is not int or pid<=0 or type(win) is not str or not win or len(win)>150:
        return "L06_SAME_CHANNEL_OWNER_UNWITNESSED"
    def player(x,station):
        return (x.pid==pid and x.window==win and type(x.record) is str and 1<=len(x.record)<=150
                and x.station==station and x.active is True and type(x.published_ms) is int
                and x.published_ms>=0 and type(x.position_ms) is int and x.position_ms>=0)
    def advancing(pair,station):
        p,q=pair
        return (all(player(x,station) for x in pair) and p.record==q.record
            and 0.35<=q.at-p.at<=8. and q.published_ms>p.published_ms and
            160<=q.position_ms-p.position_ms<=(q.at-p.at)*1000+900)
    if not (player(initial,"A") and advancing(b,"B") and advancing(a,"A") and advancing(a_after,"A")
            and a[1].record==a_after[0].record and a_after[0].published_ms>a[1].published_ms
            and a_after[0].position_ms>=a[1].position_ms):
        return "L06_SAME_CHANNEL_PLAYER_UNWITNESSED"
    for r,station in ((b_rows,"B"),(a_rows,"A"),(a_rows_after,"A")):
        if (r.pid,r.window,r.station,r.titles)!=(pid,win,station,PROGRAMMES[station]):
            return "L06_SAME_CHANNEL_PROGRAMME_UNWITNESSED"
    def transport(t):
        return (type(t) is Transfer and t.route in ROUTES and type(t.ordinal) is int and
            t.ordinal in (1,2) and bounded(t.started) and bounded(t.ended) and t.started<t.ended
            and t.outcome in OUTCOMES and type(t.sent) is int and type(t.expected) is int
            and 0<=t.sent<=t.expected<=8_000_000 and t.expected>0
            and (t.outcome=="COMPLETE")== (t.sent==t.expected))
    if not all(transport(t) for t in transfers):
        return "L06_SAME_CHANNEL_TRANSPORT_UNWITNESSED"
    traces={(t.route,t.ordinal):t for t in transfers}
    if len(traces)!=len(transfers) or set(traces)!={("A_MEDIA",1),("A_MEDIA",2),("B_MEDIA",1),
        ("A_GUIDE",1),("A_GUIDE",2),("B_GUIDE",1)}:
        return "L06_SAME_CHANNEL_TRANSPORT_UNWITNESSED"
    def completed(route,n,after,before):
        t=traces[route,n]
        return t.outcome=="COMPLETE" and after<=t.started<t.ended<=before
    if not (completed("A_MEDIA",1,0.,initial.at) and completed("B_MEDIA",1,switched_at,b[0].at)
            and completed("B_GUIDE",1,switched_at,b_rows.at)
            and completed("A_MEDIA",2,returned_at,a[0].at) and completed("A_GUIDE",2,returned_at,a_rows.at)):
        return "L06_SAME_CHANNEL_TRANSPORT_UNWITNESSED"
    old=traces["A_GUIDE",1]
    if not old.started<switched_at<a_rows.at<old_released_at<=old.ended<a_rows_after.at:
        return "L06_SAME_CHANNEL_OLD_ORDER_UNWITNESSED"
    if not (all(e.pid==pid and e.home is True and e.session_absent is True and e.service_absent is True for e in exited)
            and 0.30<=exited[1].at-exited[0].at<=7.):
        return "L06_SAME_CHANNEL_EXIT_UNWITNESSED"
    return "L06_SAME_CHANNEL_OLD_SENT" if old.outcome=="COMPLETE" else "L06_SAME_CHANNEL_OLD_DISCONNECTED"
