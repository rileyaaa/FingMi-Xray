"""A fresh TV's public Favorites flow, using only the run-owned catalog."""
from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Target:
    shape: tuple
    node: object=field(compare=False, repr=False)
    saved: bool|None=None


DETAIL_STATE={"Keep, saved":True,"收藏，已收藏":True,"Keep, not saved":False,"收藏，未收藏":False}


def detail_action(vod, nodes):
    title=vod["exact_text"](nodes,"name",{vod["SHOW"]})
    action=vod["exact_text"](nodes,"keep",vod["HOME_LABELS"]["keep"])
    if title is None or action is None or action.get("clickable")!="true":
        return None
    return Target((vod["bounds"](title),vod["bounds"](action)),action,
                  DETAIL_STATE.get(action.get("content-desc")))


def keep_state(vod, nodes):
    # The caller checks exact KeepActivity + PID before and after the read.
    # Android accessibility may flatten a non-important ProgressLayout.
    root=vod["resource"](nodes,"progressLayout")
    if root is None and any(vod["belongs"](n,"progressLayout") and vod["visible"](n) for n in nodes):
        return None # ambiguity is not an omitted wrapper
    inside=list(root.iter("node")) if root is not None else nodes
    grid=vod["resource"](inside,"recycler")
    empty=vod["exact_text"](inside,"text",vod["EMPTY_CATEGORY"])
    if grid is None:
        return ("EMPTY",vod["bounds"](empty)) if empty is not None else None
    if empty is not None:
        return None
    selected=vod["scoped_pick"](grid,"name",{vod["SHOW"]},())
    if selected is None or selected.owner.get("focusable")!="true":
        return None
    # A name alone, even the exact show in another catalog, is not our card.
    children=list(selected.owner.iter("node"))
    site=vod["exact_text"](children,"site",{vod["SOURCE"]})
    if (site is None or not vod["in_rect"](vod["bounds"](selected.owner),vod["bounds"](site))
            or vod["resource"](children,"delete") is not None
            or sum(vod["belongs"](n,"name") and vod["visible"](n) for n in inside)!=1):
        return None
    return Target((*selected.shape,vod["bounds"](site)),selected.owner)


def explain_card(vod, nodes):
    if isinstance(state:=keep_state(vod,nodes),Target):
        return "COLLECTION_EXACT_CARD"
    if type(state) is tuple and state[0]=="EMPTY":
        return "COLLECTION_EMPTY"
    root=vod["resource"](nodes,"progressLayout")
    inside=list(root.iter("node")) if root is not None else nodes
    grid=vod["resource"](inside,"recycler")
    if grid is None:
        return "COLLECTION_LAYOUT_UNPROVEN"
    titles=[n for n in grid.iter("node") if vod["belongs"](n,"name") and vod["visible"](n)]
    if len(titles)!=1 or titles[0].get("text")!=vod["SHOW"]:
        return "COLLECTION_EXACT_TITLE_UNWITNESSED"
    return ("COLLECTION_CARD_GEOMETRY_UNPROVEN" if vod["exact_text"](grid.iter("node"),"site",{vod["SOURCE"]}) is not None
            else "COLLECTION_EXACT_SITE_UNWITNESSED")


def home_menu_identity(state):
    if state is None or len(state.roles)!=len(state.shapes) or not state.shapes:
        return None
    if any(len(shape)!=4 or not isinstance(shape[0],str) or not shape[0] for shape in state.shapes):
        return None
    # home_state has already validated the one active app row and every
    # named child against its live layout. Horizontal D-pad scrolling
    # naturally changes tile and label rectangles, not the row identities.
    return state.surface, state.roles, tuple(shape[0] for shape in state.shapes)


def observe_home_move(read, identity, expected):
    prior=None

    def sample():
        nonlocal prior
        now=read()
        if now is None or home_menu_identity(now)!=identity or now.focus not in expected:
            prior=None
            return None
        focus=now.focus
        witnessed=prior==focus
        prior=focus
        return now if witnessed else None

    return sample


