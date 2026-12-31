"""One private Android 11 TV rehearsal: external chooser returns and search ownership."""
from contextlib import contextmanager
from pathlib import Path
import re
import runpy
import time

HERE=Path(__file__).resolve().parent
CASES=("P10_EXTERNAL","V09_SEARCH_DETAIL")
TAIL_CASES=("P10_EXTERNAL","V09_SEARCH_TAIL")
RECENT_CASES=("P10_EXTERNAL","V09_SEARCH_RECENT")
P10_ONLY_CASES=("P10_EXTERNAL",)
V09_FLOOR=380
V09_FRESH_HANDOFF=85 # P10 result already saved; V09 prior-state read and bounded new HOME.
P10_POST_EVIDENCE=105 # Normal read-only crash/ANR, cleanup, and final existing checkpoint.
P10_HELPER_SETUP=100
P10_MIN_ACTIVE=205
P10_V09_RESERVE=V09_FLOOR+V09_FRESH_HANDOFF+P10_POST_EVIDENCE
MIN_COMBINED=P10_V09_RESERVE+P10_HELPER_SETUP+P10_MIN_ACTIVE
MIN_P10_ONLY=P10_POST_EVIDENCE+P10_HELPER_SETUP+P10_MIN_ACTIVE
PRE_CASE_RESERVE=70
PKG="com.fongmi.android.tv"
COMPANION="org.fingmi593.p10atlas"
OWN_XML=re.compile(r"rm -f /data/local/tmp/p10-fixture-view-[0-9]+[.]xml")
PORT=re.compile(r"tcp:[1-9][0-9]{3,4}")

def load(name):
    return runpy.run_path(str(HERE/name))

def admit_before_reset(case,deadline,*,p10_only=False):
    if p10_only:
        return case==P10_ONLY_CASES[0] and deadline-time.monotonic()>=MIN_P10_ONLY+PRE_CASE_RESERVE
    need=MIN_COMBINED if case==CASES[0] else V09_FLOOR+6 if case in (CASES[1],TAIL_CASES[1],RECENT_CASES[1]) else float("inf")
    return deadline-time.monotonic()>=need+PRE_CASE_RESERVE

def fresh_home(runner,deadline):
    # Fresh disposable stock data per case, with a whole handoff bound.
    # Same normal launcher intent and content-owner validation as start().
    cut=min(deadline,time.monotonic()+45)
    def sh(*parts,timeout,check=True):
        left=cut-time.monotonic()
        if left<.20:raise runner["Stop"]("TV_EXTERNAL_SEARCH_FRESH_HOME_TIMEOUT")
        return runner["shell"](*parts,timeout=min(timeout,left-.10),check=check)
    # A failed preceding scenario may leave its test companion or reverse map.
    # Check before resetting stock, never clean an unproven owner or run V09 in it.
    for helper in (COMPANION,"org.fingmi593.wholeproof"):
        installed=sh("pm","path",helper,timeout=3,check=False)
        if installed.returncode not in (0,1) or installed.stdout.strip():
            raise runner["Stop"]("TV_EXTERNAL_SEARCH_PREVIOUS_FIXTURE_PRESENT")
    left=cut-time.monotonic()
    if left<.20:raise runner["Stop"]("TV_EXTERNAL_SEARCH_FRESH_HOME_TIMEOUT")
    if runner["adb"]("reverse","--list",timeout=min(4,left-.10)):
        raise runner["Stop"]("TV_EXTERNAL_SEARCH_PREVIOUS_FIXTURE_PRESENT")
    if sh("pm","clear",PKG,timeout=15)!="Success":
        raise runner["Stop"]("TV_EXTERNAL_SEARCH_FIXTURE_RESET_FAILED")
    start=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
             "-f","0x10200000","-n",runner["HOME"],timeout=18)
    if "Status: ok" not in start:raise runner["Stop"]("TV_EXTERNAL_SEARCH_FRESH_HOME_START")
    while True:
        tree=sh("dumpsys","window",timeout=3)
        if any("mCurrentFocus=" in line and PKG+"/" in line and ".activity.HomeActivity" in line
               for line in tree.splitlines()):break
        time.sleep(.24)
    activities=sh("dumpsys","activity","activities",timeout=3)
    pid=sh("pidof",PKG,timeout=3)
    if not any("ResumedActivity" in line and PKG+"/" in line and "HomeActivity" in line
               for line in activities.splitlines()) or not pid.isdecimal():
        raise runner["Stop"]("TV_EXTERNAL_SEARCH_FRESH_HOME_OWNER")

@contextmanager
def bounded_device(runner,cut,cleanup):
    # The original shell/driver helpers share this ADB gateway. Limit even
    # indirect UI commands, but keep only the exact companion/reverse/tmp
    # cleanup that this try already owns available for a short grace.
    original=runner["adb"]; g=original.__globals__; ports=set()
    if g.get("adb") is not original:
        raise ValueError("P10_ADB_GATEWAY_SCOPE")
    def adb(*a,timeout=20,check=True):
        teardown=(a==("uninstall",COMPANION) or a==("reverse","--list") or
                  a[:2]==("reverse","--remove") and len(a)==3 and a[2] in ports or
                  len(a)==2 and a[0]=="shell" and
                  (a[1]=="pm path "+COMPANION or OWN_XML.fullmatch(a[1]) is not None))
        left=(cleanup if teardown else cut)-time.monotonic()
        if left<.20:raise runner["Stop"]("P10_DEADLINE")
        result=original(*a,timeout=min(timeout,left-.1),check=check)
        added=(a[:2]==("reverse","--no-rebind") and len(a)==4 and a[2]==a[3]
               and PORT.fullmatch(a[2]) and check)
        if added:ports.add(a[2])
        if not teardown and time.monotonic()>=cut:
            # A checked reverse can commit at the cutoff, before the
            # caller's fixture context has entered its own finally.
            # Undo only the exact mapping just acknowledged by this call.
            if added:
                left=cleanup-time.monotonic()
                if left<.20:raise runner["Stop"]("P10_REVERSE_CUTOFF_CLEANUP_FAILED")
                try:
                    original("reverse","--remove",a[2],timeout=min(3,left-.1),check=True)
                except (runner["Stop"],OSError):
                    raise runner["Stop"]("P10_REVERSE_CUTOFF_CLEANUP_FAILED") from None
                ports.discard(a[2])
            raise runner["Stop"]("P10_DEADLINE")
        return result
    g["adb"]=adb
    try:
        yield {**runner,"adb":adb}
    finally:
        g["adb"]=original

