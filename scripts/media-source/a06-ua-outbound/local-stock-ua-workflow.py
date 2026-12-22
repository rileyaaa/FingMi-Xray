"""Independent ordinary Settings -> VIEW -> Settings candidate; no trigger hook."""
from pathlib import Path
import re,runpy

D=Path(__file__).resolve().parent
W=runpy.run_path(str(D/"ordinary-view-headers.py"))
A=runpy.run_path(str(D.parent/"a06-ua/ua-stock-android-adapter.py"))
API=A["API"]
ASSERT=W["needs"]

def home(driver,pid,base,start):
    owner=driver.verify(base)
    ASSERT(base.pid==pid and not base.modal and base.focus=="ua" and owner[0]==base.window,"SETTINGS_RETURN_OWNER")
    driver.settings.key(owner,"BACK")
    parent=driver.wait(lambda:driver.window("SettingActivity"),"A06_UA_WIRE_PARENT_RETURN",10)
    driver.settings.key(parent,"BACK")
    current=driver.wait(lambda:driver.window("HomeActivity"),"A06_UA_WIRE_HOME_RETURN",12)
    ASSERT(current==start and driver.window("HomeActivity")==start and driver.pid==pid,"SETTINGS_RETURN_HOME")

def update(driver,start,before,after):
    ASSERT(before in ("",API["TYPED"]) and after in ("",API["TYPED"]) and before!=after and
           API["TYPED"]==W["USER"] and driver.window("HomeActivity")==start and
           driver.cut-driver.now()>=85,"SETTINGS_BUDGET_OR_OWNER")
    pid=driver.pid
    driver.open_player()
    base=API["at"](driver,"engine",pid=pid,modal=False)
    base,ed=API["fresh_modal"](driver,pid,base)
    ASSERT(ed.value==before,"SETTINGS_BEFORE_VALUE")
    if after:driver.type(ed,after)
    else:driver.clear(ed)
    changed=API["at"](driver,API["FIELD"],pid=pid,window=ed.window,modal=True)
    ASSERT(changed.value==after and changed.boxes==ed.boxes,"SETTINGS_EDIT_VALUE")
    base=API["close"](driver,pid,base,changed)
    base,ed=API["fresh_modal"](driver,pid,base)
    ASSERT(ed.value==after,"SETTINGS_CONFIRM_VALUE")
    base=API["close"](driver,pid,base,ed,discard=True)
    home(driver,pid,base,start)

def run(io,driver,deps,scope,report,*,deadline):
    # The explicit verified stock caller remains required: this local entry
    # never installs, signs, launches an Android VM, or touches other settings.
    ASSERT(callable(report) and callable(scope) and 485<=deadline-driver.now()<=1120,"JOURNEY_START_BUDGET")
    origin=driver.wait(lambda:driver.window("HomeActivity"),"A06_UA_WIRE_INITIAL_HOME",12)
    pid=driver.pid
    ASSERT(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",pid) and driver.window("HomeActivity")==origin,
           "JOURNEY_INITIAL_PID")
    phase=[]
    def playback(capture,i):
        player=io(capture)
        owned=player.home()
        ASSERT(driver.pid==pid and driver.window("HomeActivity")==origin and owned is not None and
               (owned.pid,owned.home_window)==(pid,origin[0]),"SHARED_HOME_RECEIPT")
        result=W["ordinary_once"](player,deps,i)
        ASSERT(result is True and player.home()==owned and driver.pid==pid and
               driver.window("HomeActivity")==origin,"SAME_HOME_AND_PROCESS")
    with scope() as capture:
        update(driver,origin,"",API["TYPED"])
        for i in (0,1):
            playback(capture,i)
            phase.append(W["FACTS"][i]);report(phase[-1])
        update(driver,origin,API["TYPED"],"")
        playback(capture,2)
    ASSERT(driver.window("HomeActivity")==origin and driver.pid==pid and
           driver.now()<deadline-40 and tuple(phase)==W["FACTS"][:2],"FINAL_FENCE")
    report(W["FACTS"][-1])
    return True
