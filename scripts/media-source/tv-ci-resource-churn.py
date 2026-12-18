"""Orchestrate four observed normal cycles after warm-up. Local case, not registered.

The case's adapter must use the existing exact synthetic loopback fixture,
ordinary external VIEW/DPAD, media session reader and same-device auth.
There is deliberately no general shell runner, native read, or forced cleanup
inside the evidence path. Missing UI or real progress is an incomplete case.
"""
import time

WIN_STAMP=21000
CYCLES=4
MAX_BUDGET=380.


def cycle(io,proof,resources,owner,pass_number,*,deadline,now=time.monotonic):
    """Hold an exact session across at least 18 s of live guest time."""
    if now()>=deadline-28 or io.home()!=owner or io.stopped() is not True:
        return None
    chosen=io.fresh_fixture(pass_number)
    if not chosen or io.open_once(chosen) is not True:
        return None
    def playing():
        value=io.playing(chosen)
        if value is None:return None
        window,sample,guest=value
        if (not window or type(guest) is not int or guest<1 or sample.owner is None or
            sample.owner[0]!=int(owner.pid) or not proof["same_control_target"](sample) or
            sample.speed!=1. or sample.updated is None or sample.position is None or not sample.record_tag):
            return None
        return window,sample,guest

    fresh=io.wait(lambda:playing() if io.new_complete_body(chosen) is True else None,
                  min(15.,deadline-now()-28))
    if fresh is None:return None
    window,a,first=fresh
    last_time=now()
    last_sample=a
    first_pos=a.position
    genuine=0
    while now()<deadline-13:
        io.pause_for_sample(1.15)
        found=playing()
        if found is None:return None
        same,b,elapsed=found
        if (same!=window or b.owner!=a.owner or b.record_tag!=a.record_tag or
                b.updated<last_sample.updated or b.position<last_sample.position or elapsed<first):
            return None
        judgment=proof["publication_pair"](last_sample,b,now()-last_time)
        if judgment=="POSITION_ADVANCED":
            genuine+=1
            last_time=now()
            last_sample=b
        elif judgment!="POSITION_PUBLICATION_STALE":
            return None
        if elapsed-first>=WIN_STAMP:
            # A sleeping app or two stale "PLAYING" records cannot accumulate
            # dwell just by waiting out a wall timer. Require the same session
            # to publish fresh positions throughout most of this window.
            moved=b.position-first_pos
            if genuine<4 or not 18000<=moved<=elapsed-first+1600:
                return None
            if io.normal_back(window) is not True:
                return None
            stopped=io.wait(lambda:io.guest_clock() if io.home()==owner and io.stopped() is True else None,
                            min(12.,deadline-now()))
            if type(stopped) is not int or stopped<elapsed or stopped>elapsed+13000:
                return None
            return resources["Release"](pass_number,owner,True,True,True,True,elapsed-first,stopped)
    return None


def run(io,proof,resources,owner,report,*,deadline,now=time.monotonic):
    if not 185<=deadline-now()<=MAX_BUDGET or io.home()!=owner or io.stopped() is not True:
        return None
    warm=cycle(io,proof,resources,owner,0,deadline=deadline,now=now)
    if warm is None:return None
    report("N04_WARMUP_NORMAL_BACK_RELEASE")
    ledger=resources["Order"](owner,warm.released_ms)

    def settled():
        if now()>deadline-7:return False
        io.pause_for_sample(1.5)
        for i in range(3):
            p=io.settled_summary()
            if p is None or not ledger.point(p):return False
            if i<2:io.pause_for_sample(1.1)
        return True

    if not settled():return None
    report("N04_POST_WARMUP_SETTLED_BASELINE")
    for pass_number in range(1,CYCLES+1):
        r=cycle(io,proof,resources,owner,pass_number,deadline=deadline,now=now)
        if r is None or not ledger.cycle(r) or not settled():
            return None
        # Only fixed names leave the process, not PID, clock, RAM readings,
        # file URLs, visual history, raw dumps or other application state.
        report("N04_CYCLE_"+str(pass_number)+"_RELEASE_AND_SETTLED")
    return ledger.classify()