def plan(ci,media,runner,report,apk,abi,expected,deadline,record,*,tail=False,recent=False,p10_only=False,p10_returns=False):
    if not all(type(v) is bool for v in (tail,recent,p10_only,p10_returns)) or sum((tail,recent,p10_only,p10_returns))>1:
        raise ValueError("TV_EXTERNAL_SEARCH_SCOPE")
    solo=p10_only or p10_returns
    cases=P10_ONLY_CASES if solo else RECENT_CASES if recent else TAIL_CASES if tail else CASES
    profile=ci["P10_RETURNS_VERSION"] if p10_returns else ci["P10_ONLY_VERSION"] if p10_only else ci["EXTERNAL_RECENT_VERSION"] if recent else ci["EXTERNAL_SEARCH_TAIL_VERSION"] if tail else ci["EXTERNAL_SEARCH_VERSION"]
    steps=ci["SCOPED_STEPS"][profile]
    apk=Path(apk)
    def attest(case):
        body=report.load()
        row=body["tests"].get(abi,{})
        if not (abi=="arm64-v8a" and report.who["attempt"]=="1"
                and body["identity"]==report.who and body["v"]==profile
                and body["phase"]=="ANDROID_READY" and row.get("install")=="VERIFIED"
                and row.get("apk_sha256")==expected and row.get("cases",{}).get(case)=="STARTED"
                and case not in row.get("proof",{})):
            raise ValueError("TV_EXTERNAL_SEARCH_APK_IDENTITY")

    def p10():
        if deadline-time.monotonic()<(MIN_P10_ONLY if solo else MIN_COMBINED):
            return False
        attest(CASES[0])
        stage=load("p10-external/staging.py")
        side,stock,pin=stage["verify"](ci,apk.parent/"p10-companion",apk.parent,report.who)
        if stock!=expected:raise ValueError("P10_STOCK_APK_IDENTITY")
        vod=load("tv-ci-vod.py")
        journey=load("p10-external/tv-ci-external-player.py")
        stamps=[]
        def mark(x):
            order=steps[cases[0]]
            if len(stamps)>=len(order) or x!=order[len(stamps)]:
                raise ValueError("P10_PROGRESS_CONTRACT")
            record(CASES[0],x);stamps.append(x)
        accepted=[]
        def final(result):
            marker="P10_OWNED_EXTERNAL_RESULTS_VERIFIED" if p10_returns else "P10_OWNED_CHOOSER_RETURN_VERIFIED"
            if accepted or result!={"case":CASES[0],"diagnostic":marker,
                                    "phases":list(steps[cases[0]])} or \
                    tuple(stamps)!=steps[cases[0]]:
                raise ValueError("P10_FINAL_CONTRACT")
            accepted.append(True)
        cut=deadline-(P10_POST_EVIDENCE if solo else P10_V09_RESERVE)
        # Never start playback if installing the existing UI reader ate the
        # reserved portion. The wrapper spans the actual sidecar calls.
        with media["helper"](runner,apk.parent,report.who) as proof:
            if not callable(proof) or cut-time.monotonic()<P10_MIN_ACTIVE:return False
            scope=journey["Scope"](stock,pin,abi,30,True,True,True,CASES[0])
            with bounded_device(runner,cut,cut+15) as timed:
                journey["run"](timed,vod,media["MEDIA"],proof,scope,side,final,
                                deadline=cut,progress=mark,**({"fast_picker":True,
                                                            **({"optical_progress":True} if solo else {}),
                                                            **({"recover_missing_focus":True,"returns_only":True} if p10_returns else {})}
                                                           if tail or recent or solo else {}))
        return accepted==[True]

    def v09():
        if deadline-time.monotonic()<V09_FLOOR+6:
            return False
        attest(cases[1])
        vod=load("tv-ci-vod.py")
        if recent:
            candidate=load("v09-local/recent-tail.py")
            def observe(label):
                if label not in ("V09_RECENT_C_SEEDED","V09_RECENT_C_WINDOW_ENTERED"):
                    raise ValueError("V09_RECENT_OBSERVATION_SCOPE")
                print(abi,cases[1],"OBSERVATION",label)
            return candidate["run"](runner,vod,("V09_RECENT_TAIL",abi,30,"1",True,True),
                  lambda phase:record(cases[1],phase),deadline=deadline-5,note=observe) is True
        ordinary=load("v09-local/normal.py")
        return ordinary["run_tail" if tail else "run"](runner,vod,
                    ("V09_TAIL" if tail else "V09",abi,30,"1",True,True),
                    lambda phase:record(cases[1],phase),deadline=deadline-5) is True

    return ((cases[0],p10),) if solo else ((cases[0],p10),(cases[1],v09))
