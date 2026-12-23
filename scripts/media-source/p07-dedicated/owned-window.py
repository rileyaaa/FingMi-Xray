"""Local read-only API30 current-app layout fence for synthetic cases.

This classifies tightly scoped owned-window progress, not app correctness.
No command execution, policy change, display input or recording.
"""
from dataclasses import dataclass
import re
N=r"(?:0|[1-9][0-9]{0,9})"
HEX=r"[0-9a-f]{1,16}"
COMP=r"com\.fongmi\.android\.tv/(?:com\.fongmi\.android\.tv)?\.ui\.activity\.(?:VodActivity|VideoActivity)"
APP="com.fongmi.android.tv"
HEAD="WINDOW MANAGER WINDOWS (dumpsys window windows)"
WINDOW=re.compile(rf"^  Window #({N}) Window\{{({HEX}) u0 ([^\n{{}}]{{1,170}})\}}:$")
ACT=re.compile(rf"^    mActivityRecord=ActivityRecord\{{({HEX}) u0 ({COMP}) t({N})\}}$")
DISPLAY=re.compile(rf"^    mDisplayId=0 rootTaskId=({N}) mSession=Session\{{({HEX}) ({N}):u0a({N})\}} mClient=[A-Za-z.$_0-9@]{{1,120}}$")
APP_UID=re.compile(rf"^    mOwnerUid=({N}) showForAllUsers=false package={re.escape(APP)} appop=[^ \n]{{1,35}}$")
RECT=r"\[-?\d{1,4},-?\d{1,4}\]\[-?\d{1,4},-?\d{1,4}\]"
FRAME=re.compile(rf"^    mFrame=({RECT}) last=({RECT})$")
DRAW="      mDrawState=HAS_DRAWN mLastHidden=false"
VISIBLE="    mViewVisibility=0x0 mHaveFrame=true mObscured=false"
READY="    mHasSurface=true isReadyForDisplay()=true mWindowRemovalAllowed=false"
DISMISS=re.compile(rf"^    mForceSeamlesslyRotate=false seamlesslyRotate: pending=null finishedFrameNumber=-?{N}$")
WANTED=re.compile(rf"^    Requested w=(-?{N}) h=(-?{N}) mLayoutSeq=({N})$")
SHOWN=re.compile(r"^      Surface: shown=true layer=-?\d+ alpha=1\.0 rect=\((-?[0-9.]+),(-?[0-9.]+)\) ([1-9][0-9]{0,4}) x ([1-9][0-9]{0,4}) transform=\(1\.0, 0\.0, 0\.0, 1\.0\)$")
SENSITIVE_FIELDS=re.compile(r"^    (?:mParentWindow|mRelayoutCalled|mPolicyVisibility|mAnimatingExit|mOrientationChanging|mCompatFrame|mHScale|mVScale)=")
STOP=re.compile(r"^  (?:Hiding System Alert Windows:|Remove pending for:|Windows force removing:|Windows waiting to destroy their surface:|Windows waiting to resize:|m[A-Z]|WINDOW MANAGER)")
def rb(s):
    a=tuple(map(int,re.findall(r"-?\d+",s)))
    return a if len(a)==4 and 0<=a[0]<a[2]<=4096 and 0<=a[1]<a[3]<=4096 else None

@dataclass(frozen=True)
class WindowOwner:
    window:str
    component:str
    pid:int
    uid:int
    actor:str
    task:int
@dataclass(frozen=True)
class Draw:
    owner:WindowOwner
    seq:int
    rect:tuple

def pin(raw,window,component):
    if (type(raw) is not str or not 0<len(raw)<=760000 or any(ord(ch)<32 and ch not in "\t\r\n" for ch in raw)
        or type(window) is not str or TOKEN(window) is False or type(component) is not str or re.fullmatch(COMP,component) is None):
        return None
    rows=raw.splitlines()
    if not rows or rows[0]!=HEAD or any("LAST ANR" in x.upper() for x in rows):return None
    owners=[(i,WINDOW.fullmatch(s)) for i,s in enumerate(rows[1:],1) if s.startswith("  Window #")]
    if not owners or len(owners)>240 or any(m is None or int(m[1])!=k for k,(_,m) in enumerate(owners)):return None
    hits=[(i,m) for i,m in owners if m[2]==window]
    if len(hits)!=1 or not same_comp(hits[0][1][3],component):return None
    i=hits[0][0]
    end=next((n for n in range(i+1,len(rows)) if rows[n].startswith("  Window #") or STOP.match(rows[n])),len(rows))
    if end==len(rows):return None
    pending=re.compile(rf"^  (?:Remove|Removing|Destroy|Resizing|Waiting) #\d+ Window\{{{window} u0 ")
    if any(pending.match(s) for s in rows[end:]):return None
    block=rows[i+1:end]
    def one(pattern):
        hits=tuple(m for s in block if (m:=pattern.fullmatch(s)) is not None)
        return hits[0] if len(hits)==1 else None
    display,u,act,want,frame,surface=map(one,(DISPLAY,APP_UID,ACT,WANTED,FRAME,SHOWN))
    needed=[block.index(k) for k in (VISIBLE,READY,DRAW) if block.count(k)==1]
    if any(x is None for x in (display,u,act,want,frame,surface)) or len(needed)!=3 or needed!=sorted(needed):return None
    if one(DISMISS) is None or any(SENSITIVE_FIELDS.match(s) for s in block):return None
    if (int(act[3])!=int(display[1]) or not same_comp(act[2],component) or int(display[4])!=int(u[1])
        or not 10000<=int(u[1])<100000 or int(display[3])<1):return None
    if not 0<int(want[3])<=2_147_483_647:return None
    rect=rb(frame[1]); saved=rb(frame[2])
    if rect is None or saved!=rect:return None
    # An incomplete or still-shown higher window on the same display
    # cannot be treated as no overlay. Require explicit known absence.
    upper=[n for n,_ in owners if n<i]
    for j,loc in enumerate(upper):
        top=rows[loc+1:(upper+[i])[j+1]]
        display_rows=[re.match(r"^    mDisplayId=(\d{1,3})(?: |$)",t) for t in top if t.startswith("    mDisplayId=")]
        if len(display_rows)!=1 or display_rows[0] is None:return None
        if int(display_rows[0][1])==0:
            top_surface=[v for v in top if v.startswith("      Surface: shown=")]
            top_ready=[v for v in top if v.startswith("    mHasSurface=")]
            if not ((len(top_surface)==1 and top_surface[0].startswith("      Surface: shown=false ")) or
                    (not top_surface and len(top_ready)==1 and top_ready[0].startswith("    mHasSurface=false isReadyForDisplay()=false "))):
                return None
    return Draw(WindowOwner(window,component,int(display[3]),int(u[1]),act[1],int(act[3])),int(want[3]),rect)

def same_comp(a,b):
    return re.fullmatch(COMP,a) is not None and re.fullmatch(COMP,b) is not None and a.rsplit(".",1)[1]==b.rsplit(".",1)[1]

def TOKEN(value):
    return re.fullmatch(HEX,value) is not None
