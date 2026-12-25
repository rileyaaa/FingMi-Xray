"""Bounded caller-owned Android test adapter; nothing installed/signed here."""
from pathlib import Path
import re,runpy,socket,time
W=runpy.run_path(str(Path(__file__).with_name("wire.py")))
L=W["L"];need=L["need"]
GENERATOR="497825e1df5d72cf6a05a27b5ecd43c51323cc3c"
FINAL="B_POST_A_SETTLEMENT_CATALOGUE"

def run(tv,profile,vod,clips,g,manifest,report,*,deadline,installed,interfaces=socket.if_nameindex,clock=time.monotonic):
    """Caller supplies existing no-egress V06 Normal and its trusted same-job package verifier."""
    shell=tv["shell"];adb=tv["adb"]
    need(type(manifest) is dict and set(manifest)=={"abi","attempt","api","apk","generator"} and
         (manifest["abi"],manifest["attempt"],manifest["api"],manifest["generator"])==("arm64-v8a",1,30,GENERATOR)
         and type(manifest["attempt"]) is type(manifest["api"]) is int
         and type(manifest["apk"]) is str and re.fullmatch("[0-9a-f]{64}",manifest["apk"]) is not None
         and type(deadline) is float and 480<=deadline-clock()<=1120,"STOCK_PACKAGE_ARGUMENTS")
    def own():
        return ({n for _,n in interfaces()}=={"lo"} and
                tuple(shell("getprop",k,timeout=2) for k in ("sys.boot_completed","ro.build.version.sdk",
                     "ro.kernel.qemu","ro.dalvik.vm.native.bridge"))==("1","30","1","libndk_translation.so") and
                installed(shell,manifest["apk"]) is True)
    need(own() and adb("reverse","--list",timeout=4)=="","STOCK_INSTALLED")
    marks=[]
    def stage(p):
        need(len(marks)<len(L["PARTS"]) and p==L["PARTS"][len(marks)],"ORDER")
        marks.append(p)
        if p!=FINAL:report(p)
    with W["scoped"](lambda origin:profile["Fixture"](origin,clips,vod)) as (origin,wire,armed):
        port=int(origin.rsplit(":",1)[1])
        with profile["reverse"](tv,port):
            need(own(),"STOCK_CHANGED_BEFORE_INPUT")
            g.setup(origin+profile["BOOT"]);g.switch("north","south")
            need(own() and g.home("south") and deadline-clock()>=150,"STOCK_PROFILE_SEED")
            armed.set()
            tighten=deadline-60
            need(L["flow"](L["Normal"](g,vod),wire,tv["wait"],stage,tighten) is True,
                 "STOCK_MEASUREMENT")
    need(marks==list(L["PARTS"]) and adb("reverse","--list",timeout=4)=="" and
         own() and clock()<deadline-40,"STOCK_CLEANUP")
    # Uninstall is the outer signed-package owner's job. Only then may it
    # record FINAL and the completed case, alongside this owned result.
    return FINAL
