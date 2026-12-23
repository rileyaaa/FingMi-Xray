"""A07 file View: prove bounded playback publications before any optical/UI or remote key."""
from pathlib import Path
from runpy import run_path
from types import FunctionType
from hashlib import sha256
import math,re

D=Path(__file__).resolve().parent
E=run_path(str(D/"direct-entry.py"))
J,F,APP,TITLE=(E[k] for k in ("J","F","APP","TITLE"))
FACT="A07_DIRECT_FILE_OWNED_POSITION_ADVANCED"

def need(ok,code):
    if not ok:raise ValueError("A07_DIRECT_COMPACT_"+code)

def observation(d,active,proof,location,entry,checked,*,clock,cut,emit):
    """Read only ordinary public OS signals. No focus, hardware output or pixel claim."""
    need(type(entry) is tuple and len(entry)==3 and type(location) is tuple and len(location)==5,
         "FILE_CONTEXT")
    home,video,arm=entry
    for w,cls in ((home,"HomeActivity"),(video,"VideoActivity")):
        need(type(w) is tuple and len(w)==3 and type(w[0]) is str and re.fullmatch("[a-f0-9]{1,16}",w[0])
             and w[1]==APP and w[2] in (".ui.activity."+cls,APP+".ui.activity."+cls),"WINDOW_CONTEXT")
    directory=location[0]
    nonce=re.fullmatch(re.escape(F["ROOT"])+r"/00-AtlasLocal593-([a-f0-9]{16})",directory) if type(directory) is str else None
    need(nonce is not None,"FILE_CONTEXT")
    *part,playlist=F["fixture_paths"](nonce[1])
    pins=((part[1],sha256(playlist).hexdigest()),(part[2],F["PIN"]))
    need(location==(*part,pins),"FILE_CONTEXT")
    need(type(arm) is int and arm>0 and type(d.pid) is str and J["PID"].fullmatch(d.pid)
         and type(cut) is float and math.isfinite(cut) and cut-clock()>=19.
         and video!=home and callable(emit) and checked() is True,"SCOPE")
    file=location[2];pid=d.pid
    now=clock();stop=min(cut-3.,now+18.)
    parse=proof["parse"]
    parse=FunctionType(parse.__code__,{**parse.__globals__,"LABELS":frozenset({TITLE})},parse.__name__)
    first=None
    def owns():
        return clock()<stop and d.pid==pid and E["owned"](d,active,video,"VideoActivity",clock,stop)
    def read():
        nonlocal first
        need(owns(),"VIDEO_OWNER")
        g0=J["guest_ms"](active)
        now0=clock()
        data=active.sh("dumpsys","media_session",timeout=5)
        now1=clock()
        g1=J["guest_ms"](active)
        need(owns() and now0<=now1<stop and 0<=g1-g0<=2500,"READ_CLOCK_OR_OWNER")
        p=parse(data,TITLE)
        if p is None or p.owner is None or not J["session_valid"](p,pid,arm,g1):return None
        if p.owner[0]!=int(pid) or p.owner[2]!=0:return None
        if first is None:
            first=p,now1,g1
            return None
        old,host,guest=first
        need(J["same_session"](old,p),"SESSION_CHANGED")
        dgt=g1-guest
        if p.updated==old.updated:
            need(p.position==old.position and p.speed==old.speed,"REPEATED_PUBLICATION_MISMATCH")
            return None
        need(350<=dgt<=7200 and p.updated>old.updated and p.position>old.position,"FRESH_POSITION")
        need(proof["publication_pair"](old,p,now1-host,anchored=True)=="POSITION_ADVANCED","PUBLISH_RATE")
        return p.updated
    stamp=d.wait(read,"A07_DIRECT_COMPACT_POSITION_UNWITNESSED",max(.1,stop-clock()))
    need(type(stamp) is int and clock()<stop and owns() and checked() is True,"FINAL_OWNER")
    want=F["PIN"]
    clean=F["match_hash"](active.sh("sha256sum",file,timeout=6),file,want)
    need(clean and owns() and clock()<stop,"FILE_OR_CUTOFF")
    emit(FACT)
    return True