def run(tv, vod, mp4, mkv, report, *, note=lambda _:None, controls=None):
    req, wait, shell = tv["require"], tv["wait"], tv["shell"]
    pkg=vod["PKG"]
    keep_window=re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "
            +re.escape(pkg)+r"/(?:(?:"+re.escape(pkg)+r")?\.ui\.activity\.)KeepActivity\}[ \t]*$")

    def token(activity):
        if activity!="KeepActivity":
            return vod["current_window"](tv,activity)
        matches=[s for s in shell("dumpsys","window").splitlines() if s.lstrip().startswith("mCurrentFocus=")]
        hit=keep_window.fullmatch(matches[0]) if len(matches)==1 else None
        return hit[1] if hit is not None else None

    def own(activity,pid,expected):
        req(shell("pidof",pkg)==pid and token(activity)==expected,"TV_KEEP_WINDOW_OWNER_CHANGED")

    def screen(activity,pid,expected,read):
        own(activity,pid,expected)
        state=read(tv["ui"]())
        own(activity,pid,expected)
        return state

    def ready(read, condition, failure):
        chosen=wait(lambda: (found if condition(found:=read()) else None),failure,15)
        req(read()==chosen,"TV_KEEP_READBACK_CHANGED")
        return chosen

    def back(pid, from_activity, from_token, destination):
        own(from_activity,pid,from_token)
        vod["dpad_key"](tv,"BACK","TV_KEEP_BACK_UNCONFIRMED")
        return wait(lambda: token(destination) if shell("pidof",pkg)==pid else None,
                    "TV_KEEP_BACK_DESTINATION",10)

    def observed(pid,activity,window,mode):
        own(activity,pid,window)
        result=controls(mode,timeout=8)
        if not result:
            reason=getattr(result,"reason","NO_MATCH")
            if reason in {"KEEP_STATE_NOT_WITNESSED","KEEP_STATE_ACTION_REFUSED","KEEP_STATE_WINDOW_CHANGED","KEEP_STATE_UNAVAILABLE","COMMAND_FAILED","PROTOCOL","NO_MATCH"}:
                note(reason)
            raise tv["Stop"]("TV_KEEP_"+mode+"_UNWITNESSED")
        # The expected result of clicking these two surfaces is a new window.
        if mode not in ("KP_HOME_OPEN","KP_CARD_OPEN"):
            own(activity,pid,window)

    def enter(pid,home_window):
        if controls is not None:
            observed(pid,"HomeActivity",home_window,"KP_HOME_OPEN")
            return wait(lambda:token("KeepActivity") if shell("pidof",pkg)==pid else None,"TV_KEEP_SCREEN_NOT_OPEN",10)
        read=lambda:screen("HomeActivity",pid,home_window,vod["home_state"])
        state=ready(read,lambda x:x is not None and "keep" in x.roles,"TV_KEEP_HOME_MENU")
        identity=home_menu_identity(state)
        req(identity is not None,"TV_KEEP_HOME_MENU_IDENTITY")
        for _ in range(7):
            if state.focus=="keep":
                again=read()
                req(again is not None and home_menu_identity(again)==identity and again.focus=="keep",
                    "TV_KEEP_HOME_FOCUS_CHANGED")
                own("HomeActivity",pid,home_window)
                vod["dpad_key"](tv,"DPAD_CENTER","TV_KEEP_OPEN_UNCONFIRMED")
                return wait(lambda: token("KeepActivity") if shell("pidof",pkg)==pid else None,
                            "TV_KEEP_SCREEN_NOT_OPEN",10)
            req(state.focus=="title" or state.focus in state.roles,"TV_KEEP_HOME_FOCUS_UNKNOWN")
            initial=state
            if state.focus=="title":
                key="DPAD_DOWN"
                expected=frozenset(state.roles)
            else:
                i=state.roles.index(state.focus)
                j=state.roles.index("keep")
                key="DPAD_RIGHT" if i<j else "DPAD_LEFT"
                expected={state.roles[i+(1 if i<j else -1)]}
            own("HomeActivity",pid,home_window)
            vod["dpad_key"](tv,key,"TV_KEEP_FOCUS_KEY_UNCONFIRMED")
            try:
                state=wait(observe_home_move(read,identity,expected),"TV_KEEP_FOCUS_DID_NOT_MOVE",10)
            except tv["Stop"] as failure:
                if str(failure)=="TV_KEEP_FOCUS_DID_NOT_MOVE":
                    current=read()
                    note("HOME_MENU_CHANGED" if home_menu_identity(current)!=identity else
                         "HOME_FOCUS_UNOBSERVED" if current.focus is None else
                         "HOME_FOCUS_UNCHANGED" if current.focus==initial.focus else
                         "HOME_MOVE_NOT_CONFIRMED")
                raise
        raise tv["Stop"]("TV_KEEP_FOCUS_BOUND")

    def tap(activity,pid,window,target):
        own(activity,pid,window)
        x1,y1,x2,y2=vod["bounds"](target.node)
        result=shell("input","tap",(x1+x2)//2,(y1+y2)//2,timeout=6,check=False)
        req(result.returncode==0 and not result.stdout.strip(),"TV_KEEP_ACTION_UNCONFIRMED")

    def restart(pid):
        result=shell("am","force-stop",pkg,timeout=8,check=False)
        req(result.returncode==0 and not result.stdout.strip(),"TV_KEEP_FORCE_STOP_UNCONFIRMED")
        wait(lambda:not shell("pidof",pkg,timeout=5,check=False).stdout.strip(),"TV_KEEP_PROCESS_STILL_RUNNING",8)
        fresh=tv["start"]()
        req(re.fullmatch(r"[1-9][0-9]{0,9}",fresh) is not None and fresh!=pid,"TV_KEEP_NEW_PROCESS_UNWITNESSED")
        home=wait(lambda: token("HomeActivity") if shell("pidof",pkg)==fresh else None,"TV_KEEP_RESTART_HOME",12)
        return fresh,home

    def favorites(pid,window):
        return lambda:screen("KeepActivity",pid,window,lambda xml:keep_state(vod,xml))

    def must_show_collection_card(pid,window,failure):
        try:
            return ready(favorites(pid,window),lambda x:isinstance(x,Target),failure)
        except tv["Stop"] as error:
            if str(error)==failure:
                note(screen("KeepActivity",pid,window,lambda xml:explain_card(vod,xml)))
            raise

    def toggle(pid,window,expected):
        if controls is not None:
            observed(pid,"VideoActivity",window,"KP_REMOVE" if expected else "KP_ADD")
            note("DETAIL_FAVORITE_REMOVAL_CONFIRMED" if expected else "DETAIL_FAVORITE_ADD_CONFIRMED")
            return
        read=lambda: screen("VideoActivity",pid,window,lambda xml:detail_action(vod,xml))
        initial=ready(read,lambda x:isinstance(x,Target) and x.saved is expected,
                      "TV_KEEP_DETAIL_TOGGLE_OR_STATE_UNWITNESSED")
        tap("VideoActivity",pid,window,initial)
        why="TV_KEEP_REMOVE_NOT_ACKNOWLEDGED" if expected else "TV_KEEP_ADD_NOT_ACKNOWLEDGED"
        ready(read,lambda x:isinstance(x,Target) and x.shape==initial.shape and x.saved is not None
              and x.saved is not expected,why)
        note("DETAIL_FAVORITE_REMOVAL_CONFIRMED" if expected else "DETAIL_FAVORITE_ADD_CONFIRMED")

    with vod["catalog_server"](tv,mp4,mkv) as (origin,journal):
        if controls is not None:note("KEEP_CATALOG_SETUP_STARTED")
        owner=vod["show_catalog"](tv,origin,journal,lambda phase:note("CATALOG_"+phase)
                                   if controls is not None and phase in ("HOME_SOURCE_MENU","HOME_VOD_FOCUS","CATALOG_OPEN","CATEGORY_RESPONSE","CATEGORY_EXACT_CARD",
                                                "CATEGORY_CARD_FOCUS","DETAIL_OPEN","DETAIL_RESPONSE") else None)
        if controls is not None:note("KEEP_OWNED_DETAIL_READY")
        toggle(owner.pid,owner.window,False)
        catalog=back(owner.pid,"VideoActivity",owner.window,"VodActivity")
        home=back(owner.pid,"VodActivity",catalog,"HomeActivity")
        pane=enter(owner.pid,home)
        if controls is None:must_show_collection_card(owner.pid,pane,"TV_KEEP_ADDED_CARD_MISSING")
        else:observed(owner.pid,"KeepActivity",pane,"KP_CARD_PRESENT")
        report("ADDED_EXACT_SERIES_AND_SITE")
        pid,home=restart(owner.pid)
        pane=enter(pid,home)
        if controls is None:saved=must_show_collection_card(pid,pane,"TV_KEEP_RESTART_CARD_MISSING")
        else:observed(pid,"KeepActivity",pane,"KP_CARD_PRESENT")
        report("SAVED_CARD_IN_NEW_PROCESS")
        opened=journal.clock()
        if controls is None:tap("KeepActivity",pid,pane,saved)
        else:observed(pid,"KeepActivity",pane,"KP_CARD_OPEN")
        detail=wait(lambda: token("VideoActivity") if shell("pidof",pkg)==pid else None,"TV_KEEP_CARD_DID_NOT_OPEN",12)
        wait(lambda:journal.newly_completed("detail",opened),"TV_KEEP_FRESH_DETAIL_BODY_MISSING",15)
        report("SAVED_CARD_OPENED_NEW_DETAIL")
        toggle(pid,detail,True)
        pane=back(pid,"VideoActivity",detail,"KeepActivity")
        empty=lambda x:type(x) is tuple and x[0]=="EMPTY"
        if controls is None:ready(favorites(pid,pane),empty,"TV_KEEP_REMOVED_CARD_NOT_EMPTY")
        else:observed(pid,"KeepActivity",pane,"KP_EMPTY")
        pid,home=restart(pid)
        pane=enter(pid,home)
        if controls is None:ready(favorites(pid,pane),empty,"TV_KEEP_REMOVAL_NOT_PERSISTED")
        else:observed(pid,"KeepActivity",pane,"KP_EMPTY")
        report("REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART")
