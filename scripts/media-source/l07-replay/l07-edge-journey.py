"""Test-only TV replay edges using fixed synthetic data and ordinary D-pad controls.

No device, network listener, or package manager is contacted when imported.
Existing scope-attested Actions runner will provide the guest and harness.
"""
import math
from pathlib import Path
import runpy
import time

F=runpy.run_path(str(Path(__file__).with_name("l07-edge-fixture.py")))
A,B,XML=F["A"],F["B"],F["XML"]
EMPTY=("EMPTY_XML_AND_STATION_LIVE","RIGHT_KEEPS_CHANNEL_LIST_AND_SAME_LIVE","EMPTY_NORMAL_EXIT")
ARCHIVE=("OWNED_ARCHIVE_DISTINCT_BODY_AND_PROGRESS","ONE_FORWARD_SEEK_SAME_ARCHIVE",
         "EXPLICIT_LINE_ALTERNATE_LIVE_AND_LABEL","ALTERNATE_NORMAL_EXIT")
MIN_EMPTY=95
MIN_ARCHIVE=182

def advancing(first,second):
    a,x=first; b,y=second;delta=b-a
    return .30<=delta<=6 and 200<=y-x<=int(delta*1000)+1200

def one_seek(before,after,dispatched):
    a,x=before;b,y=after
    if not (a<=dispatched<b and 0<b-a<=9):
        return False
    # Known 10-second TV arrow. Count a new publication in the +10s band;
    # natural progression, preview artwork, stale prior-session samples
    # and position resets are explicitly insufficient.
    gain=(y-x)-int((b-a)*1000)
    return 7400<=gain<=12400

