"""A strict release-only verdict for an already-owned stock TV playback; no ADB by itself."""
from dataclasses import dataclass
import re

ONLY_PHASE="NORMAL_BACK_AND_RELEASE"
START="P05_EXIT_SEED_READY_UNSCORED"
FIXTURE_TITLE="Atlas Series 593"
FIXTURE_EPISODE="Atlas Episode Two"

@dataclass(frozen=True)
class Surface:
    pid:int
    token:str
    activity:str
    kind:str
    episode:str=""
    focused:bool=True

@dataclass(frozen=True)
class Playback:
    pid:int
    record:str
    episode:str
    engine:str
    playing:bool
    published:int
    position:int

class NotWitnessed(ValueError):
    pass

def need(ok,reason):
    if not ok:raise NotWitnessed(reason)

def finish(io,selected:Surface,playing:Playback,*,deadline):
    """
    Trusted caller separately attests the APK/fixture, initial EXO, a complete
    fresh H.264 body, normal one-time scale-focus seed/hide, and existing WMS/UI readers.
    Every io.read is a complete private observable, not a separately scored phase.
    """
    shot=lambda:io.surface()
    tick=io.now
    nap=io.sleep
    pid=selected.pid
    episode=selected.episode
    allowed=("VideoActivity","VodActivity","HomeActivity")
    def valid(s):
        return (type(s) is Surface and s.pid==pid and s.activity in allowed and s.focused is True
                and type(s.token) is str and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}",s.token)))
    def player(p):
        return (type(p) is Playback and p.pid==pid and p.record==playing.record and p.episode==episode
                and p.engine=="EXO" and p.playing is True and type(p.published) is int
                and type(p.position) is int and p.published>0 and 0<=p.position<144_000)
    need(type(pid) is int and pid>0 and episode==FIXTURE_EPISODE and valid(selected)
         and selected.activity=="VideoActivity" and selected.kind=="OWNED_FULLSCREEN" and player(playing),
         "P05_EXIT_SEED_IDENTITY_UNWITNESSED")
    need(tick()+35<=deadline,"P05_EXIT_MINIMUM_TIME_NOT_RUN")
    def key(owned,tag):
        need(tick()+.50<deadline and shot()==owned,"P05_EXIT_"+tag+"_OWNER_CHANGED")
        need(io.back() is True and tick()<deadline,"P05_EXIT_"+tag+"_DISPATCH_UNWITNESSED")
    need(shot()==selected,"P05_EXIT_FULLSCREEN_UNWITNESSED")
    nap(.22)
    now=io.playback()
    need(player(now) and now.published>=playing.published and now.position>=playing.position,
         "P05_EXIT_FULLSCREEN_CLOCK_UNWITNESSED")
    key(selected,"FIRST")
    def wait_ready(which,cut,record):
        old=None; first=None
        while tick()<cut:
            s=shot()
            instant=tick()
            if instant>=cut:break
            if not valid(s):
                if s is not None:raise NotWitnessed("P05_EXIT_OWNER_CHANGED")
                old=None;first=None
            elif which(s):
                if old==s and first is not None and .18<=instant-first<=3.5:return s
                if old!=s or first is None or instant-first>3.5:old=s;first=instant
            elif s!=record:
                raise NotWitnessed("P05_EXIT_UNEXPECTED_NAVIGATION_SURFACE")
            else:
                old=None;first=None
            nap(.24)
        next_step="DETAIL" if record.kind=="OWNED_FULLSCREEN" else "CATALOG"
        raise NotWitnessed("P05_EXIT_"+next_step+"_UNWITNESSED")
    detail=wait_ready(lambda s:s.activity=="VideoActivity" and s.token==selected.token
                      and s.kind=="OWNED_DETAIL" and s.episode==episode,
                      min(deadline-16.0,tick()+11.5),selected)
    key(detail,"SECOND")
    home=wait_ready(lambda s:s.activity in ("HomeActivity","VodActivity")
                    and s.kind=="OWNED_CATALOG" and s.token!=selected.token,
                    min(deadline-7.5,tick()+8.0),detail)
    first=None
    while tick()<deadline:
        a=shot()
        need(valid(a) and a==home,"P05_EXIT_RELEASE_OWNER_CHANGED")
        # These two callbacks require complete stock dumps, not negative substring search.
        active_absent=io.complete_owned_session_absent()
        service_absent=io.complete_owned_service_absent()
        after=shot()
        stamp=tick()
        need(valid(after) and after==home,"P05_EXIT_RELEASE_OWNER_CHANGED")
        if stamp>=deadline:break
        if active_absent is True and service_absent is True:
            if first is None or stamp-first>6.0:first=stamp
            elif .35<=stamp-first<=6.0:return ONLY_PHASE
        else:
            first=None
        nap(.42)
    raise NotWitnessed("P05_EXIT_RELEASE_DOUBLE_READ_UNWITNESSED")
