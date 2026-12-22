"""Local-only stitch of stock Settings navigation, sealed catalogue and two card shapes."""
from pathlib import Path
from runpy import run_path
import hashlib,math,re,time

HERE=Path(__file__).resolve().parent
S=run_path(str(HERE/"layout-snapshot.py"))
C=run_path(str(HERE/"catalogue.py"))
F=run_path(str(HERE/"card-layout-facts.py"))
CASE="A06_TWO_SAME_CARDS_ACTUAL_SIZE"
PHASES=("A06_TWO_CARDS_LARGE_STOCK",
        "A06_TWO_CARDS_EXTRA_WARM",
        "A06_TWO_CARDS_EXTRA_NEW_PROCESS",
        "A06_TWO_CARDS_RESTORED_NEW_PROCESS")
PINS={"a06-settings/settings-persistence.py":"382b21049d3eb8faf15e18a9e6de3b991be06bb0a628d485ab77c939f91c1e9c",
      "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
      "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8"}
def need(ok,code):
    if not ok:raise ValueError("A06_LAYOUT_"+code)
def modules(root):
    out={}
    for name,pin in PINS.items():
        f=root/name
        need(f.is_file() and not f.is_symlink() and f.stat().st_size<=60000,"REFERENCE")
        data=f.read_bytes()
        digest=(hashlib.sha256(data).hexdigest() if len(pin)==64 else
                hashlib.sha1(b"blob "+str(len(data)).encode()+bytes(1)+data).hexdigest())
        need(digest==pin,"REFERENCE")
        if name!="tv-ci-vod.py":out[name]=run_path(str(f))
    return out

def run(root,tv,origin,ledger,seed,identity,*,deadline,emit=lambda _:None,clock=time.monotonic,sleep=time.sleep):
    """Requires separately attested stock install, isolated reverse route and fresh data.
    seed is the normal D-pad new-source journey (already credential-free);
    identity reattests the same admitted stock APK. This function performs
    no real Android unless the future approved runner supplies its backend.
    Only the caller can publish the four phases after cleanup.
    """
    needs=(type(deadline) is float and math.isfinite(deadline) and 815<=deadline-clock()<=1120
           and type(origin) is str and re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})",origin)
           and 1024<=int(origin.rsplit(":",1)[1])<=65535 and callable(seed) and callable(identity) and callable(emit))
    need(needs,"JOURNEY_NOT_RUN")
    ref=modules(root);prefs=ref["a06-settings/settings-persistence.py"];storage=ref["tv-ci-source-storage.py"]
    need(prefs["CARD_SIZE_HOME_TITLE"]==S["SOURCE"]==C["TITLE"] and tv.get("PKG")==S["PKG"]
         and callable(getattr(ledger,"read",None)) and callable(getattr(ledger,"arm",None)) and identity() is True,
         "OWNED_IDENTITY")
    cut=deadline-60.
    d=prefs["settings_reader"](storage,tv,cut,source=C["TITLE"])
    d.pid=d.sh("pidof",S["PKG"],timeout=3)
    need(S["owner"](d) is not None,"INITIAL_HOME")
    initial_pid=d.pid
    def budget(seconds):need(clock()+seconds<cut,"ACTIVE_DEADLINE")
    ledger.arm(0,clock())
    need(seed(origin+C["CONFIG"],C["TITLE"],initial_pid,cut) is True and d.pid==initial_pid
         and identity() is True and S["owner"](d) is not None,"NORMAL_SEED_UNWITNESSED")
    sample=S["reader"](d,ledger.read,facts=F,clock=clock)
    def observe(i):
        budget(35.)
        ingress=S["owner"](d)
        need(ingress is not None,"HOME_BEFORE_CARD_READ")
        def fetched():
            need(S["owner"](d)==ingress and clock()<cut,"HOME_WHILE_CATALOGUE_CHANGED")
            return ledger.read(d.pid,clock())
        d.wait(fetched,"A06_LAYOUT_FRESH_CATALOGUE",12)
        a=sample(i,min(cut,clock()+17.));sleep(.25)
        b=sample(i,min(cut,clock()+17.))
        need(F["stable"](a,b),"OWNED_STABILITY")
        return a,b
    epochs=[observe(2)];emit(PHASES[0])
    budget(165.)
    d.settings();a=prefs["stable"](d,(False,2))
    ledger.arm(1,clock())
    b=prefs["change"](d,a,"size")
    need(b.values==(False,3),"UNEXPECTED_VALUE")
    prefs["home"](d,b);epochs.append(observe(3));emit(PHASES[1])

    # No epoch is armed during a prior process's Back or force-stop. Check
    # old PID absence inside exact stock prefs.cold, just before launcher.
    original_launch=d.launch
    want=None
    def launch():
        need(type(want) is int and want in (2,3),"LAUNCH_WITHOUT_PHASE")
        old_pid=d.pid
        gone=d.sh("pidof",S["PKG"],timeout=3,check=False)
        need(gone.returncode==1 and not gone.stdout.strip(),"OLD_PID_NOT_GONE")
        ledger.arm(want,clock())
        new_pid=original_launch()
        need(new_pid!=old_pid and identity() is True,"NEW_PID_NOT_VERIFIED")
        return new_pid
    d.launch=launch
    d.settings();a=prefs["stable"](d,(False,3));want=2
    budget(145.);prefs["cold"](d,a)
    b=prefs["stable"](d,(False,3));prefs["home"](d,b);epochs.append(observe(3));emit(PHASES[2])

    d.settings();a=prefs["stable"](d,(False,3));want=3
    for index in (0,1,2):
        budget(135. if index==0 else 40.)
        a=prefs["change"](d,a,"size")
        need(a.values==(False,index),"UNEXPECTED_CYCLE")
    prefs["cold"](d,a)
    b=prefs["stable"](d,(False,2));prefs["home"](d,b);epochs.append(observe(2))
    budget(.01)
    end_home=S["owner"](d)
    need(end_home is not None and F["journey"](tuple(epochs))=="A06_TWO_CARD_GEOMETRIES_UPDATED_RETAINED_AND_RESTORED"
         and end_home[1]==epochs[-1][0].pid and identity() is True,"FINAL_OWNER_OR_SIZE")
    return PHASES
