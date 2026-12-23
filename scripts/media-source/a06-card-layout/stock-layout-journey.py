"""Local-only stitch of stock Settings navigation, sealed catalogue and two card shapes."""
from pathlib import Path
from runpy import run_path
import hashlib,math,re,time

HERE=Path(__file__).resolve().parent
S=run_path(str(HERE/"layout-snapshot.py"))
C=run_path(str(HERE/"catalogue.py"))
F=run_path(str(HERE/"card-layout-facts.py"))
R=run_path(str(HERE/"ordinary-reveal-stock.py"))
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

def complete_geometry(epochs):
    need(type(epochs) is tuple and len(epochs)==4,"FINAL_SAMPLE_COUNT")
    if all(type(q) is tuple for q in epochs):
        return F["journey"](epochs)=="A06_TWO_CARD_GEOMETRIES_UPDATED_RETAINED_AND_RESTORED"
    readings=[]
    for i,q in enumerate(epochs):
        index=(2,3,3,2)[i]
        if type(q) is tuple:
            need(len(q)==2 and F["stable"](*q) and q[0].index==q[1].index==index and
                 q[0].source==q[1].source=="ATLAS_CARD_LAYOUT","FINAL_FULL_FRAME")
            a,b=q
            dims=tuple((v[2]-v[0],v[3]-v[1]) for _card,v in a.proof)
            readings.append((a.pid,a.window,(a.screen,a.density),a.time,b.time,dims))
        else:
            need(i in (1,2) and type(q) is R["P"]["RevealEvidence"] and
                 type(q.source_receipt) is tuple and q.source_receipt[0]==i,"FINAL_REVEAL_EPOCH")
            dims=R["P"]["witness"](q)
            window,pid=q.owner
            readings.append((pid,window,q.viewport,q.armed_at,q.returned_at,dims))
    a,b,c,d=readings
    need(a[:2]==b[:2] and len({a[0],c[0],d[0]})==3 and len({a[1],c[1],d[1]})==3
         and all(readings[j][4]<readings[j+1][3] for j in range(3))
         and len({x[2] for x in readings})==1,"FINAL_REVEAL_TRANSITION")
    need(a[-1]==d[-1] and b[-1]==c[-1] and all(
        hi[0]-lo[0]>=23 and hi[1]-lo[1]>=22 for lo,hi in zip(a[-1],b[-1])),
         "FINAL_REVEAL_SCALE")
    return True

