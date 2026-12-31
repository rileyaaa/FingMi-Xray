"""Optional stock adapter. This private module does not start or install Android."""
from pathlib import Path
import hashlib
import re
import runpy
import sys
import types
BASE=Path(__file__).resolve().parent
A=runpy.run_path(str(BASE/"one-history-entry.py"))
PKG="com.fongmi.android.tv"
LAUNCH=PKG+"/.ui.activity.HomeActivity"
STOCK="9ce33ec039c2850b466f939fd345a93bda055a9b"
SEED_NAME="SEEDED_HISTORY_AND_REAL_FOCUS"
MODAL_NAME="LONG_OK_ENTERED_VISIBLE_DELETE_MODE"

def require(ok,why):
    if not ok:raise ValueError(why)

def module(name,source,code,env):
    require(name not in sys.modules,"A04_SHORT_DUPLICATE_PRIVATE_MODULE")
    m=types.ModuleType(name)
    m.__dict__.update(__file__=str(source),**env)
    sys.modules[name]=m
    try:exec(compile(code,str(source),"exec"),m.__dict__)
    finally:del sys.modules[name]
    return m.__dict__

def pin(source):
    raw=source.read_bytes()
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==STOCK,"A04_SHORT_STOCK_DRIVER_PIN")
    return raw.decode()

def project(stock):
    # Retain actual seed: same APK/table/authenticated scope designated by outer harness;
    # two independent catalogue playback and release witnesses; exact legacy Home focus.
    root=Path(stock);path=root/"home-history-stock.py"
    c=pin(path)
    a='        return self.hist["run"](self.v,home,lambda key:self.key(ready.home,key,"HomeActivity"),long_ok,report,'
    require(c.count(a)==1 and c.index(a)>c.index('print("A04_HOME_SEEDS_PLAY_AND_RELEASE_WITNESSED")'),
            "A04_SHORT_STOCK_DRIVER_LAYOUT")
    c=c[:c.index(a)]+'''        return owned_history(self,ready.home,home,long_ok,report)
'''
    history=root/"home-history-keys.py"
    p=A["project"](history)
    a='    report(PHASES[1]);key("BACK")'
    z='def one_survivor('
    require(p.count(a)==1 and p.count(z)==1,"A04_SHORT_KEY_BINDER")
    f=p.index(a);g=p.index(z)
    p=p[:f]+'''    report(PHASES[1])
    return owner,pending

'''+p[g:]
    q=module("tv593_a04_short_keys_private",history,p,{})
    require(q["PHASES"][:2]==(SEED_NAME,MODAL_NAME),"A04_SHORT_MODAL_SEQUENCE")
    return module("tv593_a04_short_driver_private",path,c,{"owned_history": lambda *args:run(q,*args)})["Normal"]

def cold(self,old):
    self.left(45.)
    require(type(old) is tuple and len(old)==4 and self.own(old[1:],"HomeActivity") and self.pid==old[0]
            and self.tv["shell"]("pidof",PKG,timeout=3)==old[0],"A04_SHORT_COLD_OLD_OWNER")
    shell=self.tv["shell"]
    require(self.release["complete_stack_absent"](shell("dumpsys","media_session",timeout=4),0) and
            self.service(shell("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=5))
            =="SERVICE_NOT_LISTED","A04_SHORT_COLD_PRIOR_PLAYBACK")
    # Process only, and never clear application data. Existing owned test
    # catalog remains on its same synthetic endpoint. No other app/test touched.
    stop=shell("am","force-stop","--user","0",PKG,timeout=6,check=False)
    require(stop.returncode==0 and isinstance(stop.stdout,str) and not stop.stdout.strip(),
            "A04_SHORT_COLD_STOP_UNWITNESSED")
    # For pidof, exit 1 with no output is the ordinary “no match”, not
    # an ADB failure. Runner's default checked call would raise on it.
    until=min(self.clock()+8.,self.cut-31.)
    def stopped():
        remaining=until-self.clock()
        require(remaining>0.,"A04_SHORT_COLD_PROCESS_LIVE")
        try:
            result=shell("pidof",PKG,timeout=min(3.,remaining),check=False)
        except Exception as exc:
            if str(exc)=="ADB_SHELL_TIMEOUT":
                raise ValueError("A04_SHORT_COLD_PID_READ_TIMEOUT") from None
            raise
        require(self.clock()<until,"A04_SHORT_COLD_PROCESS_LIVE")
        require(type(result.returncode) is int and isinstance(result.stdout,str),
                "A04_SHORT_COLD_PID_READ_UNWITNESSED")
        if result.returncode==1 and result.stdout=="":
            return True
        # Only the known old PID may legitimately still be exiting. New
        # callers or ambiguous/transport output must not cause a restart.
        require(result.returncode==0 and result.stdout in (old[0],old[0]+"\n"),
                "A04_SHORT_COLD_PID_READ_UNWITNESSED")
        return False
    self.tv["wait"](stopped,"A04_SHORT_COLD_PROCESS_LIVE",8)
    self.left(31.)
    start=shell("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                "-f","0x10200000","-n",LAUNCH,timeout=15)
    require(type(start) is str and start.splitlines().count("Status: ok")==1,"A04_SHORT_COLD_LAUNCH_UNWITNESSED")
    p=shell("pidof",PKG,timeout=3)
    require(type(p) is str and p!=old[0] and re.fullmatch(r"[1-9][0-9]{0,9}",p) is not None,
            "A04_SHORT_COLD_NEW_PID_UNWITNESSED")
    self.pid=self.driver.pid=p
    owner=self.ready("HomeActivity")
    require(self.own(owner,"HomeActivity") and shell("pidof",PKG,timeout=3)==p,
            "A04_SHORT_COLD_HOME_CHANGED")
    return (p,*owner)

def run(q,self,initial,home,long_ok,phase):
    staged=[]
    def legacy_step(tag):
        require(len(staged)<2 and tag==(SEED_NAME,MODAL_NAME)[len(staged)],"A04_SHORT_WARM_SEQUENCE")
        staged.append(tag)
    def plain_key(key):
        require(key in ("DPAD_DOWN","DPAD_CENTER","BACK"),"A04_SHORT_KEY_SCOPE")
        self.key(initial,key,"HomeActivity")
    self.left(160.)
    before=q["run"](self.v,home,plain_key,long_ok,legacy_step,deadline=self.cut,wait=self.tv["wait"],
                    need=require,clock=self.clock,read_failure=lambda:self.snapshot_note)
    require(tuple(staged)==(SEED_NAME,MODAL_NAME) and before[0]==(self.pid,*initial),
            "A04_SHORT_PRIORITY_WRONG_EDITOR")
    live=[before[0]]
    def snap():
        owner=live[0];s=self.snap(owner[1:],"HomeActivity")
        return (owner,s.nodes) if s is not None and self.pid==owner[0] else None
    def reopen(old):
        expect=cold(self,old);live[0]=expect;return expect
    def observation(flag):
        require(flag in ("CENTER_ACK","EXACT_WARM_SURVIVOR_IN_EDITOR","BACK_ACK",
                         "EXACT_WARM_SURVIVOR_AFTER_BACK","NEW_OWNED_HOME","EXACT_COLD_SURVIVOR"),
                "A04_SHORT_OBSERVATION_SCOPE")
        print("A04_SHORT_OBSERVATION_ONLY",flag,flush=True)
    return A["execute"](q,self.v,before,snap,plain_key,reopen,phase,scratch_only=True,fresh_media_released=True,
                        deadline=self.cut,wait=self.tv["wait"],clock=self.clock,observe=observation)
