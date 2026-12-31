"""One normal TV render toggle from the shipped Surface setting to Texture.

Readback is a preference, not a rendered frame. Fullscreen engine/body/visual
proof must still be collected by the existing synthetic media acceptance path.
"""
import re

PKG="com.fongmi.android.tv"
NAMES=("HomeActivity","SettingActivity","SettingPlayerActivity","SettingOutputActivity")
WINDOWS={name:re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "+re.escape(PKG)+
                         r"/(?:"+re.escape(PKG)+r")?\.ui\.activity\."+name+r"\}[ \t]*$")
         for name in NAMES}


def select(tv,vod,control,report):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    req(vod["PKG"]==PKG and callable(control),"RENDER_OUTPUT_SCOPE")
    pid=sh("pidof",PKG,timeout=3)
    req(re.fullmatch("[1-9][0-9]{0,9}",pid) is not None,"RENDER_OUTPUT_PID")
    def window(name):
        raw=sh("dumpsys","window",timeout=4)
        rows=[line for line in raw.splitlines() if line.lstrip().startswith("mCurrentFocus=")]
        match=WINDOWS[name].fullmatch(rows[0]) if len(rows)==1 else None
        return match[1] if match is not None else None

    def same():
        req(sh("pidof",PKG,timeout=3)==pid,"RENDER_OUTPUT_PROCESS_CHANGED")

    def owned(name,token=None):
        same()
        live=window(name)
        req(live is not None and (token is None or token==live),"RENDER_OUTPUT_WINDOW_CHANGED")
        return live

    def stage(name):
        token=wait(lambda:window(name),"RENDER_OUTPUT_SCREEN_UNWITNESSED",6)
        return owned(name,token)

    def press(name,token,key):
        owned(name,token)
        vod["dpad_key"](tv,key,"RENDER_OUTPUT_INPUT_REFUSED")
        same()

    def baseline(screen,mode):
        owned("SettingOutputActivity",screen)
        observed=control("RENDER_SETTING",timeout=5)
        req(getattr(observed,"observation",None)==mode,"RENDER_OUTPUT_PREFERENCE_UNWITNESSED")
        owned("SettingOutputActivity",screen)

    home=owned("HomeActivity")
    tv["settings"]()
    settings=stage("SettingActivity")
    tv["open_option"]("player")
    player=stage("SettingPlayerActivity")
    # The existing exact owner helper requires actual focused initial engine.
    engine=control("ENGINE_SETTING",timeout=5)
    req(engine and getattr(engine,"engine",None)=="MPV","RENDER_OUTPUT_NOT_MPV")
    owned("SettingPlayerActivity",player)
    tv["open_option"]("output")
    screen=stage("SettingOutputActivity")
    baseline(screen,"RENDER_PREF_SURFACE")
    press("SettingOutputActivity",screen,"DPAD_CENTER")
    baseline(screen,"RENDER_PREF_TEXTURE")
    press("SettingOutputActivity",screen,"BACK")
    stage("SettingPlayerActivity")
    owned("SettingPlayerActivity",player)
    tv["open_option"]("output")
    reopened=stage("SettingOutputActivity")
    baseline(reopened,"RENDER_PREF_TEXTURE")
    press("SettingOutputActivity",reopened,"BACK")
    stage("SettingPlayerActivity")
    press("SettingPlayerActivity",player,"BACK")
    stage("SettingActivity")
    press("SettingActivity",settings,"BACK")
    stage("HomeActivity")
    owned("HomeActivity",home)
    report("MPV_TEXTURE_SETTING_NORMAL_READBACK")
    return True
