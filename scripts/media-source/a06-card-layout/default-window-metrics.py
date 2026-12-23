"""Read the default live Android 11 Home window geometry without changing it."""
from dataclasses import dataclass
import math,re,time

DENSITY_MARK="\n@@A06_WM_DENSITY@@\n"
DISPLAY_MARK="\n@@A06_WM_VIEW@@\n"
COMMAND=("set -e; wm size; printf '\\n@@A06_WM_DENSITY@@\\n'; wm density; "
         "printf '\\n@@A06_WM_VIEW@@\\n'; dumpsys window displays")
DIM=r"([1-9][0-9]{2,3})x([1-9][0-9]{2,3})"
DPI=r"([1-9][0-9]{1,3})"
DIM_LINE=re.compile("Physical size: "+DIM+r"(?:\nOverride size: "+DIM+r")?\Z")
DPI_LINE=re.compile("Physical density: "+DPI+r"(?:\nOverride density: "+DPI+r")?\Z")
HEAD=re.compile(r"(?m)^[ \t]*Display:[^\r\n]*$")
PRIMARY=re.compile(r"[ \t]*Display: mDisplayId=0 stacks=[0-9]{1,3}(?: mSingleTaskInstance)?[ \t]*\Z")
# DisplayContent.dump for android-11.0.0_r1 prints these initial/base/current
# dimensions together. A base field can carry only a density change.
FIELDS=re.compile(r"\n[ \t]+init="+DIM+" "+DPI+r"dpi(?: base="+DIM+" "+DPI+
    r"dpi)? cur="+DIM+" app="+DIM+" rng="+DIM+"-"+DIM+r"[ \t]*\n")
FOCUS=re.compile(r"(?m)^[ \t]*mCurrentFocus=Window\{([a-f0-9]{1,16}) u0 ([A-Za-z0-9_.]+)/"
                 r"([A-Za-z0-9_.$]+)\}[ \t]*$")
LIVE=re.compile(r"(?m)^[ \t]*deferred=(false|true) mLayoutNeeded=(false|true) mTouchExcludeRegion=[^\n]{1,4096}$")

@dataclass(frozen=True)
class WindowMetrics:
    physical:tuple
    base:tuple
    screen:tuple
    application:tuple
    density:int
    initial_density:int

def need(ok,reason):
    if not ok:raise ValueError("A06_LAYOUT_WMS_"+reason)

@dataclass(frozen=True)
class DisplayState:
    metrics:WindowMetrics
    state:str

def decode_state(packet,focus):
    need(type(packet) is str and 144<=len(packet)<=216000 and "\x00" not in packet and
         "\r" not in packet,"PACKET")
    parts=packet.split(DENSITY_MARK)
    need(len(parts)==2,"PACKET")
    size,rest=parts
    parts=rest.split(DISPLAY_MARK)
    need(len(parts)==2,"PACKET")
    density,win=parts
    # Each command prints a newline before the sentinel. No banners or
    # duplicate records may be ignored.
    sm=DIM_LINE.fullmatch(size.removesuffix("\n"))
    dm=DPI_LINE.fullmatch(density.removesuffix("\n"))
    need(sm is not None and dm is not None,"PHYSICAL_READBACK")
    physical=tuple(map(int,sm.groups()[:2]))
    base=tuple(map(int,sm.groups()[2:])) if sm[3] is not None else physical
    first_density=int(dm[1]);base_density=int(dm[2] or dm[1])
    heads=list(HEAD.finditer(win))
    need(len(heads)==1 and PRIMARY.fullmatch(heads[0][0]) is not None,"PRIMARY")
    # The focus and layout-state witness must in this same default
    # DisplayContent. Match the same window that owns the real UI dump.
    body=win[heads[0].end():]+"\n"
    m=FIELDS.match(body)
    need(m is not None,"GEOMETRY_FORMAT")
    health=LIVE.findall(body)
    need(len(health)==1,"LAYOUT_FIELDS_UNWITNESSED")
    need(FOCUS.findall(body)==[focus],"FOCUS_CHANGED")
    init_w,init_h,init_d,b_w,b_h,b_d,w,h,a_w,a_h,*_=m.groups()
    need((int(init_w),int(init_h))==physical and int(init_d)==first_density and
         (tuple(map(int,(b_w,b_h))) if b_w is not None else physical)==base and
         int(b_d or init_d)==base_density,"SHELL_WINDOW_CONFLICT")
    w,h,a_w,a_h=map(int,(w,h,a_w,a_h))
    need(640<=w<=1920 and 360<=h<w and sorted((w,h))==sorted(base) and 120<=base_density<=480,
         "INCOMPATIBLE_COORDINATES")
    # Card proof separately requires the A06 Home root to cover the exact
    # current screen and the two complete non-focused images. A system
    # vertical decoration is not an app-width adjustment.
    need(a_w==w and 0<=h-a_h<=128,"INCOMPATIBLE_APP_VIEWPORT")
    deferred,pending=health[0]
    phase="DEFERRED" if deferred=="true" else "LAYOUT_PENDING" if pending=="true" else "READY"
    return DisplayState(WindowMetrics(physical,base,(w,h),(a_w,a_h),base_density,first_density),phase)

def decode(packet,focus):
    try:value=decode_state(packet,focus)
    except ValueError as error:
        if str(error)=="A06_LAYOUT_WMS_LAYOUT_FIELDS_UNWITNESSED":
            raise ValueError("A06_LAYOUT_WMS_LAYOUT_NOT_SETTLED") from None
        raise
    need(value.state=="READY","LAYOUT_NOT_SETTLED")
    return value.metrics

def read_packet(shell,focus,cut,*,clock=time.monotonic,decode_packet=decode):
    before=clock()
    need(type(cut) is float and math.isfinite(cut) and cut-before>.12,"DEADLINE")
    packet=shell("sh","-c",COMMAND,timeout=min(4.,cut-before-.08))
    need(clock()<cut,"DEADLINE")
    return decode_packet(packet,focus)

def read(shell,focus,cut,*,clock=time.monotonic):
    return read_packet(shell,focus,cut,clock=clock)

def read_state(shell,focus,cut,*,clock=time.monotonic):
    return read_packet(shell,focus,cut,clock=clock,decode_packet=decode_state)
