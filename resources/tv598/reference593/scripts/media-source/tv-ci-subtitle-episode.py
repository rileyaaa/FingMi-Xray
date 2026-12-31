"""Proposed P08 sidecar-only playback exercise for an already-owned TV case.

This module never starts a runner, emulator, or ADB by itself. The caller
must attest an original TV test APK and read fresh preload-off/EXO UI.
"""
import time


def run(tv,vod,proof,codec,cue,fixture,owner,inspect,key,controls,gate,report,
        *,deadline,preload_off,engine_exo,now=time.monotonic,sleep=time.sleep):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    e1,e2,e3=vod["EPISODES"]
    req(fixture["TITLE"]==(e1,e2,e3),"SRT_EPISODE_FIXTURE_SCOPE")
    req(preload_off is True and engine_exo is True,"SRT_PLAYBACK_SETTINGS_UNVERIFIED")
    req(125<=deadline-now()<=175,"SRT_PLAYBACK_WINDOW_OUT_OF_SCOPE")

    def owned():
        req(now()<deadline-4,"SRT_DEADLINE")
        owner.verify(tv,"SRT_VIDEO_WINDOW_REPLACED")

    def observed(title):
        owned()
        result=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),title,proof)
        owned()
        return result if codec["scope"](result,int(owner.pid)) else None

    def control(name,timeout):
        owned()
        result=controls(name,timeout=min(timeout,max(1,int(deadline-now()-4))))
        owned()
        return result

    def recover_detail(baseline):
        def from_original():
            current=observed(e1)
            if current is None or not codec["same"](baseline,current):
                return None
            view=inspect()
            return view if view is not None and view.focus is not None else None

        detail=from_original()
        if detail is None:
            # The first episode may move focus to its real fullscreen
            # surface. Only back out of a doubly attested fullscreen on the
            # same still-playing episode; don't press toward a guessed row.
            if control("OWNED_FULLSCREEN",4) and control("OWNED_FULLSCREEN",4):
                current=observed(e1)
                req(current is not None and codec["same"](baseline,current),"SRT_E01_FULLSCREEN_SESSION_CHANGED")
                key("BACK")
            detail=wait(from_original,"SRT_E01_RETURN_DETAIL_FOCUS_UNWITNESSED",8)
        req(detail==from_original(),"SRT_E01_RETURN_DETAIL_REPLACED")
        vod["prime_detail"](tv,detail,inspect,key,lambda _:None)

    def focus(label):
        owned()
        before,exact=vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        req(before==exact and exact.focus is not None and exact.focus[:2]==("episode",label),
            "SRT_EPISODE_FOCUS_REPLACED")
        owned()

    first=wait(inspect,"SRT_DETAIL_NOT_WITNESSED",8)
    vod["prime_detail"](tv,first,inspect,key,lambda _:None)
    focus(e1)
    key("DPAD_CENTER")
    baseline=wait(lambda:observed(e1) if gate.warm_first() else None,"SRT_FIRST_SIDECAR_NOT_WITNESSED",15)
    report("SRT_E01_BASELINE","VERIFIED")
    recover_detail(baseline)
    focus(e2)
    req(gate.arm(observed(e1) is not None,True,preload_off=preload_off),"SRT_E02_ARM_REFUSED")
    key("DPAD_CENTER")
    req(gate.key_ack(True),"SRT_E02_KEY_ACK_MISSING")
    target=wait(lambda:observed(e2) if gate.delivered_second() else None,
                "SRT_E02_PLAYBACK_AND_SIDECAR_UNWITNESSED",16)
    report("SRT_E02_WIRE_AND_TITLE","VERIFIED")
    focus(e2)
    key("DPAD_CENTER")
    req(bool(control("OWNED_FULLSCREEN",5)),"SRT_E02_FULLSCREEN_UNWITNESSED")
    previous=target
    def snapshot():
        nonlocal previous
        sample=observed(e2)
        if (sample is None or not codec["same"](target,sample) or sample.speed!=1. or
            sample.updated<previous.updated or sample.position<previous.position or
            (sample.updated==previous.updated and sample.position!=previous.position)):
            return None
        previous=sample
        return sample
    anchor=snapshot()
    req(anchor is not None,"SRT_E02_PRE_PROGRESS_UNWITNESSED")
    start=now()
    advanced=wait(lambda:hit if (hit:=snapshot()) is not None and
                  proof["publication_pair"](anchor,hit,now()-start)=="POSITION_ADVANCED" else None,
                  "SRT_E02_PROGRESS_UNWITNESSED",10)
    req(advanced is not None,"SRT_E02_PROGRESS_UNWITNESSED")
    report("SRT_E02_POSITION_ADVANCES","VERIFIED")
    labels=set()
    def output(phase,state):
        if state=="VERIFIED":
            labels.add(phase)
        report(phase,state)
    def visible(mode,timeout):
        before=snapshot()
        matches=[(lo,hi) for _,lo,hi,want in fixture["PHASES"]
                 if before is not None and mode==want and lo<=before.position<=hi]
        if len(matches)!=1:
            return False
        first=codec["guest_tick"](sh)
        yes=control(mode,timeout)
        last=codec["guest_tick"](sh)
        after=snapshot()
        if (not yes or after is None or type(first) is not int or type(last) is not int or
            not (0<=last-first<=3300 and 0<=first-before.updated<=4000 and
                 before.updated<=after.updated<=last+10 and
                 abs(after.position-before.position-(after.updated-before.updated))<=750)):
            return False
        lo,hi=matches[0]
        lo=max(0,lo-1600)
        hi+=1600
        coarse_low=before.position+(first-before.updated)-750
        coarse_high=before.position+(last+10-before.updated)+750
        return lo<=coarse_low<=coarse_high<=hi
    if not cue["time_phases"](snapshot,visible,output,sleep,now,deadline-11,phases=fixture["PHASES"]):
        return False
    req(bool(control("OWNED_FULLSCREEN",5)),"SRT_BACK_FULLSCREEN_UNWITNESSED")
    key("BACK")
    detail=wait(inspect,"SRT_BACK_DETAIL_UNWITNESSED",7)
    req(e2 in detail.order and detail==inspect(),"SRT_BACK_DETAIL_REPLACED")
    key("BACK")
    def released():
        if now()>=deadline or sh("pidof",vod["PKG"],timeout=3)!=owner.pid:
            return False
        if not (vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")):
            return False
        raw=sh("dumpsys","media_session",timeout=4)
        if now()>=deadline or not raw.startswith("MEDIA SESSION SERVICE (dumpsys media_session)"):
            return False
        state=proof["parse"](raw,vod["SHOW"])
        return state.status=="SESSION_MISSING" or state.active is False and state.status in ("NONE","STOPPED")
    if not gate.final(title_advance=True,lead="SRT_E02_LEAD" in labels,
                      active="SRT_E02_ACTIVE" in labels,tail="SRT_E02_TAIL" in labels,
                      normal_release=bool(wait(released,"SRT_NORMAL_BACK_RELEASE_UNWITNESSED",8))):
        return False
    report("SRT_NORMAL_BACK_RELEASE","VERIFIED")
    return True
