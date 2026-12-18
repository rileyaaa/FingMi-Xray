"""Ordinary TV D-pad seeking; runs only in the existing disposable Android lane."""
from dataclasses import dataclass
from math import isfinite
import socket
import time

PKG="com.fongmi.android.tv"
STEP_MS=10_000   # TV SeekInput uses Constant.INTERVAL_SEEK for one nonrepeat DOWN.
DELTA_TOLERANCE=1750
PLAYING_DRIFT=1100
MAX_FRESH_POLL=.850  # Bounded observed publisher-first-appearance interval.


def identity(point):
    return (point.owner,point.record_tag) if getattr(point,"owner",None) is not None and point.record_tag else None


@dataclass(frozen=True)
class Seen:
    point: object
    host: float


class Fresh:
    """Wait for a genuinely new baseline clock publication, not an arbitrary cached row."""
    def __init__(self):
        self.previous=None

    def observe(self, sample):
        if sample is None:
            self.previous=None
            return None
        past,self.previous=self.previous,sample
        if (past is None or identity(sample.point)!=identity(past.point)
                or not 0<sample.host-past.host<=MAX_FRESH_POLL
                or sample.point.updated<=past.point.updated):
            return None
        return sample


@dataclass(frozen=True)
class SeekWitness:
    prior: Seen
    sent: float
    direction: int

    def verdict(self, seen):
        a,b=self.prior.point,seen.point
        if self.direction not in (-1,1) or type(self.direction) is not int:
            return "BAD_DIRECTION"
        if identity(a) is None or identity(a)!=identity(b):
            return "SESSION_REPLACED"
        if (a.status!="PLAYING" or b.status!="PLAYING" or a.active is not True or b.active is not True
                or a.title!="TITLE_MATCH" or b.title!="TITLE_MATCH" or a.speed!=1.0 or b.speed!=1.0):
            return "PLAY_STATE_CHANGED"
        if any(type(x) is not int or x<0 for x in (a.updated,b.updated,a.position,b.position)):
            return "NO_PUBLICATION"
        if not all(isfinite(x) for x in (self.prior.host,self.sent,seen.host)):
            return "TIMING_UNVERIFIED"
        lead=self.sent-self.prior.host
        delay=seen.host-self.sent
        if not 0<=lead<=0.6 or not 0<=delay<=5:
            return "TIMING_UNVERIFIED"
        if b.updated<=a.updated:
            return "OLD_PUBLICATION"
        drift=b.updated-a.updated
        if drift>=(lead+delay)*1000.+850:
            return "DEVICE_CLOCK_INCONSISTENT"
        jump=(b.position-a.position)-drift
        if abs(jump)<=PLAYING_DRIFT:
            return "STILL_ORDINARY_PLAYBACK"
        if abs(jump-self.direction*STEP_MS)<=DELTA_TOLERANCE:
            # Never count an old cached row following a later host key; the
            # fresh Android clock has to advance plausibly in the key window.
            return "EXPECTED_NEW_SEEK" if delay>=.2 else "TOO_EARLY_TO_HAVE_COMMITTED"
        return "WRONG_DIRECTION_OR_AMOUNT"