def exercise(tv,guide,vod,numeric,lines,controls,lease,report,*,empty,deadline,clock=time.monotonic):
    """lease owns one previously configured synthetic feed, no shared ADB bypass."""
    req,wait=tv["require"],tv["wait"]
    req(type(empty) is bool and type(deadline) is float and math.isfinite(deadline),"L07_EDGE_SCOPE")
    minimum=MIN_EMPTY if empty else MIN_ARCHIVE
    if deadline-clock()<minimum:return False
    origin,host=lease
    journal=host.ledger
    archive=journal.f.archive
    req((archive is None) is empty,"L07_EDGE_FIXTURE_SCOPE")

    def open_start():
        # The existing device adapter supplies this normal source setting.
        tv["select_playlist"](origin,host)
        return wait(lambda:guide["live_owner"](tv),"L07_EDGE_INITIAL_OWNER",12)

    start=clock();owner=open_start()
    def owned():
        req(journal.live(),"L07_EDGE_UNEXPECTED_ROUTE_ATTEMPT")
        req(owner is not None and deadline-clock()>=10 and guide["live_owner"](tv)==owner,
            "L07_EDGE_OWNER_OR_TIME")
    def key(keycode):
        owned();vod["dpad_key"](tv,keycode,"L07_EDGE_KEY_UNACKNOWLEDGED");owned()
    def overlay(mode,timeout=7):
        owned();seen=controls(mode,timeout=timeout);owned()
        req(bool(seen),"L07_EDGE_"+mode+"_UNWITNESSED")
    def pos():
        owned();s=tv["d07_session"]();at=clock();owned()
        return (at,s[2]) if type(s) is tuple and len(s)==3 and s[:2]==("0",3) and type(s[2]) is int and 0<=s[2]<=160000 else None
    def pair(cut,tag,extra=lambda _p:True):
        first=wait(lambda:(p if ((p:=pos()) is not None and p[0]>=cut and extra(p)) else None),tag,9)
        def next_time():
            after=pos()
            return (first,after) if after and advancing(first,after) and extra(after) else None
        return wait(next_time,tag,7)
    def full(path,cut,tag):
        wait(lambda:(owned() is None and journal.fresh(path,cut)),tag,12)
    def initial_drawer():
        lines["await_clear"](wait,controls,owned,"L07_EDGE_FULLSCREEN_INITIAL")
        overlay("LG_PLAYER");overlay("LNAV")
        key("DPAD_CENTER");overlay("LG_LIST")
    def exit_same():
        numeric["exit_without_overlay"](tv,controls,str(owner[0]),deadline=deadline,clock=clock,station="0")
        req(clock()<deadline,"L07_EDGE_DEADLINE")

    full(F["FEED"],start,"L07_EDGE_FEED_BODY")
    full(XML,start,"L07_EDGE_XML_BODY")
    full(A,start,"L07_EDGE_PRIMARY_BODY")
    play=pair(start,"L07_EDGE_LIVE_POSITION")
    req(journal.no_request(B,archive),"L07_EDGE_UNEXPECTED_EARLY_BODY")
    initial_drawer()
    if empty:
        report(EMPTY[0])
        key("DPAD_RIGHT")                 # Empty source: channel drawer must remain.
        overlay("LG_LIST")
        same=pair(play[-1][0],"L07_EDGE_EMPTY_CHANGED_STATION",lambda p:p[1]>play[-1][1])
        overlay("LG_LIST"); req(journal.no_request(B),"L07_EDGE_EMPTY_REOPENED_ROUTE")
        key("BACK");overlay("LG_PLAYER")
        now=pos()
        req(now is not None and now[1]>=same[-1][1] and
            now[1]-play[-1][1]<=int((now[0]-play[-1][0])*1000)+1400,"L07_EDGE_EMPTY_BACK_CLOCK")
        report(EMPTY[1]);exit_same();report(EMPTY[2]);return True

    key("DPAD_RIGHT");overlay("LR_PAST")
    old=pos()
    req(old is not None and journal.no_request(B,archive),"L07_EDGE_ARCHIVE_ALREADY_REQUESTED")
    choose=clock();key("DPAD_CENTER")
    full(archive,choose,"L07_EDGE_ARCHIVE_BODY")
    after=pair(choose,"L07_EDGE_ARCHIVE_POSITION",lambda p:p[1]+250<old[1])
    overlay("LG_PLAYER")
    report(ARCHIVE[0])

    known=pair(after[-1][0],"L07_EDGE_ARCHIVE_PRE_SEEK")[1]
    overlay("LNAV")
    before=pos();req(before is not None and before[1]>=known[1],"L07_EDGE_SEEK_PRE_POSITION")
    cut=clock();key("DPAD_RIGHT")           # One short physical seek, not a rewrite or adb transport command.
    witness=pair(cut,"L07_EDGE_SEEK_ADVANCE",lambda p:one_seek(before,p,cut))
    req(journal.no_request(B),"L07_EDGE_SEEK_SWAPPED_LINE")
    report(ARCHIVE[1])

    # While the short archive is still well before its end, open the same
    # proven L04 control. Return to a different live line is part of the
    # explicit product action and not an automatic replay completion.
    lines["await_clear"](wait,controls,owned,"L07_EDGE_ARCHIVE_OVERLAY")
    one=pos()
    req(one is not None and one[1]>=witness[-1][1] and one[1]<48000 and journal.no_request(B),
        "L07_EDGE_ARCHIVE_TIME_OR_BACKUP_ADMISSION")
    calibrate=lambda:numeric["clock_read"](tv["shell"],clock)
    first=calibrate();req(first is not None,"L07_EDGE_LINE_CLOCK")
    action=controls("LIVE_LINE_SELECT_REMOTE",timeout=9);owned()
    req(action and type(getattr(action,"guest_ms",None)) is int,"L07_EDGE_LINE_ACTIVATION")
    last=calibrate();edge=lines["click_latest"](first,last,action.guest_ms)
    req(edge is not None,"L07_EDGE_LINE_TIME")
    full(B,edge,"L07_EDGE_BACKUP_BODY")
    pair(edge,"L07_EDGE_BACKUP_LIVE_CLOCK",lambda p:p[1]+250<one[1])
    lines["await_clear"](wait,controls,owned,"L07_EDGE_BACKUP_OVERLAY")
    overlay("LIVE_LINE_READ_REMOTE",timeout=9)
    report(ARCHIVE[2]);exit_same();report(ARCHIVE[3]);return True
