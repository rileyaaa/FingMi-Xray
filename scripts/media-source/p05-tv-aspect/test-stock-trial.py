from types import SimpleNamespace
from pathlib import Path
import runpy,sys,threading
HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"scale-stock.py"))
W=P["WIRE"]
codes=list(W["PHASES"])
class Fake:
    def __init__(self,mode):self.mode=mode;self.samples=0;self.guests=0;self.go=threading.Event()
    def guest(self):
        n=self.guests//2
        lead=self.guests%2
        self.guests+=1
        i,j=divmod(n,4)
        return 10000+16000*i+(55,3055,3125,6055)[j]+10*lead
    def now(self):return self.samples/7.0
    def sample(self):
        n=self.samples
        self.samples+=1
        i,j=divmod(max(n-1,0),4)
        pulse=(0,3000,3000,6000)[j]
        return SimpleNamespace(owner=(81,10018,0),record_tag="session" if self.mode!="MS" or n<6 else "stale",
           status="PLAYING",title="TITLE_MATCH",active=True,position=6600+i*16000+pulse,
           speed=1.,updated=10000+i*16000+pulse)
    def shell(self,*args,**kwargs):
        if args[:2]!=("am","instrument") or args[args.index("-e")+2]!="PV_MODE_FULL":raise AssertionError("not ordinary scope")
        assert self.go.wait(2)
        return SimpleNamespace(stdout=raw if self.mode!="WIRE" else "bad",returncode=0)
    def sleep(self,_):
        # The anchor must not be counted as a bracket sample.
        if self.samples>=17:self.go.set();threading.Event().wait(.007)
    def verified(self):return self.mode!="OWNER" or self.samples<8

class DeviceStop(Exception):pass
def fixture():
    stages=[]
    for i in range(4):
        now=10000+i*16000
        stages.append(",".join(map(str,(0 if i==0 else now-92,0,now+500,now+550,1,now+5780,now+5850))))
    return "\n".join([W["PREFIX"]+";".join(stages),W["STATUS"],W["RESULT"],W["ACCEPT"]])
raw=fixture()
def test(mode):
    fake=Fake(mode)
    io=SimpleNamespace(deadline=200.,pid=81,Stop=DeviceStop,now=fake.now,sample=fake.sample,guest=fake.guest)
    codec={"scope":lambda g,p:g.owner[0]==p and g.active and g.title=="TITLE_MATCH",
           "same":lambda a,b:a.owner==b.owner and a.record_tag==b.record_tag}
    try:
        answer=P["trial"](fake.shell,io,codec,fake.verified,10018,sleep=fake.sleep)
        if mode:raise AssertionError(mode)
        assert answer==tuple(codes)
    except P["Stop"]:
        if not mode:raise
    finally:
        fake.go.set()
for case in ("","WIRE","MS","OWNER"):test(case)
print("P05_SCALE_STOCK_SINGLE_ADAPTER 4/4 with fake ADB packets; no device, service or APK")

# Project the EXACT stock format runner, including its real setup callback and
# release ordering. Only this host tests provider/date/device seams; there is
# no second ordered callback protocol invented for a test.
import ast, contextlib, hashlib, time
base=HERE.parent
source=(base/"tv-ci-format-pair.py").read_bytes()
assert hashlib.sha1(f"blob {len(source)}\0".encode()+source).hexdigest()==P["PINS"]["tv-ci-format-pair.py"]
fmt=runpy.run_path(str(base/"tv-ci-format-pair.py"))
real=fmt["run"]; ns=real.__globals__
test_expiry=1000.
stock=SimpleNamespace(who={"attempt":"1"},load=lambda:{"identity":{"attempt":"1"},"phase":"ANDROID_READY","v":68,
    "tests":{"arm64-v8a":{"install":"VERIFIED","cases":{P["CASE"]:"STARTED"}}}})
passed=[]
def require(x,why):
    if not x:raise DeviceStop(why)
def wait(predicate,why,_):
    hit=predicate();require(hit,why);return hit
