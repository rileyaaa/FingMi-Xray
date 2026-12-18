"""V10 isolated evidence: a fixed UI key never implies an episode changed."""
from dataclasses import dataclass
import math

# Before a manual Next/Prev, the known synthetic item continues for at
# least this long; exclude a natural end within the command's proof window.
NATURAL_END_RESERVE_MS=13_000
MAX_BUTTON_WINDOW=6.
MAX_CONFIRM_WINDOW=11.
ALLOWED={"QUEUE_NEXT":("Atlas Episode Two","Atlas Episode Three"),
         "QUEUE_PREV":("Atlas Episode Three","Atlas Episode Two")}

@dataclass(frozen=True)
class Observation:
    window: str
    episode: str
    clock: float
    session: object


def eligible(a,window,episode,pid):
    s=a.session
    return (a.window==window and a.episode==episode and
            type(a.clock) is float and math.isfinite(a.clock) and
            s is not None and s.owner is not None and s.owner[0]==pid and s.owner[2]==0 and
            bool(s.record_tag) and s.active is True and s.status=="PLAYING" and
            s.title=="TITLE_MATCH" and s.speed==1. and
            type(s.position) is int and s.position>=0 and type(s.updated) is int and s.updated>0)


@dataclass(frozen=True)
class Turn:
    mode: str
    original: Observation
    pid: int
    issued: float
    duration_ms: int

    def justify(self):
        return (self.mode in ALLOWED and type(self.pid) is int and self.pid>0
                and type(self.duration_ms) is int and
                type(self.issued) is float and math.isfinite(self.issued)
                and eligible(self.original,self.original.window,ALLOWED[self.mode][0],self.pid)
                and 0.<=self.issued-self.original.clock<=0.8
                and self.duration_ms-self.original.session.position>NATURAL_END_RESERVE_MS)

    def qualify(self, first,second, proof, *, key, media):
        if not self.justify() or key!="QUEUE_KEY_SENT":
            return "QUEUE_ACTION_NOT_WITNESSED"
        if self.mode=="QUEUE_NEXT" and media is not True:
            return "QUEUE_FRESH_BODY_NOT_WITNESSED"
        before=self.original
        title=ALLOWED[self.mode][1]
        if not (eligible(first,before.window,title,self.pid) and
                eligible(second,before.window,title,self.pid)):
            return "QUEUE_WRONG_EPISODE_OR_OWNER"
        if not (0<=first.clock-self.issued<=MAX_BUTTON_WINDOW and
                0.2<=second.clock-first.clock<=MAX_CONFIRM_WINDOW and
                second.clock-self.issued<=MAX_CONFIRM_WINDOW):
            return "QUEUE_CLOCK_WINDOW_NOT_WITNESSED"
        a,b,c=(x.session for x in (before,first,second))
        if not (b.owner==c.owner==a.owner and b.record_tag==c.record_tag==a.record_tag and a.updated<b.updated<c.updated):
            return "QUEUE_SESSION_CHANGED_OR_STALE"
        if proof["publication_pair"](b,c,second.clock-first.clock)!="POSITION_ADVANCED":
            return "QUEUE_PROGRESS_NOT_WITNESSED"
        return "QUEUE_EPISODE_PLAYING"


def run_buttons(io,proof,journal,report,*,durations,deadline):
    """Owner-bound two commands after the real entry opened E02. Never retries a key.

    The caller binds io.observe to the same VideoActivity WindowManager token and
    process; io.command uses the fixed helper mode, not arbitrary key names.
    """
    req,wait,clock=io.require,io.wait,io.clock
    req(type(deadline) is float and deadline-clock()>=42 and
        set(durations)==set(ALLOWED) and all(type(t) is int and 30_000<=t<=120_000 for t in durations.values()),
        "QUEUE_SCOPE_OR_BUDGET")
    for mode in ("QUEUE_NEXT","QUEUE_PREV"):
        current,target=ALLOWED[mode]
        wait(io.ready,"QUEUE_FULLSCREEN_UNWITNESSED",7)
        owned=wait(lambda:io.observe(current),"QUEUE_START_NOT_PLAYING",5)
        trial=Turn(mode,owned,io.pid,clock(),durations[mode])
        req(trial.justify() and deadline-clock()>=14,"QUEUE_PRECONDITION")
        gate=None
        if mode=="QUEUE_NEXT":
            try:gate=journal.untouched_media_gate("/atlas-ep03.mp4")
            except ValueError:raise io.Stop("QUEUE_NEW_MEDIA_ALREADY_REQUESTED") from None
        key=io.command(mode)
        req(key=="QUEUE_KEY_SENT","QUEUE_ACTION_NOT_WITNESSED")
        first=None
        def check():
            nonlocal first
            req(clock()<=deadline,"QUEUE_RUNTIME_EXPIRED")
            media=mode=="QUEUE_PREV" or journal.full_file_after("/atlas-ep03.mp4",gate)
            view=io.observe(target)
            if view is None or not media:return False
            if first is None:
                first=view
                return False
            result=trial.qualify(first,view,proof,key=key,media=media)
            if result=="QUEUE_EPISODE_PLAYING":return True
            req(result=="QUEUE_PROGRESS_NOT_WITNESSED" or
                (result=="QUEUE_CLOCK_WINDOW_NOT_WITNESSED" and view.clock-first.clock<.2) or
                (result=="QUEUE_SESSION_CHANGED_OR_STALE" and view.session==first.session),
                result)
            return False
        wait(check,"QUEUE_PLAYBACK_PROGRESS_UNWITNESSED",MAX_CONFIRM_WINDOW)
        report("NEXT_DIFFERENT_EPISODE_PLAYING" if mode=="QUEUE_NEXT" else "PREVIOUS_EPISODE_PLAYING")
    return True
