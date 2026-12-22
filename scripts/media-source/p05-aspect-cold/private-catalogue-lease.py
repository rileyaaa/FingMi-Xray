"""One synthetic, isolated normal TV catalogue port from warm launch to cold release."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from runpy import run_path
import math,re,socket,threading,time

D=Path(__file__).parent
C=run_path(str(D/"normal-cold-catalog.py"))
E=C["E"]  # same exact Epochs identity consumed by the A04 cold bridge
CLIP=(31018,"a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37")
APP="com.fongmi.android.tv"
# The inert first card is another byte-pinned, fully authored local fixture.
ALT_SHA="37d1d8ae9ad5a08eaef165e954503e3e1546f3871e64a5c4fdaa216fc6cc0e30"

def need(ok,tag):
    if not ok:raise ValueError(tag)

def interfaces():
    return {n for _,n in socket.if_nameindex()}

def baseline(base,fmt):
    return E["assemble"](Path(base),Path(fmt))

@contextmanager
def server(tv,installed,scope,pid,movie,mp4,vod,fmt,handler,active,cleanup,*,clock=time.monotonic,net=interfaces):
    """Returns local origin + pinned single-rotation ledger. No external fetches.

    Actual runner must use default net(), not a replacement allowed in test fixture.
    """
    need(type(active) is type(cleanup) is float and math.isfinite(active) and math.isfinite(cleanup)
         and 90<=active-clock()<=1050 and 17<=cleanup-active<=60 and
         type(pid) is int and pid>0 and type(scope) is tuple and len(scope)==6
         and net()=={"lo"} and type(movie) is bytes and (len(movie),sha256(movie).hexdigest())==CLIP
         and type(mp4) is bytes and 1000<=len(mp4)<=1_500_000 and mp4[4:8]==b"ftyp"
         and sha256(mp4).hexdigest()==ALT_SHA,
         "P05_CATALOGUE_INPUT_SCOPE")
    sh=tv["shell"]
    need(sh("pidof",APP,timeout=3)==str(pid) and installed(sh,APP)==scope[-1] and clock()<active,
         "P05_CATALOGUE_APK_IDENTITY")
    epoch=E["Epochs"](vod,fmt,scope,pid)
    def call(*args,cut=active,check=True):
        left=cut-clock()
        need(left>.3 and net()=={"lo"},"P05_CATALOGUE_ROUTE_DEADLINE")
        r=tv["adb"]("reverse",*args,timeout=min(5.,left-.1),check=check)
        need(clock()<cut,"P05_CATALOGUE_ROUTE_DEADLINE")
        return r
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as s:
        origin=f"http://127.0.0.1:{s.server_port}";port=f"tcp:{s.server_port}"
        s.fixture=vod["Fixture"](origin,mp4,movie,vod["synthetic_poster"]())
        s.journal=epoch
        thread=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        def matches(cut):
            raw=call("--list",cut=cut)
            need(type(raw) is str and raw.isascii() and len(raw)<=2048,"P05_CATALOGUE_ROUTE_READBACK")
            rows=[]
            for line in raw.splitlines():
                v=line.split()
                need(len(v) in (2,3) and all(re.fullmatch(r"[a-zA-Z0-9_:./-]{1,140}",x) for x in v),
                     "P05_CATALOGUE_ROUTE_READBACK")
                if port==v[-2]:rows.append(tuple(v[-2:]))
            return tuple(rows)
        need(matches(active)==(),"P05_CATALOGUE_ROUTE_PREEXISTING")
        commanded=False;owned=False
        try:
            # A successful shell ACK records custody even after active phase; on
            # unknown ACK we won't remove a neighbour's binding with the same port.
            left=active-clock()
            need(left>6 and net()=={"lo"},"P05_CATALOGUE_ROUTE_DEADLINE")
            result=tv["adb"]("reverse","--no-rebind",port,port,timeout=min(5.,left-.1),check=False)
            commanded=True
            # The pinned existing P05 Loopback adapter normalizes guarded
            # success to exactly empty text. Raw ADB produces a reply object.
            owned=(type(result) is str and result=="") or (
                getattr(result,"returncode",None)==0 and
                getattr(result,"stdout",None) in ("",port[4:]+chr(10)))
            need(owned and clock()<active and matches(active)==((port,port),),"P05_CATALOGUE_ROUTE_INSTALL")
            thread.start()
            yield origin,epoch
        finally:
            if thread.ident is not None:
                s.shutdown();thread.join(2.)
                need(not thread.is_alive(),"P05_CATALOGUE_SERVER_STILL_RUNNING")
            if owned:
                found=matches(cleanup)
                if found==((port,port),):
                    ack=call("--remove",port,cut=cleanup,check=False)
                    need((type(ack) is str and ack=="") or
                         (getattr(ack,"returncode",None)==0 and getattr(ack,"stdout",None)==""),
                         "P05_CATALOGUE_ROUTE_REMOVE")
                else:
                    need(found==(),"P05_CATALOGUE_ROUTE_OTHER_OWNER")
                need(matches(cleanup)==(),"P05_CATALOGUE_ROUTE_STILL_PRESENT")
            elif commanded:
                need(matches(cleanup)==(),"P05_CATALOGUE_ROUTE_ACK_UNKNOWN")
