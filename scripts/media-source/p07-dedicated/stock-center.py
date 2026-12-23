"""Local candidate P07 stock-only ordinary Center + dedicated keys adapter."""
from pathlib import Path
from runpy import run_path
from secrets import token_hex
from hashlib import sha1
import re

D=Path(__file__).resolve().parent
A=run_path(str(D/"controls.py")); P=A["P"]; F=A["F"]
Y=run_path(str(D/"owned-window.py"))
baseline=Path(__file__).resolve().with_name("stock-driver.py")
b=baseline.read_bytes()
if sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!="a6c903901c642eb43a4150fdc3ab93daaaf8a2d9":
    P["fail"]("OWNED_STOCK_DRIVER_PIN")
S=run_path(str(baseline));PKG=S["PKG"]
DISPLAY_HEAD="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
DISP=re.compile(r"^[ ]*Display: mDisplayId=0 stacks=[0-9]{1,3}(?: mSingleTaskInstance)?[ ]*$")
SZ=re.compile(r"^[ ]+init=[1-9][0-9]{2,3}x[1-9][0-9]{2,3} [1-9][0-9]{1,3}dpi(?: base=[1-9][0-9]{2,3}x[1-9][0-9]{2,3} [1-9][0-9]{1,3}dpi)? cur=([1-9][0-9]{2,3})x([1-9][0-9]{2,3}) app=[1-9][0-9]{2,3}x[1-9][0-9]{2,3} rng=[1-9][0-9]{2,3}x[1-9][0-9]{2,3}-[1-9][0-9]{2,3}x[1-9][0-9]{2,3}[ ]*$")
STAMP=re.compile(r"^[ ]+mLayoutSeq=([1-9][0-9]{0,9})[ ]*$")
FOCUS=re.compile(r"^[ ]+mCurrentFocus=Window\{([0-9a-f]{1,16}) u0 ("+Y["COMP"]+r")\}[ ]*$")
LAYOUT=re.compile(r"^[ ]+deferred=(true|false) mLayoutNeeded=(true|false) mTouchExcludeRegion=[^\r\n]{1,4096}$")
# API30 WindowManagerService writes the orientation with rotation, then the
# config-waiting flag on the immediately following global-summary line.
ROT=re.compile(r"^  mRotation=([0-3])  mLastOrientation=(-?[0-9]{1,2})$")

def must(v,s):
    if not v:P["fail"]("OWNED_CENTER_"+s)

def one(lines,rex):
    hits=[m for text in lines if (m:=rex.fullmatch(text))]
    return hits[0] if len(hits)==1 else None

def normal_rotation(raw):
    # Only the root Windows summary; the independent pin() still proves the
    # current one-app surface, epoch and absence of a shown higher window.
    rows=raw.splitlines()
    rotations=[i for i,line in enumerate(rows) if line.startswith("  mRotation=")]
    waiting=[i for i,line in enumerate(rows) if line.startswith(" waitingForConfig=")]
    if len(rotations)!=1 or waiting!=[rotations[0]+1]:return None
    r=ROT.fullmatch(rows[rotations[0]])
    return int(r[1]) if r and -2<=int(r[2])<=14 and rows[waiting[0]]==" waitingForConfig=false" else None

def display(text,seen):
    if type(text) is not str or not 130<=len(text)<=216000 or "\0" in text:return None
    lines=text.splitlines()
    if lines[0]!=DISPLAY_HEAD or any("LAST ANR" in l.upper() for l in lines):return None
    heads=[s for s in lines if s.strip().startswith("Display: mDisplayId=")]
    if len(heads)!=1 or DISP.fullmatch(heads[0]) is None:return None
    frames=lines[lines.index(heads[0])+1:]
    dim,epoch,focus,phase=(one(frames,key) for key in (SZ,STAMP,FOCUS,LAYOUT))
    if any(v is None for v in (dim,epoch,focus,phase)) or focus[1]!=seen.window or not Y["same_comp"](focus[2],S["PKG"]+"/.ui.activity.VideoActivity"):
        return None
    if phase[1]!="false" or phase[2]!="false":return None  # no pending-layout alternative in P07
    if not (320<=int(dim[1])<=4096 and 180<=int(dim[2])<=4096 and 0<int(epoch[1])<=2147483647):return None
    return focus[2],int(epoch[1]),(0,0,int(dim[1]),int(dim[2]))

