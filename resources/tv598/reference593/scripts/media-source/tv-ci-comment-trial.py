"""Narrow P09 playback evidence using the standard, attested TV harness.

Only the pure fixture and helper are staged. A hosted caller must separately
attest Android, an exact signed stock APK, private namespace, and the case.
"""
import time


# Authored top comments start at 12, 17 and 22 seconds in the exact 36s clip.
# Bound the entire observed screenshot interval, with time on both sides where
# the marker must not exist. Do not change Java glyph size/colour thresholds.
TIMED_WINDOWS=((5200,11600,"EMPTY",15),(12000,27500,"NEW_BAND",23),
               (28700,34500,"EMPTY",17))
STALE_COLOURS={"OLD_BAND", "TWO_BANDS", "RED_UNSCOPED", "MIXED_UNSCOPED"}


def timed_overlay(tv,proof,codec,read,control,script,second,*,now,deadline,note):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    last=second
    started=now()
    for idx,(lo,hi,want,limit) in enumerate(TIMED_WINDOWS):
        cap=min(deadline-29,now()+limit)
        green_only=False
        reason=("P09_LEAD_CLEAR_UNWITNESSED","P09_TIMED_NEW_ONLY_OVERLAY_UNWITNESSED",
                "P09_TAIL_CLEAR_UNWITNESSED")[idx]
        def wire():
            current=script.wire_snapshot()
            if current!="P09_WIRE_NO_OLD_XML_AT_SAMPLE":
                note(current)
                raise tv["Stop"]("P09_OLD_XML_AFTER_EPISODE_CHANGE")
        def sample():
            nonlocal green_only
            wire()
            if now()>=cap:return None
            before=read()
            if before is None or not codec["same"](last,before) or not script.new_wire_ready():
                return None
            first=codec["guest_tick"](sh)
            if type(first) is not int or not 0<=first-before.updated<=4000 or now()>=cap:
                return None
            low=before.position+(first-before.updated)-750
            if low<lo or low+1510>hi:return None
            probe=control("COMMENT_TINT_DETAIL")
            end=codec["guest_tick"](sh)
            after=read()
            wire()
            if (after is None or not codec["same"](before,after) or type(end) is not int or now()>=cap or
                not 0<=end-first<=3300 or not before.updated<=after.updated<=end+10 or
                abs(after.position-before.position-(after.updated-before.updated))>750):
                return None
            high=before.position+(end+10-before.updated)+750
            if not lo<=low<=high<=hi:return None
            # This image is tied to the same actual playback clock; a nonmoving
            # or retimed publication cannot satisfy multiple phases.
            if proof["publication_pair"](last,after,now()-started)!="POSITION_ADVANCED":
                # API30 can skip >1 publish between the authored windows.
                # A continuously paced publication arriving during this image
                # may bridge that gap, but it must be independently later.
                elapsed=after.updated-last.updated
                moved=after.position-last.position
                if not (1000<=elapsed<=21500 and 1000<=moved and abs(elapsed-moved)<=1000 and
                        abs(1000*(now()-started)-elapsed)<=3800):return None
            raw=getattr(probe,"observation",None)
            code=raw.removeprefix("COMMENT_TINT_DETAIL_") if isinstance(raw,str) and raw.startswith("COMMENT_TINT_DETAIL_") else None
            if code in STALE_COLOURS:
                note(script.wire_snapshot())
                raise tv["Stop"]("P09_OPTICAL_"+code)
            if want=="EMPTY" and code in ("NEW_BAND","GREEN_UNSCOPED"):
                raise tv["Stop"](("P09_LEAD_COLOURED","","P09_TAIL_COLOURED")[idx])
            if want=="NEW_BAND" and code=="GREEN_UNSCOPED":
                green_only=True
            if code!=want:return None
            return after
        try:
            hit=wait(sample,reason,max(0.,cap-now()))
        except tv["Stop"] as failed:
            if str(failed)==reason:
                note(script.wire_snapshot())
                if green_only:raise tv["Stop"]("P09_OPTICAL_GREEN_UNSCOPED") from None
            raise
        req(hit is not None and now()<cap,reason)
        last=hit
        started=now()
    return last


