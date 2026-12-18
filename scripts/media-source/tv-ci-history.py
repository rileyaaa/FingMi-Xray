"""TV navigation for a fresh, run-owned Android emulator's VOD persistence test."""
from dataclasses import dataclass

HISTORY = {"History", "最近觀看", "最近观看"}
RECOMMEND = {"Recommend", "更新推薦", "更新推荐"}
POSITION_FLOOR_MS = 12_000
POSITION_MARGIN_MS = 2_500
REOPEN_PROOF_SECONDS = 7.0
LEAVE_PROOF_SECONDS = 5.0


@dataclass(frozen=True)
class HistoryCard:
    layout: tuple
    focused: bool


def live_card(vod, nodes):
    rows = vod["resource"](nodes, "recycler")
    if rows is None:
        return None
    all_nodes = set(rows.iter("node"))
    header = vod["exact_text"](all_nodes, "text", HISTORY)
    if header is None:
        return None
    inside, bounds = vod["in_rect"], vod["bounds"]
    recommendations=[n for n in all_nodes if vod["belongs"](n,"text")
                     and vod["visible"](n) and n.get("text") in RECOMMEND]
    if len(recommendations)>1:
        return None
    recommend=recommendations[0] if recommendations else None
    bottom = bounds(recommend)[1] if recommend is not None else bounds(rows)[3]
    selections = []
    for row in all_nodes:
        if (row.get("package")!=vod["PKG"] or not vod["visible"](row)
                or (not vod["belongs"](row,"row_content") and row.get("class")!=vod["MENU_ROW"])
                or not inside(bounds(rows), bounds(row))
                or not bounds(header)[3] <= bounds(row)[1] < bounds(row)[3] <= bottom):
            continue
        candidate = vod["scoped_pick"](row, "name", {vod["SHOW"]}, (bounds(header),))
        if candidate is not None and candidate.owner.get("focusable") == "true":
            # HistoryPresenter renders the saved episode in this exact card.
            # The identical series title in Recommendations is not a receipt.
            remark=vod["exact_text"](candidate.owner.iter("node"),"remark",{vod["EPISODES"][1]})
            if remark is not None and inside(bounds(candidate.owner),bounds(remark)):
                selections.append(candidate)
    if len(selections) != 1:
        return None
    picked = selections[0]
    active = vod["one"](n for n in nodes if n.get("focused") == "true")
    return HistoryCard(picked.shape, active is picked.owner)


def position_continuity(saved, sample, wall, *, exit_seconds=0.0):
    """A clock starting from zero must not be able to catch up into this grant."""
    if (saved < POSITION_FLOOR_MS or not 0 <= wall <= REOPEN_PROOF_SECONDS
            or not 0 <= exit_seconds <= LEAVE_PROOF_SECONDS):
        return False
    if sample is None or sample.status != "PLAYING":
        return False
    if sample.speed is None or not 0.95 <= sample.speed <= 1.05 or sample.position is None:
        return False
    floor = saved - POSITION_MARGIN_MS
    return (floor > wall * 1000 and floor <= sample.position
            <= saved + ((wall+exit_seconds) * 1_100) + POSITION_MARGIN_MS)


def back_to(tv,vod,pid,activity,verify):
    verify()
    vod["dpad_key"](tv,"BACK","TV_HISTORY_BACK_KEY")
    def window():
        tv["require"](tv["shell"]("pidof",vod["PKG"])==pid,"TV_HISTORY_EXIT_OWNER_REPLACED")
        return vod["current_window"](tv,activity)
    return tv["wait"](window,"TV_HISTORY_BACK_DESTINATION_UNWITNESSED",LEAVE_PROOF_SECONDS)