class StockRead(S["Device"]):
    def read(self):
        # Independent normal-window and MediaSession observations, not a
        # claim that a global media-button target or notification owns input.
        io=self.io
        if self.path is None or not io.new_complete_body(self.path):return None
        if self.focused is None:self.start_witness=max(self.start_witness,1)
        w=io.window();pid=io.owner()
        if w is None or w[1]!=self.runtime["VIDEO"] or pid!=self.pid:return None
        if self.focused is None and io.window()==w and io.owner()==pid:
            self.start_witness=max(self.start_witness,2)
        s=io.raw_media(); g=io.guest_clock()
        if (s is None or s.title!="TITLE_MATCH" or s.status not in ("PLAYING","PAUSED") or s.active is not True or
            s.owner is None or s.owner[0]!=int(pid) or s.owner[2]!=0 or not s.record_tag or s.updated is None or
            type(s.position) is not int or g is None or io.window()!=w or io.owner()!=pid or
            (self.focused is not None and w[0]!=self.focused)):
            return None
        if self.focused is None:self.start_witness=max(self.start_witness,4)
        return P["Reading"](w[0],int(pid),s.record_tag,self.runtime["TITLE"],s.status,s.position,s.updated,g,s.speed)

    def back_and_release(self,last):
        io=self.io
        cur=self.read()
        if not P["same"](last,cur) or cur.status!="PLAYING" or not io.normal_back(last.window):return False
        a=io.wait(lambda:self.idle(self.target),12.)
        if a is None:return False
        io.pause_for_sample(.50)
        b=io.wait(lambda:self.idle(self.target),6.)
        return b is not None and 300<=b-a<=6500

class Capture:
    def __init__(self,dev,cleanup_deadline):
        must(type(cleanup_deadline) is float and 12.<=cleanup_deadline-dev.io.deadline<=25.,"CLEANUP_RESERVE")
        self.clean_cut=cleanup_deadline
        self.d=dev;self.io=dev.io;self.nonce=token_hex(8);self.serial=0;self.sealed=None
    def snapshot_owner(self):
        k=self.d.read()
        if k is None:return None
        view=display(self.io.cmd("dumpsys","window","displays",timeout=4),k)
        if view is None:return None
        comp,seq,port=view
        raw=self.io.cmd("dumpsys","window","windows",timeout=5)
        d=Y["pin"](raw,k.window,comp)
        r=normal_rotation(raw)
        if d is None or r is None or d.rect!=port or d.owner.pid!=k.pid or d.seq!=seq:return None
        fresh=self.d.read()
        if (not P["same"](k,fresh) or k.status!=fresh.status or fresh.published<k.published or
            (k.status=="PAUSED" and abs(k.position-fresh.position)>120)):
            return None
        owner=F["Owner"](k.window,comp,k.pid,k.record,k.title,0,port,r)
        return owner,seq,fresh
    def one(self):
        a=self.snapshot_owner()
        if a is None:return None
        self.serial+=1
        must(1<=self.serial<=10,"DUMP_COUNT")
        p=f"/data/local/tmp/tv593-p07-{self.nonce}-{self.serial}.xml"
        def shell(*x,timeout=3,check=False):return self.io.cmd(*x,timeout=timeout,check=check)
        for f in ("-e","-L"):
            test=shell("test",f,p)
            must(test.returncode==1 and not test.stdout,"DUMP_PREEXISTING")
        try:
            ack=shell("uiautomator","dump",p,timeout=12)
            if ack.returncode!=0 or len(ack.stdout)>300 or ack.stdout.rstrip().endswith(p) is False:return None
            doc=shell("cat",p,timeout=4)
            if doc.returncode!=0:return None
            b=self.snapshot_owner();g=self.io.guest_clock()
            if b is None or (a[0],a[1],a[2].status)!=(b[0],b[1],b[2].status) or type(g) is not int:
                return None
            f=F["sample"](doc.stdout,a[0],b[0],a[2].title,g,b[2].status)
            return (f,b[1]) if f is not None else None
        finally:
            remaining=self.clean_cut-self.io.now()
            must(remaining>.25,"DUMP_CLEANUP_CUTOFF")
            cleanup=self.io.tv["shell"]("rm","-f",p,timeout=min(3.,remaining-.1),check=False)
            must(cleanup.returncode==0 and not cleanup.stdout,"DUMP_CLEAN")
    def settle(self,_):
        self.sealed=None
        first=self.one()
        if first is None:return None,None
        self.io.pause_for_sample(.24)
        second=self.one()
        if second is None or first[1]!=second[1]:return None,None
        self.sealed=second
        return first[0],second[0]
    def recheck(self):
        if self.sealed is None:return None
        a=self.snapshot_owner()
        if a is None or (a[0],a[1],a[2].status)!=(self.sealed[0].owner,self.sealed[1],self.sealed[0].state):
            self.sealed=None
            return None
        return a[0]
    def stamp(self):return self.io.guest_clock()
    def deliver(self,key):
        allowance={"KEYCODE_DPAD_CENTER","KEYCODE_MEDIA_FAST_FORWARD","KEYCODE_MEDIA_REWIND"}
        if self.sealed is None or key not in allowance:return None
        saved=self.sealed
        self.sealed=None
        before=self.stamp()
        if type(before) is not int or not 0<=before-saved[0].stamp<=650:return None
        out=self.io.cmd("input","dpad","keyevent",key,timeout=4,check=False)
        after=self.stamp()
        return (before,after) if out.returncode==0 and not out.stdout.strip() and type(after) is int else None

