"""Seek-free pixel evidence for one locked synthetic subtitle timeline; no screenshot leaves the guest."""
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
PINS = runpy.run_path(str(HERE / "tv-ci-pinned-media.py"))
PROOF = runpy.run_path(str(HERE / "tv-ci-media-proof.py"))
TITLE = "AtlasMKVProof"  # Retain the same supported TV fullscreen helper path.
PATH = "/cue-visual.mkv"
PIN = [45465, "26ca93cb240381d58cebb9efe312a379d8e208c1ebd3ec0495e0f0d2209c3909"]
# The sole cue is active from 27.000 to 48.000 s. Guard bands allow for the
# Android 11 MediaSession publication lag and bounded guest screenshot latency.
PHASES = (("CUE_LEAD", 8000, 21000, "CUEEMPTY"),
          ("CUE_ACTIVE", 31000, 41000, "CUEOVERLAY"),
          ("CUE_TAIL", 53000, 60500, "CUEEMPTY"))
# Identical locally generated color/signature frames; a longer empty lead
# before a sole fixed 43–65s cue gives the broader suite enough time for the
# real track menu. The old fixture and its timing assertions remain intact.
CATALOG_PHASES = (("CUE_LEAD", 8000, 35000, "CUEEMPTY"),
                  ("CUE_ACTIVE", 51000, 61000, "CUEOVERLAY"),
                  ("CUE_TAIL", 73000, 80500, "CUEEMPTY"))
CATALOG_TITLE = "AtlasCueWindowProof"
CATALOG_PATH = "/cue-visual-v2.mkv"
CATALOG_PIN = [59624, "96b85c0d0acf0f223669160909f2c9019807f03acc5d4eca87100c28a0f37871"]


def locked_fixture(*, catalog=False):
    try:
        path = HERE / ("fixtures/synthetic-cue-v2.mkv" if catalog else "fixtures/synthetic-cue-v1.mkv")
        data = PINS["checked_file"](path, 65536)
        PINS["pin"](data, 65536, CATALOG_PIN if catalog else PIN)
        if data[:4] != bytes.fromhex("1a45dfa3"):
            raise ValueError
        return data
    except (OSError, RuntimeError, ValueError):
        raise ValueError("CUE_FIXTURE_UNVERIFIED") from None


def time_phases(snapshot, controls, report, sleep, clock, deadline, *, scoped_pid=lambda: True, explain=lambda _: None, phases=PHASES):
    """Require chronological owner-checked clock bands around each actual pixel observation."""
    previous = None
    for field, low, high, mode in phases:
        while clock()<deadline:
            sample = snapshot()
            if sample is None or sample.position>high:
                explain(field+("_PRE_SAMPLE_UNAVAILABLE" if sample is None else "_WINDOW_ALREADY_PASSED"))
                report(field, "ASSERTION_NOT_MET")
                return False
            if sample.position>=low and (previous is None or sample.updated>previous.updated):
                break
            sleep(.7)
        else:
            explain(field+"_CLOCK_DEADLINE")
            report(field, "ASSERTION_NOT_MET")
            return False
        # Always recheck playback after the guest witness. A timeout, ownership
        # break, stale next phase or a late sample cannot be credited as pixels.
        if clock()>=deadline or not scoped_pid() or clock()>=deadline:
            explain(field+"_PRE_PIXEL_OWNER_OR_DEADLINE")
            report(field, "ASSERTION_NOT_MET")
            return False
        evidence = controls(mode, timeout=6)
        after = snapshot() if evidence and clock()<deadline and scoped_pid() and clock()<deadline else None
        if after is None or clock()>=deadline or not sample.position<=after.position<=high or after.updated<sample.updated:
            explain(field+("_PIXELS_NOT_WITNESSED" if not evidence else "_POST_PIXEL_CONTINUITY"))
            report(field, "ASSERTION_NOT_MET")
            return False
        report(field, "VERIFIED")
        previous=after
    return True


