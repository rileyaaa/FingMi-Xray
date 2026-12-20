"""Normal Android TV MPV and Texture preferences in a single owned Settings visit.

Only the P05 H264 visual case calls this. No app mutation beyond the same two
ordinary setting clicks already authorized, no overlay or direct preference write.
"""
from dataclasses import dataclass
import math
import re
import time

APP="com.fongmi.android.tv"
HOME="HomeActivity"
SETTINGS="SettingActivity"
PLAYER="SettingPlayerActivity"
OUTPUT="SettingOutputActivity"
SCREENS=frozenset((HOME,SETTINGS,PLAYER,OUTPUT))
PID=re.compile(r"[1-9][0-9]{0,9}")
WMS=re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-f]{1,16}) u0 " + re.escape(APP)
               + r"/(?:(?:"+re.escape(APP)+r")?\.ui\.activity\.)([A-Za-z]+)\}[ \t]*$")
COLS=("output","preload","danmaku")
ROWS=("engine","mpvConf",*COLS)


@dataclass(frozen=True)
class PlayerRows:
    focus:str
    shape:tuple


def profile(nodes,vod):
    if not isinstance(nodes,list) or not 0<len(nodes)<=512:return None
    rows=[]
    for role in ROWS:
        matches=[n for n in nodes if vod["belongs"](n,role) and vod["bounds"](n) is not None]
        if len(matches)!=1:return None
        row=matches[0]
        if any(row.get(a)!="true" for a in ("enabled","clickable","focusable")):return None
        rows.append(row)
    engine,conf,*cols=rows
    descendants=set(engine.iter("node"))
    labels=[n for n in descendants if vod["belongs"](n,"engineText") and vod["bounds"](n) is not None]
    if len(labels)!=1 or labels[0].get("text")!="MPV":return None
    parents={child:node for node in nodes for child in node if child.tag=="node"}
    column_parent=parents.get(cols[0]); container=parents.get(engine)
    if (column_parent is None or container is None or parents.get(conf) is not container
            or parents.get(column_parent) is not container or any(parents.get(n) is not column_parent for n in cols)):
        return None
    shapes=tuple(vod["bounds"](n) for n in rows)
    if (not shapes[0][3]<=shapes[1][1] or not shapes[1][3]<=min(r[1] for r in shapes[2:])
            or any(a[2]>b[0] or not max(a[1],b[1])<min(a[3],b[3]) for a,b in zip(shapes[2:],shapes[3:]))):return None
    focus=[n for n in nodes if n.get("focused")=="true"]
    if len(focus)!=1 or not any(focus[0] is n for n in rows):return None
    return PlayerRows(next(role for role,n in zip(ROWS,rows) if focus[0] is n),shapes)


def nav(shape):
    if shape.focus=="engine":return "DPAD_DOWN",frozenset(("mpvConf",))
    if shape.focus=="mpvConf":return "DPAD_DOWN",frozenset(COLS)
    pos=COLS.index(shape.focus)
    return ("DPAD_LEFT",frozenset((COLS[pos-1],))) if pos else (None,frozenset())


