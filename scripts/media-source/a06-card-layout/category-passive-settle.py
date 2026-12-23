"""Wait once for a genuine API30 mLayoutNeeded transition; no replay of navigation."""
from pathlib import Path
from runpy import run_path
import math,time

D=Path(__file__).resolve().parent
M=run_path(str(D/"default-window-metrics.py"))
def need(ok,code):
    if not ok:raise ValueError("A06_CATEGORY_SIZE_"+code)

def packet_pair(shell,focus,seen,snapshot,inspect,cut,*,clock=time.monotonic,sleep=time.sleep,read=None):
    """Require two stable owned trees. A genuine pending flag gets at most one passive reread.

    A WindowManager dump that cannot be parsed, reports deferred removal, belongs to
    another owner, or changes viewport is not eligible for recovery. A tree captured
    during unstable layout is discarded, with no old proof and no navigation input.
    """
    take=M["read_state"] if read is None else read
    need(type(cut) is float and math.isfinite(cut) and clock()<cut and all(callable(v)
         for v in (seen,snapshot,inspect,take)),"WMS_PASSIVE_SCOPE")
    used=False;anchor=None
    def identity():
        need(clock()+.1<cut and seen() is True,"WMS_PASSIVE_OWNER_OR_CUT")
    def state():
        nonlocal anchor
        identity()
        x=take(shell,focus,min(cut,clock()+4.2),clock=clock)
        identity()
        need(x.state in ("READY","LAYOUT_PENDING") and x.metrics is not None,"WMS_WINDOW_DEFERRED")
        if anchor is None:anchor=x.metrics
        else:need(x.metrics==anchor,"WMS_PASSIVE_DISPLAY_CHANGED")
        return x
    def recover():
        nonlocal used
        need(not used and clock()+4.8<cut,"WMS_PENDING_UNWITNESSED")
        used=True
        sleep(.45)
        need(state().state=="READY","WMS_PENDING_UNWITNESSED")
    def frame():
        start=state()
        if start.state=="LAYOUT_PENDING":recover()
        identity()
        maximum=min(cut,clock()+16.5)
        d=snapshot()
        identity()
        need(clock()<maximum and d is not None,"WMS_CATEGORY_SURFACE")
        finish=state()
        need(clock()<maximum,"WMS_CATEGORY_SURFACE_LATE")
        if finish.state=="LAYOUT_PENDING":
            # The accessibility tree must be recaptured, even if it looked
            # complete initially. No second passive recovery is allowed.
            recover()
            return None
        return inspect(d,finish.metrics,clock())
    one=frame()
    if one is None:one=frame()
    identity();sleep(.25)
    two=frame()
    if two is None:
        # Discard the first accepted sample as well, preserving a fresh pair.
        one=frame(); identity();sleep(.25);two=frame()
    need(one is not None and two is not None,"WMS_PENDING_UNWITNESSED")
    return one,two,used
