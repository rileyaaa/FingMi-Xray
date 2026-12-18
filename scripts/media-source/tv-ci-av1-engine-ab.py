
"""Independent ordinary TV AV1 engine A/B. Never changes decoder or any product default."""
from pathlib import Path
import re
import time

AB={"P05_AV1_EXO":"EXO","P05_AV1_MPV":"MPV"}
PKG="com.fongmi.android.tv"
WINDOWS={name:re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "
                           +re.escape(PKG)+r"/(?:"+re.escape(PKG)+r")?\.ui\.activity\."
                           +name+r"\}[ \t]*$") for name in ("HomeActivity","SettingActivity","SettingPlayerActivity")}

def window(tv,name):
    rows=[line for line in tv["shell"]("dumpsys","window",timeout=4).splitlines() if line.lstrip().startswith("mCurrentFocus=")]
    match=WINDOWS[name].fullmatch(rows[0]) if len(rows)==1 else None
    return match[1] if match is not None else None

def choose(tv,vod,controls,expected):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    req(expected in AB.values() and PKG==vod["PKG"] and callable(controls),"AV1_AB_ENGINE_SCOPE")
    pid=sh("pidof",PKG,timeout=3)
    home=window(tv,"HomeActivity")
    req(re.fullmatch(r"[1-9][0-9]{0,9}",pid) is not None and home is not None,"AV1_AB_NO_HOME_OWNER")
    def same_pid():
        req(sh("pidof",PKG,timeout=3)==pid,"AV1_AB_PROCESS_REPLACED")
    tv["settings"]()
    main=wait(lambda:window(tv,"SettingActivity"),"AV1_AB_NO_SETTINGS",6)
    same_pid()
    tv["open_option"]("player")
    player=wait(lambda:window(tv,"SettingPlayerActivity"),"AV1_AB_NO_ENGINE_SETTINGS",6)
    def verify(target):
        same_pid()
        req(window(tv,"SettingPlayerActivity")==player,"AV1_AB_SETTINGS_OWNER_REPLACED")
        mode=controls("ENGINE_SETTING",timeout=4)
        req(mode and mode.engine==target,"AV1_AB_SETTING_NOT_CONFIRMED")
        same_pid()
        req(window(tv,"SettingPlayerActivity")==player,"AV1_AB_SETTINGS_OWNER_REPLACED")
    # Separate fresh process profiles always begin at the shipped EXO
    # setting, not an inherited favourite. No blind retry of a toggle.
    verify("EXO")
    if expected=="MPV":
        vod["dpad_key"](tv,"DPAD_CENTER","AV1_AB_TOGGLE_NOT_SENT")
        verify("MPV")
    vod["dpad_key"](tv,"BACK","AV1_AB_SETTING_BACK_NOT_SENT")
    wait(lambda:window(tv,"SettingActivity")==main,"AV1_AB_BACK_WRONG_SETTINGS",6)
    same_pid()
    vod["dpad_key"](tv,"BACK","AV1_AB_SETTING_BACK_NOT_SENT")
    wait(lambda:window(tv,"HomeActivity")==home,"AV1_AB_BACK_WRONG_HOME",6)
    same_pid()
    return expected


def active(expected,view,sample,same,require):
    """Normal fullscreen menu observation; never force a fallback backend."""
    require(expected in AB.values(),"AV1_AB_ENGINE_SCOPE")
    before=sample()
    require(before is not None and before.status=="PLAYING" and before.title=="TITLE_MATCH"
            and before.speed==1.,"AV1_AB_OWNER_NOT_PLAYING")
    proof=view("ENGINE_CHECK_"+expected,timeout=8)
    require(proof,"AV1_AB_ENGINE_NOT_OBSERVED")
    after=sample()
    require(after is not None and after.status=="PLAYING" and after.title=="TITLE_MATCH"
            and after.speed==1. and same(before,after),"AV1_AB_SESSION_REPLACED_DURING_ENGINE_CHECK")
    return True
