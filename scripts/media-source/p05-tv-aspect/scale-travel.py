"""TV aspect mode evidence join; not an Android producer or input sender."""
from dataclasses import dataclass
from typing import NamedTuple

LABELS=("Original","Fill","Zoom")
PER_PHASE=8000
MEDIA_END=144000
EDGE_MARGIN=420
OWNER_READ_LIMIT=1600
WAIT_FOR_PUBLISH=7200

@dataclass(frozen=True)
class Anchor:
    pid: int
    uid: int
    wms: str
    root: int
    session: str
    title: str
    engine: str

class Sample(NamedTuple):
    owner: Anchor
    media: int
    published: int
    observed: int
    speed: float
    playing: bool

class Picture(NamedTuple):
    owner: Anchor
    begin: int
    end: int
    mode: str
    phase: int

class Press(NamedTuple):
    owner: Anchor
    ack: int
    before: str
    after: str
    stable: bool
    count: int


def after_press(expected, owner, press, pictures, evidence, *, deadline):
    first,second=pictures
    a,b,c=evidence
    if expected not in LABELS or owner.engine!="EXO":
        return False
    base=LABELS.index(expected)
    if base:
        if (press is None or owner!=press.owner or not press.stable or press.count!=1
            or (press.before,press.after)!=(LABELS[base-1],expected)):
            return False
    elif press is not None and (press.owner!=owner or not press.stable or press.count!=1
                                or (press.before,press.after)!=("Zoom","Original")):
        return False
    if any(x.owner!=owner for x in pictures) or any(x.owner!=owner for x in evidence):
        return False
    if any(x.mode!=expected or x.phase not in (0,1) or not 0<=x.end-x.begin<=900 for x in pictures):
        return False
    if first.phase==second.phase:
        return False
    # Raw output is joined to independent Android uptime + published positions.
    # A delayed or stale MediaSession position cannot certify an image phase.
    if not 0<a.observed<=first.begin<first.end<=b.observed<=second.begin<second.end<=c.observed<=deadline:
        return False
    if press is not None and not a.observed>=press.ack:
        return False
    if not 0<first.begin-a.observed<=OWNER_READ_LIMIT or not 0<second.begin-b.observed<=OWNER_READ_LIMIT:
        return False
    if not (a.published<b.published<c.published and c.observed-a.observed<=WAIT_FOR_PUBLISH):
        return False
    if any(not x.playing or x.speed!=1 or not 0<=x.observed-x.published<=1100 or not 0<=x.media<MEDIA_END
           for x in evidence):
        return False
    for old,new in ((a,b),(b,c)):
        if not 0<new.media-old.media<=abs(new.published-old.published)+260:
            return False
        if abs((new.media-old.media)-(new.published-old.published))>260:
            return False
    for x,o in ((first,a),(second,b)):
        lo=o.media+(x.begin-o.published)
        hi=o.media+(x.end-o.published)
        if not (0<lo<=hi<MEDIA_END and lo//PER_PHASE==hi//PER_PHASE and (lo//PER_PHASE)%2==x.phase
                and EDGE_MARGIN<=lo%PER_PHASE and hi%PER_PHASE<=PER_PHASE-EDGE_MARGIN):
            return False
    return True


def continued(last, first, press):
    if (press is None or not last.observed<press.ack<=first.observed
            or last.published>first.published or first.owner!=last.owner):
        return False
    # An unchanged official position publication can straddle the ordinary
    # aspect key. It is not another distinct position observation. Each mode
    # still independently requires three monotonically advancing publications.
    elapsed=first.published-last.published
    movement=first.media-last.media
    return movement==0 if elapsed==0 else movement>0 and abs(movement-elapsed)<=260


def complete(owner, journey, *, deadline):
    if len(journey)!=4 or tuple(x[0] for x in journey)!=("Original","Fill","Zoom","Original"):
        return False
    for i,(mode,press,pictures,clock) in enumerate(journey):
        if not after_press(mode,owner,press,pictures,clock,deadline=deadline):
            return False
        if i==0 and press is not None:
            return False
        if i and not continued(journey[i-1][3][-1],clock[0],press):
            return False
    return True
