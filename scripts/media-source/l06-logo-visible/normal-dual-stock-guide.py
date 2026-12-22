"""Optional private logical adapter to the exact existing normal guide journey."""
from contextlib import contextmanager
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import time

D=Path(__file__).parent
T=run_path(str(D/"focus-bounded-logo-pair.py"))
O=run_path(str(D/"logo-stock-admission.py"))
CORE="2abe0db9a6e36fb59de520065bc98e674db400a1"
PHASE="L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE"

def need(ok,why):
    if not ok:raise ValueError(why)

def run(stock,tv,vod,sample,controls,report,*,scope,serial,platform,deadline,
        observer,cleanup,interfaces,clock=time.monotonic,sleep=time.sleep,raster_check=T["valid_frame"]):
    need(type(deadline) is float and 150<=deadline-clock()<=1120,"L06_DUAL_STOCK_BUDGET")
    O["admitted"](scope,serial,platform,interfaces())
    source=Path(stock)
    need(source.is_file() and not source.is_symlink() and source.stat().st_size<30000,
         "L06_DUAL_STOCK_SOURCE")
    raw=source.read_bytes()
    need(sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()==CORE,"L06_DUAL_STOCK_SOURCE")
    guide=run_path(str(source))
    original=guide["loopback_guide"]
    original.__globals__["synthetic_logo"]=T["R"]["L"]["authored_logo"]
    lease={}; opened=None;observed=False
    @contextmanager
    def wrap(*a,**kw):
        with original(*a,**kw) as state:
            need(not lease,"L06_DUAL_STOCK_REPEAT_SERVER")
            lease.update(s=state[1],done=state[2])
            yield state
    guide["loopback_guide"]=wrap
    def ordinary(tv_,key,why):
        nonlocal opened
        if key=="DPAD_CENTER":
            need(opened is None and not observed,"L06_DUAL_STOCK_REPEAT_ENTER")
            opened=clock()
        return vod["dpad_key"](tv_,key,why)
    nav={**vod,"dpad_key":ordinary}
    def prove(mode,*,timeout):
        nonlocal observed
        reply=controls(mode,timeout=timeout)
        if mode!="LG_LIST" or not reply:return reply
        need(type(opened) is float and not observed and lease and 0<clock()-opened<2.3,
             "L06_DUAL_STOCK_DRAWER_OPEN_UNWITNESSED")
        begin=observer.quick(min(deadline,opened+T["DRAWER_MAX"]))
        need(T["known"](begin) and guide["live_owner"](tv)==(begin.pid,begin.window),
             "L06_DUAL_STOCK_OWNER")
        def edge(when):
            return opened<=clock()<when and observer.quick(when)==begin and guide["live_owner"](tv)==(begin.pid,begin.window)
        class Bounded:
            quick=observer.quick
            geometry=observer.geometry
            frame=observer.frame
            screen=observer.screen
            own_focus=observer.own_focus
            read_focus=getattr(observer,"read_focus",None)
            @staticmethod
            def complete(label):
                if label not in T["LABELS"]:return False
                return lease["done"](guide["LOGOS"][T["LABELS"].index(label)])
            @staticmethod
            def no_alternate_media():
                return not lease["s"].d07_requests.target_after(0.)
            @staticmethod
            def key(name,when):
                need(name in ("DPAD_DOWN","DPAD_UP") and edge(when),"L06_DUAL_STOCK_DPAD_SCOPE")
                vod["dpad_key"](tv,name,"L06_DUAL_STOCK_DPAD_ACK")
                return edge(when)
        lane_until=min(deadline-37.,clock()+14.)
        need(T["browse"](Bounded(),begin,opened,lane_until,clock=clock,sleep=sleep,raster_check=raster_check)==PHASE,
             "L06_DUAL_STOCK_LOGOS_NOT_WITNESSED")
        observed=True
        return reply
    if guide["run_test"](tv,nav,guide,sample,prove,lambda _seed:None,abi=scope.abi,deadline=deadline-18.) is not True:
        raise ValueError("L06_DUAL_STOCK_GUIDE_UNWITNESSED")
    need(observed and cleanup() is True and clock()<deadline,"L06_DUAL_STOCK_EXIT_UNWITNESSED")
    report(PHASE)
    return True
