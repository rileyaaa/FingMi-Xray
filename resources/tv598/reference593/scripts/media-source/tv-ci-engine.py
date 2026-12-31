"""TV playback-engine transition acceptance, with actual route and session evidence."""
from dataclasses import dataclass
import math

MIN_PLAY_POSITION=19_000
SWITCH_MARGIN=2400
SWITCH_SECONDS=13.0
PAUSED_MARGIN=1350
KNOWN_ENGINE_REASONS=frozenset("""
ENGINE_MODE_REFUSED ENGINE_FULLSCREEN_UNWITNESSED ENGINE_MENU_KEY_REFUSED
ENGINE_CURRENT_CHIP_UNWITNESSED ENGINE_STRIP_FOCUS_REFUSED ENGINE_STRIP_KEY_REFUSED
ENGINE_STRIP_MOVE_UNWITNESSED ENGINE_PICKER_OPEN_KEY_REFUSED ENGINE_PICKER_UNWITNESSED
ENGINE_MPV_OPTION_UNWITNESSED ENGINE_PICKER_MOVE_KEY_REFUSED ENGINE_TARGET_FOCUS_UNWITNESSED
ENGINE_APPLY_KEY_REFUSED ENGINE_READBACK_CLOSE_KEY_REFUSED ENGINE_RETURN_UNWITNESSED
ENGINE_REMOTE_UNAVAILABLE OWNED_FULLSCREEN_NOT_READY OWNED_FULLSCREEN_CHANGED OWNED_FULLSCREEN_UNAVAILABLE
PROTOCOL COMMAND_FAILED NO_MATCH
""".split())


def same_record(a,b):
    return a is not None and b is not None and a.owner is not None and a.record_tag is not None and (
        a.owner,a.record_tag)==(b.owner,b.record_tag) and a.active is True and b.active is True


@dataclass(frozen=True)
class Transition:
    before: object
    when: float
    pause: bool=False

    def classify(self, after, observed):
        if after is None:
            return "NO_PROOF"
        if not same_record(self.before,after):
            return "SESSION_REPLACED"
        if (self.before.updated is None or after.updated is None or after.updated<=self.before.updated
                or self.before.position is None or after.position is None):
            return "NO_FRESH_PUBLICATION"
        elapsed=observed-self.when
        if not math.isfinite(elapsed) or not 0<=elapsed<=SWITCH_SECONDS:
            return "TIMING_UNPROVEN"
        if self.pause:
            if after.status=="PLAYING":
                return "PAUSE_LOST"
            if after.status!="PAUSED":
                return "NO_PROOF"
            return "VERIFIED" if abs(after.position-self.before.position)<=PAUSED_MARGIN else "PAUSED_POSITION_MOVED"
        if (after.status!="PLAYING" or self.before.status!="PLAYING" or self.before.speed is None
                or self.before.speed!=after.speed):
            return "PLAY_STATE_CHANGED"
        low=self.before.position-SWITCH_MARGIN
        # An unrelated playback restarting from zero must never be allowed to
        # catch up into a positive. Classify the first fresh PLAYING publication.
        if low<=elapsed*1000*self.before.speed:
            return "TIMING_UNPROVEN"
        if after.position<low:
            return "PLAY_POSITION_REWOUND"
        high=self.before.position+math.ceil(elapsed*1000*self.before.speed)+SWITCH_MARGIN
        return "VERIFIED" if after.position<=high else "PLAY_POSITION_JUMPED"


def switch_return_readback(transition, sample, observed):
    """Finite read-only diagnosis, never a switch, fullscreen or resume proof."""
    if sample is None:
        return "P03_RETURN_MEDIA_UNWITNESSED"
    result=transition.classify(sample,observed)
    return {
        "SESSION_REPLACED":"P03_RETURN_MEDIA_OWNER_CHANGED",
        "NO_FRESH_PUBLICATION":"P03_RETURN_MEDIA_NO_NEW_PUBLICATION",
        "TIMING_UNPROVEN":"P03_RETURN_MEDIA_OUT_OF_BUDGET",
        "PAUSE_LOST":"P03_RETURN_MEDIA_NOW_PLAYING",
        "PAUSED_POSITION_MOVED":"P03_RETURN_MEDIA_PAUSED_POSITION_MOVED",
        "VERIFIED":"P03_RETURN_MEDIA_PAUSED_AT_SAME_POSITION",
    }.get(result,"P03_RETURN_MEDIA_UNWITNESSED")


