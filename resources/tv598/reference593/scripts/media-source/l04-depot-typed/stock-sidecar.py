"""Existing 593 TV stock/ARM64 admission only. Not wired into CI by this file."""
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,re,socket,time

P=Path(__file__).resolve().parent
F=run_path(str(P/"fixture.py"))
G=run_path(str(P/"stock-journey.py"),init_globals={"DEPOT_TYPES":F})
PKG="com.fongmi.android.tv"
CASE="L04_DEPOT_TYPED_HISTORY"
COLD_CASE="L04_DEPOT_COLD_OWNERSHIP"
PINS={'tv-ci-local-sources.py': '5f9bb6618aa9a94084a3b9765cd073cd5c91bd93', 'tv-ci-source-storage.py': 'fcbdbf4e575af0855982fe841a5784f4425327c6', 'tv-ci-live-import.py': '121b610e4a35be588d940694c1d6350d1c0e3b0d', 'tv-ci-vod.py': 'b19c2649afbb11804241f8d5191d5e21d24626e8', 'tv-ci-media-proof.py': 'b1b2bf020bb91e8d5dbb211e8bd66b6d94eb42aa', 'v02-filter/v02-filter-guest.py': '0550a6745d094b36e2df026e2e55d3783d149a4f', 'v06-profile/session-release.py': 'a80be362c5a7d1dbcc74dd4f7367c38614170362', 'l06-guide-same-station/owned_release.py': '513c7a064e9d4531b3a6a5326341abaffee425c6', 'l06-guide-same-station/same_channel_proof.py': '0b93abb025d069d1366a7c54c78900d0fb221efe', 'a06-card-layout/catalogue.py': '9b6ed07a18af04ef1fb656d5fd933966e7c3670c'}
KEYS=("stock","storage","import","vod","media","reverse","session","release","evidence","poster")
def need(ok,why):
    if not ok:raise ValueError("DEPOT_TV_SCOPE_"+why)
def read(root):
    for rel,sha in PINS.items():
        p=root/rel
        need(p.is_file() and not p.is_symlink() and p.stat().st_size<180_000,"PREREQUISITE_SRC")
        b=p.read_bytes()
        need(sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==sha,"PREREQUISITE_HASH")
    return {k:run_path(str(root/n)) for k,n in zip(KEYS,PINS,strict=True)}
def run(root,runner,admit,expected,emit,*,deadline,clock=time.monotonic,sleep=time.sleep,
        interfaces=socket.if_nameindex,read_modules=read,make_movie=F["movie"],serve=F["serve"],actor=G["Stock"]):
    need(type(admit) is tuple and len(admit)==6 and admit[0] in (CASE,COLD_CASE) and admit[1:4]==("arm64-v8a",30,"1")
         and type(admit[2]) is int and type(admit[4]) is str and re.fullmatch(r"[0-9a-f]{40}",admit[4])
         and admit[5] is True and type(expected) is str and re.fullmatch(r"[0-9a-f]{64}",expected)
         and runner.get("PKG")==PKG and runner.get("HOME") in
             (PKG+"/.ui.activity.HomeActivity",PKG+"/"+PKG+".ui.activity.HomeActivity")
         and {n for _,n in interfaces()}=={"lo"} and callable(emit)
         and type(deadline) is float and math.isfinite(deadline)
         and 860.<=deadline-clock()<=1120.,"ENTRY")
    use_cold=admit[0]==COLD_CASE
    facts=F["COLD_STEPS"] if use_cold else F["STEPS"]
    journey=F["cold_journey"] if use_cold else F["journey"]
    m=read_modules(root)
    gui=m["import"]
    active_cut=deadline-85.
    wait_for_clean=gui["Bound"](runner,deadline-54.,clock,sleep)
    staged=gui["Bound"](runner,min(clock()+120.,active_cut-600),clock,sleep)
    try:
        platform=tuple(staged.sh("getprop",p,timeout=3) for p in (
            "ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed","ro.dalvik.vm.native.bridge"))
        need(platform==("30","1","1","libndk_translation.so") and
             m["stock"]["same_install"](staged.sh,expected),"INSTALLED_STOCK")
        need(staged.adb("reverse","--list",timeout=4)=="","REVERSE_PREEXISTING")
        need(m["stock"]["fresh"](staged.view(),expected,staged.until,m["storage"],clock,sleep) is True,"FRESH_HOME")
        pid=staged.sh("pidof",PKG,timeout=3)
        need(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,8}",pid),"FRESH_PID")
        soundless_video=make_movie()
        poster=m["poster"]["still_poster"]((44,109,176))
        need(active_cut-clock()>=570.,"INSUFFICIENT_ACTIVE_TIME")
        base=gui["Bound"](runner,active_cut,clock,sleep)
        def launch():
            owned=base.sh("am","start","-W","-a","android.intent.action.MAIN","-c",
                         "android.intent.category.LAUNCHER","-f","0x10200000","-n",runner["HOME"],timeout=22)
            need("Status: ok" in owned.splitlines(),"COLD_START")
            return base.sh("pidof",PKG,timeout=3)
        active=gui["Bound"]({**runner,"start":launch},active_cut,clock,sleep)
        emitted=[]
        def record(value):
            need(len(emitted)<len(facts)-1 and value==facts[len(emitted)] and clock()<active_cut,"FACT_ORDER")
            emitted.append(value);emit(value)
        def identify():
            return m["stock"]["same_install"](active.sh,expected)
        with serve(soundless_video,poster,clock=clock) as ledger:
            def execute():
                d=gui["driver"](m["storage"],m["media"],active,wait_for_clean,ledger.nonce)
                d.pid=pid
                return journey(ledger,actor(d,m,ledger,identify,clock=clock,sleep=sleep,cut=active_cut),
                                    record,cut=active_cut,clock=clock)
            end=m["reverse"]["use_reverse"](wait_for_clean.view(),int(ledger.origin.rsplit(":",1)[-1]),execute)
        need(end==facts[-1] and tuple(emitted)==facts[:-1]
             and wait_for_clean.adb("reverse","--list",timeout=4)==""
             and m["stock"]["same_install"](wait_for_clean.sh,expected),"END_PROOF")
        return end # only outer package-finally cleanup may publish complete
    except (ValueError,OSError,runner.get("Stop",RuntimeError)) as err:
        value=str(err)
        if re.fullmatch(r"(?:DEPOT_TV|L04_IMPORT|STORAGE|V02_LOCAL|L04)_[A-Z0-9_]{3,75}",value):
            raise ValueError(value) from None
        raise ValueError("DEPOT_TV_SCOPE_STOCK_ACTOR_UNWITNESSED") from None
