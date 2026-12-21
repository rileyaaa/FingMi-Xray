"""True local TCP + exact generated MP4 + V04 ordered adapter, no stock Android."""
from pathlib import Path
from urllib.request import build_opener,Request,ProxyHandler
from urllib.error import HTTPError
import json,runpy,sys,tempfile,time,contextlib,io

d=Path(__file__).resolve().parent
base=Path(sys.argv[1])
scope=runpy.run_path(str(d/"line-catalog.py"))
fixed_mkv=scope["stock_seed"](base)
with contextlib.redirect_stdout(io.StringIO()):
    original=runpy.run_path(str(d/"test-stock-line-order.py"))
order=original["s"]
Fake=original["Fake"]
A,B,E,C=scope["PATHS"]
net=build_opener(ProxyHandler({}))
def fetch(origin,path,expect=200):
    try:
        with net.open(Request(origin+path),timeout=3) as r:
            assert r.status==expect
            return r.read()
    except HTTPError as e:
        assert e.code==expect
        return e.read()

with tempfile.TemporaryDirectory(prefix="v04-true-local-") as tmp:
    media=scope["sealed_media"]()
    class Driver(Fake):
        def __init__(self,kind,origin,ledger):
            super().__init__("")
            self.variant=kind
            self.origin=origin
            self.ledger=ledger
            self.got=[]
        def get(self,role):
            b=fetch(self.origin,role,404 if role==E else 200)
            assert b==(b"" if role==E else media[role])
            self.got.append(role)
        def open_catalog(self):
            found=json.loads(fetch(self.origin,"/atlas-api.json?ac=detail&ids=atlas-series"))["list"][0]
            assert found["vod_play_from"].split("$$$")==list(scope["LABELS"])
            if self.variant=="EARLY_ALT":self.get(B)
            else:self.get(A)
            return original["old"]
        def wait(self,predicate,timeout,label):
            for _ in range(40):
                if predicate():return
                time.sleep(.004)
            raise order["Stop"](label)
        def key_right(self,owner):
            super().key_right(owner)
            if self.real==1:self.get(B)
            elif self.variant=="EARLY_RESERVE":
                self.get(C);self.get(E)
            elif self.variant=="NO_RESERVE":self.get(E)
            else:self.get(E);self.get(C)
            return True
    cases=(
      ("",3,2,[A,B,E,C]),("EARLY_ALT",0,0,[B]),("EARLY_RESERVE",2,2,[A,B,C,E]),("NO_RESERVE",2,2,[A,B,E]))
    for label,num,keys,route in cases:
        owned={}
        trace=[]
        def adb(*args,**kwargs):
            if args==("reverse","--list"):return "\n".join(f"(reverse) {x} {y}" for x,y in owned.items())
            if args[:2]==("reverse","--no-rebind"):
                x,y=args[2:];assert x==y and x not in owned;owned[x]=y;trace.append("ADD")
            elif args[:2]==("reverse","--remove"):
                [x]=args[2:];assert x in owned; del owned[x];trace.append("REMOVE")
            else:raise AssertionError("not known fake ADB call")
            return ""
        marks=[];done=None
        with scope["catalog"](base,media,fixed_mkv,adb=adb) as (origin,ledger):
            assert len(owned)==1
            q=Driver(label,origin,ledger)
            try:done=order["trial"](q,ledger,scope["PATHS"],marks.append,deadline=900.)
            except order["Stop"]:
                if not label:raise
            assert q.got==route and len(q.keys)==keys
            assert done==(order["STEPS"][-1] if not label else None)
        assert trace==["ADD","REMOVE"] and owned=={}
        assert marks==list(order["STEPS"][:num])
        if done:marks.append(done)
        assert len(marks)==(4 if not label else num)
print("V04_INTEGRATED_ORDINARY_LOCAL 4/4; exact stock order + three exact previously decoded synthetic MP4 bodies + true loopback + fake device/ADB")
print("V04_ANDROID_REAL_DEVICE / API28 / AV / HOSTED_WORKFLOW NOT_RUN")
