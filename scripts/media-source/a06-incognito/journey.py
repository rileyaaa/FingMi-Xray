"""Normal viewing, toggle, restart, and visible History control; no private App DB."""
from pathlib import Path
from runpy import run_path
import math,time
F=run_path(str(Path(__file__).with_name("fixture.py")))
TITLES=F["TITLES"]; NEED=F["need"]
PHASES=("A06_INCOGNITO_OFF_CONTROL_HISTORY",
        "A06_INCOGNITO_EXISTING_TITLE_ONLY_REMOVED",
        "A06_INCOGNITO_OFF_SAME_TITLE_SAVES_AGAIN")

def run(io,report,*,deadline,clock=time.monotonic):
    NEED(callable(report) and type(deadline) is float and math.isfinite(deadline) and
         715<=deadline-clock()<=1120,"JOURNEY_START_BUDGET")
    def fence(wall):NEED(clock()+wall<deadline,"JOURNEY_ACTIVE_CUTOFF")
    def push(i):
        fence(50)
        NEED(io.view(i) is True,"OWNED_PLAY_AND_RELEASE")
    def history(names,pid):
        fence(22)
        view=io.history(frozenset(names),pid)
        NEED(view==frozenset(names),"EXACT_HISTORY")
    base=io.current_pid()
    NEED(base is not None and io.preferences(False,base) is True,"INITIAL_OFF")
    push(0);push(1)
    history(TITLES[:2],base)
    fence(400)
    report(PHASES[0])
    NEED(io.set_incognito(False,True,base) is True and io.preferences(True,base) is True,"ON_CONFIRM")
    push(2);push(3)
    fence(250)
    cold=io.cold_reopen(base)
    NEED(cold is not None and cold!=base and io.preferences(True,cold) is True,"COLD_ON")
    history((TITLES[1],),cold)
    report(PHASES[1])
    NEED(io.set_incognito(True,False,cold) is True and io.preferences(False,cold) is True,"OFF_RESTORE")
    push(4)
    cold2=io.cold_reopen(cold)
    NEED(cold2 is not None and cold2 not in (base,cold) and io.preferences(False,cold2) is True,"COLD_OFF")
    history(TITLES[1:],cold2)
    NEED(io.finish(cold2) is True and clock()<deadline-10,"SCOPED_FINISH")
    report(PHASES[2])
    return True
