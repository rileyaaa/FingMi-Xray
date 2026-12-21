"""One isolated stock history short-delete lane. No runner process is started here."""
import hashlib
from pathlib import Path
import runpy
BASE=Path(__file__).resolve().parent
ADAPTER=runpy.run_path(str(BASE/"ordinary-owned-adapter.py"))
A=ADAPTER["A"]
CASE="A04_HISTORY_SINGLE_DELETE"
VERSION="A04_HISTORY_SINGLE_DELETE_VERSION"
STEPS=A["STEPS"]
PINS={"home-history-acceptance.py":"022ffdb88ac41e8492234539ae96ed1a0ea592d8",
      "home-history-scope.py":"d8706c3b698876ec610b603090c42df5197fb9ac"}
def proof(path):
    z=path.read_bytes()
    A["require"](hashlib.sha1(f"blob {len(z)}\0".encode()+z).hexdigest()==PINS[path.name],
                 "A04_SHORT_HOSTED_PIN")
    return z.decode()
def load(historical):
    origin=Path(historical)
    sc=origin/"home-history-scope.py"
    core=proof(sc)
    for old,new in (
        ('SCOPE="A04_HOME_HISTORY"','SCOPE=CASE'),
        ('MIN_SECONDS=530.','MIN_SECONDS=650.'),
        ('expected=modules["keys"]["PHASES"]','expected=STEPS'),
        ('stock(final_shell,scope[-1])==pid','stock(final_shell,scope[-1])==exact.pid and exact.pid!=pid'),
    ):core=A["replace"](core,old,new)
    sc_native=ADAPTER["module"]("a04_short_scope_private",sc,core,{"CASE":CASE,"STEPS":STEPS})
    old=origin/"home-history-acceptance.py"
    c=proof(old)
    for before,after in (
        ('CASE="A04_HOME_HISTORY"','CASE=CASE_NAME'),
        ('PHASES=("SEEDED_HISTORY_AND_REAL_FOCUS","LONG_OK_ENTERED_VISIBLE_DELETE_MODE",\n'
         '        "BACK_CANCELLED_WITH_BOTH_CARDS_INTACT","SCROLLED_BACK_TO_TOP_FUNCTIONS")','PHASES=STEPS'),
        ('WORK=530.','WORK=650.'),
        ('ci["HOME_HISTORY_VIEW_VERSION"]','ci[CASE_VERSION]'),
        ('scope=read(source,"a04-home/home-history-scope.py")',
         'scope=SCOPED\n        mods["host"]={"Normal":HOST}'),
    ):c=A["replace"](c,before,after)
    env={"CASE_NAME":CASE,"CASE_VERSION":VERSION,"STEPS":STEPS,"SCOPED":sc_native,"HOST":ADAPTER["project"](origin)}
    return ADAPTER["module"]("a04_short_hosted_private",old,c,env)