def settle_large_pair(facts,a,b,read,check,limit,*,clock=time.monotonic,sleep=time.sleep):
    """Up to one passive, equally strict reread of recognized timing/scroll settling."""
    if facts["stable"](a,b):
        return a,b
    Sample=facts["Sample"]
    need(type(a) is Sample and type(b) is Sample,"PAIR_WITNESS_TYPE")
    key=lambda f:(f.pid,f.window,f.screen,f.density,f.source,f.index)
    need(key(a)==key(b) and a.index==2,"PAIR_OWNER_CHANGED")
    gap=b.time-a.time
    need(.18<=gap<=12.5,"PAIR_TIME_UNRELATED")
    def one_shift(old,new):
        if len(old)!=2 or len(new)!=2:return False
        all_offsets=set()
        for item_before,item_after in zip(old,new):
            if len(item_before)!=2 or len(item_after)!=2:return False
            for r,s in zip(item_before,item_after):
                if len(r)!=4 or len(s)!=4:return False
                dx,dy,dx2,dy2=(q-u for u,q in zip(r,s))
                if dx!=0 or dx2!=0 or dy!=dy2 or not 0<abs(dy)<=32:return False
                all_offsets.add(dy)
        return len(all_offsets)==1
    delay=a.proof==b.proof and gap>3.4
    need(delay or one_shift(a.proof,b.proof),"PAIR_GEOMETRY_DIFFERENT")
    need(clock()+3.65<limit and check() is True,"PAIR_RECHECK_NOT_ADMITTED")
    sleep(.25)
    c=read()
    need(clock()<limit and check() is True and facts["stable"](b,c),"PAIR_RECHECK_UNWITNESSED")
    print("A06_TWO_CARD_SETTLED_PAIR", "TIMING" if delay else "VERTICAL_SETTLING",flush=True)
    return b,c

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
    def observe(i,*,extra_epoch=None):
        budget(35.)
        ingress=S["owner"](d)
        need(ingress is not None,"HOME_BEFORE_CARD_READ")
        def fetched():
            need(S["owner"](d)==ingress and clock()<cut,"HOME_WHILE_CATALOGUE_CHANGED")
            return ledger.read(d.pid,clock())
        current=d.wait(fetched,"A06_LAYOUT_FRESH_CATALOGUE",12)
        if extra_epoch is None:
            measure=min(cut,clock()+34.25)
            def held():
                return S["owner"](d)==ingress and clock()<measure and ledger.read(d.pid,clock())==current
            def read_plain():
                need(held(),"PAIR_OWNED_HOME_CHANGED")
                return sample(i,min(measure,clock()+17.))
            a=read_plain();sleep(.25)
            b=read_plain()
            return settle_large_pair(F,a,b,read_plain,held,measure,clock=clock,sleep=sleep)
        need(i==3 and extra_epoch in (1,2) and current[0]==extra_epoch,"EXTRA_CARD_EPOCH")
        measure=min(cut,clock()+34.25)
        def read(*,first=False):
            need(S["owner"](d)==ingress and clock()<measure,"HOME_CARD_MEASUREMENT_SCOPE")
            return sample(i,min(measure,clock()+17.),allow_loading=first,visible_clip=R["clip_finding"] if first else None)
        a=read(first=True)
        before=None
        if type(a) is F["Loading"]:
            before=a
            sleep(.25)
            a=read(first=True)
            need(type(a) in (F["Sample"],R["ClipFinding"]),"EXTRA_PRESENTATION_NOT_PUBLISHED")
        if type(a) is R["ClipFinding"]:
            # Separate original green-path measurement from a real owned
            # viewport constraint. One validated ordinary Down/adjacent/Up
            # only; never if the first surface is simply unrecognized.
            need(a.frame.source_receipt==current and a.frame.owner==(ingress[0][0],ingress[1]) and
                 (before is None or (before.pid,before.window,(before.screen,before.density))==
                   (a.frame.owner[1],a.frame.owner[0],a.frame.viewport)),"EXTRA_REVEAL_OWNER")
            budget(66.)
            proved=R["run"](d,ledger.read,identity,deadline=min(cut,clock()+75.),finding=a,clock=clock)
            need(proved.source_receipt==current and S["owner"](d)==ingress and
                 identity() is True and clock()<cut,"EXTRA_REVEAL_RETURN_UNWITNESSED")
            print("A06_EXTRA_CARD_REVEAL_OBSERVED",("WARM" if extra_epoch==1 else "COLD"),flush=True)
            return proved
        if before is not None:
            shape=lambda f:(f.pid,f.window,f.screen,f.density,f.source,f.index)
            need(shape(before)==shape(a) and a.time>before.time,"EXTRA_PRESENTATION_OWNER_CHANGED")
        sleep(.25)
        b=read()
        need(F["stable"](a,b),"OWNED_STABILITY")
        return a,b
    epochs=[observe(2)];emit(PHASES[0])
    budget(165.)
    d.settings();a=prefs["stable"](d,(False,2))
    ledger.arm(1,clock())
    b=prefs["change"](d,a,"size")
    need(b.values==(False,3),"UNEXPECTED_VALUE")
    prefs["home"](d,b);epochs.append(observe(3,extra_epoch=1));emit(PHASES[1])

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
    b=prefs["stable"](d,(False,3));prefs["home"](d,b);epochs.append(observe(3,extra_epoch=2));emit(PHASES[2])

    d.settings();a=prefs["stable"](d,(False,3));want=3
    for index in (0,1,2):
        budget(135. if index==0 else 40.)
        a=prefs["change"](d,a,"size")
        need(a.values==(False,index),"UNEXPECTED_CYCLE")
    prefs["cold"](d,a)
    b=prefs["stable"](d,(False,2));prefs["home"](d,b);epochs.append(observe(2))
    budget(.01)
    end_home=S["owner"](d)
    need(end_home is not None and complete_geometry(tuple(epochs))
         and end_home[1]==epochs[-1][0].pid and identity() is True,"FINAL_OWNER_OR_SIZE")
    return PHASES