def run(tv, vod, proof, mp4, mkv, controls, report, *, note=lambda _: None):
    req, wait, shell = tv["require"], tv["wait"], tv["shell"]
    pkg, label, media = vod["PKG"], vod["EPISODES"][1], vod["MEDIA"][1]

    def home_context(pid):
        win = wait(lambda: vod["current_window"](tv, "HomeActivity"),
                   "TV_HISTORY_HOME_WINDOW", 12)
        def own():
            req(shell("pidof",pkg)==pid and vod["current_window"](tv,"HomeActivity")==win,
                "TV_HISTORY_HOME_REPLACED")
        def read():
            own()
            nodes = tv["ui"]()
            own()
            return nodes
        return own, read

    with vod["catalog_server"](tv, mp4, mkv) as (origin,journal):
        owner = vod["show_catalog"](tv, origin, journal, lambda _: None)
        inspect, key = vod["direct_detail"](tv, owner, controls, note)
        first = wait(inspect,"TV_HISTORY_DETAIL_UNAVAILABLE",12)
        vod["prime_detail"](tv,first,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        opened = journal.gate(media)
        key("DPAD_CENTER")
        vod["advance_episode"](tv,proof,label,owner,lambda:journal.follows(media,opened))
        report("EPISODE_TWO_INITIAL_REAL_PLAY")

        def read(owned=owner):
            owned.verify(tv,"TV_HISTORY_VIDEO_REPLACED")
            raw = shell("dumpsys","media_session")
            sample = vod["observed_episode"](raw,label,proof)
            owned.verify(tv,"TV_HISTORY_VIDEO_REPLACED")
            if sample is not None:
                req(sample.owner[0]==int(owned.pid),"TV_HISTORY_SESSION_OWNER")
            return sample

        before = wait(lambda: (p if (p:=read()) is not None and p.status=="PLAYING" and
                                     p.position>=POSITION_FLOOR_MS else None),
                      "TV_HISTORY_INITIAL_POSITION",22)
        # Leaving via the TV Activity's own Back is the persistence path.
        # A device-wide media-button route is not a precondition for history.
        detail=inspect()
        req(detail is not None and detail.focus is not None and detail.order.count(label)==1
            and detail.focus[0] in (*vod["ALLOWED_ROWS"],"video"),
            "TV_HISTORY_EXIT_DETAIL_FOCUS_UNWITNESSED")
        anchor=read()
        req(anchor is not None and anchor.owner==before.owner and anchor.record_tag==before.record_tag
            and anchor.position>=before.position and anchor.updated>=before.updated,
            "TV_HISTORY_EXIT_BASELINE_CHANGED")
        start_leave=journal.clock()
        catalog=back_to(tv,vod,owner.pid,"VodActivity",lambda:owner.verify(tv,"TV_HISTORY_VIDEO_REPLACED"))
        exit_seconds=journal.clock()-start_leave
        req(0<=exit_seconds<=LEAVE_PROOF_SECONDS,"TV_HISTORY_EXIT_TIME_NOT_BOUNDED")
        report("OWNED_BACK_LEFT_NONZERO_EPISODE")
        def verify_catalog():
            req(vod["current_window"](tv,"VodActivity")==catalog and shell("pidof",pkg)==owner.pid,
                "TV_HISTORY_CATALOG_REPLACED")
        back_to(tv,vod,owner.pid,"HomeActivity",verify_catalog)
        old_home, old_read = home_context(owner.pid)
        wait(lambda:live_card(vod,old_read()),"TV_HISTORY_OLD_CARD_MISSING",12)
        old_home()
        report("HISTORY_VISIBLE_AFTER_ORDINARY_BACK")
        # Only the attested disposable job package is force-stopped; no data clear or SQL writes.
        stopped=shell("am","force-stop",pkg,timeout=6,check=False)
        req(stopped.returncode==0 and not stopped.stdout.strip(),"TV_HISTORY_PROCESS_STOP_NOT_ACKNOWLEDGED")
        wait(lambda:not shell("pidof",pkg,timeout=5,check=False).stdout.strip(),"TV_HISTORY_OLD_PROCESS_LINGERING",8)
        tv["start"]()
        pid=shell("pidof",pkg)
        req(pid!=owner.pid and pid.isascii() and pid.isdecimal() and 0<int(pid)<10**10,
            "TV_HISTORY_FRESH_PROCESS_UNWITNESSED")
        home, home_read=home_context(pid)
        card=wait(lambda:live_card(vod,home_read()),"TV_HISTORY_PERSISTED_CARD_MISSING",12)
        req(live_card(vod,home_read())==card,"TV_HISTORY_PERSISTED_CARD_CHANGED")
        report("HISTORY_VISIBLE_IN_NEW_PROCESS")
        if not card.focused:
            vod["acquire_home_vod"](tv,lambda:vod["home_state"](home_read()),home,lambda _:None)
            home()
            vod["dpad_key"](tv,"DPAD_DOWN","TV_HISTORY_FOCUS_KEY")
            card=wait(lambda: (state if (state:=live_card(vod,home_read())) is not None and state.focused else None),
                      "TV_HISTORY_CARD_FOCUS_UNWITNESSED",6)
        req(live_card(vod,home_read())==card and card.focused,"TV_HISTORY_TARGET_UNSTABLE")
        home()
        start=journal.clock()
        vod["dpad_key"](tv,"DPAD_CENTER","TV_HISTORY_OPEN_KEY")
        win=wait(lambda:vod["current_window"](tv,"VideoActivity"),"TV_HISTORY_PERSISTED_OPEN",8)
        incoming=vod["DetailOwner"](pid,win)
        def restored():
            incoming.verify(tv,"TV_HISTORY_RESTORED_OWNER_REPLACED")
            elapsed=journal.clock()-start
            req(elapsed<=REOPEN_PROOF_SECONDS,"TV_HISTORY_RESUME_OUTSIDE_PROOF_BUDGET")
            if not journal.newly_completed("detail",start) or not journal.newly_completed(media,start):
                return None
            p=read(incoming)
            elapsed=journal.clock()-start
            return (p,journal.clock()) if position_continuity(anchor.position,p,elapsed,exit_seconds=exit_seconds) else None
        baseline, stamp = wait(restored,"TV_HISTORY_NONZERO_POSITION_NOT_RESTORED",REOPEN_PROOF_SECONDS)
        report("NEW_DETAIL_AND_EPISODE_BODY_AT_RESTORED_POSITION")
        def progress_after_restore():
            p=read(incoming)
            if p is None:
                return False
            req((p.owner,p.record_tag)==(baseline.owner,baseline.record_tag),"TV_HISTORY_RESTORED_SESSION_REPLACED")
            req(p.position>=baseline.position-150,"TV_HISTORY_RESTORED_POSITION_REWOUND")
            return proof["publication_pair"](baseline,p,journal.clock()-stamp)=="POSITION_ADVANCED"
        wait(progress_after_restore,"TV_HISTORY_RESTORED_POSITION_NOT_ADVANCING",10)
        report("RESTORED_EPISODE_REAL_POSITION_ADVANCED")
        back_to(tv,vod,pid,"HomeActivity",lambda:incoming.verify(tv,"TV_HISTORY_RESTORED_OWNER_REPLACED"))
        def released():
            scope=proof["parse"](shell("dumpsys","media_session"),vod["SHOW"])
            return scope.status=="SESSION_MISSING" or scope.active is False or scope.status in ("NONE","STOPPED")
        wait(released,"TV_HISTORY_RESTORED_SESSION_NOT_RELEASED",8)
        report("NORMAL_BACK_RESTORED_SESSION_RELEASED")
