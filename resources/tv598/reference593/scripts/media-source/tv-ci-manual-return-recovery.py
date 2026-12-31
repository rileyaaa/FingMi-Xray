"""Ordinary foreground user recovery after a failed automatic TV return.

This is a separate Media PAUSE / PLAY / BACK journey of the already owned,
synthetic, direct playback. It never changes the automatic-return result,
reads images, requests any internal probe, or emits media positions/dumps.
"""
import copy
import math
import time

CODES=frozenset({
    "MANUAL_RETURN_NOT_RUN_BUDGET","MANUAL_RETURN_NOT_RUN_OWNER","MANUAL_RETURN_UNAVAILABLE",
    "MANUAL_RETURN_PAUSE_UNWITNESSED","MANUAL_RETURN_PLAY_UNWITNESSED",
    "MANUAL_RETURN_SIX_SECOND_PAIR_UNWITNESSED","MANUAL_RETURN_EXIT_UNWITNESSED",
    "MANUAL_RETURN_FOREGROUND_PAUSE_PLAY_AND_EXIT_VERIFIED",
})


def attempt(trial,controls,deadline,*,sleep=time.sleep):
    if (type(deadline) not in (int,float) or not math.isfinite(deadline)
            or deadline-trial.clock()<90):
        return "MANUAL_RETURN_NOT_RUN_BUDGET"
    if (trial.record is None or trial.task is None or trial.service is None
            or trial.optical is not None or not trial.bundled_off_return
            or not isinstance(trial.witness_window,str) or not trial.witness_window):
        return "MANUAL_RETURN_NOT_RUN_OWNER"

    # Keep the same owner, normal MediaSession parser and visible controls.
    # A copy keeps this optional user journey separate from the failed return.
    local=copy.copy(trial)
    local.return_window=trial.witness_window
    clock,req=trial.clock,trial.req
    cut=min(deadline,clock()+90)
    phase_cut=cut
    reason="MANUAL_RETURN_NOT_RUN_OWNER"

    def remaining():
        return min(cut,phase_cut)-clock()

    def bounded_shell(*args,**kwargs):
        left=remaining()
        req(left>=0.3,"MANUAL_RETURN_DEADLINE")
        kwargs["timeout"]=min(float(kwargs.get("timeout",5)),left)
        result=trial.sh(*args,**kwargs)
        req(remaining()>0,"MANUAL_RETURN_DEADLINE")
        return result

    def wait(probe,why,seconds):
        nonlocal phase_cut
        prior=phase_cut
        phase_cut=min(prior,cut,clock()+seconds)
        try:
            while remaining()>0.3:
                result=probe()
                req(remaining()>0,why)
                if result:return result
                if remaining()<=0.5:break
                sleep(0.25)
            req(False,why)
        finally:
            phase_cut=prior

    def visible(mode,*,timeout):
        req(mode in ("OWNED_FULLSCREEN","VOD_DETAIL") and remaining()>=2,
            "MANUAL_RETURN_VISIBLE_SCOPE")
        result=controls(mode,timeout=min(timeout,remaining()))
        req(remaining()>0,"MANUAL_RETURN_DEADLINE")
        return result

    local.sh=bounded_shell
    local.tv={**trial.tv,"shell":bounded_shell}
    local.wait=wait

    def read():
        return local.read_off_return_bundle(min(cut,phase_cut))

    proof=local.proof
    def playing(p):
        return (p is not None and proof["same_control_target"](p.media)
                and p.media.position is not None and p.media.updated is not None)

    def media_key(name):
        req(name in ("MEDIA_PAUSE","MEDIA_PLAY") and remaining()>6,"MANUAL_RETURN_KEY_SCOPE")
        out=bounded_shell("input","keyevent","KEYCODE_"+name,timeout=6,check=False)
        req(out.returncode==0 and isinstance(out.stdout,str) and not out.stdout.strip(),
            "MANUAL_RETURN_KEY_ACK")

    try:
        first=read()
        req(playing(first),"MANUAL_RETURN_NOT_PLAYING")
        req(bool(visible("OWNED_FULLSCREEN",timeout=8)),"MANUAL_RETURN_OWNER_SURFACE")
        before=read()
        req(playing(before) and local.witness_window==local.return_window
            and before.media.updated>=first.media.updated and before.media.position>=first.media.position
            and before.media.speed==first.media.speed
            and (before.media.updated!=first.media.updated or before.media.position==first.media.position),
            "MANUAL_RETURN_OWNER_CHANGED")

        reason="MANUAL_RETURN_PAUSE_UNWITNESSED"
        media_key("MEDIA_PAUSE")
        def pause():
            p=read()
            if p is None or p.media.status!="PAUSED" or p.at-before.at<0.2:return None
            req(proof["pause_edge"](before.media,p.media,p.at-before.at),"MANUAL_RETURN_PAUSE_EDGE")
            return p
        paused=wait(pause,"MANUAL_RETURN_NOT_PAUSED",8)
        def held():
            p=read()
            if p is None or p.at-paused.at<0.8:return None
            req(proof["paused_hold"](paused.media,p.media,p.at-paused.at),"MANUAL_RETURN_PAUSE_DRIFT")
            return p
        paused=wait(held,"MANUAL_RETURN_NO_HOLD",3)

        reason="MANUAL_RETURN_PLAY_UNWITNESSED"
        # An explicit user action, not another HOME/Launcher cycle or a seek.
        media_key("MEDIA_PLAY")
        def resumed():
            p=read()
            if not playing(p):return None
            if p.at-paused.at<0.2:return None
            req(proof["resume_edge"](paused.media,p.media,p.at-paused.at),"MANUAL_RETURN_PLAY_EDGE")
            return p
        anchor=wait(resumed,"MANUAL_RETURN_NOT_PLAYING",8)
        previous=anchor

        # Independently require exactly the original publication time/position
        # law. Never use a newer anchor to recover from a late update.
        reason="MANUAL_RETURN_SIX_SECOND_PAIR_UNWITNESSED"
        def advanced():
            nonlocal previous
            p=read()
            if p is None:return None
            req(playing(p),"MANUAL_RETURN_PLAY_STATE_CHANGED")
            a,old,new=anchor.media,previous.media,p.media
            req(new.updated>=old.updated and new.position>=old.position and new.speed==a.speed,
                "MANUAL_RETURN_POSITION_REWOUND")
            if new.updated==old.updated:
                req(new.position==old.position,"MANUAL_RETURN_CONTRADICTORY")
                return None
            elapsed=new.updated-a.updated
            req(elapsed<=6000,"MANUAL_RETURN_POSITION_GAP")
            margin=proof["PROGRESS_JITTER_MS"]
            req(new.position-old.position<=math.ceil((new.updated-old.updated)*new.speed)+margin and
                new.position-a.position<=math.ceil(elapsed*new.speed)+margin,
                "MANUAL_RETURN_POSITION_JUMP")
            previous=p
            if elapsed<200 or p.at-anchor.at<0.2 or new.position-a.position<250:return None
            verdict=proof["publication_pair"](a,new,p.at-anchor.at)
            if verdict=="POSITION_PUBLICATION_STALE":return None
            req(verdict=="POSITION_ADVANCED","MANUAL_RETURN_PROGRESS_UNCONFIRMED")
            return p
        wait(advanced,"MANUAL_RETURN_NO_ADVANCE",10)

        reason="MANUAL_RETURN_EXIT_UNWITNESSED"
        phases=[]
        # Reuse the original owned, normal BACK and dual release function;
        # its completion is deliberately not passed to the X14 phase reporter.
        local.stop(visible,phases.append)
        req(tuple(phases)==("NORMAL_BACK_ORIGINAL_CATALOG","NORMAL_BACK_SESSION_SERVICE_RELEASED"),
            "MANUAL_RETURN_RELEASE_INCOMPLETE")
        req(remaining()>0,"MANUAL_RETURN_DEADLINE")
        return "MANUAL_RETURN_FOREGROUND_PAUSE_PLAY_AND_EXIT_VERIFIED"
    except (trial.tv["Stop"],ValueError,OSError,TimeoutError):
        return reason
