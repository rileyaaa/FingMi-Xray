"""Bounded Android-11 default display evidence. No display change or other display readout."""
import re,struct
from dataclasses import dataclass
H=re.compile(r"Logical Displays: size=([0-9]{1,3})\Z")
D=re.compile(r"  Display ([0-9]{1,4}):\Z")
SHAPE=r"([1-9][0-9]{2,3}) x ([1-9][0-9]{2,3})"
REAL=re.compile(", real "+SHAPE+r"(?=,)")
APP=re.compile(r', app '+SHAPE+r', density ([1-9][0-9]{2,3}) \(')
DISPLAY=re.compile(r'DisplayInfo\{"[^"\r\n]{1,64}", displayId 0(?=,).{5,2600}\}\Z')
LAYER=re.compile(r", layerStack ([0-9]{1,4}),")
ANGLE=re.compile(r", rotation ([0-3]), state (ON|OFF|DOZE|DOZE_SUSPEND|UNKNOWN|VR|ON_SUSPEND),")
def f32(value):return struct.unpack(">f",struct.pack(">f",value))[0]
@dataclass(frozen=True)
class Display:
    screen:tuple
    system_density:int
    angle:int

def fields(raw):
    if DISPLAY.fullmatch(raw) is None:return None
    a,b,c,e=map(lambda p:p.findall(raw),(REAL,APP,LAYER,ANGLE))
    if not len(a)==len(b)==len(c)==len(e)==1 or c!=["0"]:return None
    return tuple(map(int,a[0])),tuple(map(int,b[0][:2])),int(b[0][2]),int(e[0][0]),e[0][1]

def read(raw):
    # The relevant section is logical display 0 only, never stale physical
    # device, preceding display history, or a later unrelated dump section.
    if type(raw) is not str or not 50<=len(raw)<=160000 or "\x00" in raw or "\r" in raw:return None
    rows=raw.splitlines()
    heads=[(i,H.fullmatch(l)) for i,l in enumerate(rows) if l.startswith("Logical Displays:")]
    if len(heads)!=1 or heads[0][1] is None or heads[0][1][1]!="1":return None
    under=[]
    for l in rows[heads[0][0]+1:]:
        if not l.strip():continue
        if not l.startswith(" "):break
        under.append(l)
    if len(under)>85 or [D.fullmatch(l)[1] for l in under if D.fullmatch(l)]!=["0"] or not under or under[0]!="  Display 0:":return None
    keys=("    mDisplayId=","    mLayerStack=","    mBaseDisplayInfo=","    mOverrideDisplayInfo=")
    values=tuple(tuple(l[len(k):] for l in under if l.startswith(k)) for k in keys)
    if any(len(v)!=1 for v in values) or values[:2]!=(("0",),("0",)):return None
    base,override=(v[0] for v in values[2:])
    first=fields(base)
    if first is None or first[-1]!="ON":return None
    # API30 getDisplayInfoLocked replaces the application and logical
    # dimensions, rotation and density from the current override. The
    # base device power state is retained. Require a full logical frame.
    active=first if override=="null" else fields(override)
    if active is None:return None
    real,app,dpi,angle,_=active
    w,h=app
    if real!=app or not 960<=w<=1920 or not 480<=h<w or not 120<=dpi<=480:return None
    return Display(real,dpi,angle)

def stock_dimensions(display,index):
    if type(display) is not Display or type(index) is not int or not 0<=index<=3:return None
    width,height=display.screen
    # AutoSize v1.2.1 explicitly writes the application's DisplayMetrics
    # as well as Activity's; the stock Leanback manifest pins 960 design dp.
    # ResUtil truncates TypedValue DIP to int. Do not substitute wm density
    # or the complex-to-pixel-size +0.5 conversion.
    density=f32(f32(width)/f32(960))
    dp=lambda v:int(f32(f32(v)*density))
    n=7-index
    w=(width-dp(48)-dp(16*(n-1)))//n
    return w,int(f32(f32(w)/f32(.75)))