def run(tv,vod,proof,mp4,mkv,controls,report,*,deadline):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    req({n for _,n in socket.if_nameindex()}=={"lo"} and controls is not None and receipt is not None,"TV_SEEK_WRONG_SCOPE")
    state=receipt.load()
    row=state["tests"].get("arm64-v8a",{})
    req(state["identity"]==receipt.who and receipt.who["attempt"]=="1" and
        state["v"]==tv["CI"]["NAVIGATION_VERSION"] and state["phase"]=="ANDROID_READY" and
        row.get("install")=="VERIFIED" and row["cases"].get("P07_SEEK")=="STARTED","TV_SEEK_WRONG_SCOPE")
    req(type(deadline) is float and deadline-time.monotonic()>=115,"TV_SEEK_BUDGET")
    # The real detail screen can start E01 and prewarm its next episode
    # without input. Use the third row (the same fixed 45 s MP4 on its own
    # route) and require that nothing has already requested that route.
    label,path=vod["EPISODES"][2],vod["MEDIA"][2]
    with vod["catalog_server"](tv,mp4,mkv) as (origin,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
        inspect,key=vod["direct_detail"](tv,owner,controls)
        start=wait(inspect,"TV_SEEK_DETAIL_UNAVAILABLE",12)
        vod["prime_detail"](tv,start,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        try:
            fence=journal.untouched_media_gate(path)
        except ValueError:
            raise tv["Stop"]("TV_SEEK_INITIAL_ROUTE_NOT_FRESH") from None
        key("DPAD_CENTER")
        vod["advance_episode"](tv,proof,label,owner,lambda:journal.full_file_after(path,fence))
        report("EXACT_EPISODE_AND_COMPLETE_INITIAL_BODY_PLAYING")
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        req(controls("OWNED_FULLSCREEN",timeout=7),"TV_SEEK_WRONG_SURFACE")

        def point():
            owner.verify(tv,"TV_SEEK_OWNER_CHANGED")
            obj=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),label,proof)
            owner.verify(tv,"TV_SEEK_OWNER_CHANGED")
            if obj is not None:
                req(obj.owner[0]==int(owner.pid),"TV_SEEK_PID_MISMATCH")
                return Seen(obj,time.monotonic())
            return None

        def move(direction):
            # Re-check the intended remote focus before each action. Its
            # settling wait must not sit between the clock anchor and the key.
            req(controls("OWNED_FULLSCREEN",timeout=7),"TV_SEEK_WRONG_SURFACE")
            freshness=Fresh()
            def current():
                seen=freshness.observe(point())
                return seen if seen is not None and (12_000<=seen.point.position<=26_000 if direction==1 else 16_000<=seen.point.position<=39_000) else None
            prior=wait(current,"TV_SEEK_PLAYING_FRESH_BASELINE",22 if direction==1 else 9)
            req(prior is not None and time.monotonic()-prior.host<=0.6 and deadline-time.monotonic()>=12,"TV_SEEK_ANCHOR_MISSING")
            t=time.monotonic()
            vod["dpad_key"](tv,"DPAD_RIGHT" if direction==1 else "DPAD_LEFT","TV_SEEK_KEY_UNCONFIRMED")
            witness=SeekWitness(prior,t,direction)
            def first_seek():
                nxt=point()
                if nxt is None:return None
                result=witness.verdict(nxt)
                if result=="EXPECTED_NEW_SEEK":return nxt
                req(result in ("OLD_PUBLICATION","STILL_ORDINARY_PLAYBACK","TOO_EARLY_TO_HAVE_COMMITTED"),"TV_SEEK_"+result)
                return None
            confirmed=wait(first_seek,"TV_SEEK_JUMP_NOT_WITNESSED",5)
            def advanced():
                nxt=point()
                if nxt is None:return None
                req(identity(nxt.point)==identity(confirmed.point),"TV_SEEK_SESSION_REPLACED")
                # Do not credit a time jump as resumed output. Require a
                # later genuinely advancing Android PLAYING publication.
                return (nxt if proof["publication_pair"](confirmed.point,nxt.point,nxt.host-confirmed.host)
                        =="POSITION_ADVANCED" else None)
            return wait(advanced,"TV_SEEK_PLAYBACK_DID_NOT_CONTINUE",5)

        move(1)
        report("ONE_RIGHT_KEY_TEN_SECONDS_AND_CONTINUED_CLOCK")
        move(-1)
        report("ONE_LEFT_KEY_TEN_SECONDS_AND_CONTINUED_CLOCK")
        # The normal first Back leaves fullscreen; do not skip straight to
        # HOME/force-stop or blindly send keys through an unseen dialog.
        owner.verify(tv,"TV_SEEK_EXIT_OWNER_CHANGED")
        req(controls("OWNED_FULLSCREEN",timeout=7),"TV_SEEK_WRONG_EXIT_SURFACE")
        key("BACK")
        def detail_again():
            current=inspect()
            return current if current is not None and label in current.order else None
        first=wait(detail_again,"TV_SEEK_BACK_DETAIL_NOT_WITNESSED",5)
        req(detail_again()==first and deadline-time.monotonic()>=10,"TV_SEEK_BACK_DETAIL_CHANGED")
        key("BACK")
        def released():
            if sh("pidof",PKG,timeout=3)!=owner.pid:return False
            if not (vod["current_window"](tv,"VodActivity") or vod["current_window"](tv,"HomeActivity")):return False
            raw=sh("dumpsys","media_session",timeout=5)
            lines=raw.splitlines()
            if (not 0<len(raw)<=262144 or not lines or
                    lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or
                    lines.count("User Records:")!=1):return False
            status=proof["parse"](raw,vod["SHOW"])
            return status.status=="SESSION_MISSING" or (
                status.active is False and status.status in ("NONE","STOPPED"))
        wait(released,"TV_SEEK_SESSION_NOT_RELEASED",8)
        report("NORMAL_BACK_RELEASED_SESSION")
        return True
