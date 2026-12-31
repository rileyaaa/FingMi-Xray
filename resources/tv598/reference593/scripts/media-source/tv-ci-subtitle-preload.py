"""Read normal stock TV preload/EXO settings before the subtitle case."""
import re

PKG="com.fongmi.android.tv"
SCREEN="SettingPreloadActivity"
PID=re.compile("[1-9][0-9]{0,9}")
OFF=frozenset(("Off","關","关"))


def state(driver,owner):
    sample=driver.snapshot(PKG,SCREEN)
    if sample is None or sample.owner!=owner:
        return None
    rows=[n for n in sample.nodes if n.get("resource-id")==PKG+":id/preload"]
    if len(rows)!=1:
        return None
    labels=[n for n in sample.nodes if n.get("resource-id")==PKG+":id/preloadText"]
    if len(labels)!=1 or labels[0] not in tuple(rows[0].iter("node")):
        return None
    return labels[0].get("text","") in OFF


def read(tv,driver,control,*,report):
    req,sh=tv["require"],tv["shell"]
    pid=sh("pidof",PKG,timeout=3)
    req(PID.fullmatch(pid) is not None,"SRT_SETTING_APP_PROCESS")
    driver.pid=pid

    def direct(name,prior=None):
        owner=driver.screen(name)
        req((prior is None or owner==prior) and sh("pidof",PKG,timeout=3)==pid,
            "SRT_SETTING_OWNER_CHANGED")
        return owner

    home=direct("HomeActivity")
    tv["settings"]()
    settings=direct("SettingActivity")
    # Use precisely the normal entry used by the engine control case. Do
    # it from clean Home before entering a VOD source or opening its editor.
    tv["open_option"]("player")
    player=direct("SettingPlayerActivity")
    def engine():
        direct("SettingPlayerActivity",player)
        got=control("ENGINE_SETTING",timeout=5)
        direct("SettingPlayerActivity",player)
        value=getattr(got,"engine",None)
        return value if got and value in ("EXO","MPV") else None
    got=tv["wait"](engine,"SRT_SETTING_ENGINE_UNWITNESSED",10)
    req(got=="EXO","SRT_SETTING_MPV_INSTEAD_OF_EXO")
    driver.click(lambda n:n.get("resource-id")==PKG+":id/preload",cls="SettingPlayerActivity")
    preload=direct(SCREEN)
    # Read-only setting: if preloading is enabled this new test is not
    # eligible. Never toggle or use a shell settings/db shortcut.
    req(state(driver,preload) is True and state(driver,preload) is True,
        "SRT_SETTING_PRELOAD_OFF_NOT_WITNESSED")
    direct(SCREEN,preload)
    driver.back(preload);direct("SettingPlayerActivity",player)
    driver.back(player);direct("SettingActivity",settings)
    driver.back(settings);direct("HomeActivity",home)
    report("SRT_ENGINE_AND_PRELOAD_UI","VERIFIED")
    return True,True