def run(tv, open_server, controls, report, sleep, clock, *, explain=lambda _: None, catalog=False):
    shell, pkg = tv["shell"], tv["PKG"]
    path,title,phases,limit,budget=(CATALOG_PATH,CATALOG_TITLE,CATALOG_PHASES,82,106) if catalog else (PATH,TITLE,PHASES,66,88)
    try:
        # The new synthetic file has a longer timeline, not looser pixel nor
        # clock-continuity evidence. Retain the same outer case deadline.
        if tv["remaining"]()<budget:
            return None
        files = {path: locked_fixture(catalog=catalog)}
    except (tv["Stop"], OSError, ValueError):
        return None
    shell("am", "force-stop", pkg)
    try:
        def raw():
            return PROOF["parse"](shell("dumpsys", "media_session", timeout=5), title)
        tv["wait"](lambda:raw().status=="SESSION_MISSING", "CUE_PREVIOUS_SESSION", 8)
        with open_server(tv, files) as (server, url):
            if (not re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",url) or
                    server.files!=files or server.hits):
                return False
            launch = shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", url+path,
                           "-t", "video/x-matroska", "--es", "title", title,
                           "-n", pkg+"/.ui.activity.ExternalActivity", timeout=18, check=False)
            if launch.returncode!=0 or re.findall(r"(?m)^Status: (\w+)\r?$",launch.stdout)!=["ok"] or \
                    re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",launch.stdout):
                return False
            tv["wait"](tv["foreground"],"CUE_FULLSCREEN_ENTRY",12)
            tv["wait"](lambda:path in server.media_delivery.eligible("MKV"),"CUE_DELIVERY",12)
            def playing():
                sample=raw()
                return sample if (PROOF["same_control_target"](sample) and sample.speed==1.0 and sample.active is True
                                  and sample.owner and sample.record_tag and sample.position is not None and
                                  sample.updated is not None) else None
            first=tv["wait"](playing,"CUE_OWNED_PLAYBACK",15)
            def scoped_pid():
                return shell("pidof",pkg,timeout=2)==str(first.owner[0])
            if first.owner[2]!=0 or not scoped_pid():
                return False
            retired=False
            last=first
            def snapshot(*, visual=False, settle=None):
                nonlocal retired,last
                if retired:
                    return None
                pending = False
                def reject(reason):
                    nonlocal retired
                    retired=True
                    explain(reason)
                    return None
                while True:
                    sample=raw()
                    if (sample.title!="TITLE_MATCH" or sample.active is not True or sample.owner!=first.owner
                            or sample.record_tag!=first.record_tag):
                        return reject("CUE_SESSION_CHANGED")
                    if (sample.updated is None or sample.position is None or sample.updated<last.updated
                            or sample.position<last.position or
                            (sample.updated==last.updated and sample.position!=last.position)):
                        return reject("CUE_CLOCK_DISCONTINUITY")
                    if visual and not tv["foreground"]():
                        return reject("CUE_FOREGROUND_CHANGED")
                    if settle is not None and (not scoped_pid() or clock()>=settle):
                        return reject("CUE_CLOSE_SETTLE_TIMEOUT_OR_PID")
                    last=sample
                    if PROOF["same_control_target"](sample) and sample.speed==1.0:
                        if pending:
                            explain("CUE_CLOSE_PLAYING_RECOVERED")
                        return sample
                    if settle is None or sample.status not in ("BUFFERING","CONNECTING"):
                        return reject("CUE_PLAY_STATE_NOT_READY")
                    pending=True
                    sleep(min(.45,max(0,settle-clock())))
            def step(mode):
                return snapshot() is not None and controls(mode,timeout=8)
            if not (step("FULL") and step("TEXT")):
                report("CUE_TRACK","ASSERTION_NOT_MET")
                return False
            # A default-selected English row is a readback, not a new choice.
            # The original track test has already witnessed real select/readback.
            if not step("TCHECK"):
                if not (step("TOFF") and step("TARM") and step("TEXT") and step("TCHECK")):
                    report("CUE_TRACK","ASSERTION_NOT_MET")
                    return False
            if not step("TCLOSE"):
                report("CUE_TRACK","ASSERTION_NOT_MET")
                return False
            report("CUE_TRACK","VERIFIED")
            # A bounded read-only settle window immediately after the proven
            # close may survive a transient decoder state, not a different
            # session, rewound clock, lost foreground or a late subtitle band.
            deadline=clock()+min(tv["remaining"]()-1,limit)
            first_visual=True
            def visual_sample():
                nonlocal first_visual
                settle=min(deadline,clock()+2.8) if first_visual else None
                first_visual=False
                return snapshot(visual=True,settle=settle)
            return time_phases(visual_sample,controls,report,sleep,clock,deadline,
                               scoped_pid=scoped_pid,explain=explain,phases=phases)
    except (tv["Stop"], OSError, ValueError):
        return False
    finally:
        tv.get("cleanup_shell",shell)("am","force-stop",pkg,timeout=10)
