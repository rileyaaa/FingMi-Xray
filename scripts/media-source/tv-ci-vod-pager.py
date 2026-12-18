"""Ordinary TV D-pad paging via a disposable, authored catalog only."""
from pathlib import Path
import re
import runpy
import socket
import time
from types import SimpleNamespace

P=runpy.run_path(str(Path(__file__).with_name("tv-ci-vod-pager-fixture.py")))
ROWS=P["ROWS"]
ROOT=P["ROOT"]


def rank(view):
    if (type(view) is not tuple or len(view)!=4 or any(type(n) is not int for n in view)
            or not 1<=view[0]<=view[2]<=view[1]<=2 or not 0<=view[3]<ROWS):
        return None
    return (view[2]-1)*ROWS+view[3]


def navigate(io,journal,report,*,anchor,deadline):
    """Bound all inputs by exact owned focus. Never count missing/blocked keys."""
    wait,req,Stop=io.wait,io.require,io.Stop
    pinned=None
    sent_down=False
    def observation():
        view=io.read()
        if (view is None or type(view.window) is not int or not 0<=view.window<=2147483647 or
                type(view.header) is not bool or type(view.top) is not int or not 0<=view.top<=4096 or
                rank(view.cards) is None):
            return None
        return view
    def acquire():
        view=observation()
        if view is None:return None
        req(view.window==pinned.window,"V02_CONTENT_WINDOW_REPLACED")
        # Same actual Activity/PID is checked independently by the caller
        # before and after each read. Also require this same helper window,
        # proof of the original visible entitled category, a Down already
        # sent by this monitor, and a measured upward pager relayout.
        if view.header:
            return view.cards if view.top==pinned.top else None
        return view.cards if sent_down and pinned.top-view.top>=12 else None
    def focus(view,action):
        return P["Focus"](io.owner,P["NAMES"][view[2]][view[3]],True,action,io.now())
    def page_sent(p):
        return any(page==p and t>=anchor for page,t in journal.snapshot()[1])
    def has_multiple_or_extra():
        got=[p for p,t in journal.snapshot()[0] if t>=anchor]
        return bool(got and (max(got)>3 or len(set(got))!=len(got)))

    def move(before,key):
        nonlocal sent_down
        req(io.now()+11<deadline and not has_multiple_or_extra(),"V02_DUPLICATE_PAGE_OR_DEADLINE")
        req(acquire()==before,"V02_FOCUS_REPLACED")
        io.key(key)
        if key=="DPAD_DOWN":sent_down=True
        old=rank(before)
        observations=set()
        def verify_move():
            after=acquire()
            nex=rank(after)
            if nex is None or nex==old:
                observations.add("UNAVAILABLE" if nex is None else "STATIONARY")
                return None
            jump=nex-old
            good=(1<=jump<=12 if key=="DPAD_DOWN" else -12<=jump<=-1 if key=="DPAD_UP" else jump==1)
            req(good and not has_multiple_or_extra(),"V02_UNEXPECTED_FOCUS_DIRECTION_OR_PAGE")
            return after
        try:
            return wait(verify_move,"V02_FOCUS_MOVE_UNWITNESSED",5)
        except Stop as mismatch:
            if str(mismatch)!="V02_FOCUS_MOVE_UNWITNESSED":
                raise
            if observations=={"UNAVAILABLE"}:
                raise Stop("V02_POST_KEY_READBACK_UNAVAILABLE") from None
            if observations=={"STATIONARY"}:
                raise Stop("V02_POST_KEY_FOCUS_STATIONARY") from None
            raise  # Mixed observations: retain the original bounded failure.

    pinned=wait(lambda:(v if (v:=observation()) is not None and v.header and v.cards[2]==1 and page_sent(1) else None),
                "V02_FIRST_PAGE_NOT_WITNESSED",10)
    original=focus(pinned.cards,False)
    report("EXACT_FIRST_PAGE_VISIBLE_AND_REQUESTED")
    view=pinned.cards
    stride=0
    remaining=38
    while view[2]==1 and remaining>0:
        change=move(view,"DPAD_DOWN")
        stride=max(stride,rank(change)-rank(view))
        view=change
        remaining-=1
    req(view[2]==2 and page_sent(2) and 1<=stride<=12,"V02_SECOND_PAGE_NOT_WITNESSED")
    second=focus(view,False)
    report("EXACT_NEW_PAGE_VISIBLE_AFTER_REMOTE_FOCUS")
    while rank(view)<2*ROWS-stride and remaining>0:
        change=move(view,"DPAD_DOWN")
        stride=max(stride,rank(change)-rank(view))
        view=change
        remaining-=1
    while rank(view)<2*ROWS-1 and remaining>0:
        view=move(view,"DPAD_RIGHT")
        remaining-=1
    req(rank(view)==2*ROWS-1,"V02_EXACT_TERMINAL_ROW_NOT_WITNESSED")
    wait(lambda:page_sent(3),"V02_DECLARED_EMPTY_TERMINAL_UNWITNESSED",10)
    tail=focus(view,False)
    actions=[]
    for _ in range(3):
        moved=move(view,"DPAD_UP")
        req(moved[2]==2,"V02_TERMINAL_RETURN_WRONG_PAGE")
        again=move(moved,"DPAD_DOWN")
        req(again==view,"V02_TERMINAL_RETURN_WRONG_CARD")
        actions.append(focus(again,True))
    io.delay(1.8)
    req(acquire()==view,"V02_FOCUS_REPLACED")
    result=P["classify"](journal,original,second,tail,actions,anchor=anchor)
    req(result=="V02_EXACT_VISIBLE_PAGES_AND_EMPTY_TERMINAL",result)
    report("DECLARED_EMPTY_TERMINAL_NO_EXTRA_AFTER_THREE_RETURNS")
    return True


