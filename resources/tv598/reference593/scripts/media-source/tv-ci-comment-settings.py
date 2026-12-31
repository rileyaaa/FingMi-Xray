"""Use the stock TV remote menu to enable the opted-in synthetic comment API."""
import re

OFF=frozenset(("Off","關","关"))
ON=frozenset(("On","開","开"))
PACKAGE="com.fongmi.android.tv"
TITLES=("HomeActivity","SettingActivity","SettingPlayerActivity","SettingDanmakuActivity")
FIELDS=("danmakuLoad","danmakuAuto")
RX={name:re.compile(r"^[ \t]*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "+
                   re.escape(PACKAGE)+r"/(?:"+re.escape(PACKAGE)+r")?\.ui\.activity\."+name+r"\}[ \t]*$")
    for name in TITLES}


def row_token(driver,key):
    if key not in FIELDS:
        return None
    screen=driver.snapshot(PACKAGE,"SettingDanmakuActivity")
    if screen is None:
        return None
    rows=[n for n in screen.nodes if n.get("resource-id")==PACKAGE+":id/"+key]
    if len(rows)!=1:
        return None
    row=rows[0]
    labels=tuple(n.get("text") for n in row.iter("node") if n.get("resource-id")==PACKAGE+":id/"+key+"Text"
                 and n in screen.nodes)
    if len(labels)!=1:
        return None
    label=labels[0]
    return True if label in ON else False if label in OFF else None


def arm(tv,driver,report):
    req,sh,wait=tv["require"],tv["shell"],tv["wait"]
    pid=sh("pidof",PACKAGE,timeout=3)
    req(re.fullmatch("[1-9][0-9]{0,9}",pid) is not None,"P09_SETTINGS_PID")
    driver.pid=pid
    def owned(name,expected=None):
        raw=sh("dumpsys","window",timeout=4)
        if sh("pidof",PACKAGE,timeout=3)!=pid:
            raise tv["Stop"]("P09_SETTINGS_PROCESS_CHANGED")
        focus=[line for line in raw.splitlines() if line.lstrip().startswith("mCurrentFocus=")]
        hit=RX[name].fullmatch(focus[0]) if len(focus)==1 else None
        return hit[1] if hit and (expected is None or hit[1]==expected) else None
    def exact(cls,existing=None):
        return wait(lambda:owned(cls,existing),"P09_SETTINGS_OWNER_UNWITNESSED",7)

    home=exact("HomeActivity")
    tv["settings"]()
    settings=exact("SettingActivity")
    driver.click(lambda n:n.get("resource-id")==PACKAGE+":id/player",cls="SettingActivity",step="PLAYER")
    player=exact("SettingPlayerActivity")
    driver.click(lambda n:n.get("resource-id")==PACKAGE+":id/danmaku",cls="SettingPlayerActivity",step="COMMENTS")
    sheet=exact("SettingDanmakuActivity")
    def selected(key,want):
        exact("SettingDanmakuActivity",sheet)
        answer=row_token(driver,key)
        exact("SettingDanmakuActivity",sheet)
        return answer is want
    for field in FIELDS:
        req(wait(lambda:selected(field,False),"P09_SETTINGS_PREVIOUS_STATE_NOT_FRESH",5),
            "P09_SETTINGS_PREVIOUS_STATE_NOT_FRESH")
        driver.click(lambda n:n.get("resource-id")==PACKAGE+":id/"+field,cls="SettingDanmakuActivity",step={"danmakuLoad":"LOAD","danmakuAuto":"AUTO"}[field])
        req(wait(lambda:selected(field,True),"P09_SETTINGS_OPTION_NOT_CONFIRMED",6),
            "P09_SETTINGS_OPTION_NOT_CONFIRMED")
    # Source import must already have installed the local synthetic API, or
    # Auto will be absent and the trial stops without an alternate provider.
    for here,back,window in (("SettingDanmakuActivity","SettingPlayerActivity",player),
                             ("SettingPlayerActivity","SettingActivity",settings),
                             ("SettingActivity","HomeActivity",home)):
        owner=driver.screen(here)
        driver.back(owner)
        exact(back,window)
    report("P09_COMMENT_LOAD_AND_AUTO_NORMAL_UI")
