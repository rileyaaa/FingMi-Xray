"""Actual API30 media-session parser plus ordinary read-only guest doubles."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path

D=Path(__file__).resolve().parent
P=run_path(str(D/"compact-clock.py"))
S=run_path(str(D.parents[1]/"tv-ci-media-proof.py"))
F=P["F"];APP=P["APP"];TITLE=P["TITLE"]
HOME=("aa0",APP,".ui.activity.HomeActivity")
VIDEO=("abe",APP,".ui.activity.VideoActivity")
RAW=F["fixture_paths"]("3"*16)
L=(RAW[0],RAW[1],RAW[2],RAW[3],((RAW[1],sha256(RAW[4]).hexdigest()),(RAW[2],F["PIN"])))
FILE=L[2]
PID="1234"

class Guest:
    def __init__(self,mode):
        self.mode=mode;self.t=20.;self.pid=PID;self.owner=VIDEO;self.last=0;self.actions=[]
    def now(self):return self.t
    def owns(self,pkg,cls):return self.owner if (pkg,cls)==(APP,"VideoActivity") else None
    def sh(self,*parts,timeout):
        self.actions.append(parts[0:2])
        if parts==("pidof",APP):return self.pid
        if parts==("cat","/proc/uptime"):return f"{self.t:.2f} 60.00"
        if parts==("sha256sum",FILE):
            if self.mode=="late-final":self.t+=20.
            return ("e"*64 if self.mode=="wrong-bytes" else F["PIN"])+"  "+FILE
        assert parts==("dumpsys","media_session")
        self.last+=1
        if self.mode=="owner-change" and self.last==2:self.owner=HOME
        if self.mode=="past-cut" and self.last==2:self.t+=20.
        owner="4321" if self.mode=="wrong-app-pid" else PID
        desc=TITLE if self.mode!="wrong-title" else "There is a different title"
        token="separate" if self.mode=="record-changed" and self.last>1 else "atlas-proof"
        stamp=19750 if self.mode in ("same-stamp","bad-pos-stale") else int(self.t*1000)-250
        pos=(3000+3000*(self.last-1)) if self.mode!="same-stamp" else 3000
        if self.mode=="bad-jump" and self.last>1:pos=25000
        if self.mode=="source-before-action":stamp=12000
        state="PAUSED(2)" if self.mode=="paused" else "PLAYING(3)"
        return (f"    {token} {APP}/{token} (userId=0)\n"
                f"      ownerPid={owner}, ownerUid=10122, userId=0\n"
                f"      package={APP}\n      active=true\n"
                f"      metadata: size=3, description={desc}, null, null\n"
                f"      state=PlaybackState {{state={state}, position={pos}, speed=1.0, updated={stamp}}}\n")
    def wait(self,call,error,remaining):
        for _ in range(4):
            if x:=call():return x
            self.t+=3.
        raise ValueError(error)

cases=(
 ("ok",True),("same-stamp",False),("bad-pos-stale",False),("record-changed",False),("bad-jump",False),
 ("wrong-app-pid",False),("wrong-title",False),("owner-change",False),("paused",False),
 ("source-before-action",False),("past-cut",False),("wrong-bytes",False),("late-final",False),
)
for mode,ok in cases:
    d=Guest(mode);facts=[]
    try:z=P["observation"](d,d,S,L,(HOME,VIDEO,19000),lambda:True,clock=d.now,cut=220.,emit=facts.append)
    except ValueError as e:z=str(e)
    assert (z is True) is ok and facts==([P["FACT"]] if ok else []),(mode,z,facts)
    assert not any(x[0] in ("input","am","uiautomator") for x in d.actions)
for malformed in (("foreign",*L[1:]),(L[0],L[1],"/storage/emulated/0/other.mp4",*L[3:])):
    d=Guest("ok");f=[]
    try:P["observation"](d,d,S,malformed,(HOME,VIDEO,19000),lambda:True,clock=d.now,cut=220.,emit=f.append)
    except ValueError as e:assert str(e)=="A07_DIRECT_COMPACT_FILE_CONTEXT"
    else:raise AssertionError("path not refused")
    assert d.actions==[] and f==[]
print("A07_COMPACT_OWNED_POSITION_PUBLIC_WITH_REAL_MEDIASESSION_PARSER 15/15; fake guest, zero input")

class Stop(Exception):pass
def act_bad():
    raise Stop("L04_IMPORT_UI_DUMP_HOST_TIMEOUT")
def unknown_bad():
    raise Stop("untrusted content must not be surfaced")
for watcher,revoke,should,expected in (
 (lambda:"position",lambda:True,"position",[]),
 (act_bad,lambda:True,"L04_IMPORT_UI_DUMP_HOST_TIMEOUT",["A07_DIRECT_CAPTURE_L04_IMPORT_UI_DUMP_HOST_TIMEOUT"]),
 (act_bad,lambda:False,"A07_DIRECT_COMPACT_CAPTURE_AND_REVOKE_UNVERIFIED",
     ["A07_DIRECT_CAPTURE_L04_IMPORT_UI_DUMP_HOST_TIMEOUT","A07_DIRECT_VISIBLE_REVOKE_UNWITNESSED"]),
 (lambda:"position",lambda:False,"A07_DIRECT_COMPACT_REVOKE_UNVERIFIED",["A07_DIRECT_VISIBLE_REVOKE_UNWITNESSED"]),
 (unknown_bad,lambda:True,"A07_DIRECT_CAPTURE_OTHER_REFUSED",["A07_DIRECT_CAPTURE_OTHER_REFUSED"]),
):
    note=[];done=[]
    def once():
        done.append(1);return revoke()
    try:value=P["scoped_outcome"](watcher,once,note=note.append,stop_type=Stop)
    except ValueError as error:value=str(error)
    assert value==should and note==expected and done==[1],(value,note,done)
print("A07_PRIMARY_CAPTURE_VERSUS_VISIBLE_REVOKE 5/5; finite outcomes, no secret/raw, no permission mutation")

class Leave(Guest):
    def __init__(self,mode):
        super().__init__("ok");self.exit_mode=mode;self.back_count=0;self.gone_reads=0
        self.timer=[0,.35,.70,1.05,1.40]
    def owns(self,pkg,cls):
        return (self.owner if (pkg,cls)==(APP,self.owner[2].rsplit(".",1)[-1]) else None)
    def back(self,win):
        assert self.back_count==0 and win==VIDEO and self.owner==VIDEO
        self.back_count+=1
        self.owner=(VIDEO if self.exit_mode=="stays-video" else
             ("b12",APP,".ui.activity.HomeActivity") if self.exit_mode=="wrong-home" else HOME)
        if self.exit_mode=="wrong-pid":self.pid="3746"
    def screen(self,cls):
        out=self.owns(APP,cls)
        if out is None:raise ValueError("A07_HOME_UI_UNWITNESSED")
        return out
    def wait(self,call,err,timeout):
        for w in self.timer:
            self.t=200.+w
            if call():return True
        raise ValueError(err)
    def release(self):
        self.gone_reads+=1
        if self.exit_mode=="exit-overlay" and self.gone_reads==2:self.owner=("0a",APP,".ui.activity.HomeActivity")
        return self.exit_mode not in ("still-alive","released-once") or self.exit_mode=="released-once" and self.gone_reads==1

for mode,backs,want in (
 ("ok",1,P["EXIT"]),("stays-video",1,"A07_HOME_UI_UNWITNESSED"),
 ("wrong-home",1,"A07_DIRECT_COMPACT_EXIT_ORIGINAL_HOME_UNWITNESSED"),
 ("wrong-pid",1,"A07_DIRECT_COMPACT_EXIT_ORIGINAL_HOME_UNWITNESSED"),
 ("still-alive",1,"A07_DIRECT_COMPACT_EXIT_RELEASE_NOT_WITNESSED"),
 ("released-once",1,"A07_DIRECT_COMPACT_EXIT_RELEASE_NOT_WITNESSED"),
 ("exit-overlay",1,"A07_DIRECT_COMPACT_EXIT_HOME_CHANGED"),
 ("unbound-before",0,"A07_DIRECT_COMPACT_EXIT_VIDEO_OWNER"),
):
    h=Leave(mode);h.t=200.
    try:y=P["ordinary_exit"](h,h,h.release,(HOME,VIDEO,19000),lambda:mode!="unbound-before",clock=h.now,cut=400.)
    except ValueError as e:y=str(e)
    assert h.back_count==backs and y==want,(mode,y,h.back_count,h.gone_reads)
    if y==P["EXIT"]:assert h.gone_reads==2
print("A07_COMPACT_ONE_NORMAL_BACK_AND_DOUBLE_RELEASE 8/8; no keys to unknown views, no Android")
