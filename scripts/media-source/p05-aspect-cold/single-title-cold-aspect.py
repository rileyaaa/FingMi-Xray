"""One normal scale write and a read after the same test APK cold start.

Adapters provide owned player, phase/clock, cold Home and complete-bodies proof.
A partial run never becomes this case's proof, including any cleanup error.
"""
from dataclasses import dataclass
from math import isfinite

CASE="P05_ASPECT_COLD_PERSISTENCE"
STEPS=("ASPECT_WARM_DEFAULT_AND_MODE_CHANGE_WITNESSED",
       "ASPECT_COLD_RESTORED_WITHOUT_SCALE_KEY",
       "ASPECT_HOME_RELEASE_AND_ROUTE_CLEAN_WITNESSED")
WITNESSED="P05_ASPECT_MODE_AND_CLOCK_WITNESSED"

@dataclass(frozen=True)
class Scope:
    apk:str
    pid:int
    uid:int
    home:str
    wms:str
    activity:str
    record:str
    title:str
    episode:str
    engine:str
    epoch:int

def need(ok,code):
    if not ok:raise ValueError(code)

def sound(s):
    return (type(s) is Scope and len(s.apk)==64 and all(c in "0123456789abcdef" for c in s.apk)
            and type(s.pid) is type(s.uid) is int and s.pid>0 and 10000<=s.uid<=19999
            and all(type(x) is str and 0<len(x)<=128 for x in
                           (s.home,s.wms,s.activity,s.record,s.title,s.episode))
            and s.engine=="EXO" and type(s.epoch) is int and s.epoch in (0,1))

def same_title(old,new):
    return (new.apk,new.uid,new.title,new.episode,new.engine)==(
        old.apk,old.uid,old.title,old.episode,old.engine)

def run(lease,driver,out,*,wall_cut,clock):
    need(type(wall_cut) is float and isfinite(wall_cut) and 740<=wall_cut-clock()<=1100,
         "P05_TV_COLD_ASPECT_BUDGET_NOT_RUN")
    def cut(take):
        left=wall_cut-clock()
        need(left>=take,"P05_TV_COLD_ASPECT_BUDGET_NOT_RUN")
        return min(wall_cut,clock()+take)
    def legitimate(owner,epoch):
        need(sound(owner) and owner.epoch==epoch and driver.current(owner) is True,
             "P05_TV_COLD_ASPECT_OWNER_UNWITNESSED")
    def visible(owner,mode):
        legitimate(owner,owner.epoch)
        stop=cut(44)
        need(driver.compose(owner,mode,stop)==WITNESSED and clock()<stop,
             "P05_TV_COLD_ASPECT_COMPOSED_UNWITNESSED")
        legitimate(owner,owner.epoch)
    with lease() as (origin,ledger):
        warm=driver.enter(origin,ledger.current,False,cut(115))
        legitimate(warm,0)
        first=ledger.current
        need(first.asset.phase()=="FORMAT_ALL_AUTHORED_BYTES" and ledger.pid==warm.pid,
             "P05_TV_COLD_ASPECT_WARM_BODY_UNWITNESSED")
        stop=cut(55)
        need(driver.scale(warm,"Original",False,stop)==("Original",0) and clock()<stop,
             "P05_TV_COLD_ASPECT_WARM_DEFAULT_UNWITNESSED")
        visible(warm,"Original")
        stop=cut(55)
        need(driver.scale(warm,"Original",True,stop)==("Fill",1) and clock()<stop,
             "P05_TV_COLD_ASPECT_ACTUAL_SCALE_KEY_UNWITNESSED")
        visible(warm,"Fill")
        stop=cut(35)
        need(driver.release(warm,stop) is True and clock()<stop,
             "P05_TV_COLD_ASPECT_WARM_RELEASE_UNWITNESSED")
        out(STEPS[0])
        next_pid,second=driver.cold_launch(warm,ledger,cut(90))
        need(type(next_pid) is int and next_pid>0 and next_pid!=warm.pid and
             ledger.pid==next_pid and ledger.before is first and ledger.current is second and
             first is not second and second.asset.phase()=="FORMAT_NO_MEDIA_GET",
             "P05_TV_COLD_ASPECT_COLD_IDENTITY_UNWITNESSED")
        # Pass None deliberately; the cold adapter cannot write a source.
        new=driver.enter(None,second,True,cut(115))
        legitimate(new,1)
        need(new.pid==next_pid and same_title(warm,new) and new.wms!=warm.wms
             and second.asset.phase()=="FORMAT_ALL_AUTHORED_BYTES",
             "P05_TV_COLD_ASPECT_COLD_BODY_UNWITNESSED")
        stop=cut(55)
        need(driver.scale(new,"Fill",False,stop)==("Fill",0) and clock()<stop,
             "P05_TV_COLD_ASPECT_COLD_VALUE_UNWITNESSED")
        visible(new,"Fill")
        out(STEPS[1])
        stop=cut(35)
        need(driver.release(new,stop) is True and clock()<stop,
             "P05_TV_COLD_ASPECT_COLD_RELEASE_UNWITNESSED")
    need(clock()<wall_cut,"P05_TV_COLD_ASPECT_LATE_CLEANUP")
    out(STEPS[2])
    return True
