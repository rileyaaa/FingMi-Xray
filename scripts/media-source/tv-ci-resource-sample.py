"""Take one summary for the exact owned stock TV test process, never globbed."""
import re
import socket

CASE="N04_PLAYBACK_CHURN"
PKG="com.fongmi.android.tv"


def read(tv,resource,owner,window,stopped,guest_clock,*,isolation=socket.if_nameindex):
    receipt=tv.get("REPORT")
    if (receipt is None or type(owner) is not resource["Owner"] or owner.api!=30 or owner.abi!="arm64-v8a" or
       re.fullmatch("[1-9][0-9]{0,9}",owner.pid) is None or
       re.fullmatch("[a-fA-F0-9]{1,16}",owner.home_window) is None or
       {name for _,name in isolation()}!={"lo"}):
        return None
    state=receipt.load()
    target=state.get("tests",{}).get(owner.abi,{})
    if (state.get("identity")!=receipt.who or receipt.who.get("attempt")!="1" or
        state.get("phase")!="ANDROID_READY" or target.get("install")!="VERIFIED" or
        re.fullmatch("[a-f0-9]{64}",target.get("apk_sha256","")) is None or
        target.get("cases",{}).get(CASE)!="STARTED"):
        return None
    sh=tv["shell"]
    def stable():
        return sh("pidof",PKG,timeout=2)==owner.pid and window()==owner.home_window and stopped() is True
    if sh("getprop","ro.build.version.sdk",timeout=2)!="30" or not stable():
        return None
    a=guest_clock()
    if type(a) is not int or a<1:
        return None
    raw=sh("dumpsys","meminfo","-s",owner.pid,timeout=4)
    if not stable():
        return None
    b=guest_clock()
    if type(b) is not int or not 0<=b-a<=5000:
        return None
    summary=resource["extract"](raw,owner.pid)
    return resource["Point"](owner,(a+b)//2,summary,True,True) if summary is not None else None
