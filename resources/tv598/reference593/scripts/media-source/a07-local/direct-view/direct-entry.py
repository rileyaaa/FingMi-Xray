"""Unwired, ordinary API30 local-video entry; tests use no Android device."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import math
import re

P=Path(__file__).resolve().parent
F=run_path(str(P.parent/"fixture.py"))
J=run_path(str(P.parent/"journey.py"))
APP=J["PKG"]
SYSTEM="com.android.settings"
EXTERNAL=APP+"/.ui.activity.ExternalActivity"
ACTION="android.intent.action.VIEW"
MIME="video/mp4"
TITLE="atlas-local.mp4"
META=re.compile(r"priority=-?\d{1,9} preferredOrder=-?\d{1,9} match=0x[0-9a-f]{1,8} specificIndex=-?\d{1,9} isDefault=true")

def need(value,reason):
    if not value:
        raise ValueError("A07_DIRECT_"+reason)

def valid_resolution(raw):
    if type(raw) is not str or len(raw)>490:return False
    lines=raw.splitlines()
    return lines==[EXTERNAL] or (len(lines)==2 and lines[1]==EXTERNAL and META.fullmatch(lines[0]) is not None)

def route(nonce,location):
    # Same legacy admitted shelf. Direct VIEW targets its MP4 leaf, never its playlist.
    root,listing,media,relative,playlist=F["fixture_paths"](nonce)
    required=((listing,sha256(playlist).hexdigest()),(media,F["PIN"]))
    need(type(location) is tuple and location==(root,listing,media,relative,required),"FILE_SCOPE")
    return ("-a",ACTION,"-d","file://"+media,"-t",MIME,"-p",APP),media

def owned(d,active,window,cls,clock,cut):
    return (d.owns(APP,cls)==window and active.sh("pidof",APP,timeout=3)==d.pid and
            d.owns(APP,cls)==window and clock()<cut)

def enter(d,active,nonce,location,*,checked_package,no_player,clock,cut):
    """No test caller may emit 'playing' from this return. Caller must revoke even on failure."""
    need(type(cut) is float and math.isfinite(cut) and 100<=cut-clock()<=1120
         and callable(checked_package) and callable(no_player) and checked_package() is True,"SCOPE")
    need(tuple(active.sh("getprop",k,timeout=3) for k in (
        "ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))==
         ("30","1","libndk_translation.so","1"),"BOOT_IDENTITY")
    need(type(d.pid) is str and J["PID"].fullmatch(d.pid) is not None,"PID")
    args,path=route(nonce,location)
    home=d.screen("HomeActivity")
    need(owned(d,active,home,"HomeActivity",clock,cut) and no_player() is True,"FRESH_HOME")
    need(F["match_hash"](active.sh("sha256sum",path,timeout=8),path,F["PIN"]),"FILE_BYTES")
    need(valid_resolution(active.sh("cmd","package","resolve-activity","--brief",*args,timeout=6)) and
         owned(d,active,home,"HomeActivity",clock,cut) and checked_package() is True,"VIEW_RESOLUTION")
    armed=J["guest_ms"](active)
    q=active.sh("am","start","-W",*args,timeout=14,check=False)
    need(q.returncode==0 and q.stdout.splitlines().count("Status: ok")==1,"VIEW_NOT_ACKNOWLEDGED")
    d.wait(lambda:d.owns(SYSTEM),"A07_DIRECT_SETTINGS_NOT_SHOWN",12)
    win,read=d.permission_switch()
    off=d.wait(read,"A07_DIRECT_INITIAL_PERMISSION",8)
    need(win[1]==SYSTEM and off[0].owner==win and off[1].get("checked")=="false"
         and d.owns(SYSTEM)==win and active.sh("pidof",APP,timeout=3)==d.pid and clock()<cut,
         "PERMISSION_OWNER")
    d.grant_possible=True  # Must be known to existing finally/revocation before the key.
    d.click(lambda n:n.get("class")=="android.widget.Switch" and n.get("checkable")=="true",
            pkg=SYSTEM,anchor=win)
    def granted():
        a=read()
        return a if a is not None and a[0].owner==win and a[1].get("checked")=="true" else None
    d.wait(granted,"A07_DIRECT_PERMISSION_NOT_WITNESSED",8)
    need(d.owns(SYSTEM)==win and active.sh("pidof",APP,timeout=3)==d.pid and clock()<cut,
         "PERMISSION_CHANGED")
    d.back(win)
    video=d.screen("VideoActivity")
    need(video!=home and owned(d,active,video,"VideoActivity",clock,cut)
         and checked_package() is True,"VIDEO_OWNER")
    return home,video,armed
