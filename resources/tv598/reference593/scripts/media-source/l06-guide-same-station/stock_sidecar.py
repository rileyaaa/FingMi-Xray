"""Existing guide-late stock APK/helper only; same-profile public UI control."""
from pathlib import Path
import math, re, runpy, secrets, socket, time
from contextlib import contextmanager

D=Path(__file__).resolve().parent
PACKAGE="com.fongmi.android.tv"
ABI="arm64-v8a"
PIN=re.compile(r"[0-9a-f]{64}")
ROOT_FILES=(
    "tv-ci-local-sources.py","tv-ci-source-storage.py","tv-ci-vod.py",
    "tv-ci-live-import.py","tv-ci-media-proof.py","l06-guide/late-live-focus.py",
    "l06-guide/guide-acceptance.py","v06-profile/session-release.py",
)
HOST_CASE="L06_GUIDE_SAME_STATION"

def same_normal_helper(packet, shape):
    if type(packet) is bool:return packet is True
    return type(packet) is shape and packet.verified is True and packet.reason=="VERIFIED"

def safe_label(exc):
    atom=str(exc)
    return atom if re.fullmatch(r"(?:L06_SAME_CHANNEL|L04_IMPORT|L04_LINE|GUIDE_LATE|MEDIA_HELPER)_[A-Z0-9_]{3,59}",atom) else "L06_SAME_CHANNEL_STOCK_ADAPTER_REFUSED"

@contextmanager
def own_reverse(adb,mapping):
    if not re.fullmatch(r"tcp:[1-9][0-9]{3,4}",mapping) or adb("reverse","--list",timeout=4).strip():
        raise ValueError("L06_SAME_CHANNEL_REVERSE_NOT_CLEAN")
    def cleanup():
        rows=adb("reverse","--list",timeout=4).splitlines()
        if not rows:return True
        # Never remove an unidentified or additional reverse. The existing
        # line_gateway also requires its own ACK for the same mapping.
        bits=rows[0].split() if len(rows)==1 else []
        if len(bits)!=3 or bits[1:]!=[mapping,mapping] or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,70}",bits[0]):
            return False
        adb("reverse","--remove",mapping,timeout=5)
        return not adb("reverse","--list",timeout=4).strip()
    try:
        adb("reverse","--no-rebind",mapping,mapping,timeout=4)
        yield cleanup
    finally:
        if not cleanup():raise ValueError("L06_SAME_CHANNEL_REVERSE_CLEANUP_UNWITNESSED")

def bind_normal_import(ui,storage,media_proof,lower,clean,nonce,pid):
    """Give the existing import adapter only this job's verified current Home owner."""
    if type(pid) is not str or not re.fullmatch(r"[1-9][0-9]{0,8}",pid):
        raise ValueError("L06_SAME_CHANNEL_NORMAL_PID_SCOPE")
    d=ui["driver"](storage,media_proof,lower,clean,nonce)
    if d.pid!="":
        raise ValueError("L06_SAME_CHANNEL_NORMAL_DRIVER_PREBOUND")
    d.pid=pid
    owner=d.owns(PACKAGE,"HomeActivity")
    if owner is None or d.owns(PACKAGE,"HomeActivity")!=owner:
        raise ValueError("L06_SAME_CHANNEL_NORMAL_HOME_OWNER")
    return d

