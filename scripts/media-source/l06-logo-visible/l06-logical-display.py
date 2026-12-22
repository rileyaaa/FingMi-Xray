"""Read AOSP API 30 display 0's actual logical coordinates; don't rotate a display."""
from pathlib import Path
from runpy import run_path
import math,re,time
D=Path(__file__).parent
T=run_path(str(D/"focus-bounded-logo-pair.py"))
CASE="L06_STOCK_LOGICAL_DISPLAY_UNWITNESSED"

def need(ok,w=CASE):
    if not ok:raise ValueError(w)

def parse(panel,window):
    need(type(panel) is type(window) is str and panel.isascii()
         and 12<=len(panel)<=110 and 60<=len(window)<=215000,"L06_DISPLAY_OUTPUT_BOUND")
    dim=r"([1-9][0-9]{2,3})x([1-9][0-9]{2,3})"
    m=re.fullmatch("Physical size: "+dim+r"(?:\nOverride size: "+dim+")?",panel)
    need(m is not None,"L06_DISPLAY_WM_SIZE_FORMAT")
    native=tuple(map(int,m.groups()[:2]))
    layout=tuple(map(int,m.groups()[2:])) if m[3] is not None else native
    rows=list(re.finditer(r"(?m)^[ \t]*Display:[^\r\n]*$",window))
    need(len(rows)==1 and re.fullmatch(r"[ \t]*Display: mDisplayId=0 stacks=[0-9]+"
         r"(?: mSingleTaskInstance)?[ \t]*",rows[0][0]),"L06_DISPLAY_PRIMARY_RECORD")
    tail=window[rows[0].end():]
    # Same Android 11 DisplayContent.dump fields and scope. With scaling
    # disabled, the official " noscale" println is before the " cur=" print.
    q=re.match(r"\n[ \t]+init="+dim+r" [1-9][0-9]{1,3}dpi(?: base="+dim+
               r" [1-9][0-9]{1,3}dpi)?(?: noscale\n)? cur="+dim+r" app="+dim+
               r" rng="+dim+r"-"+dim+r"[ \t]*\n",tail)
    need(q is not None,"L06_DISPLAY_WMS_SIZE_FORMAT")
    need(tuple(map(int,q.groups()[:2]))==native,"L06_DISPLAY_PHYSICAL_MISMATCH")
    base=tuple(map(int,q.groups()[2:4])) if q[3] is not None else native
    w,h,a,b=map(int,q.groups()[4:8])
    need(base==layout and sorted((w,h))==sorted(base),"L06_DISPLAY_MODE_MISMATCH")
    need(T["display_shape"]((w,h)) and 0<w-h and 640<=w<=1920 and 360<=h<=1080,
         "L06_DISPLAY_MODE_BOUNDS")
    need(480<=a<=w and 240<=b<=h,"L06_DISPLAY_APP_VIEWPORT")
    return w,h

DISPLAY_MARK="\n@@L06_DISPLAY_READ@@\n"
DISPLAY_COMMAND="set -e; wm size; printf '\\n@@L06_DISPLAY_READ@@\\n'; dumpsys window displays"

def read(tv,until,*,clock=time.monotonic,bundled=False):
    need(type(until) is float and math.isfinite(until) and type(bundled) is bool)
    left=until-clock()
    need(left>.2,"L06_DISPLAY_TIME_BUDGET")
    if bundled:
        paired=tv["shell"]("sh","-c",DISPLAY_COMMAND,timeout=min(3.,left-.10))
        need(type(paired) is str and 80<=len(paired)<=215160,"L06_DISPLAY_TRANSPORT_BOUND")
        blocks=paired.split(DISPLAY_MARK)
        need(len(blocks)==2,"L06_DISPLAY_TRANSPORT_FRAME")
        physical,dump=blocks[0].strip(),blocks[1]
    else:
        physical=tv["shell"]("wm","size",timeout=min(2.,left-.10))
        left=until-clock()
        need(left>.2,"L06_DISPLAY_TIME_BUDGET")
        dump=tv["shell"]("dumpsys","window","displays",timeout=min(3.,left-.10))
    need(clock()<until,"L06_DISPLAY_TIME_BUDGET")
    return parse(physical,dump)
