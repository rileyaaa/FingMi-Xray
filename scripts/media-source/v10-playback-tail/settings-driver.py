"""Only normal Leanback settings, with same-window owned D-pad and readback."""
from dataclasses import dataclass

PKG="com.fongmi.android.tv"
HOME="HomeActivity"
SETTINGS="SettingActivity"
PLAYER="SettingPlayerActivity"
PRELOAD="SettingPreloadActivity"
BOOL={"On":True,"開":True,"开":True,"Off":False,"關":False,"关":False}

class Refused(ValueError): pass
def need(ok,why):
    if not ok:raise Refused("V10_PRELOAD_SETTINGS_"+why)

def rid(want):
    return lambda n:n.get("resource-id")==PKG+":id/"+want

def value(nodes,name):
    result=[n.get("text") for n in nodes if rid(name)(n)]
    need(len(result)<=1,"DUPLICATE_VALUE")
    return result[0] if result else None

@dataclass(frozen=True)
class State:
    master:bool
    next:bool|None

def switches(nodes):
    a=value(nodes,"preloadText")
    b=value(nodes,"preloadNextText")
    need(a in BOOL and ((b in BOOL) if BOOL[a] else b is None),"TOGGLE_STRUCTURE")
    return State(BOOL[a],None if b is None else BOOL[b])

def same_home_setting(d,vod,source):
    owner=d.screen(HOME)
    def read():
        x=d.snapshot(PKG,HOME)
        need(x is not None and x.owner==owner,"HOME_OWNER")
        p=vod["home_state"](x.nodes,source=source)
        return p if p is not None and p.roles[-1:]==("setting",) and len(set(p.roles))==len(p.roles) and 2<=len(p.roles)<=7 else None
    initial=d.wait(read,"V10_PRELOAD_SETTINGS_HOME_NOT_WITNESSED",12)
    def settle(values):
        last=None
        def check():
            nonlocal last
            sample=read()
            if sample is None or sample.surface!=initial.surface or sample.roles!=initial.roles or sample.focus not in values:
                last=None
                return None
            if sample==last:return sample
            last=sample
            return None
        return d.wait(check,"V10_PRELOAD_SETTINGS_HOME_FOCUS",12)
    p=settle(("title",*initial.roles))
    for _ in range(len(initial.roles)+1):
        if p.focus=="setting":
            need(read()==p,"HOME_FOCUS_CHANGED")
            d.key(owner,"DPAD_CENTER")
            actual=d.screen(SETTINGS)
            need(actual!=owner,"SETTINGS_NOT_NEW")
            return owner,actual
        if p.focus=="title":
            d.key(owner,"DPAD_DOWN")
            p=settle(initial.roles)
        else:
            at=initial.roles.index(p.focus)
            need(at+1<len(initial.roles),"HOME_FOCUS_ORDER")
            d.key(owner,"DPAD_RIGHT")
            p=settle((initial.roles[at+1],))
    raise Refused("V10_PRELOAD_SETTINGS_HOME_BUDGET")

def visit(d,vod,source,*,enabled):
    """Return from an exact owned Settings visit; non-enabled means read-only."""
    home,settings=same_home_setting(d,vod,source)
    d.click(rid("player"),cls=SETTINGS,anchor=settings)
    player=d.screen(PLAYER)
    need(player!=settings,"PLAYER_NOT_NEW")
    def stable(cls,owner,read):
        last=None
        def inspect():
            nonlocal last
            s=d.snapshot(PKG,cls)
            need(s is not None and s.owner==owner,"SETTING_OWNER_CHANGED")
            a=read(s.nodes)
            if a is not None and a==last:return a
            last=a
            return None
        return d.wait(inspect,"V10_PRELOAD_SETTINGS_VALUE_UNWITNESSED",12)
    engine=stable(PLAYER,player,lambda nodes:value(nodes,"engineText"))
    need(engine=="EXO","EXO_NOT_SELECTED")
    d.click(rid("preload"),cls=PLAYER,anchor=player)
    panel=d.screen(PRELOAD)
    need(panel!=player,"PRELOAD_NOT_NEW")
    state=stable(PRELOAD,panel,switches)
    if enabled:
        if not state.master:
            d.click(rid("preload"),cls=PRELOAD,anchor=panel)
            state=stable(PRELOAD,panel,switches)
            need(state.master,"MASTER_DID_NOT_ENABLE")
        if state.next is not True:
            d.click(rid("preloadNext"),cls=PRELOAD,anchor=panel)
            state=stable(PRELOAD,panel,switches)
        need(state==State(True,True),"NEXT_DID_NOT_ENABLE")
    else:
        need(state==State(False,None),"DEFAULT_PRELOAD_NOT_OFF")
    for a,cls,b in ((panel,PLAYER,player),(player,SETTINGS,settings),(settings,HOME,home)):
        d.key(a,"BACK")
        need(d.screen(cls)==b,"PRELOAD_RETURN_OWNER")
    return "EXO_AND_NEXT_PRELOAD_ON" if enabled else "EXO_AND_PRELOAD_OFF"

def launch_and_verify(d,vod,source):return visit(d,vod,source,enabled=True)

def read_disabled(d,vod,source):return visit(d,vod,source,enabled=False)
