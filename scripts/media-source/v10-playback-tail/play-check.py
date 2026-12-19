"""Use normal TV-owned next action only after the fixture witnesses preload."""
from collections import deque
from pathlib import Path
import runpy,time

W=runpy.run_path(str(Path(__file__).resolve().with_name("preload-witness.py")))
A,B=W["A"],W["B"]
Refused=W["Refused"]
Watch,need=W["Watch"],W["need"]
STEPS=(W["RESOLVER_TWO"],W["MEDIA_TWO"],W["ADVANCED"])

def flow(*,observe,journal,wait,control,emit,owner,gate,pid,window,proof,clock=time.monotonic):
    """The caller runs normal Home/Settings/detail, validates stock install and owns cleanup."""
    need(all(callable(x) for x in (observe,journal,wait,control,emit,owner,clock)),"RUNTIME_SCOPE")
    w=Watch(gate,pid,window,lambda a,b,dt:proof["publication_pair"](a,b,dt,anchored=True))
    previous=deque(maxlen=16)
    notified=False
    def check_preload():
        nonlocal notified
        owner()
        o=observe(A)
        owner()
        if o is None:return False
        w.validate(o,A)
        wires=journal()
        obs=[e for e in wires if e.label=="play-2"]
        if len(obs)>1 or any(e.label=="play-3" for e in wires):
            raise Refused("V10_PRELOAD_RESOLVER_IDENTITY")
        earlier=tuple(previous)
        previous.append(o)
        if not obs:return False
        e,=obs
        for before in reversed(earlier):
            if not before.seen<=e.begin<=e.end<=o.seen:continue
            try: steps=w.preselect(before,o,wires)
            except Refused as err:
                if str(err)=="V10_PRELOAD_CLOCK_NOT_FORWARD":continue
                raise
            if not notified:
                emit(STEPS[0]);notified=True
            if steps==(STEPS[0],):return False
            emit(STEPS[1]);return True
        return False
    wait(check_preload,"V10_PRELOAD_TIMED_BODY_NOT_WITNESSED",35)
    owner()
    before=clock()
    # Existing helper navigates the owned rail after normal Menu, and
    # commits exactly one Center only if Next itself still owns focus.
    reply=control("QUEUE_NEXT",timeout=9)
    after=clock()
    owner()
    w.sent(before,after,"QUEUE_KEY_SENT" if bool(reply) and getattr(reply,"reason",None)=="VERIFIED" else "")
    first=None
    def verify_new():
        nonlocal first
        owner()
        q=observe(B)
        owner()
        if q is None:return False
        w.validate(q,B)
        if first is None:
            first=q
            return False
        try: step=w.after(first,q,journal())
        except Refused as err:
            if str(err)=="V10_PRELOAD_CLOCK_NOT_FORWARD":return False
            raise
        emit(step)
        return True
    wait(verify_new,"V10_PRELOAD_NEXT_PLAYBACK_NOT_WITNESSED",11)
    return True