def run(media,runner,root,apk,expected,who,deadline,*,clock=time.monotonic,sleep=time.sleep,
        load=runpy.run_path,if_names=socket.if_nameindex):
    """Stock case runs only within the existing disposable guide-late batch.
    The caller records signed installation before calling and owns final uninstall.
    """
    if (type(expected) is not str or not PIN.fullmatch(expected) or type(deadline) is not float
        or not math.isfinite(deadline) or not 400.<=deadline-clock()<=1120.
        or not isinstance(apk,Path) or apk.is_symlink()
        or apk.name!="arm64-v8a.apk" or who.get("attempt")!="1" or who.get("job")!="android-test"
        or {name for _,name in if_names()}!={"lo"}):
        return "L06_SAME_CHANNEL_STOCK_NOT_RUN"
    stock,storage,vod,ui,media_proof,focus,guide,session=(load(str(root/f)) for f in ROOT_FILES)
    entry=load(str(D/"normal_entry.py"))
    ev=load(str(D/"same_channel_proof.py"))
    actor=load(str(D/"owned_navigation.py"))
    release=load(str(D/"owned_release.py"))
    ranged=load(str(D/"owned_range.py"))
    led=load(str(D/"loopback_ledger.py"))
    path=load(str(D/"same_channel_journey.py"))
    exact_range=ranged["old"](root/"l06-guide/guide-journey-evidence.py")
    try:
        if not stock["clean_handoff"](runner,media["PACKAGE"],min(deadline-80.,clock()+23.),clock):
            return "L06_SAME_CHANNEL_HANDOFF_INCOMPLETE"
        if not stock["fresh"](runner,expected,min(deadline-90.,clock()+85.),storage,clock,sleep):
            return "L06_SAME_CHANNEL_STOCK_FRESH_UNWITNESSED"
        clip=(guide["authored_clip"](root),guide["compact_second_clip"](root))
        gateway_cut=min(deadline-80.,clock()+242.)
        active=gateway_cut-12.
        cleanup_cut=deadline-43.
        with stock["line_gateway"](runner,media["PACKAGE"],apk.parent/"media-helper.apk",
                                  lambda:gateway_cut,cleanup_cut,clock) as timed:
            if timed["shell"]("getprop","ro.build.version.sdk",timeout=4)!="30" or timed["shell"]("getprop","ro.kernel.qemu",timeout=4)!="1":
                return "L06_SAME_CHANNEL_STOCK_API_UNWITNESSED"
            pid=timed["shell"]("pidof",PACKAGE,timeout=4)
            stamp=timed["shell"]("date","+%s",timeout=4)
            zone=timed["shell"]("date","+%z",timeout=4)
            if (not re.fullmatch(r"[1-9][0-9]{0,9}",pid) or not re.fullmatch(r"[0-9]{10}",stamp)
                or not re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",zone)):
                return "L06_SAME_CHANNEL_STOCK_TIME_UNWITNESSED"
            off=(60*int(zone[1:3])+int(zone[3:5]))*(-1 if zone[0]=="-" else 1)
            nonce=secrets.token_hex(8)
            day=led["programme_day"](int(stamp),off)
            ledger=led["Ledger"](nonce,clip,day,evidence=ev,engine=exact_range,deadline=active,clock=clock)
            lower=ui["Bound"](timed,active,clock,sleep)
            clean=ui["Bound"](timed,gateway_cut,clock,sleep)
            setup=bind_normal_import(ui,storage,media_proof,lower,clean,nonce,pid)
            with media["helper"](timed,apk.parent,who) as controls:
                if not callable(controls):return "L06_SAME_CHANNEL_EXISTING_HELPER_UNWITNESSED"
                with led["only_loopback"](ledger) as (origin,port):
                    mapping=f"tcp:{port}"
                    with own_reverse(timed["adb"],mapping) as cleanup:
                        bound=[]
                        def owner():
                            return focus["live"](timed)[0]
                        def strike(key):
                            vod["dpad_key"](timed,key,"L06_SAME_CHANNEL_NORMAL_KEY_REFUSED")
                        def read(name,*,timeout):
                            if name not in ("Fixture0","Fixture1"):return None
                            raw=timed["shell"]("dumpsys","media_session",timeout=timeout)
                            if type(raw) is not str or not 0<len(raw)<=700000 or not raw.startswith("MEDIA SESSION SERVICE (dumpsys media_session)\n"):
                                return None
                            return media_proof["_parse_scoped"](raw,name)
                        def enter():
                            token=entry["enter"](setup=ui,driver=setup,stock_same=lambda:stock["same_install"](timed["shell"],expected),
                                 route=origin+ledger.m3u,confirm_catalogue=ledger.m3u_ready,
                                 media_clock_fence=lambda q:q<active and not ledger.ranges(),live_owner=owner,
                                 prior_pid=int(pid),deadline=active,clock=clock)
                            bound.append(token)
                            return True
                        def owned_actor():
                            if len(bound)!=1 or owner()!=bound[0]:return None
                            return actor["Actor"](owner,read,
                                lambda mode,timeout:same_normal_helper(controls(mode,timeout=timeout),media["ControlEvidence"]),
                                strike,bound[0],clock=clock,cut=active,evidence=ev)
                        def released(pid,cut):
                            return release["read_pair"](shell=timed["shell"],
                                home=lambda:vod["current_window"](timed,"HomeActivity"),gone=session["complete_stack_absent"],
                                pid=pid,cut=cut,clock=clock,sleep=sleep,evidence=ev)
                        result=path["execute"](actor_for=owned_actor,cut=active,ledger=ledger,evidence=ev,engine=exact_range,
                            coverage=ranged["aggregate"],clips=tuple((p,len(b)) for p,b in zip(ledger.media,clip,strict=True)),
                            enter=enter,released=released,cleanup=cleanup,clock=clock,sleep=sleep)
        if not stock["clean_handoff"](runner,media["PACKAGE"],cleanup_cut,clock):
            return "L06_SAME_CHANNEL_OUTER_CLEAN_UNWITNESSED"
        return result
    except (OSError,ValueError,runner["Stop"]) as err:
        return safe_label(err)
