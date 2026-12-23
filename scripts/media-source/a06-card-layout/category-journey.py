"""Separate A06 four-phase normal category sizes, under stock setup and existing permission."""
from pathlib import Path
from runpy import run_path
import math
import re
import time

D=Path(__file__).resolve().parent
V=run_path(str(D/"category-card-size.py"))
C=V["C"]
P=V["P"]
CASE="A06_NORMAL_CATEGORY_CARD_SIZE"
STEPS=("A06_CATEGORY_CARDS_LARGE","A06_CATEGORY_CARDS_WARM_EXTRA",
       "A06_CATEGORY_CARDS_COLD_EXTRA","A06_CATEGORY_CARDS_RESTORED")
def need(ok,why):V["need"](ok,why)

def journey(prefs,d,observe,seed,origin,ledger,identity,*,deadline,clock=time.monotonic,emit):
    need(type(deadline) is float and math.isfinite(deadline) and 835<=deadline-clock()<=1120
         and type(origin) is str and re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin)
         and all(callable(x) for x in (observe,seed,identity,emit)) and identity() is True,"JOURNEY_NOT_RUN")
    cut=deadline-55.
    def guard(seconds):
        need(clock()+seconds<cut and identity() is True,"APP_OR_BUDGET")
    def visit(index):
        guard(44.)
        pair=observe(d.pid,index,cut)
        need(type(pair) is tuple and len(pair)==2 and all(type(r) is V["Reading"] and
             r.index==index and r.pid==d.pid and r.sampled<=clock()<cut for r in pair),"EXACT_CATEGORY_PAIR")
        return pair
    home=d.screen("HomeActivity")
    pid=d.pid
    need(P["PID"].fullmatch(pid) is not None,"FRESH_PID")
    ledger.arm(0,clock())
    need(seed(origin+C["CONFIG"],C["TITLE"],pid,cut) is True and
         d.pid==pid and d.owns(V["PKG"],"HomeActivity")==home,"SEED_AND_HOME")
    guard(40.)
    d.settings();initial=prefs["stable"](d,(False,2));prefs["home"](d,initial)
    read=[visit(2)];emit(STEPS[0])
    guard(165.)
    d.settings()
    original=prefs["stable"](d,(False,2))
    extra=prefs["change"](d,original,"size")
    need(extra.values==(False,3) and extra.pid==pid,"WARM_PREFERENCE")
    prefs["home"](d,extra)
    read.append(visit(3));emit(STEPS[1])
    guard(155.)
    d.settings()
    warm=prefs["stable"](d,(False,3));prefs["cold"](d,warm)
    fresh=prefs["stable"](d,(False,3))
    need(fresh.pid!=pid and fresh.locale==initial.locale,"COLD_PREFERENCE")
    prefs["home"](d,fresh)
    read.append(visit(3));emit(STEPS[2])
    guard(155.)
    d.settings();a=prefs["stable"](d,(False,3))
    for value in (0,1,2):
        a=prefs["change"](d,a,"size")
        need(a.values==(False,value),"RESTORE_SEQUENCE")
    prefs["cold"](d,a)
    final=prefs["stable"](d,(False,2))
    need(final.pid not in (pid,fresh.pid) and final.locale==initial.locale,"RESTORED_PREFERENCE")
    prefs["home"](d,final)
    read.append(visit(2))
    need(V["assert_sequence"](tuple(read)) is True and identity() is True and clock()<cut,
         "CATEGORY_GEOMETRY_NOT_RETAINED")
    # Reverse and uninstall remain the outer same-job scoped responsibility.
    return STEPS[-1]