def exercise(tv,vod,proof,codec,owner,inspect,key,controls,script,journal,report,*,deadline,now=time.monotonic,natural_since=None,note=lambda _:None,detailed_colours=False,timed_colours=False):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    e1,e2=vod["EPISODES"][:2]
    p1,p2=vod["MEDIA"][:2]
    req(95<=deadline-now()<=170,"P09_PLAYBACK_BUDGET_SCOPE")
    req(not timed_colours or detailed_colours is True,"P09_TIMED_COLOUR_SCOPE")

    def owned():
        req(now()<deadline-8,"P09_PLAYBACK_DEADLINE")
        owner.verify(tv,"P09_WRONG_APP_OWNER")

    def read(label):
        owned()
        raw=sh("dumpsys","media_session",timeout=4)
        sample=vod["observed_episode"](raw,label,proof)
        owned()
        return sample if codec["scope"](sample,int(owner.pid)) else None

    def control(mode):
        owned()
        result=controls(mode,timeout=5)
        owned()
        return result

    def fresh_before_key(path,when):
        # Distinguish earlier delivery from a general synthetic refusal;
        # this never grants credit for preloading, even if video would play.
        try:
            return journal.untouched_media_gate(path)
        except ValueError as denied:
            if str(denied)=="VOD_MEDIA_ALREADY_REQUESTED":
                raise tv["Stop"]("P09_"+when+"_MEDIA_PRECEDES_KEY") from None
            raise tv["Stop"]("P09_"+when+"_MEDIA_GATE_UNAVAILABLE") from None

    initial=wait(inspect,"P09_VIDEO_DETAIL_NOT_VISIBLE",8)
    vod["prime_detail"](tv,initial,inspect,key,lambda _:None)
    vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{e1})
    try:
        first_gate=fresh_before_key(p1,"E01")
    except tv["Stop"] as early:
        if (str(early)!="P09_E01_MEDIA_PRECEDES_KEY" or
                type(natural_since) is not float or not 0.<natural_since<=now()):
            raise
        # A normal catalogue transition can start playing before the planned
        # episode key. Require a whole response from this one navigation,
        # the held first lookup and advancing exact E01 PLAYING publications.
        # Do not send a redundant key or claim a post-key first delivery.
        def natural_first():
            if not script.held.is_set() or not journal.full_file_after(p1,natural_since):
                return None
            return read(e1)
        first=wait(natural_first,"P09_E01_EARLY_NETWORK_WITHOUT_OWNED_PLAYBACK",8)
        marked=now()
        wait(lambda:(hit if (hit:=natural_first()) is not None and codec["same"](first,hit)
                     and proof["publication_pair"](first,hit,now()-marked)=="POSITION_ADVANCED" else None),
             "P09_E01_EARLY_PLAYBACK_NOT_ADVANCING",8)
        note("P09_NATURAL_E01_PLAYING_BASELINE")
    else:
        key("DPAD_CENTER")
        wait(lambda:read(e1) if script.held.is_set() and journal.newly_started(p1,first_gate) else None,
             "P09_OLD_LOOKUP_OR_INITIAL_PLAYBACK_NOT_WITNESSED",13)
    report("P09_OLD_LOOKUP_HELD_AND_FIRST_PLAYING")
    vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{e2})
    req(read(e1) is not None and script.arm_next(first_playing=True,exact_episode_focused=True),
        "P09_OLD_LOOKUP_NOT_ISOLATED")
    second_gate=fresh_before_key(p2,"E02")
    key("DPAD_CENTER")
    req(script.key_result(True),"P09_NEW_EPISODE_DISPATCH_UNWITNESSED")
    second=wait(lambda:read(e2) if journal.newly_started(p2,second_gate) else None,
                "P09_NEW_EPISODE_PLAYBACK_NOT_WITNESSED",15)
    script.release.set()
    report("P09_SECOND_PLAYING_AND_DELAYED_FIRST_RELEASED")
    vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{e2})
    key("DPAD_CENTER")
    req(bool(control("OWNED_FULLSCREEN")),"P09_FULLSCREEN_UNWITNESSED")

    def rendered():
        before=read(e2)
        if before is None or not codec["same"](before,second) or not 3300<=before.position<=9100:
            return None
        probe=control("COMMENT_TINT_DETAIL" if detailed_colours else "COMMENT_TINT")
        after=read(e2)
        if after is None or not codec["same"](before,after) or not before.position<=after.position<=9450:
            return None
        if not 250<=after.position-second.position<=10000:
            return None
        value=getattr(probe,"observation",None)
        if detailed_colours is True:
            # Rejected colours still fail; optionally distinguish the
            # optical result from the old XML request/body at this instant.
            failed={
                "COMMENT_TINT_DETAIL_OLD_BAND":"P09_OPTICAL_OLD_BAND",
                "COMMENT_TINT_DETAIL_TWO_BANDS":"P09_OPTICAL_TWO_BANDS",
                "COMMENT_TINT_DETAIL_GREEN_UNSCOPED":"P09_OPTICAL_GREEN_UNSCOPED",
                "COMMENT_TINT_DETAIL_RED_UNSCOPED":"P09_OPTICAL_RED_UNSCOPED",
                "COMMENT_TINT_DETAIL_MIXED_UNSCOPED":"P09_OPTICAL_MIXED_UNSCOPED",
            }
            if value in failed:
                note(script.wire_snapshot())
                raise tv["Stop"](failed[value])
            ready=value=="COMMENT_TINT_DETAIL_NEW_BAND"
        else:
            if value in ("COMMENT_TINT_OLD","COMMENT_TINT_MIXED_OR_OVERSIZED"):
                raise tv["Stop"]("P09_STALE_OR_UNSCOPED_COLOUR")
            ready=value=="COMMENT_TINT_NEW"
        if ready and script.complete_lookup and script.complete_new:
            if detailed_colours is True:
                wire=script.wire_snapshot()
                if wire!="P09_WIRE_NO_OLD_XML_AT_SAMPLE":
                    note(wire)
                    raise tv["Stop"]("P09_OLD_XML_AFTER_EPISODE_CHANGE")
            return after
        return None

    if timed_colours is True:
        timed_overlay(tv,proof,codec,lambda:read(e2),control,script,second,
                      now=now,deadline=deadline,note=note)
    else:
        wait(rendered,"P09_TIMED_NEW_ONLY_OVERLAY_UNWITNESSED",15)
    report("P09_SCOPED_NEW_COLOUR_ON_ADVANCING_SECOND")
    req(bool(control("OWNED_FULLSCREEN")),"P09_EXIT_SURFACE_NOT_WITNESSED")
    key("BACK")
    detail=wait(inspect,"P09_DETAIL_NOT_RESTORED",7)
    req(e2 in detail.order and detail==inspect(),"P09_DETAIL_REPLACED")
    key("BACK")
    def released():
        if sh("pidof",vod["PKG"],timeout=3)!=owner.pid:
            return False
        if not (vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")):
            return False
        raw=sh("dumpsys","media_session",timeout=4)
        if not raw.startswith("MEDIA SESSION SERVICE (dumpsys media_session)"):
            return False
        state=proof["parse"](raw,vod["SHOW"])
        return state.status=="SESSION_MISSING" or state.active is False and state.status in ("NONE","STOPPED")
    req(bool(wait(released,"P09_NORMAL_RELEASE_UNWITNESSED",8)) and script.prove(
        second_episode_advancing=True,owned_new_overlay=True,stale_old_absent=True,normal_stop=True),
        "P09_COMMENT_SCOPE_INCOMPLETE")
    report("P09_NORMAL_BACK_RELEASE")
    return True
