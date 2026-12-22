"""Private host join for ONE normal aspect observation; no ADB or output renderer."""
from hashlib import sha1
from itertools import product
from pathlib import Path
import runpy

HERE=Path(__file__).parent
PIN={"scale-travel.py":"ffb92fc499dd9239a3d9cee4dda4d9593e0bf174",
     "scale-wire-host.py":"7ae6a923472aba6f58ce3174a6e292e38b425d7f"}
REF=HERE.parent/"p05-tv-aspect"
for path,blob in PIN.items():
    raw=(REF/path).read_bytes()
    if sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()!=blob:
        raise ValueError("P05_ASPECT_TIME_REFERENCE_CHANGED")
W=runpy.run_path(str(REF/"scale-wire-host.py"))
J=W["J"]
Owner=W["OWNER"]
Poll=W["Poll"]
Picture=W["Picture"]
PRESS=W["Press"]
MODES=J["LABELS"]

def join(owner, mode, images, polls, *, after, cut):
    """Inputs are private owned evidence in integer Android uptime milliseconds."""
    bad="P05_ASPECT_CLOCK_UNWITNESSED"
    order="P05_ASPECT_SHUTTER_UNWITNESSED"
    pair="P05_ASPECT_TWO_PHASES_UNWITNESSED"
    if (type(owner) is not Owner or type(owner.uid) is not int or not 10000<=owner.uid<=19999
        or type(owner.pid) is not int or owner.pid<1 or owner.engine!="EXO"
        or any(type(x) is not str or not x for x in (owner.wms,owner.session,owner.title))
        or type(owner.root) is not int or owner.root<0
        or type(after) is not int or type(cut) is not int or not 0<=after<cut
        or type(mode) is not str or mode not in MODES or type(polls) is not tuple
        or not 4<=len(polls)<=276):
        return bad
    if (type(images) is not tuple or len(images)!=2 or
        any(type(x) is not Picture or x.owner!=owner or x.mode!=mode
            or type(x.begin) is not int or type(x.end) is not int or
            type(x.phase) is not int for x in images)):
        return order
    a,b=images
    if (not 0<after<=a.begin<a.end<b.begin<b.end<=cut
        or a.phase not in (0,1) or b.phase!=1-a.phase
        or not W["IMAGE_GAP_MS"]<=b.begin-a.end<=14500
        or a.end-a.begin>900 or b.end-b.begin>900):
        return order
    if (any(type(s) is not Poll or s.owner!=owner or s.playing is not True
        or type(s.speed) not in (int,float) or s.speed!=1 or type(s.media) is not int
        or type(s.published) is not int or type(s.observed) is not int
        or not 0<=s.media<J["MEDIA_END"] or not 0<s.published<=s.observed<=cut
        or s.observed-s.published>W["PAIR_EDGE_MS"] for s in polls)
        or any(x.observed>=y.observed or x.published>y.published
               or not W["_movement"](x,y,same_publication=True) for x,y in zip(polls,polls[1:]))):
        return bad
    fresh=[x for x in polls if x.observed-x.published<=W["PAIR_FRESH_MS"]]
    left=W["_surround"](a,fresh,after,cut)
    right=W["_surround"](b,fresh,a.end,cut)
    if any(p.observed<q.observed<r.observed<s.observed
           and s.observed-p.observed<=W["MODE_MAX_MS"] and W["_movement"](q,r,same_publication=True)
           for (p,q),(r,s) in product(left,right)):
        return "P05_ASPECT_MODE_AND_CLOCK_WITNESSED"
    return pair