def run_format(accept):
    signals=[]; keys=[]
    sh=lambda *a,**k:"81" if a[0]=="pidof" else "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:"
    detail=SimpleNamespace(order=("TITLE","EPISODE","OTHER"))
    own=SimpleNamespace(pid="81",verify=lambda _,why:None)
    observed=SimpleNamespace(observed=lambda partial,exact,named: exact if partial=="BODY" and named else None)
    asset=SimpleNamespace(arm=lambda:signals.append("after-exact-selection"),phase=lambda:"BODY")
    answer={"tv-ci-format-pin.py":{"load":lambda *_:b"fixture"},
            "tv-ci-format-start.py":{"Observation":object,"PlaybackObservation":lambda _:observed}}
    @contextlib.contextmanager
    def catalog(*_):yield "local fixture",SimpleNamespace(asset=asset)
    replacements={"CASES":{P["CASE"]:("H264","EXO")},"time":SimpleNamespace(monotonic=lambda:0.),
     "socket":SimpleNamespace(if_nameindex=lambda:[(1,"lo")]),"runpy":SimpleNamespace(run_path=lambda k:answer[Path(k).name]),
     "catalog":catalog,"frames":lambda io,cd,emit,*a,**k:[emit(q) for q in codes]}
    old={k:ns[k] for k in replacements}
    ns.update(replacements)
    tv={"REPORT":stock,"require":require,"wait":wait,"shell":sh,"Stop":DeviceStop}
    vod={"EPISODES":("TITLE","EPISODE","OTHER"),"SHOW":"SERIES","PKG":"fixture.tv",
         "show_catalog":lambda *a:own,"prime_detail":lambda *a:None,
         "choose_dpad":lambda *a:signals.append("exact episode"),
         "direct_detail":lambda *a:(lambda:detail,keys.append),
         "observed_episode":lambda _raw, label, _proof: bool(label=="EPISODE"),
         "current_window":lambda tv,activity:"HOME" if activity=="HomeActivity" and keys[-2:]==["BACK","BACK"] else None}
    codec={"same":lambda *_:True}
    engine={"choose":lambda *a:"EXO","active":lambda *a:True}
    proof={"parse":lambda *a:SimpleNamespace(status="SESSION_MISSING",active=False)}
    try:
        got=real(tv,vod,proof,codec,engine,P["CASE"],b"synthetic",lambda *a,**kw:True,
                 accept,lambda _:None,deadline=test_expiry,version=68,fixtures=base/"fixtures")
        require(got and keys==["DPAD_CENTER","DPAD_CENTER","BACK","BACK"],"P05_EXACT_BACK_ORDER")
        require(signals==["exact episode","after-exact-selection","exact episode"],"P05_EXACT_ARM_ORDER")
    finally:
        ns.update(old)

def refused(action):
    try:action()
    except P["Stop"] as e:
        assert str(e)=="P05_SCALE_RECEIPT_SCOPE"
    else:raise AssertionError("unexpected receipt acceptance")

gate=P["ReceiptOrder"](passed.append,test_expiry,now=lambda:0.)
run_format(gate.accept)
assert passed==list(P["STEPS"][:-1]) and gate.legacy_release and gate.configured
startup=gate.SETUP
assert startup not in passed
refused(lambda:gate.accept(startup))
for mode in ("omitted","duplicate","unknown","expired","wrong-order","fake-release"):
    limited=[];g=P["ReceiptOrder"](limited.append,test_expiry,now=lambda:test_expiry if mode=="expired" else 0.)
    if mode=="omitted":refused(lambda:g.accept(P["STEPS"][0]))
    if mode=="duplicate":
        g.accept(startup); refused(lambda:g.accept(startup))
    if mode=="unknown":
        g.accept(startup); refused(lambda:g.accept("UNRELATED_SETTINGS_PASS"))
    if mode=="expired":refused(lambda:g.accept(startup))
    if mode=="wrong-order":
        g.accept(startup); refused(lambda:g.accept(P["STEPS"][1]))
    if mode=="fake-release":
        g.accept(startup); refused(lambda:g.accept(P["STEPS"][-1]))
    assert limited==[] and not g.legacy_release

# Exact old phase gate (verified extraction) rejects the real preflight token.
if len(sys.argv)>1:
    prior=Path(sys.argv[1]); data=prior.read_bytes()
    tree=ast.parse(data)
    obj=next(i for i in ast.walk(tree) if isinstance(i,ast.FunctionDef) and i.name=="on_phase")
    stub={"state":[],"legacy_release":False,"STEPS":P["STEPS"],"deadline":test_expiry,
          "time":SimpleNamespace(monotonic=lambda:0.),"report":lambda x:None,"need":P["need"]}
    obj.body=[ast.Global(names=i.names) if isinstance(i,ast.Nonlocal) else i for i in obj.body]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[obj],type_ignores=[])),str(prior),"exec"),stub)
    refused(lambda:run_format(stub["on_phase"]))
    print("P05_REAL_FORMAT_PRECONDITION_OLD_REJECTION_REPRODUCED")
print("P05_REAL_FORMAT_PHASE_PROJECTION 8/8 normal + six negative + after release; settings unscored; no Android")

