"""Unwired bridge to the already-admitted TV stock+WholeProof A07 shelf."""
import re
from contextlib import nullcontext
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import secrets

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
D=run_path(str(HERE/"direct-entry.py"))
W=run_path(str(HERE/"direct-watch.py"))
X=run_path(str(HERE/"compact-clock.py"))
APP=D["APP"]; F=D["F"]; J=D["J"]
PROFILE="A07_OWNED_STOCK_DIRECT_FILE"
FIRST="A07_DIRECT_VIDEO_OWNER"
FACTS=(FIRST,W["FACT"],W["EXIT"])
COMPACT=(X["FACT"],X["EXIT"])
GRANTED=("A07_PICKER_GRANT_CANCEL_UNCHANGED","A07_GRANTED_DIRECT_VIDEO_OWNER",
         "A07_GRANTED_DIRECT_FRAMES_ADVANCED","A07_GRANTED_DIRECT_RELEASED")
def need(b,c):D["need"](b,c)

def exercise(tv,media,report,apk,pin,phase,active_cut,file_cut,enter_cleanup,clock,sleep,*,reserved_test=None,picker_grant=False,compact=False):
    """Caller must first attest run, branch, ABI, stock bytes, entry and existing helper.
       Terminal evidence is *returned*, not emitted; the existing caller must check
       helper removal, stock uninstall and active deadline before publishing it."""
    need(type(picker_grant) is bool and type(compact) is bool and not (picker_grant and compact),"PICKER_MODE_SCOPE")
    facts=COMPACT if compact else GRANTED if picker_grant else FACTS
    def load(path):return run_path(str(BASE/path))
    if reserved_test is not None:
        # Only offline host fixture may supply a test bundle. Runtime must
        # leave this unset, consuming the already-imported exact sibling files.
        need(type(reserved_test) is tuple and len(reserved_test)==6,"BRIDGE_FIXTURE")
        fixture_runner,stock,storage,proof,session,service=reserved_test
    else:
        fixture_runner=load("tv-ci-live-import.py")
        stock=load("tv-ci-local-sources.py")
        storage=load("tv-ci-source-storage.py")
        proof=load("tv-ci-media-proof.py")
        session=load("v06-profile/session-release.py")
        service=load("l05-channel/release.py")
    need(type(pin) is str and re.fullmatch("[a-f0-9]{64}",pin) is not None and
         type(active_cut) is float and type(file_cut) is float and
         170<=active_cut-clock()<=960 and active_cut+35<=file_cut and callable(phase),"BRIDGE_SCOPE")
    active=fixture_runner["Bound"](tv,active_cut,clock,sleep)
    cleanup=fixture_runner["Bound"](tv,file_cut,clock,sleep)
    nonce=secrets.token_hex(8)
    d=fixture_runner["driver"](storage,{},active,cleanup,nonce,existing_edit=True)
    d.pid=pid=active.sh("pidof",APP,timeout=4)
    need(type(pid) is str and J["PID"].fullmatch(pid) is not None,"BRIDGE_PID")

    def checked():return stock["same_install"](active.sh,pin) is True
    def released():
        return (session["complete_stack_absent"](active.sh("dumpsys","media_session",timeout=5),0) and
            service["service_status"](active.sh("dumpsys","activity","services",J["SERVICE"],timeout=5))=="RELEASED")
    seen=[]
    def mark(fact):
        need(len(seen)<len(facts)-1 and fact==facts[len(seen)] and clock()<active_cut,"BRIDGE_PHASE_ORDER")
        phase(fact)
        seen.append(fact)
    def revoke():
        if not d.grant_possible:return True
        enter_cleanup()
        r=fixture_runner["driver"](storage,{},cleanup,cleanup,nonce+"-rev",existing_edit=True)
        r.pid=pid
        return r.revoke() is True

    terminal=None
    with TemporaryDirectory(prefix="atlas-direct-local-view-",dir=apk.parent) as owned_host:
        source=Path(owned_host)/F["LEAVES"][-1]
        source.write_bytes(F["pinned_bytes"]())
        helper_context=nullcontext(None) if compact else media["helper"](tv,apk.parent,report.who)
        with helper_context as controls:
            need(controls is None if compact else callable(controls),"BRIDGE_HELPER")
            with J["shelf"](active,cleanup,nonce,source,F["PIN"],enter_cleanup) as location:
                if compact:
                    def normal_compact():
                        picker=run_path(str(HERE/"picker-grant.py"))
                        prior=picker["seed"](d,storage,active,checked,released,clock,active_cut)
                        entry=picker["enter"](d,active,nonce,location,prior,checked,released,clock,active_cut)
                        need(X["observation"](d,active,proof,location,entry,checked,
                             clock=clock,cut=active_cut,emit=mark) is True,"COMPACT_NO_POSITION")
                        return X["ordinary_exit"](d,active,released,entry,checked,clock=clock,cut=active_cut)
                    terminal=X["scoped_outcome"](normal_compact,revoke,
                          note=lambda code:print("A07_DIRECT_COMPACT_OBSERVATION",code,flush=True),
                          stop_type=tv.get("Stop",ValueError))
                else:
                    try:
                        if picker_grant:
                            picker=run_path(str(HERE/"picker-grant.py"))
                            granted=picker["seed"](d,storage,active,checked,released,clock,active_cut)
                            mark(GRANTED[0])
                            entry=picker["enter"](d,active,nonce,location,granted,checked,released,clock,active_cut)
                            mark(GRANTED[1])
                            def optic(name):
                                need(name==W["FACT"],"PICKER_WRONG_OPTICAL_PHASE")
                                mark(GRANTED[2])
                        else:
                            entry=D["enter"](d,active,nonce,location,checked_package=checked,
                                no_player=released,clock=clock,cut=active_cut)
                            mark(FIRST)
                            optic=mark
                        terminal=W["watch"](d,active,proof,controls,released,location,entry,checked,
                            clock=clock,cut=active_cut,emit=optic)
                    finally:
                        need(revoke() is True,"BRIDGE_REVOCATION")
            need(clock()<file_cut,"BRIDGE_FILE_CLEANUP")
    need(terminal==(COMPACT[-1] if compact else FACTS[2]) and tuple(seen)==facts[:-1] and d.grant_possible and clock()<file_cut,"BRIDGE_TERMINAL")
    return facts[-1]