def run(tv,vod,controls,report,*,deadline):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    clock=time.monotonic
    receipt=tv.get("REPORT")
    req(receipt is not None and callable(controls) and type(deadline) is float and deadline-clock()>=170
        and {name for _,name in socket.if_nameindex()}=={"lo"},"V02_PAGING_SCOPE")
    state=receipt.load()
    row=state["tests"].get("arm64-v8a",{})
    req(state["identity"]==receipt.who and receipt.who["attempt"]=="1"
        and state["v"] in (tv["CI"]["PAGING_VERSION"],tv["CI"]["NATURAL_VERSION"])
        and "V02_CATEGORY" in tv["CI"]["case_order"](state["v"]) and state["phase"]=="ANDROID_READY"
        and row.get("install")=="VERIFIED" and row["cases"].get("V02_CATEGORY")=="STARTED","V02_PAGING_SCOPE")
    with P["loopback"](tv,vod["synthetic_poster"]()) as (origin,journal):
        start=clock()
        tv["settings"]()
        tv["open_option"]("vod")
        entry=tv["playlist_entry"]("VOD_PAGING_BEFORE_INPUT")
        desired=origin+P["CONFIG"]
        empty={"","Please enter the config…","請輸入配置…","请输入配置…"}
        req(entry.get("text","") in (empty|{desired}),"V02_PAGING_SOURCE_NOT_FRESH")
        if entry.get("text","")!=desired:
            tv["tap"](entry)
            sh("input","text","h")
            sh("input","text",desired[7:])
        req(tv["playlist_entry"]("VOD_PAGING_AFTER_INPUT").get("text")==desired,"V02_PAGING_SOURCE_NOT_CONFIRMED")
        tv["open_option"]("positive")
        wait(lambda:journal.has("config"),"V02_PAGING_NO_CONFIG",15)
        tv["key"]("BACK")
        wait(lambda:tv["focus"]("HomeActivity") and journal.has("home"),"V02_PAGING_NO_HOME",20)

        pid=sh("pidof",vod["PKG"],timeout=3)
        home=vod["current_window"](tv,"HomeActivity")
        req(re.fullmatch(r"[1-9][0-9]{0,9}",pid) is not None and home is not None,"V02_HOME_OWNER_UNWITNESSED")
        def verify(view,token):
            req(sh("pidof",vod["PKG"],timeout=3)==pid and vod["current_window"](tv,view)==token,"V02_WINDOW_REPLACED")
        def home_owner():
            verify("HomeActivity",home)
        def home_read():
            home_owner()
            shape=vod["home_state"](tv["ui"](),source=ROOT)
            home_owner()
            return shape
        vod["acquire_home_vod"](tv,home_read,home_owner,lambda _unused:None)
        home_owner()
        req(not journal.snapshot()[0],"V02_ADAPTIVE_PAGE_PREFETCH_OUTSIDE_CATALOG")
        vod["dpad_key"](tv,"DPAD_CENTER","V02_OPEN_KEY_UNCONFIRMED")
        window=wait(lambda:vod["current_window"](tv,"VodActivity") if sh("pidof",vod["PKG"],timeout=3)==pid else None,
                    "V02_PAGE_ACTIVITY_UNWITNESSED",12)
        def owned():
            verify("VodActivity",window)
        def card():
            owned()
            _,shape=vod["category_card"](tv["ui"](),category=ROOT,show=P["NAMES"][1][0])
            owned()
            return shape
        selected=wait(card,"V02_PAGE_FIRST_ROW_UNWITNESSED",12)
        req(card()==selected and selected.focus in ("tab","card"),"V02_PAGE_FIRST_ROW_CHANGED")
        def key(name):
            owned()
            vod["dpad_key"](tv,name,"V02_DPAD_KEY_UNCONFIRMED")
        if selected.focus=="tab":key("DPAD_DOWN")
        def read():
            owned()
            obtained=controls("VOD_PAGER",timeout=4)
            owned()
            return obtained.snapshot if obtained else None
        navigate(SimpleNamespace(wait=wait,require=req,Stop=tv["Stop"],read=read,key=key,owner=(pid,window),now=clock,delay=time.sleep),
                 journal,report,anchor=start,deadline=deadline)
        # Back first moves a scrolled category to the top. Never send the
        # second unless the same owned category visibly returned to page one.
        key("BACK")
        def after_back():
            if sh("pidof",vod["PKG"],timeout=3)!=pid:return None
            if vod["current_window"](tv,"HomeActivity") is not None:return "HOME"
            if vod["current_window"](tv,"VodActivity")==window and card() is not None:return "OWNED_TOP"
            return None
        moved=wait(after_back,"V02_BACK_NOT_WITNESSED",7)
        if moved=="OWNED_TOP":
            req(after_back()==moved,"V02_BACK_OWNER_CHANGED")
            key("BACK")
            wait(lambda:after_back()=="HOME","V02_HOME_RETURN_NOT_WITNESSED",8)
        report("NORMAL_BACK_TO_ORIGINAL_HOME")
    return True