def observed(*args,cleanup_deadline,**kwargs):
    d=StockRead(*args,**kwargs); c=Capture(d,cleanup_deadline)
    return A["OwnedKeys"](d,c.settle,c.recheck,c.deliver,c.stamp)

CASE="P07_OWNED_FOREGROUND_KEYS"
ABI="arm64-v8a"
VERSION=114
def run(ci,tv,receipt,*,abi,version,apk_sha,deadline,emit,clock=None,sleep=None,interfaces=None):
    import math,socket,time
    clock=clock or time.monotonic;sleep=sleep or time.sleep;interfaces=interfaces or socket.if_nameindex
    who=receipt.who;doc=receipt.load()
    must(type(who) is dict and set(who)=={"job","source","attempt","run"} and who["job"]=="android-test" and
        who["attempt"]=="1" and type(who["run"]) is str and re.fullmatch(r"[1-9][0-9]{1,20}",who["run"]) and
        type(who["source"]) is str and re.fullmatch(r"[a-f0-9]{40}",who["source"]) and
        abi==ABI and type(version) is int and ci["P07_OWNED_FOREGROUND_VERSION"]==VERSION==version and
        ci["P07_OWNED_FOREGROUND_STEPS"]=={CASE:P["PHASES"]} and doc["v"]==version and
        doc["identity"]==who and doc["phase"]=="ANDROID_READY" and doc["final"] is None and
        type(apk_sha) is str and re.fullmatch(r"[a-f0-9]{64}",apk_sha) and
        doc["tests"]=={ABI:{"install":"VERIFIED","apk_sha256":apk_sha,"cases":{CASE:"STARTED"},"proof":{}}} and
        tv.get("PKG")==PKG and {x for _,x in interfaces()}=={"lo"} and callable(emit),
        "PROFILE")
    must(type(deadline) is float and math.isfinite(deadline) and 425<=deadline-clock()<=1120,"RUN_BUDGET")
    must(tuple(tv["shell"]("getprop",k,timeout=4) for k in S["SDK"])==S["PLATFORM"],"ANDROID_IDENTITY")
    pid=S["installed"](tv["shell"],apk_sha)
    media=S["sealed"]()
    r=S["W"]["deps"]()
    clip=S["scoped_clip"](r,media)
    seen=[]
    def report(fact):
        must(clock()<deadline-45. and len(seen)<len(P["PHASES"]) and fact==P["PHASES"][len(seen)],"FACT_ORDER")
        seen.append(fact)
        if fact!=P["PHASES"][-1]:
            receipt.local_phase(ABI,CASE,fact);emit(fact)
    with S["W"]["listener"](r,clip,r.fixture["Handler"],lambda port:S["R"](tv,port)) as address:
        d=observed(tv,address,deadline-66.,clip,r,pid,clock=clock,sleep=sleep,cleanup_deadline=deadline-48.)
        must(P["journey"](d,report,deadline=deadline-66.,title=r.runtime["TITLE"],clock=clock) is True
            and tuple(seen)==P["PHASES"],"INCOMPLETE")
    must(clip.quiet() and tv["adb"]("reverse","--list",timeout=4)=="" and
         S["installed"](tv["shell"],apk_sha)==pid and clock()<deadline-18.,"ROUTE_CLEANUP")
    receipt.local_phase(ABI,CASE,P["PHASES"][-1]);emit(P["PHASES"][-1])
    return True
