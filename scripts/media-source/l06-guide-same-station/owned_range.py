"""Use exact existing authored-body coverage without joining pre-key bytes to post-key bytes."""
import hashlib
import math
import runpy
from pathlib import Path

HERE=Path(__file__).resolve().parent
PIN="1c8fef3d92959516e73111ecf5e82a4be2edb0fc"

def old(path=None):
    p=HERE.parent/"l06-guide"/"guide-journey-evidence.py" if path is None else path
    if not isinstance(p,Path) or p.is_symlink():raise ValueError("L06_SAME_CHANNEL_EXACT_RANGE_MODULE")
    b=p.read_bytes()
    token=hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
    if token!=PIN:raise ValueError("L06_SAME_CHANNEL_EXACT_RANGE_MODULE")
    return runpy.run_path(str(p))

def aggregate(spans,*,engine,evidence,clips,seeds):
    """Three separate fixed bodies, summarized as per-epoch complete coverage.
    clips: ((exact A route, independently proven length), (exact B route, length)).
    seeds: (start, A media by, switch, B media by, return, new A media by).
    Never claim a single GET or a decoder success from this summary.
    """
    numeric=lambda k:type(k) is float and math.isfinite(k) and k>=0.
    if (type(spans) is not tuple or not 3<=len(spans)<=128 or type(seeds) is not tuple or len(seeds)!=6
        or not all(numeric(k) for k in seeds) or not all(a<b for a,b in zip(seeds,seeds[1:]))
        or seeds[-1]-seeds[0]>240. or type(clips) is not tuple or len(clips)!=2 or
        any(type(x) is not tuple or len(x)!=2 or type(x[0]) is not str or not x[0].startswith("/")
            or not 2<=len(x[0])<=100 or type(x[1]) is not int or not 1<=x[1]<=6*1024*1024 for x in clips)
        or clips[0][0]==clips[1][0]):return ()
    start,init,sw,b,ret,a=seeds
    known=dict(clips)
    if any(type(x) is not engine["WholeBody"] or x.path not in known or type(x.total) is not int
           or x.total!=known[x.path] or not numeric(x.started) or not numeric(x.finished)
           or not x.started<x.finished or type(x.first) is not int or type(x.after) is not int
           or not 0<=x.first<x.after<=x.total for x in spans):return ()
    result=[]
    for n,route,(path,total),lo,hi in ((1,"A_MEDIA",clips[0],start,init),
                                      (1,"B_MEDIA",clips[1],sw,b),(2,"A_MEDIA",clips[0],ret,a)):
        fresh=tuple(x for x in spans if x.path==path and lo<x.started<x.finished<hi)
        if not 1<=len(fresh)<=48 or not engine["complete_cold_body"](fresh,path,lo,hi,total):return ()
        if len({(x.started,x.finished,x.first,x.after) for x in fresh})!=len(fresh):return ()
        if sum(x.first==0 and x.after==total for x in fresh)>4:return ()
        t0=min(x.started for x in fresh);t1=max(x.finished for x in fresh)
        result.append(evidence["Transfer"](route,n,t0,t1,"COMPLETE",total,total))
    return tuple(result)
