"""Bounded owner/transport bridge for synthetic logo observations; opt-in only."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
import os
import re
import selectors
import socket
import subprocess
import time

L=run_path(str(Path(__file__).with_name("logo_pixels.py")))
PKG="com.fongmi.android.tv"
SERIAL="emulator-5554"
ABI="arm64-v8a"
PLATFORM=("30","1","libndk_translation.so","1")

@dataclass(frozen=True)
class Admission:
    abi:str
    sdk:Path
    install_hash:str
    job:int
    run:int
    attempt:int
    isolated:bool

@dataclass(frozen=True)
class Owned:
    # WMS focus token, ActivityRecord, Android process ID, playback record and
    # label are read from the current approved stock adapter, never guessed.
    window:str
    activity_record:str
    pid:int
    media_record:str
    station:str
    xml:str

def need(ok,code):
    if not ok:raise ValueError(code)

def admitted(scope,adb_id,platform,interfaces):
    ok=(type(scope) is Admission and scope.abi==ABI and scope.isolated is True and scope.attempt==1
        and type(scope.job) is type(scope.run) is int and scope.job>0 and scope.run>0
        and type(scope.install_hash) is str and re.fullmatch(r"[0-9a-f]{64}",scope.install_hash)
        and isinstance(scope.sdk,Path) and scope.sdk.is_absolute() and platform==PLATFORM and
        adb_id==SERIAL and set(interfaces)=={"lo"})
    need(ok,"L06_LOGO_STOCK_SCOPE")
    return scope.sdk/"platform-tools"/"adb"

def runner_png(command,absolute,*,clock=time.monotonic,cap=L["MAX_PNG"]):
    """No caller logging/file writes, receipt data is only the eventual verdict."""
    try:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                data=bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(p.stdout,selectors.EVENT_READ)
                    while True:
                        remaining=absolute-clock()
                        need(remaining>0 and selector.select(remaining),"L06_LOGO_CAPTURE_DEADLINE")
                        block=os.read(p.stdout.fileno(),min(65536,cap+1-len(data)))
                        if not block:break
                        data.extend(block);need(len(data)<=cap,"L06_LOGO_CAPTURE_BOUND")
                remaining=absolute-clock()
                need(remaining>0,"L06_LOGO_CAPTURE_DEADLINE")
                rc=p.wait(timeout=remaining)
                need(rc==0 and clock()<absolute and data.startswith(L["PNG"]),"L06_LOGO_CAPTURE_UNWITNESSED")
                return bytes(data)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=1.0)
    except subprocess.TimeoutExpired:raise ValueError("L06_LOGO_CAPTURE_DEADLINE") from None
    except OSError:raise ValueError("L06_LOGO_CAPTURE_UNWITNESSED") from None

def capture(scope,serial,platform,cut,*,clock=time.monotonic,
            interfaces=lambda:tuple(n for _,n in socket.if_nameindex()),read=runner_png):
    adb=admitted(scope,serial,platform,interfaces())
    need(type(cut) is float and .25<cut-clock()<=8.0,"L06_LOGO_CAPTURE_DEADLINE")
    return read((str(adb),"-s",SERIAL,"exec-out","screencap","-p"),cut,clock=clock)

def identity(x):
    if type(x) is not Owned:return None
    return x.window,x.activity_record,x.pid,x.media_record,x.station

def owned_pair(scope,serial,platform,expected,served,deadline,*,owner,frame,sleep=time.sleep,clock=time.monotonic):
    """Observe two allocated synthetic frames; never press keys or print pixels."""
    need(type(deadline) is float and 4.0<=deadline-clock()<=65.0,"L06_LOGO_PHASE_TIME")
    need(type(expected) is tuple and len(expected)==5 and expected[-1] in ("Fixture0","Fixture1")
         and all(type(q) is str and 0<len(q)<=128 for q in (expected[0],expected[1],expected[3]))
         and type(expected[2]) is int and expected[2]>0 and type(served) is int and served>0,
         "L06_LOGO_OWNER")
    def take():
        now=clock()
        need(now+.8<deadline,"L06_LOGO_PHASE_TIME")
        a=owner()
        need(identity(a)==expected,"L06_LOGO_OWNER")
        region=L["owned_logo_roi"](a.xml,expected[-1])
        before=round(clock()*1000)
        need(before>=served,"L06_LOGO_BODY_NOT_COMPLETE")
        raw=frame(scope,serial,platform,min(deadline-.2,clock()+2.0),clock=clock)
        b=owner();done=clock()
        need(identity(b)==expected and L["owned_logo_roi"](b.xml,expected[-1])==region,
             "L06_LOGO_OWNER_CHANGED")
        need(done<deadline and 0<=done-now<=3.5,"L06_LOGO_PHASE_TIME")
        return before,expected,region,raw
    a=take()
    sleep(.3)
    b=take()
    return L["pair"](a,b,owner=expected,index=("Fixture0","Fixture1").index(expected[-1]),served=served)