def reobserve_owned_return(controls,verify,clock,transition):
    """Observe the returning stock scene without sending a key or extending the switch."""
    cut=transition.when+SWITCH_SECONDS-2.0  # leave the original playback-read budget
    for _ in range(3):
        left=cut-clock()
        if not math.isfinite(left) or left<1.2:
            return False
        verify()
        left=cut-clock()
        if not math.isfinite(left) or left<1.0:
            return False
        view=controls("OWNED_FULLSCREEN",timeout=min(2.0,left-.2))
        verify()
        after=clock()
        if not math.isfinite(after) or after>=cut:
            return False
        if view:
            return view
    return False

def run(tv,vod,proof,mp4,mkv,controls,report,*,note=lambda _:None,return_witness=False):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    pkg,label,path=vod["PKG"],vod["EPISODES"][1],vod["MEDIA"][1]
    clock=vod["time"].monotonic

    with vod["catalog_server"](tv,mp4,mkv) as (origin,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
        inspect,key=vod["direct_detail"](tv,owner,controls,note)
        first=wait(inspect,"TV_ENGINE_DETAIL_UNAVAILABLE",12)
        vod["prime_detail"](tv,first,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        open_fence=journal.gate(path)
        key("DPAD_CENTER")
        vod["advance_episode"](tv,proof,label,owner,lambda:journal.follows(path,open_fence))
        report("EXACT_SECOND_EPISODE_INITIAL_PLAYING")

        def fullscreen_command(mode,timeout,*,paused_transition=None):
            owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
            answer=controls(mode,timeout=timeout)
            owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
            if not answer:
                reason=getattr(answer,"reason","NO_MATCH")
                if reason in KNOWN_ENGINE_REASONS:
                    note(reason)
                if mode=="ENGINE_SWITCH_EXO" and reason=="ENGINE_RETURN_UNWITNESSED":
                    # This finite reason comes only after the target choice
                    # key was accepted. Never send that choice again. A fresh
                    # read-only probe still has to see the original window,
                    # and after_switch must read back EXO and the paused clock.
                    retry_view=controls("OWNED_FULLSCREEN",timeout=4)
                    owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
                    if retry_view:
                        note("EXO_RETURN_SAME_OWNER_REOBSERVED")
                        return retry_view
                    if return_witness is True and paused_transition is not None:
                        if recovered:=reobserve_owned_return(controls,
                                lambda:owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED"),clock,paused_transition):
                            note("EXO_RETURN_SAME_OWNER_REOBSERVED")
                            return recovered
                        # A normal target D-pad key was accepted. The visual
                        # proof still failed, so never send another key or infer
                        # the active engine. At most one owned media read records
                        # whether the old episode is still paused or has moved.
                        left=paused_transition.when+SWITCH_SECONDS-clock()
                        observation="P03_RETURN_MEDIA_OUT_OF_BUDGET"
                        if left>1.0:
                            try:
                                owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
                                raw=sh("dumpsys","media_session",timeout=min(3.0,left-0.5))
                                pi=vod["observed_episode"](raw,label,proof,paused=True)
                                if pi is None:
                                    pi=vod["observed_episode"](raw,label,proof,paused=False)
                                owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
                                observation=switch_return_readback(paused_transition,pi,clock())
                            except (tv["Stop"],OSError):
                                observation="P03_RETURN_MEDIA_UNWITNESSED"
                        note(observation)
                raise tv["Stop"]("TV_ENGINE_REMOTE_"+mode+"_UNWITNESSED")
            return answer

        # Selecting the already playing exact episode once more is this TV
        # product's documented fullscreen entry, not a deep link or touch.
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        fullscreen_command("OWNED_FULLSCREEN",7)
        report("OWNED_FULLSCREEN_FROM_REMOTE")

        def point(*,paused=False):
            owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
            raw=sh("dumpsys","media_session",timeout=6)
            p=vod["observed_episode"](raw,label,proof,paused=paused)
            owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
            if p is not None:
                req(p.owner[0]==int(owner.pid),"TV_ENGINE_SESSION_OWNER_CHANGED")
            return p
        def body(fence):
            return journal.newly_completed(path,fence)

        def after_switch(anchor,target,*,paused):
            def read_switch():
                p=point(paused=paused)
                return point() if paused and p is None else p

            def classify(candidate,stamp):
                classification=anchor.classify(candidate,stamp)
                if classification in ("NO_PROOF","NO_FRESH_PUBLICATION"):
                    return None
                req(classification=="VERIFIED","TV_ENGINE_"+classification)
                return candidate,stamp

            # Get the first eligible clock without waiting for another HTTP
            # request: the bundled player can read verified cached ranges.
            # This first observation is not sufficient on its own: the actual
            # PlayerManager-selected engine must be read back, and a later
            # publication must also be owned by that same Android session.
            early=read_switch()
            early_stamp=clock()
            try:
                fullscreen_command("ENGINE_CHECK_"+target,13)
                report(target+"_ACTIVE_ENGINE_READBACK")
                first=classify(early,early_stamp)

                def after_readback():
                    candidate=read_switch()
                    stamp=clock()
                    if first is None:
                        return classify(candidate,stamp)
                    if candidate is None:
                        return None
                    observed,_=first
                    req(same_record(observed,candidate),"TV_ENGINE_READBACK_SESSION_REPLACED")
                    if candidate.updated<observed.updated:
                        return None
                    if paused:
                        req(candidate.status=="PAUSED","TV_ENGINE_PAUSE_LOST")
                        req(abs(candidate.position-observed.position)<=60,"TV_ENGINE_PAUSED_POSITION_MOVED")
                    else:
                        req(candidate.status=="PLAYING" and candidate.speed==observed.speed,
                            "TV_ENGINE_PLAY_STATE_CHANGED")
                        req(candidate.position>=observed.position,"TV_ENGINE_PLAY_POSITION_REWOUND")
                    return candidate,stamp

                return wait(after_readback,"TV_ENGINE_POST_SWITCH_CLOCK_UNWITNESSED",SWITCH_SECONDS)
            except tv["Stop"]:
                try:
                    owner.verify(tv,"TV_ENGINE_SCREEN_REPLACED")
                    current=proof["parse"](sh("dumpsys","media_session",timeout=5),vod["SHOW"])
                    status=current.status if current.status in ("PLAYING","PAUSED","BUFFERING","CONNECTING","ERROR",
                        "NONE","STOPPED","SESSION_MISSING","SESSION_AMBIGUOUS") else "OTHER"
                    note(target+"_MEDIA_"+status)
                    note(target+"_TITLE_"+("MATCH" if current.title=="TITLE_MATCH" else "NOT_WITNESSED"))
                except (tv["Stop"],OSError):
                    note(target+"_MEDIA_OBSERVATION_UNAVAILABLE")
                raise
            finally:
                if body(anchor.when):
                    note(target+"_NEW_HTTP_BODY")
                elif journal.newly_started(path,anchor.when):
                    note(target+"_NEW_GET_WITHOUT_COMPLETE_BODY")
                else:
                    note(target+"_NO_NEW_HTTP_GET")

        def continued(last,stamp):
            p=point()
            if p is None:
                return False
            req(same_record(last,p),"TV_ENGINE_PROGRESS_SESSION_REPLACED")
            req(p.position>=last.position,"TV_ENGINE_PROGRESS_REWOUND")
            return proof["publication_pair"](last,p,clock()-stamp)=="POSITION_ADVANCED"

        begin=wait(lambda: (p if (p:=point()) is not None and p.position>=MIN_PLAY_POSITION else None),
                   "TV_ENGINE_INITIAL_CLOCK",25)
        trans=Transition(begin,clock())
        fullscreen_command("ENGINE_SWITCH_MPV",13)
        report("MPV_SELECTION_KEY_DELIVERED_AND_FULLSCREEN_RETURNED")
        mpv,stamp=after_switch(trans,"MPV",paused=False)
        wait(lambda:continued(mpv,stamp),"TV_ENGINE_MPV_PROGRESS_UNWITNESSED",9)
        report("EXO_TO_MPV_ACTUAL_SELECTION_AND_SAME_PLAYING_POSITION")

        fullscreen_command("OWNED_FULLSCREEN",7)
        pre_pause=point()
        req(pre_pause is not None and same_record(mpv,pre_pause),"TV_ENGINE_PAUSE_WRONG_TARGET")
        sent=clock()
        vod["dpad_key"](tv,"DPAD_CENTER","TV_ENGINE_PAUSE_KEY")
        def pause_signal():
            p=point(paused=True)
            if p is None:
                return None
            req(same_record(pre_pause,p),"TV_ENGINE_PAUSE_SESSION_REPLACED")
            return p if proof["pause_edge"](pre_pause,p,clock()-sent) else None
        paused=wait(pause_signal,"TV_ENGINE_PAUSE_EDGE_UNWITNESSED",7)
        pause_time=clock()
        def held(reference,stamp):
            p=point(paused=True)
            if p is None:
                # A status transition back to playing after the exact paused
                # receipt cannot later be accepted via a stale pause sample.
                req(point() is None,"TV_ENGINE_PAUSE_NOT_RETAINED")
                return None
            req(same_record(reference,p),"TV_ENGINE_PAUSE_SESSION_REPLACED")
            age=clock()-stamp
            req(abs(p.position-reference.position)<=60,"TV_ENGINE_PAUSE_CLOCK_MOVED")
            return p if proof["paused_hold"](reference,p,age) else None
        paused=wait(lambda:held(paused,pause_time),"TV_ENGINE_MPV_PAUSE_HOLD_UNWITNESSED",3)
        report("MPV_PAUSED_OWNED_POSITION_HELD")

        trans=Transition(paused,clock(),pause=True)
        fullscreen_command("ENGINE_SWITCH_EXO",13,paused_transition=trans)
        report("EXO_SELECTION_KEY_DELIVERED_AND_FULLSCREEN_RETURNED")
        frozen,stamp=after_switch(trans,"EXO",paused=True)
        wait(lambda:held(frozen,stamp),"TV_ENGINE_EXO_PAUSE_HOLD_UNWITNESSED",3)
        report("MPV_TO_EXO_ACTUAL_SELECTION_AND_SAME_PAUSED_POSITION")

        fullscreen_command("OWNED_FULLSCREEN",7)
        pre_resume=point(paused=True)
        req(pre_resume is not None and same_record(frozen,pre_resume)
            and abs(pre_resume.position-frozen.position)<=60,"TV_ENGINE_RESUME_WRONG_TARGET")
        sent=clock()
        vod["dpad_key"](tv,"DPAD_CENTER","TV_ENGINE_RESUME_KEY")
        def resume_signal():
            p=point()
            if p is None:
                return None
            req(same_record(pre_resume,p),"TV_ENGINE_RESUME_SESSION_REPLACED")
            if p.updated>pre_resume.updated:
                req(p.position>=pre_resume.position,"TV_ENGINE_RESUME_POSITION_REWOUND")
            return (p,clock()) if proof["resume_edge"](pre_resume,p,clock()-sent) else None
        exo,stamp=wait(resume_signal,"TV_ENGINE_RESUME_EDGE_UNWITNESSED",8)
        wait(lambda:continued(exo,stamp),"TV_ENGINE_EXO_PROGRESS_UNWITNESSED",9)
        report("EXO_RESUMED_SAME_EPISODE_AND_CLOCK_ADVANCED")
        tv["exit_player"]("TV","P03_ENGINE_SWITCH_FINISH")
        def released():
            p=proof["parse"](sh("dumpsys","media_session",timeout=6),vod["SHOW"])
            return p.status=="SESSION_MISSING" or p.active is False or p.status in ("NONE","STOPPED")
        wait(released,"TV_ENGINE_SESSION_NOT_RELEASED",8)
        report("NORMAL_BACK_RELEASED_PLAYING_SESSION")