# Ordinary API30 MediaSession can publish positions roughly three seconds
# apart. These are synthetic schedules, never measured device latency.
from collections import Counter
from itertools import product
K=W
BOOT=100000
OWN=K["OWNER"](81,10018,"same-checked-window",1,"known","Atlas fixture","EXO")
Poll=K["Poll"]
def fake(offset, publisher, spacing, interval, *, ready, gap, hold, jitter=0, stable=False):
    elapsed=0;rows=[]
    for index in range(4):
        keyed=0 if index==0 else 900+elapsed
        elapsed+=1450+ready
        first=None
        for a in range(elapsed,elapsed+14100,420):
            pos=a+offset
            if not (1040<=pos%8000<=6950 if stable else 450<=pos%8000<=7500):continue
            shot=(pos//8000%2,a,a+65)
            if first is None:first=shot
            elif shot[1]-first[2]>=gap and shot[0]!=first[0]:
                rows.append((keyed,first,shot));elapsed=shot[2]+hold+(630 if stable else 0);break
            elif shot[0]==first[0] and shot[1]-first[2]>=(6200 if stable else 5500):first=shot
        else:return None,(),0
    if elapsed>89500:return None,(),0
    wire=";".join(",".join(map(str,(BOOT+sent if sent else 0,a[0],BOOT+a[1],BOOT+a[2],b[0],BOOT+b[1],BOOT+b[2])))
                  for sent,a,b in rows)
    text="\n".join((K["PREFIX"]+wire,K["STATUS"],K["RESULT"],K["ACCEPT"]))
    recorded=K["parse"](SimpleNamespace(returncode=0,stdout=text))
    samples=[]
    for x in range(315,elapsed,spacing):
        p=x-(x-publisher)%interval
        v=(p//interval%3-1)*jitter
        samples.append(Poll(OWN,p+offset+v,p+BOOT,x+BOOT,1.,True))
    return recorded,tuple(samples),BOOT+elapsed

def evaluate(shape,fn):
    out=Counter(); max_end=0; accepted=None
    for o,p,spacing,interval in product(range(850,8000,977),range(25,3000,481),(360,575),(2800,3000,3300)):
        rows,ss,h=fake(o,p,spacing,interval,**shape)
        max_end=max(max_end,h-BOOT)
        key=fn(rows,ss,h) if rows and ss else "NO_CAPTURE"
        out[key]+=1
        if key=="VERIFIED":accepted=(rows,ss,h)
    return out,max_end,accepted

def original(rows,ss,h):
    codes=[]
    text,marks=K["join"](rows,OWN,ss,h,advice=codes.append)
    return "VERIFIED" if marks else codes[0].split("CLOCK_")[-1].lstrip("1234_")


def real_paired(rows, samples, horizon):
    # Once the ordinary asset actually starts, the MediaSession contains
    # no negative position. Drop simulated samples preceding that boundary.
    samples=tuple(q for q in samples if q.media>=0)
    reasons=[]
    reply,facts=K["join_paired"](rows,OWN,samples,horizon,advice=reasons.append)
    if facts:
       assert reply=="P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED" and facts==K["PHASES"] and not reasons
       return "VERIFIED"
    assert len(reasons)==1 and reasons[0].startswith("P05_SCALE_CLOCK_")
    return reasons[0]
old,_,_=evaluate(dict(ready=0,gap=2250,hold=0),original)
new,wall,passed=evaluate(dict(ready=3700,gap=5200,hold=4500,jitter=55,stable=True),real_paired)
print("P05_REGULAR_PUBLICATION_SWEEP",old["VERIFIED"],new["VERIFIED"],sum(new.values()),wall)
assert old["VERIFIED"]==0 and new["VERIFIED"]>=290 and wall<=89500 and passed is not None
holdout=Counter();holdout_max=0
for o,epoch,poll,rate in product(range(1760,29500,4139),range(110,3050,733),(300,455,700),(2750,2850,3150,3350)):
    r,s,e=fake(o,epoch,poll,rate,ready=3700,gap=5200,hold=4500,jitter=95,stable=True)
    holdout[real_paired(r,s,e) if r and s else "NO_CAPTURE"]+=1
    holdout_max=max(holdout_max,e-BOOT)
print("P05_WIDER_PUBLICATION_SWEEP",holdout["VERIFIED"],sum(holdout.values()),holdout_max)
assert holdout["VERIFIED"]>=350 and holdout_max<=89500
rows, ss, end=passed
ss=tuple(q for q in ss if q.media>=0)
from dataclasses import replace
negatives=(
    (rows,tuple(q._replace(media=6000) for q in ss),end),
    (rows,tuple(q._replace(playing=False) if k==12 else q for k,q in enumerate(ss)),end),
    (rows,tuple(q._replace(media=q.media+5000) if k>=len(ss)//2 else q for k,q in enumerate(ss)),end),
    (rows,ss,rows[-1].e2-1),
    (rows,tuple(reversed(ss)),end),
    (rows,tuple(q._replace(published=q.published-5000) for q in ss),end),
    (rows,tuple(q._replace(speed=.75) for q in ss),end),
    ((replace(rows[0],p1=1-rows[0].p1,p2=1-rows[0].p2),*rows[1:]),ss,end),
    ((replace(rows[0],t2=rows[0].e1+2300,e2=rows[0].e1+2350),*rows[1:]),ss,end),
    (rows,(*ss[:-1],ss[-1]._replace(owner=K["OWNER"](82,10018,"other-window",1,"known","Atlas fixture","EXO"))),end),
    (rows,tuple(q for q in ss if q.published<=rows[-1].e2),end),
)
for r,s,e in negatives:
    assert real_paired(r,s,e)!="VERIFIED"
print("P05_PAIRED_PUBLICATION_REFUSED",len(negatives),"synthetic bad paths; NOT Android")