def setup(tv,vod,control,emit,deadline,*,clock=time.monotonic):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    req(vod["PKG"]==APP and callable(control) and type(deadline) is float and math.isfinite(deadline)
        and 30<deadline-clock()<=84,"P05_RENDER_SCOPE")
    def budget(seconds):
        left=deadline-clock()
        req(left>.25,"P05_RENDER_ROUTE_CUTOFF")
        return min(seconds,left)
    def raw_window():
        text=sh("dumpsys","window",timeout=budget(4))
        rows=[l for l in text.splitlines() if l.lstrip().startswith("mCurrentFocus=")]
        match=WMS.fullmatch(rows[0]) if len(rows)==1 else None
        return match.groups() if match and match[2] in SCREENS else None
    pid=sh("pidof",APP,timeout=budget(3))
    req(type(pid) is str and PID.fullmatch(pid),"P05_RENDER_PROCESS_UNWITNESSED")
    def same_process():
        req(sh("pidof",APP,timeout=budget(3))==pid,"P05_RENDER_PROCESS_CHANGED")
    def owner(belongs,token=None):
        same_process(); live=raw_window()
        req(live is not None and live[1]==belongs and (token is None or live[0]==token),"P05_RENDER_WINDOW_OWNER_CHANGED")
        return live[0]
    def arrived(name,expected=None):
        def found():
            live=raw_window()
            return live[0] if live is not None and live[1]==name and (expected is None or live[0]==expected) else None
        token=wait(found,"P05_RENDER_SCREEN_"+name.upper()+"_UNWITNESSED",budget(7))
        return owner(name,token)
    def key(name,token,press):
        owner(name,token)
        vod["dpad_key"](tv,press,"P05_RENDER_NORMAL_KEY_UNWITNESSED")
        same_process()
    def safe_existing(name,fn,*a):
        # The original stock Home -> Settings -> Player entry was already
        # proved on Android v64; use it once. Do not mask route failures.
        try:fn(*a)
        except (tv["Stop"],ValueError,OSError) as exc:raise ValueError(name) from exc
    def preference(name,token,mode,label,code):
        owner(name,token)
        result=control(mode,timeout=budget(5))
        owner(name,token)
        value=getattr(result,"engine" if mode=="ENGINE_SETTING" else "observation",None)
        req(value==label,code)
    home=owner(HOME)
    safe_existing("P05_RENDER_HOME_SETTINGS_ENTRY_UNWITNESSED",tv["settings"])
    settings=arrived(SETTINGS)
    safe_existing("P05_RENDER_PLAYER_SETTINGS_ENTRY_UNWITNESSED",tv["open_option"],"player")
    player=arrived(PLAYER)
    preference(PLAYER,player,"ENGINE_SETTING","EXO","P05_RENDER_FRESH_EXO_UNWITNESSED")
    key(PLAYER,player,"DPAD_CENTER")
    preference(PLAYER,player,"ENGINE_SETTING","MPV","P05_RENDER_MPV_READBACK_UNWITNESSED")
    emit("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED")

    def focused_rows():
        owner(PLAYER,player)
        try:nodes=tv["ui"]()
        except (tv["Stop"],ValueError,OSError) as exc:raise ValueError("P05_RENDER_PLAYER_HIERARCHY_UNWITNESSED") from exc
        owner(PLAYER,player)
        return profile(nodes,vod)
    def stable_rows(want=None,shape=None):
        earlier=None
        def check():
            nonlocal earlier
            got=focused_rows()
            if got is None:earlier=None;return None
            if shape is not None:req(got.shape==shape,"P05_RENDER_PLAYER_ROW_GEOMETRY_CHANGED")
            if want is not None and got.focus not in want:earlier=None;return None
            proved=got if got==earlier else None
            earlier=got
            return proved
        return wait(check,"P05_RENDER_OUTPUT_ROW_FOCUS_UNWITNESSED",budget(12))
    def open_output():
        current=stable_rows()
        for _ in range(5):
            req(focused_rows()==current,"P05_RENDER_PLAYER_ROW_CHANGED_BEFORE_KEY")
            press,expected=nav(current)
            if press is None:
                key(PLAYER,player,"DPAD_CENTER")
                return arrived(OUTPUT)
            key(PLAYER,player,press)
            current=stable_rows(expected,current.shape)
        raise ValueError("P05_RENDER_OUTPUT_DPAD_LIMIT")

    screen=open_output()
    preference(OUTPUT,screen,"RENDER_SETTING","RENDER_PREF_SURFACE","P05_RENDER_INITIAL_SURFACE_UNWITNESSED")
    key(OUTPUT,screen,"DPAD_CENTER")
    preference(OUTPUT,screen,"RENDER_SETTING","RENDER_PREF_TEXTURE","P05_RENDER_TEXTURE_AFTER_PRESS_UNWITNESSED")
    key(OUTPUT,screen,"BACK");arrived(PLAYER,player)
    reopened=open_output()
    preference(OUTPUT,reopened,"RENDER_SETTING","RENDER_PREF_TEXTURE","P05_RENDER_TEXTURE_REOPEN_UNWITNESSED")
    key(OUTPUT,reopened,"BACK");arrived(PLAYER,player)
    key(PLAYER,player,"BACK");arrived(SETTINGS,settings)
    key(SETTINGS,settings,"BACK");arrived(HOME,home)
    emit("MPV_TEXTURE_SETTING_NORMAL_READBACK")
    return True
