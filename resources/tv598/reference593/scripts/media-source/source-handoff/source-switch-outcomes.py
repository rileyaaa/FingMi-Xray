"""Normal source switch with separately identified old HTTP settlement.
This does not change the historic v124 strict complete-late-body contract.
The caller must bind the existing disposable stock source, loopback and normal UI driver.
"""
from dataclasses import dataclass
from pathlib import Path
import math,runpy
L=runpy.run_path(str(Path(__file__).with_name("late.py")))
need=L["need"]
FACTS=("SOURCE_SWITCH_A_IN_FLIGHT_BEFORE_DISMISS","SOURCE_SWITCH_B_WARM_NEW_COMPLETE",
       "SOURCE_SWITCH_B_CATEGORY_NORMAL_BACK_AFTER_A_SETTLEMENT")
OUTCOMES=("A_BODY_FLUSHED_AFTER_B_ACCEPTED","A_BODY_FLUSHED_BEFORE_B_ACCEPTED",
          "A_TRANSPORT_CLOSED_AFTER_B_ACCEPTED","A_TRANSPORT_CLOSED_BEFORE_B_ACCEPTED")
@dataclass(frozen=True)
class Result:
    outcome:str
    strict_late_complete:bool

def flow(driver,wire,wait,report,deadline):
    """A and B seeded by the existing owner-specific fixture, current B shown.
    An old closed transport is a distinct legitimate observation, never late-body proof.
    This function does not grant new keys, extend the A hold, or retry an uncertain dialog.
    """
    now=wire.clock
    need(type(deadline) is float and math.isfinite(deadline) and 160<=deadline-now()<=1120,
         "SWITCH_BUDGET")
    begin=now();active=min(deadline-30,begin+100.)
    def gate():
        need(now()<active,"SWITCH_ACTIVE_CUTOFF")
    def rows(kind,lo,hi):
        with wire.lock:
            return [x for x in wire.rows if x.kind==kind and lo<x.begin<=hi]
    try:
        owner=driver.select("north","south")
        a=wait(lambda:wire.observed("A_OPTION",begin,now(),settled=False),"A_PENDING",8)
        hold=min(a.begin+L["DISPLAY_TIMEOUT"],active)
        def ready():
            need(now()<hold and wire.observed("A_OPTION",begin,now(),settled=False) is not None,"SWITCH_A_NOT_PENDING")
            return wire.observed("A_CONFIG",begin,now())
        wait(ready,"SWITCH_A_CONFIG_COMPLETE",min(2.,hold-now()))
        need(ready() is not None and now()+15<hold,"SWITCH_A_NOT_PENDING")
        report(FACTS[0])
        driver.dismiss_progress_once(owner)
        # The original progress Back was witnessed once. Its own transport
        # may legitimately close, so read the original Settings and choose B
        # via the unchanged owner-checked normal adapter. No speculative retry.
        gate();choose=now()
        need(not any(rows(k,begin,choose) for k in ("B_CONFIG","B_HOME","B_CATEGORY")),
             "SWITCH_PREMATURE_B")
        driver.select("south","north",from_settings=True);gate()
        driver.confirm_warm_b(owner);gate()
        def accepted():
            gate()
            p=wire.observed("B_CONFIG",choose,now())
            q=wire.observed("B_HOME",choose,now(),owned_header=True)
            return (p,q) if p is not None and q is not None else None
        wait(accepted,"SWITCH_B_ACCEPTANCE",min(2.,active-now()))
        gate();need(accepted() is not None,"SWITCH_B_ACCEPTANCE")
        b_accepted=now()
        report(FACTS[1])
        wire.resume.set()
        def settled():
            gate()
            return wire.observed("A_OPTION",begin,now())
        old=wait(settled,"SWITCH_A_SETTLEMENT",min(7.,active-now()))
        need(old.begin==a.begin and old.end is not None and old.end>=old.begin and old.end<=now(),
             "SWITCH_A_SETTLEMENT_ORDER")
        after=old.end>b_accepted
        outcome=("A_TRANSPORT_CLOSED_" if old.closed else "A_BODY_FLUSHED_")+("AFTER_B_ACCEPTED" if after else "BEFORE_B_ACCEPTED")
        need(outcome in OUTCOMES,"SWITCH_OUTCOME")
        category=now()
        driver.proceed_category_b();gate()
        got=wait(lambda:wire.observed("B_CATEGORY",category,now(),owned_header=True),"SWITCH_FINAL_B_CATEGORY",min(10.,active-now()))
        need(got is not None and got.end>old.end and wire.no_old_catalogue_after(choose),"SWITCH_OLD_ROUTE_OR_NO_B")
        need(driver.exit_same_owner() and now()<active and wire.no_old_catalogue_after(choose),"SWITCH_NORMAL_BACK")
        report(FACTS[2])
        return Result(outcome,not old.closed and after)
    finally:
        wire.resume.set()
