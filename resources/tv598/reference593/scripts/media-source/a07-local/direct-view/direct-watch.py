"""Unwired local-file visual journey on the existing WholeProof VOD grid modes."""
from pathlib import Path
from runpy import run_path
from types import FunctionType
import re

D=Path(__file__).resolve().parent
E=run_path(str(D/"direct-entry.py")); J=E["J"]; F=E["F"]; APP=E["APP"]; TITLE=E["TITLE"]
RECT=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]\Z")
EARLY="GRID_PHASE_EARLY"; LATE="GRID_PHASE_LATE"
FACT="A07_DIRECT_VOD_FRAMES_ADVANCED"
EXIT="A07_DIRECT_VOD_EXIT_RELEASED"

def need(ok,msg):E["need"](ok,msg)

def rect(n):
    s=RECT.fullmatch(n.get("bounds",""))
    if not s:return None
    a,b,c,d=map(int,s.groups())
    return (a,b,c,d) if a<c and b<d else None

def inner(a,b):return a is not None and b is not None and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
def rid(n,k):return n.get("resource-id")==APP+":id/"+k
def eligible(n):return n.get("package")==APP and n.get("enabled")=="true" and n.get("visible-to-user","true")=="true"

def local_detail(packet,expected,*,prekey):
    if packet is None or packet.owner!=expected or type(packet.nodes) is not list:return None
    nodes=tuple(n for n in packet.nodes if eligible(n))
    def one(k):
        v=tuple(n for n in nodes if rid(n,k))
        return v[0] if len(v)==1 else None
    root,video,name,scroll,episode=(one(k) for k in ("progressLayout","video","name","scroll","episode"))
    if any(x is None for x in (root,video,name,scroll,episode)):return None
    if name.get("text")!=TITLE or video.get("class")!="android.widget.FrameLayout" or video.get("clickable")!="true":return None
    if video not in tuple(root) or name not in tuple(root) or scroll not in tuple(root) or episode not in tuple(scroll.iter("node")):return None
    if any(rid(n,k) for n in nodes for k in ("control","action","recycler","error","center")):return None
    R,V,N,S,I=map(rect,(root,video,name,scroll,episode))
    if not (all(inner(R,x) for x in (V,N,S,I)) and inner(S,I) and V[2]<=N[0] and V[3]<=S[1]):return None
    focus=tuple(n for n in nodes if n.get("focused")=="true")
    if len(focus)!=1 or focus[0].get("focusable")!="true" or focus[0] not in tuple(root.iter("node")):return None
    if prekey and focus[0] is not video:return None
    return R,V,N,S,I,focus[0].get("resource-id"),rect(focus[0])

def watch(d,active,proof,controls,release,location,entered,checked_package,*,clock,cut,emit):
    home,video,arm=entered; pid=d.pid
    def owns(w,cls):return E["owned"](d,active,w,cls,clock,cut)
    def require_video():need(owns(video,"VideoActivity") and checked_package() is True,"VIDEO_CHANGED")
    def detail(prekey):
        def sample():return local_detail(d.snapshot(APP,"VideoActivity"),video,prekey=prekey)
        a=d.wait(sample,"A07_DIRECT_DETAIL_UNWITNESSED",9)
        b=sample()
        need(a==b and owns(video,"VideoActivity") and checked_package() is True,"DETAIL_CHANGED")
    require_video()
    if controls("OWNED_FULLSCREEN",timeout=8) is not True:
        detail(True)
        # Exact VideoActivity.initEvent → video.onClick → onVideo() enters fullscreen.
        d.key(video,"DPAD_CENTER")
        require_video()
        need(controls("OWNED_FULLSCREEN",timeout=8) is True,"FULLSCREEN_NOT_WITNESSED")
    parse=proof["parse"]
    parse=FunctionType(parse.__code__,{**parse.__globals__,"LABELS":frozenset({TITLE})},parse.__name__)
    def sample(mode,prior=None):
        require_video()
        session=parse(active.sh("dumpsys","media_session",timeout=5),TITLE)
        guest=J["guest_ms"](active)
        if not J["session_valid"](session,pid,arm,guest):return None
        if prior is not None and (not J["same_session"](session,prior) or
            session.updated<=prior.updated or session.position-prior.position<1000):return None
        first=J["guest_ms"](active)
        band=J["EARLY"] if mode==EARLY else J["LATE"]
        if not J["projection_in_window"](session,first,first,band):return None
        found=controls(mode,timeout=8)
        last=J["guest_ms"](active)
        require_video()
        return session if found is True and J["projection_in_window"](session,first,last,band) else None
    first=d.wait(lambda:sample(EARLY),"A07_DIRECT_EARLY_FRAME",44)
    d.wait(lambda:sample(LATE,first),"A07_DIRECT_LATE_FRAME",64)
    file=location[2]
    need(F["match_hash"](active.sh("sha256sum",file,timeout=8),file,F["PIN"]),"FILE_CHANGED_DURING_PLAYBACK")
    emit(FACT)
    require_video()
    need(controls("OWNED_FULLSCREEN",timeout=8) is True,"EXIT_MODE_UNKNOWN")
    require_video()
    d.back(video)
    detail(False)  # Real stock Back first restores the original VideoActivity detail.
    d.back(video)
    need(d.screen("HomeActivity")==home and owns(home,"HomeActivity"),"EXIT_HOME")
    first_clear=None
    def sober_home():
        nonlocal first_clear
        if not owns(home,"HomeActivity") or release() is not True or not owns(home,"HomeActivity"):
            first_clear=None;return False
        t=clock()
        if first_clear is None or t-first_clear>7:first_clear=t;return False
        return .30<=t-first_clear<=7
    need(d.wait(sober_home,"A07_DIRECT_RELEASE_NOT_WITNESSED",22) is True and checked_package() is True,
         "EXIT_RELEASE")
    # Only the existing outer stop may emit this after normal permission revoke,
    # scoped file cleanup and uninstall. No helper/assets are built or copied here.
    return EXIT
