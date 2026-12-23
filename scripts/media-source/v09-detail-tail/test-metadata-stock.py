"""Actual stock adapter with loopback and public release parser; no media asset or Android."""
from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest.mock import patch
import time

D=Path(__file__).resolve().parent
T=run_path(str(D/"test-metadata-only-catalogue.py"))
S=run_path(str(D/"stock-tail.py"))
A=run_path(str(D.parent/"l05-channel/release_transcript.py"))
B=T["Device"];PKG=S["PKG"];ABI=S["ABI"];PIN="3"*64
PROP={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}

class Guest(B):
    def __init__(self,mode):
        super().__init__(None,"no-row")
        self.mode=mode;self.tv={"shell":self.shell};self.operations=[]
    def shell(self,*cmd,timeout=4):
        self.operations.append(cmd[:2])
        if cmd[0]=="getprop":return PROP[cmd[1]]
        if cmd==("pidof",PKG):return str(self.pid)
        if cmd==("dumpsys","media_session"):
            return A["dump"](A["record"](self.pid)) if self.mode=="kept-session" else A["dump"]()
        if cmd[:3]==("dumpsys","activity","services"):
            return A["NO_SERVICE"]
        raise AssertionError(cmd)
    def until(self,call,code,seconds=8):
        if code!="V09_TAIL_SESSION_AND_SERVICE_RELEASE":return super().until(call,code,seconds)
        if call() is True:raise AssertionError("one release reading certified")
        time.sleep(.34)
        if call() is True:return True
        raise ValueError(code)

for mode,n,expect in (("ok",1,True),("kept-session",1,False),("bad-apk",0,False),
                      ("bad-abi",0,False),("not-local",0,False),("flags-conflict",0,False)):
    d=Guest(mode);trace=[];facts=[];bound=False
    def adb(*cmd,timeout):
        assert cmd==("reverse","--list")
        return "" if not bound else "owned connection"
    @contextmanager
    def direction(tv,port):
        global bound
        assert type(port) is int and 1024<port<=65535 and not bound
        bound=True;trace.append("REVERSE")
        try:yield
        finally:bound=False;trace.append("DETACH")
    def reader_factory(_):
        def read(tv,vod,pid,deadline):
            assert pid==d.pid;trace.append("ONE_STOCK_READER");return d
        return read
    def provision(tv,origin,j):
        assert bound and j.selection is None and type(origin) is str and origin.startswith("http://127.0.0.1:")
        d.origin=origin;trace.append("ONLY_SYNTHETIC_CONFIG")
    def no_clip():
        raise AssertionError("metadata-only must not open the prior video fixture")
    run=S["run"]
    with patch.dict(run.__globals__,checked_clip=no_clip,UI={"reader":reader_factory},
                    socket=SimpleNamespace(if_nameindex=lambda:((1,"lo"),(2,"eth0")) if mode=="not-local" else ((1,"lo"),))):
        try:ans=run({"shell":d.shell,"adb":adb},{"synthetic_poster":lambda:T["T"]["PNG"]},provision,facts.append,
                   "armeabi-v7a" if mode=="bad-abi" else ABI,PIN,time.monotonic()+600.,
                   same_install=lambda sh,p: p==PIN and mode!="bad-apk",reverse=direction,
                   metadata_only=True,finite_detail=mode=="flags-conflict")
        except ValueError as e:ans=str(e)
    assert (ans is True)==expect and facts==list(T["OUT"][:n]) and not bound,(mode,ans,facts,trace)
    if n:assert trace==["ONE_STOCK_READER","REVERSE","ONLY_SYNTHETIC_CONFIG","DETACH"]
    else:assert trace==[]
print("V09_V112_STOCK_RUNTIME_EXACT_DISPATCH 6/6; actual loopback and public release parser; no clip, no Android")
