"""Distinct A07 precondition: ordinary app file picker, no config save."""
from dataclasses import dataclass
from pathlib import Path
import math
import runpy

P=Path(__file__).resolve().parent
E=runpy.run_path(str(P/"direct-entry.py"))
J=E["J"]
APP=E["APP"]
SYS=E["SYSTEM"]
BLANK=("","Please enter the config…","請輸入配置…","请输入配置…")
def need(x,c): E["need"](x,"VISIBLE_PICKER_"+c)

@dataclass(frozen=True)
class Grant:
    home:tuple
    pid:str
    after:float

def seed(d,s,active,checked,released,clock,cut):
    need(type(cut) is float and math.isfinite(cut) and 240<=cut-clock()<=1120
         and not d.grant_possible and callable(checked) and checked() is True and released() is True,
         "START_SCOPE")
    home=d.screen("HomeActivity")
    need(E["owned"](d,active,home,"HomeActivity",clock,cut),"ORIGINAL_HOME")
    d.home_settings()
    setting=d.screen("SettingActivity")
    def pristine():
        tree=d.snapshot(APP,"SettingActivity")
        if tree is None or tree.owner!=setting:return None
        row=s["unique"](n for n in tree.nodes if s["rid"](n,"liveUrl"))
        return (setting,s["name"](row)) if row is not None else None
    old=d.wait(pristine,"A07_VISIBLE_PICKER_SETTINGS_VALUE_UNWITNESSED",8)
    need(old==pristine() and old[1] in BLANK
         and E["owned"](d,active,setting,"SettingActivity",clock,cut),"ORIGINAL_VALUE")
    d.editor()
    editor=d.editor_view()
    need(editor is not None and editor[0]!=setting and s["name"](editor[1]) in BLANK
         and E["owned"](d,active,editor[0],"SettingActivity",clock,cut),"EDITOR_OWNER")
    d.choose(lambda n:s["rid"](n,"choose"),"SettingActivity",anchor=editor[0])
    target=d.wait(lambda:d.owns(SYS) or d.owns(APP,"FileActivity"),"A07_VISIBLE_PICKER_PERMISSION_NOT_SHOWN",14)
    need(target[1]==SYS and d.owns(SYS)==target and active.sh("pidof",APP,timeout=3)==d.pid,"PERMISSION_WINDOW")
    # Performs only the user's ordinary per-app permission toggle in the
    # actual Android Settings UI. Failed focus never sends a toggle.
    d.permit(True)
    picker=d.screen("FileActivity")
    need(d.grant_possible and picker!=editor[0] and E["owned"](d,active,picker,"FileActivity",clock,cut),
         "PERMISSION_HANDOFF")
    # Back and cancel in the original editor, never select a file or apply
    # changed configuration. Do not accept another live editor or modal.
    d.back(picker)
    returned=d.wait(d.editor_view,"A07_VISIBLE_PICKER_ORIGINAL_EDITOR_NOT_WITNESSED",8)
    need(returned[0]==editor[0] and s["name"](returned[1])==s["name"](editor[1])
         and E["owned"](d,active,editor[0],"SettingActivity",clock,cut),"CANCEL_EDITOR_OWNER")
    d.choose(lambda n:s["rid"](n,"negative"),"SettingActivity",anchor=editor[0])
    need(pristine()==old and pristine()==old and E["owned"](d,active,setting,"SettingActivity",clock,cut),
         "CANCEL_ORIGIN_UNCHANGED")
    d.back_to_home()
    need(E["owned"](d,active,home,"HomeActivity",clock,cut) and released() is True and checked() is True,
         "RETURN_TO_ORIGIN")
    return Grant(home,d.pid,clock())

def enter(d,active,nonce,location,grant,checked,released,clock,cut):
    need(type(grant) is Grant and type(cut) is float and math.isfinite(cut)
         and 0<=clock()-grant.after<=18 and 105<=cut-clock()<=1120
         and d.grant_possible and grant.pid==d.pid and checked() is True and released() is True,
         "ALREADY_ALLOWED_SCOPE")
    need(tuple(active.sh("getprop",k,timeout=3) for k in (
        "ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))==
         ("30","1","libndk_translation.so","1"),"BOOT")
    args,path=E["route"](nonce,location)
    need(E["F"]["match_hash"](active.sh("sha256sum",path,timeout=8),path,E["F"]["PIN"]) and
         E["valid_resolution"](active.sh("cmd","package","resolve-activity","--brief",*args,timeout=6)) and
         E["owned"](d,active,grant.home,"HomeActivity",clock,cut) and checked() is True and
         0<=clock()-grant.after<=18,"DIRECT_FILE_SCOPE")
    armed=J["guest_ms"](active)
    proc=active.sh("am","start","-W",*args,timeout=14,check=False)
    need(proc.returncode==0 and proc.stdout.splitlines().count("Status: ok")==1,"DIRECT_VIEW_NOT_ACKNOWLEDGED")
    # A repeat permission view remains unverified; no additional grant.
    win=d.screen("VideoActivity")
    need(win!=grant.home and E["owned"](d,active,win,"VideoActivity",clock,cut) and checked() is True,
         "DIRECT_VIEW_OWNER")
    return grant.home,win,armed
