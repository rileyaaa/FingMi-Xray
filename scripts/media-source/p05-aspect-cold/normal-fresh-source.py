"""Private adapter for the ordinary TV D-pad Settings + focused synthetic URL.
No unconditional touch, storage setting changes, external URLs, or preloading DB.
"""
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,re,time

PINS={
    "a06-settings/settings-persistence.py":"e51ddc6f9f6b2888b9e02207c0f51c312f8a02a0",
    "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
}
APP="com.fongmi.android.tv"
LOOP=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})")

def need(ok,why):
    if not ok:raise ValueError(why)

def pin(base,name):
    path=Path(base)/name
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=100000,
         "P05_SETTINGS_SOURCE_PIN")
    data=path.read_bytes()
    need(sha1(b"blob "+str(len(data)).encode()+bytes(1)+data).hexdigest()==PINS[name],
         "P05_SETTINGS_SOURCE_PIN")
    return run_path(str(path))

def attach(base,*,clock=time.monotonic,sleep=time.sleep):
    A=pin(base,"a06-settings/settings-persistence.py")
    S=pin(base,"tv-ci-source-storage.py")
    return lambda tv,vod,origin,j,end:configure(A,S,tv,vod,origin,j,end,clock=clock,sleep=sleep)

def configure(pref,storage,tv,vod,origin,j,cut,*,clock,sleep):
    match=LOOP.fullmatch(origin) if type(origin) is str else None
    need(match is not None and 1024<=int(match[1])<=65535 and type(cut) is float and math.isfinite(cut)
         and 32<=cut-clock()<=145,"P05_SETTINGS_TEST_SOURCE_SCOPE")
    stat=tv["shell"]("pidof",APP,timeout=2)
    need(type(stat) is str and re.fullmatch(r"[1-9][0-9]{0,9}",stat),"P05_SETTINGS_VIEW_OWNER")
    driver=pref["settings_reader"](storage,tv,cut)
    driver.pid=stat
    expected=origin+vod["CONFIG"]
    controller=[None,None,False]
    def wait(fn,why,seconds=12):
        stop=min(cut,clock()+seconds)
        while clock()<stop:
            out=fn()
            if clock()<stop and out:return out
            sleep(.3)
        raise ValueError(why)
    def settings():
        need(controller==[None,None,False] and driver.owns(APP,"HomeActivity") and clock()<cut,
             "P05_SETTINGS_ENTRY_ORDER")
        s=driver.settings()
        need(s is not None and s==driver.owns(APP,"SettingActivity") and clock()<cut,
             "P05_SETTINGS_SCREEN_OWNER")
        controller[0]=s
    def opt(name):
        s=controller[0]
        if name=="vod":
            need(s is not None and controller[1] is None and controller[2] is False
                 and driver.owns(APP,"SettingActivity")==s and clock()<cut,"P05_SETTINGS_CONFIG_ORDER")
            driver.click(lambda n:pref["rid"](n,"vod"),cls="SettingActivity",anchor=s)
            def dialog():
                d=driver.owns(APP,"SettingActivity")
                return d if d is not None and d!=s else None
            controller[1]=wait(dialog,"P05_SETTINGS_NEW_EDITOR",7.)
        elif name=="positive":
            d=controller[1]
            need(d is not None and controller[2] is False and driver.owns(APP,"SettingActivity")==d
                 and field("P05_SETTINGS_POSITIVE_FIELD").get("text")==expected,"P05_SETTINGS_SAVE_ORDER")
            driver.click(lambda n:pref["rid"](n,"positive"),cls="SettingActivity",anchor=d)
            wait(lambda:driver.owns(APP,"SettingActivity")==s,"P05_SETTINGS_PROMPT_DID_NOT_CLOSE",7.)
            controller[2]=True
        else:
            raise ValueError("P05_SETTINGS_OPTION_OUT_OF_SCOPE")
    def field(tag):
        need(tag in ("VOD_BEFORE_INPUT","VOD_AFTER_INPUT","P05_SETTINGS_POSITIVE_FIELD")
             and controller[1] is not None and controller[2] is False,"P05_SETTINGS_FIELD_ORDER")
        r=driver.snapshot(APP,"SettingActivity")
        need(r is not None and r.owner==controller[1] and driver.owns(APP,"SettingActivity")==controller[1]
             and clock()<cut,"P05_SETTINGS_FIELD_OWNER")
        choices=[n for n in r.nodes if pref["rid"](n,"text") and n.get("class")=="android.widget.EditText"
                 and n.get("enabled")=="true" and n.get("focusable")=="true"]
        need(len(choices)==1 and choices[0].get("focused")=="true","P05_SETTINGS_FIELD_NOT_FOCUSED")
        return choices[0]
    def focus_only(entry):
        # Legacy interface names this callback tap; no actual touch is sent.
        live=field("VOD_BEFORE_INPUT")
        need(entry.attrib==live.attrib and live.get("focused")=="true"
             and live.get("text","") in ("","Please enter the config…","請輸入配置…","请输入配置…"),
             "P05_SETTINGS_CLICKLESS_FIELD")
    def shell(*args,timeout=5,check=True):
        left=cut-clock()
        need(left>.2,"P05_SETTINGS_STAGE_DEADLINE")
        if args[:3]==("input","dpad","keyevent"):
            need(controller[2] is True and len(args)==4 and args[-1] in
                 ("KEYCODE_DPAD_DOWN","KEYCODE_DPAD_UP","KEYCODE_DPAD_LEFT","KEYCODE_DPAD_RIGHT","KEYCODE_DPAD_CENTER")
                 and any(driver.owns(APP,stage) for stage in ("HomeActivity","VodActivity")),
                 "P05_SETTINGS_STOCK_NAVIGATION_SCOPE")
        elif args and args[0]=="input":
            need(args in (("input","text","h"),("input","text",expected[7:]))
                 and controller[1] is not None and driver.owns(APP,"SettingActivity")==controller[1]
                 and not controller[2],"P05_SETTINGS_TEXT_SCOPE")
            f=field("VOD_BEFORE_INPUT")
            expect="" if args[-1]=="h" else "http://"
            v=f.get("text","")
            if not expect:need(v in ("","Please enter the config…","請輸入配置…","请输入配置…"),
                               "P05_SETTINGS_TEXT_NOT_EMPTY")
            else:need(v==expect,"P05_SETTINGS_PREFIX_UNWITNESSED")
        left=cut-clock()
        need(left>.2,"P05_SETTINGS_STAGE_DEADLINE")
        ret=tv["shell"](*args,timeout=min(timeout,left-.1),check=check)
        need(clock()<cut,"P05_SETTINGS_STAGE_DEADLINE")
        return ret
    def key(k):
        need(controller[2] is True and k=="BACK" and driver.owns(APP,"SettingActivity")==controller[0]
             and clock()<cut,"P05_SETTINGS_BACK_SCOPE")
        driver.key(controller[0],"BACK")
    proxy={**tv,"settings":settings,"open_option":opt,"playlist_entry":field,"tap":focus_only,
           "shell":shell,"wait":wait,"key":key}
    return vod["show_catalog"](proxy,origin,j,lambda _:None)
