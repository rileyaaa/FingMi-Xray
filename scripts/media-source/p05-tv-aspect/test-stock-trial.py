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
        i,j=divmod(n,3)
        return 10000+16000*i+3080*j+45+10*lead
    def now(self):return self.samples/7.0
    def sample(self):
        n=self.samples
        self.samples+=1
        i,j=divmod(max(n-1,0),3)
        return SimpleNamespace(owner=(81,10018,0),record_tag="session" if self.mode!="MS" or n<6 else "stale",
           status="PLAYING",title="TITLE_MATCH",active=True,position=6600+i*16000+j*3080,
           speed=1.,updated=10000+i*16000+j*3080)
    def shell(self,*args,**kwargs):
        if args[:2]!=("am","instrument") or args[args.index("-e")+2]!="PV_MODE_FULL":raise AssertionError("not ordinary scope")
        assert self.go.wait(2)
        return SimpleNamespace(stdout=raw if self.mode!="WIRE" else "bad",returncode=0)
    def sleep(self,_):
        # The anchor must not be counted as a bracket sample.
        if self.samples>=13:self.go.set();threading.Event().wait(.007)
    def verified(self):return self.mode!="OWNER" or self.samples<8

class DeviceStop(Exception):pass
def fixture():
    stages=[]
    for i in range(4):
        now=10000+i*16000
        stages.append(",".join(map(str,(0 if i==0 else now-92,0,now+150,now+193,1,now+3270,now+3330))))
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