# Use the current visible per-app revoke callback, never a shell permission
# mutation. Preserve both finite findings even when cleanup also refuses.
WATCH_FAILURES=frozenset(("L04_IMPORT_UI_DUMP_HOST_TIMEOUT","L04_IMPORT_UI_ANDROID_NOT_IDLE",
    "A07_DIRECT_DETAIL_UNWITNESSED","A07_DIRECT_EARLY_FRAME","A07_DIRECT_LATE_FRAME",
    "A07_DIRECT_RELEASE_NOT_WITNESSED","A07_DIRECT_COMPACT_POSITION_UNWITNESSED",
    "A07_DIRECT_COMPACT_VIDEO_OWNER","A07_DIRECT_COMPACT_READ_CLOCK_OR_OWNER",
    "A07_DIRECT_COMPACT_SESSION_CHANGED","A07_DIRECT_COMPACT_REPEATED_PUBLICATION_MISMATCH",
    "A07_DIRECT_COMPACT_FRESH_POSITION","A07_DIRECT_COMPACT_PUBLISH_RATE",
    "A07_DIRECT_COMPACT_FINAL_OWNER","A07_DIRECT_COMPACT_FILE_OR_CUTOFF",
    "A07_DIRECT_COMPACT_EXIT_ORIGINAL_HOME_UNWITNESSED","A07_DIRECT_COMPACT_EXIT_HOME_CHANGED",
    "A07_DIRECT_COMPACT_EXIT_RELEASE_NOT_WITNESSED","A07_DIRECT_COMPACT_EXIT_TERMINAL"))
def scoped_outcome(watch,revoke,*,note,stop_type=ValueError):
    need(all(callable(f) for f in (watch,revoke,note)) and isinstance(stop_type,type)
         and issubclass(stop_type,Exception),"CALLBACKS")
    expected=OSError,ValueError,stop_type
    watch_error=None;value=None
    try:
        try:value=watch()
        except expected as exc:
            why=str(exc)
            watch_error=why if why in WATCH_FAILURES else "A07_DIRECT_CAPTURE_OTHER_REFUSED"
            note("A07_DIRECT_CAPTURE_"+why if why in WATCH_FAILURES else watch_error)
    finally:
        try:
            if revoke() is not True:raise ValueError("visible revoke was not witnessed")
        except expected:
            note("A07_DIRECT_VISIBLE_REVOKE_UNWITNESSED")
            raise ValueError("A07_DIRECT_COMPACT_CAPTURE_AND_REVOKE_UNVERIFIED" if watch_error is not None
                             else "A07_DIRECT_COMPACT_REVOKE_UNVERIFIED") from None
    if watch_error is not None:raise ValueError(watch_error) from None
    return value

EXIT="A07_COMPACT_DIRECT_RELEASED"

def ordinary_exit(d,active,release,entry,checked,*,clock,cut):
    """One normal Back from the attested VideoActivity. No blind second Back."""
    need(type(entry) is tuple and len(entry)==3 and callable(release) and callable(checked)
         and type(cut) is float and math.isfinite(cut) and clock()+32<cut,"EXIT_SCOPE")
    home,v,_=entry;pid=d.pid
    need(type(pid) is str and J["PID"].fullmatch(pid) and E["owned"](d,active,v,"VideoActivity",clock,cut)
         and checked() is True,"EXIT_VIDEO_OWNER")
    d.back(v)  # One ordinary root Back only, never retry on no focus/home.
    need(d.screen("HomeActivity")==home and d.pid==pid and E["owned"](d,active,home,"HomeActivity",clock,cut),
         "EXIT_ORIGINAL_HOME_UNWITNESSED")
    first=None
    close=min(cut,clock()+18.)
    def sample():
        nonlocal first
        need(clock()<close and d.pid==pid and E["owned"](d,active,home,"HomeActivity",clock,close),"EXIT_HOME_CHANGED")
        gone=release() is True
        need(clock()<close and E["owned"](d,active,home,"HomeActivity",clock,close),"EXIT_HOME_CHANGED")
        if not gone:first=None;return False
        t=clock()
        if first is None or t-first>7.:first=t;return False
        return .30<=t-first<=7.
    need(d.wait(sample,"A07_DIRECT_COMPACT_EXIT_RELEASE_NOT_WITNESSED",max(.1,close-clock())) is True
         and checked() is True and clock()<cut,"EXIT_TERMINAL")
    return EXIT
