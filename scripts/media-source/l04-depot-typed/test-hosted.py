"""Scoped v104 receipt, exact module admission, and no complete proof before cleanup."""
from pathlib import Path
from runpy import run_path
import tempfile,time

P=Path(__file__).resolve().parent
SRC=P.parent
H=run_path(str(P/"hosted.py"))
C=run_path(str(SRC/"tv-ci-receipt.py"))
CASE=H["CASE"];ABI=H["ABI"];PKG=H["PKG"]
VERSION=C["LIVE_TYPED_DEPOT_VERSION"]
WHO={"run":"71","attempt":"1","source":"7"*40,"job":"android-test"}
PIN="8"*64
APK="/data/app/~~normal-tv/stock/base.apk"
assert VERSION==104 and C["case_order"](VERSION)==(CASE,) and C["expected_abis"](VERSION)==(ABI,)
assert C["case_order"](C["LIVE_EXISTING_EDIT_VERSION"])==("L04_EXISTING_EDIT",)
assert C["case_order"](C["GUIDE_SAME_STATION_VERSION"])==("L06_GUIDE_SAME_STATION",)
assert C["case_order"](C["A06_CARD_LAYOUT_VERSION"])==("A06_TWO_SAME_CARDS_ACTUAL_SIZE",)

class Rig:
    def __init__(self,bad,r):
        self.bad,self.r=bad,r;self.present=False;self.n=[]
    def shell(self,*a,timeout):
        self.n.append(a);assert timeout>0
        if a==("pm","list","packages",PKG):return "package:"+PKG if self.present else ""
        if a==("pm","list","packages","org.fingmi593.wholeproof"):return ""
        if a==("pm","path",PKG):return "package:"+APK
        if a==("sha256sum",APK):return ("5"*64 if self.bad=="cleanup_owner" else PIN)+"  "+APK
        raise AssertionError(a)
    def adb(self,*a,timeout):
        assert timeout>0;self.n.append(a)
        if a==("reverse","--list"):return "foreign" if self.bad=="reverse" else ""
        if a==("uninstall",PKG):
            assert self.present and self.r.load()["tests"][ABI]["cases"]=={CASE:"STARTED"}
            if self.bad=="cleanup_package":return "Never removed"
            self.present=False
            return "Success"
        raise AssertionError(a)
    def install(self,abi,apk,pin):
        assert abi==ABI and apk.name=="arm64-v8a.apk" and pin==PIN and not self.present
        self.present=True
    def run(self,src,runner,admit,pin,emit,*,deadline,**_):
        assert src==SRC and admit==(CASE,ABI,30,"1",WHO["source"],True) and pin==PIN
        assert deadline-time.monotonic()>=860
        steps=C["LIVE_TYPED_DEPOT_STEPS"][CASE]
        if self.bad=="wrong_fact":emit(steps[2])
        emit(steps[0]);emit(steps[1])
        if self.bad=="old_product":raise ValueError("DEPOT_TV_COLD_PRE_LIVE_DEFAULTS")
        emit(steps[2])
        return steps[-1]

for bad,expect,proof in ((None,[],4),("old_product",[CASE],2),("wrong_fact",[CASE],0),
   ("low",[CASE],0),("cleanup_owner","DEPOT_TV_BATCH_CLEANUP_IDENTITY",3),
   ("cleanup_package","DEPOT_TV_BATCH_CLEANUP_UNINSTALL",3),
   ("abi","DEPOT_TV_BATCH_ENTRY",0),("legacy","DEPOT_TV_BATCH_ENTRY",0),
   ("reverse","DEPOT_TV_BATCH_PREEXISTING",0)):
    with tempfile.TemporaryDirectory(prefix="tv-depot-v104-envelope-") as t:
        root=Path(t)
        r=C["Receipt"](root/"receipt-state",WHO)
        r.start(regression=True,**({"live_existing_edit":True} if bad=="legacy" else {"live_typed_depot":True}))
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
        rig=Rig(bad,r);stock=root/"arm64-v8a.apk"
        try:out=H["batch"](C,{"shell":rig.shell,"adb":rig.adb,"package_info":rig.install},r,
                           stock,"armeabi-v7a" if bad=="abi" else ABI,PIN,SRC,root,
                           time.monotonic()+(960. if bad=="low" else 1000.),
                           interfaces=lambda:((1,"lo"),),side=rig.run)
        except ValueError as e:out=str(e)
        doc=r.load()
        assert out==expect and len(doc["tests"][ABI]["proof"].get(CASE,[]))==proof,(bad,out,doc,rig.n)
        if bad is None:
            assert not rig.present
            r.finish();doc=r.load()
            assert doc["final"]=="VERIFIED_TV_ARM64_DEPOT_TYPED_HISTORY"
            assert len(C["encode"](doc))<8192
        elif bad in {"abi","legacy","low"}:
            assert not rig.n
        elif str(bad).startswith("cleanup"):
            assert rig.present and doc["tests"][ABI]["cases"][CASE]=="STARTED"
print("TV_DEPOT_V104_SCOPE_RECEIPT_CLEANUP_HOST 9/9 independent from all legacy cases")
