"""Actual TCP/SQLite plus the isolated receipt envelope; this is not Android evidence."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import sqlite3,time

P=Path(__file__).resolve().parent
H=run_path(str(P/"test-hosted.py"))
S=run_path(str(P/"test-stock-sidecar.py"))
B=S["M"]
CASE=B["COLD_CASE"];F=B["F"];STATE=F["COLD_STEPS"];A=S["O"];ABI=H["ABI"];PKG=H["PKG"]
for bad,why,proof in (
    (None,STATE[-1],2),("old_prune","DEPOT_TV_COLD_TYPED_DEFAULTS",1),
    ("no_fresh_live","DEPOT_TV_COLD_TYPED_DEFAULTS",1),("early_live_bytes","DEPOT_TV_COLD_TYPED_DEFAULTS",1),
    ("old_pid","DEPOT_TV_COLD_TYPED_HOME",1),("partial","DEPOT_TV_COLD_TYPED_MEDIA",2),
    ("mixed_session","DEPOT_TV_COLD_TYPED_MEDIA",2),("wrong_card","DEPOT_TV_COLD_SEED_VOD_CHILD",0),
    ("bad_release","DEPOT_TV_COLD_TYPED_RELEASE",2),("low","DEPOT_TV_SCOPE_ENTRY",0),
    ("other_if","DEPOT_TV_SCOPE_ENTRY",0),
):
    x=S["Runner"](None);seen=[];created=[]
    with sqlite3.connect(":memory:") as db:
        class Cold(A["Ordinary"]):
            def live(self,station):
                assert self.l.current==2, "unnecessary warm playback"
                return super().live(station)
            def release(self,pid):
                assert self.l.current==2, "unnecessary warm release"
                return super().release(pid) and bad!="bad_release"
        def actor(d,m,l,identity,**_):
            assert identity();q=Cold(l,db,bad);created.append(q);return q
        try:
            actual=B["run"](P.parent,{"PKG":PKG,"HOME":S["HOME"],"shell":x.sh,"adb":x.adb,"require":S["req"]},
                (CASE,ABI,30,"1","7"*40,True),S["APK"],seen.append,
                deadline=time.monotonic()+(850. if bad=="low" else 980.),
                interfaces=lambda:((1,"lo"),(2,"eth0")) if bad=="other_if" else ((1,"lo"),),
                make_movie=lambda:A["mp4"],actor=actor)
        except ValueError as e:actual=str(e)
        assert (actual,seen)==(why,list(STATE[:proof])),(bad,actual,seen)
        if bad is None:
            assert created[0].traces==[("source","live"),("source","vod"),("cold",None),("live",F["L"])]
            assert created[0].exits==1 and x.mapping is None
            assert db.execute(A["choice"],{"type":1}).fetchone() is not None
        if bad in {"low","other_if"}:assert not x.calls and not created
        if created and bad!="bad_release":assert created[0].exits==(1 if bad is None else 0)
print("L04_COLD_TAIL_IN_SCOPE_HOST 11/11: no warm playback, actual SQL and TCP, fake guest")

C=H["C"];who=H["WHO"];pin=H["PIN"]
assert C["case_order"](105)==(CASE,) and C["LIVE_DEPOT_COLD_STEPS"]=={CASE:STATE}
class ColdRig(H["Rig"]):
    def adb(self,*argv,timeout):
        if argv==("uninstall",PKG):
            assert timeout>0 and self.present and self.r.load()["tests"][ABI]["cases"]=={CASE:"STARTED"}
            self.n.append(argv)
            if self.bad=="retained":return "Never removed"
            self.present=False
            return "Success"
        return super().adb(*argv,timeout=timeout)
    def run(self,src,runner,admit,pin2,emit,*,deadline,**_):
        assert src==P.parent and admit==(CASE,ABI,30,"1",who["source"],True) and pin2==pin
        if self.bad=="warm_fact":
            emit(F["STEPS"][0])
        emit(STATE[0])
        if self.bad=="failed_cold":raise ValueError("DEPOT_TV_COLD_TYPED_DEFAULTS")
        emit(STATE[1]);return STATE[2]
for bad,outcome,count in (
    (None,[],3),("warm_fact",[CASE],0),("failed_cold",[CASE],1),("retained","DEPOT_TV_BATCH_CLEANUP_UNINSTALL",2),
    ("low",[CASE],0),("legacy","DEPOT_TV_BATCH_ENTRY",0),("preexisting","DEPOT_TV_BATCH_PREEXISTING",0),
):
    with TemporaryDirectory(prefix="cold-v105-receipt-") as path:
        r=C["Receipt"](Path(path)/"r",who)
        r.start(regression=True,**({"local_lines":True} if bad=="legacy" else {"live_depot_cold":True}))
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
        d=ColdRig(bad,r);d.present=bad=="preexisting"
        try:
            x=H["H"]["batch"](C,{"shell":d.shell,"adb":d.adb,"package_info":d.install},r,Path(path)/(ABI+".apk"),
                           ABI,pin,P.parent,Path(path),time.monotonic()+(950. if bad=="low" else 1000.),
                           interfaces=lambda:((1,"lo"),),side=d.run)
        except ValueError as e:x=str(e)
        assert x==outcome and len(r.load()["tests"][ABI]["proof"].get(CASE,[]))==count,(bad,x)
        if bad is None:
            r.finish();final=r.load();assert final["final"]=="VERIFIED_TV_ARM64_DEPOT_COLD_OWNERSHIP"
            assert 0<len(C["encode"](final))<=8192 and not d.present
        if bad=="retained":assert d.present and r.load()["tests"][ABI]["cases"][CASE]=="STARTED"
        if bad in ("legacy","low"):assert not d.n
print("L04_COLD_V105_RECEIPT_HOST 7/7: old facts and unsafe cleanup never complete")
