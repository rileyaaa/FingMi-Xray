"""Owned normal Back after exact VOD detail exit; no rediscovery of a different owner."""
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,re,time

PIN="b19c2649afbb11804241f8d5191d5e21d24626e8"
APP="com.fongmi.android.tv"

def need(ok,reason):
    if not ok:raise ValueError(reason)

def vod_from(path):
    path=Path(path)
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=100000,
         "P05_RETURN_STOCK_SOURCE")
    raw=path.read_bytes()
    need(sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()==PIN,
         "P05_RETURN_STOCK_SOURCE")
    return run_path(str(path))

def run(tv,vod,release,pid,home_id,deadline,*,clock=time.monotonic):
    """Predecessor already returned from the normal full/player detail sequence.
    The only allowed key is optional Back from the now-focused owned catalog.
    """
    need(type(pid) is int and pid>0 and type(home_id) is str
         and re.fullmatch(r"[0-9a-f]{1,20}",home_id),"P05_RETURN_CATALOG_SCOPE")
    entered=clock()
    # The enclosing owned release allows 35s including its fullscreen and
    # detail steps. A fast valid handoff can arrive with more than 30 left.
    # Keep the exact original local ceiling and also honor the global cut.
    need(type(deadline) is float and math.isfinite(deadline) and 7.5<=deadline-entered<=35,
         "P05_RETURN_CATALOG_BUDGET")
    deadline=min(deadline,entered+30.)
    sh=tv["shell"]
    def pid_owned():
        left=deadline-clock()
        need(left>.15,"P05_RETURN_TIME_UNWITNESSED")
        current=sh("pidof",APP,timeout=min(2.,left-.1))
        need(clock()<deadline,"P05_RETURN_TIME_UNWITNESSED")
        return current==str(pid)
    def home():
        if not pid_owned():raise ValueError("P05_RETURN_REPLACED_PID")
        h=vod["current_window"](tv,"HomeActivity")
        need(h is None or h==home_id,"P05_RETURN_FOREIGN_HOME")
        return h
    def home_exact():
        if home()!=home_id:return False
        state=vod["home_state"](tv["ui"]())
        if home()!=home_id or state is None:return False
        return clock()<deadline
    if home() is None:
        before=vod["current_window"](tv,"VodActivity")
        need(type(before) is str and re.fullmatch(r"[0-9a-f]{1,20}",before)
             and pid_owned(),"P05_RETURN_CATALOG_OWNER_UNWITNESSED")
        def category():
            need(pid_owned() and vod["current_window"](tv,"VodActivity")==before
                 and clock()+.4<deadline,"P05_RETURN_CATALOG_REPLACED")
            _state,view=vod["category_card"](tv["ui"]())
            need(pid_owned() and vod["current_window"](tv,"VodActivity")==before
                 and view is not None and view.focus in ("tab","card")
                 and clock()+.4<deadline,"P05_RETURN_CATALOG_UNREADABLE")
            return view
        need(category()==category() and release(pid,deadline) is True and pid_owned()
             and vod["current_window"](tv,"VodActivity")==before and clock()+.4<deadline,
             "P05_RETURN_OLD_CATALOG_NOT_SETTLED")
        vod["dpad_key"](tv,"BACK","P05_RETURN_HOME_KEY_UNWITNESSED")
        tv["wait"](home_exact,"P05_RETURN_HOME_NOT_WITNESSED",min(6.,deadline-clock()))
    need(home_exact() and release(pid,deadline) is True and home()==home_id and clock()<deadline,
         "P05_RETURN_HOME_UNWITNESSED")
    return "P05_RETURN_ORIGINAL_OWNED_HOME"
