"""Ordinary remote-only ingress to the existing EXO settings readback."""
from pathlib import Path
import hashlib,re,runpy,time

D=Path(__file__).resolve().parent
SOURCES={
    "a06-settings/settings-persistence.py":"e51ddc6f9f6b2888b9e02207c0f51c312f8a02a0",
    "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
    "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
}
APP="com.fongmi.android.tv"
PID=re.compile(r"[1-9][0-9]{0,9}")
ROUTE_FAILURES=frozenset((
    "A06_HOME_SCREEN_UNWITNESSED","A06_HOME_OWNER_CHANGED","A06_HOME_FUNCTION_ROW_UNWITNESSED",
    "A06_HOME_FUNCTION_FOCUS_UNWITNESSED","A06_HOME_FOCUS_MOVE_UNWITNESSED",
    "A06_HOME_NAVIGATION_BOUND","A06_SETTINGS_SCREEN_UNWITNESSED","A06_SETTINGS_WINDOW_SCOPE",
    "A06_SETTINGS_READ_BUDGET","A06_SYSTEM_IDLE_UNWITNESSED","A06_OWN_XML_CLEANUP","A06_ACTIVE_DEADLINE",
    "A06_SETTINGS_FOCUS_UNWITNESSED","A06_SETTINGS_FOCUS_CYCLE","A06_SETTINGS_FOCUS_CHANGED",
    "A06_SETTINGS_FOCUS_NO_PROGRESSION","A06_SETTINGS_FOCUS_OWNER_CHANGED","A06_SETTINGS_FOCUS_BUDGET",
    "A06_SETTINGS_UI_NOT_WITNESSED","A06_SETTINGS_PERMISSION_TARGET_CHANGED",
    "A06_SETTINGS_KEY_NOT_ACKNOWLEDGED","STORAGE_FOCUS_OWNER_CHANGED","STORAGE_KEY_NOT_ACKNOWLEDGED",
    "ADB_SHELL_TIMEOUT","STORAGE_TIME_EXPIRED",
))

def need(ok,code):
    if not ok:raise ValueError(code)

def verify(path,expected):
    need(path.is_file() and not path.is_symlink() and not path.parent.is_symlink()
         and 0<path.stat().st_size<=100000,"P05_EXIT_SETTINGS_TESTER_INPUT")
    raw=path.read_bytes()
    need(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==expected,
         "P05_EXIT_SETTINGS_TESTER_INPUT")

def attach(tv,base,deadline):
    # This scope already verifies the installed product APK, helper, ABI, API
    # and loopback before coming here. Use the witnessed A06 normal remote
    # Settings reader; permission/settings mutations are not dispatched.
    base=Path(base)
    for name,want in SOURCES.items():verify(base/name,want)
    pref=runpy.run_path(str(base/"a06-settings/settings-persistence.py"))
    storage=runpy.run_path(str(base/"tv-ci-source-storage.py"))
    target=tv["shell"]("pidof",APP,timeout=3)
    now=time.monotonic()
    need(type(target) is str and PID.fullmatch(target) is not None and
         type(deadline) is float and now+275<=deadline,"P05_EXIT_SETTINGS_OWNER_OR_BUDGET")
    cut=min(now+105,deadline-175)
    driver=pref["settings_reader"](storage,tv,cut)
    driver.pid=target
    before=driver.owns(APP,"HomeActivity")
    expected=".ui.activity.HomeActivity"
    need(before is not None and before[2] in (expected,APP+expected)
         and time.monotonic()<cut,"P05_EXIT_SETTINGS_INITIAL_HOME")
    parent=None
    opened=False
    supplied=tv.get("Stop",ValueError)
    def action(stage,call):
        try:return call()
        except (supplied,ValueError) as e:
            code=str(e)
            detail=code if code in ROUTE_FAILURES else "UNWITNESSED"
            raise ValueError(f"P05_EXIT_{stage}_{detail}") from None
    def settings():
        nonlocal parent
        need(parent is None and not opened and driver.owns(APP,"HomeActivity")==before
             and time.monotonic()<cut,"P05_EXIT_SETTINGS_CALL_ORDER")
        parent=action("HOME",driver.settings)
        exact=".ui.activity.SettingActivity"
        need(parent is not None and parent[2] in (exact,APP+exact)
             and time.monotonic()<cut and driver.owns(APP,"SettingActivity")==parent,
             "P05_EXIT_SETTINGS_PARENT_CHANGED")
    def open_option(name):
        nonlocal opened
        need(name=="player" and parent is not None and not opened
             and driver.owns(APP,"SettingActivity")==parent and time.monotonic()<cut,
             "P05_EXIT_SETTINGS_PLAYER_CALL_SCOPE")
        opened=True
        action("PLAYER",lambda:driver.click(lambda n:pref["rid"](n,"player"),
               cls="SettingActivity",anchor=parent))
    return {**tv,"settings":settings,"open_option":open_option}


def engine_only(tv,engine,base,deadline):
    # Protect only the one normal EXO preference read. The VOD setup
    # later deliberately opens Settings again for its source. That second
    # use must keep its original independent scoped settings callbacks.
    entered=False
    original=engine["choose"]
    def choose(value,vod,controls,mode):
        nonlocal entered
        need(value is tv and mode=="EXO" and not entered,"P05_EXIT_ENGINE_PREFLIGHT_SCOPE")
        entered=True
        return original(attach(value,base,deadline),vod,controls,mode)
    return {**engine,"choose":choose}
