"""Synthetic media checks underneath the existing isolated, APK-attested Android runner."""
from contextlib import contextmanager
from pathlib import Path
import re
import runpy
import sys
import threading
from typing import NamedTuple

MEDIA = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-media-proof.py")))
FORMATS = {
    "HLS": ("AtlasAdaptiveH", "/index.m3u8", "application/vnd.apple.mpegurl"),
    "DASH": ("AtlasAdaptiveD", "/manifest.mpd", "application/dash+xml"),
    "MKV": ("AtlasMKVProof", "/tracks.mkv", "video/x-matroska"),
}
HLS = {f"/s{i:02}.ts" for i in range(8)}
DASH = {"/i0.m4s", "/i1.m4s"} | {f"/m{j}-{i:02}.m4s" for j in range(2) for i in range(1,9)}
LOCAL = re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})\Z")

def require(ok, label):
    if not ok:
        raise ValueError(label)

def mime(path):
    return {".m3u8":FORMATS["HLS"][2],".mpd":FORMATS["DASH"][2],".mkv":FORMATS["MKV"][2],
            ".ts":"video/mp2t",".m4s":"video/mp4"}.get(Path(path).suffix)

def scoped_handler(tv):
    # Reuse the existing loopback Range/HEAD/GET handler; specialize media MIME.
    class Scoped(tv["Clip"]):
        def do_GET(self):
            if self.path not in self.server.files:
                return super().do_GET()
            journal=self.server.media_delivery
            journal.request_begin()
            try:
                return super().do_GET()
            finally:
                journal.request_end()
        def send_header(self,key,value):
            if key.lower()=="content-type" and self.path in self.server.files:
                value=mime(self.path)
                require(value is not None,"UNSCOPED_MIME")
            super().send_header(key,value)
    return Scoped

class MediaDelivery:
    """Completed server writes, including valid split HTTP ranges."""
    def __init__(self, files):
        self.sizes = {path: len(data) for path, data in files.items()}
        self.ranges = {}
        self.lock = threading.Lock()
        self.starts = 0
        self.ends = 0

    def request_begin(self):
        with self.lock:self.starts += 1

    def request_end(self):
        with self.lock:self.ends += 1

    def traffic(self):
        with self.lock:return self.starts, self.ends

    def record(self, path, start, end):
        if path not in self.sizes or not 0 <= start <= end < self.sizes[path]:
            return
        with self.lock:
            merged = []
            for low, high in sorted([*self.ranges.get(path, ()), (start, end)]):
                if merged and low <= merged[-1][1] + 1:
                    last, previous = merged[-1]
                    merged[-1] = (last, max(previous, high))
                else:
                    merged.append((low, high))
            if len(merged) <= 64:
                self.ranges[path] = merged

    def initial_body(self,path):
        with self.lock:
            covered=self.ranges.get(path,())
            return bool(path in self.sizes and covered and covered[0][0]==0
                        and covered[0][1]+1>=min(65_536,self.sizes[path]))

    def eligible(self, family):
        with self.lock:
            # MKV permits progressive, partial reads; the adaptive fixtures
            # require full responses (or complete coverage by successful ranges).
            if family == "MKV":
                return set(self.ranges)
            return {path for path, ranges in self.ranges.items()
                    if ranges == [(0, self.sizes[path] - 1)]}


@contextmanager
def loopback(tv,files):
    # Called only below the existing runner isolation/package gates.
    with tv["http"].server.ThreadingHTTPServer(("127.0.0.1",0),scoped_handler(tv)) as server:
        server.files=files
        server.hits=set()
        server.media_delivery=MediaDelivery(files)
        server.on_body_sent=server.media_delivery.record
        port=f"tcp:{server.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port,timeout=10)
        th=threading.Thread(target=server.serve_forever,daemon=True)
        th.start()
        try:
            yield server,"http://127.0.0.1:"+str(server.server_port)
        finally:
            try:
                server.shutdown()
                th.join(timeout=5)
                require(not th.is_alive(),"MEDIA_SERVER_CLEANUP")
            finally:
                tv["adb"]("reverse","--remove",port,timeout=10)

def requested(family,hits):
    hits=set(hits)
    if FORMATS[family][1] not in hits:
        return False
    if family=="HLS":
        return len(hits&HLS)>=2
    if family=="DASH":
        return {"/i0.m4s","/i1.m4s"}<=hits and all(
            any(f"/m{j}-{i:02}.m4s" in hits for i in range(1,9)) for j in range(2))
    return True

def mkv_transport(tv, snapshot, sleep, clock, retire_owner, *, gate=lambda _: None, direct_ready=None):
    # The legacy lane uses globally dispatched explicit media keys. The
    # distinct TV lane uses its normal fullscreen D-pad Center only after
    # verifying the intended before-state and an unobstructed application
    # surface. Neither path may fall through to the other or replay input.
    sh, pkg = tv["shell"], tv["PKG"]
    before = snapshot()
    record_tag = before.record_tag
    def feasible(sample):
        return (sample is not None and record_tag is not None and sample.record_tag == record_tag
                and before.owner is not None and sample.owner == before.owner
                and sample.active is True and MEDIA["same_control_target"](sample)
                and sample.position is not None and sample.position >= 500 and sample.updated is not None
                and sample.position >= before.position and sample.updated >= before.updated
                and (sample.updated != before.updated or sample.position == before.position))

    if (before.position is None or before.updated is None or not feasible(before)):
        gate("PAUSE_SESSION_NOT_READY")
        return "NOT_RUN", "NOT_RUN"
    if not tv["foreground"]():
        gate("PAUSE_FOREGROUND_NOT_READY")
        return "NOT_RUN", "NOT_RUN"
    pid = sh("pidof", pkg)
    if not re.fullmatch(r"[1-9][0-9]{0,9}", pid):
        retire_owner("PID_UNAVAILABLE")
        return "NOT_RUN", "NOT_RUN"
    if before.owner is None or int(pid) != before.owner[0]:
        retire_owner("PID_MISMATCH")
        return "NOT_RUN", "NOT_RUN"

    def owns():
        if not tv["foreground"]():
            return False
        return sh("pidof", pkg) == pid or retire_owner("PID_MISMATCH")

    def key(action):
        args = (("input","dpad","keyevent","KEYCODE_DPAD_CENTER") if direct_ready is not None else
                ("input","keyevent","KEYCODE_MEDIA_"+action))
        result = sh(*args, timeout=6, check=False)
        return result.returncode == 0 and not re.search(r"(?im)^\s*(?:error|exception)\b", result.stdout)

    def route_snapshot():
        try:
            return snapshot(timeout=5)
        except (tv["Stop"], OSError, ValueError):
            return None

    # PID/foreground can succeed while Android's default receiver is
    # elsewhere. Reconfirm the stock route immediately before dispatch.
    selected = route_snapshot()
    if not feasible(selected):
        gate("PAUSE_SESSION_CHANGED")
        return "NOT_RUN", "NOT_RUN"
    def observed_fullscreen(stage):
        status=direct_ready()
        if status:
            return True
        reason=getattr(status,"reason",None)
        known={"OWNED_FULLSCREEN_NOT_READY","OWNED_FULLSCREEN_CHANGED","OWNED_FULLSCREEN_UNAVAILABLE",
               "PROTOCOL","COMMAND_FAILED","NO_MATCH"}
        gate(stage+"_"+(reason if reason in known else "FULLSCREEN_NOT_WITNESSED"))
        return False

    if direct_ready is not None:
        if not observed_fullscreen("PAUSE"):
            return "NOT_RUN", "NOT_RUN"
        fresh = route_snapshot()
        if (not feasible(fresh) or fresh.position < selected.position or fresh.updated < selected.updated
                or (fresh.updated==selected.updated and fresh.position!=selected.position) or not owns()):
            gate("PAUSE_FULLSCREEN_TARGET_CHANGED")
            return "NOT_RUN", "NOT_RUN"
        selected=fresh
        gate("PAUSE_VOD_DPAD_CENTER")
    elif not selected.button_route:
        # The app can be playing before Android's global media-key dispatch is
        # assigned. Wait only for readback of the same session/PID/foreground.
        # Never send a key when the dispatch target is still unverified.
        due = clock() + 2.8
        prior = selected
        for _ in range(4):
            if clock() >= due:
                break
            sleep(.5)
            if clock() >= due:
                break
            selected = route_snapshot()
            if (not feasible(selected) or selected.position < prior.position or selected.updated < prior.updated
                    or (selected.updated == prior.updated and selected.position != prior.position)
                    or not owns()):
                gate("PAUSE_ROUTE_TARGET_CHANGED")
                return "NOT_RUN", "NOT_RUN"
            if selected.button_route and clock() < due:
                gate("PAUSE_ROUTE_RECOVERED")
                break
            prior = selected
        else:
            selected = None
        if selected is None or not selected.button_route or clock() >= due:
            gate("PAUSE_ROUTE_NOT_WITNESSED")
            return "NOT_RUN", "NOT_RUN"
    before = selected
    started = clock()
    if not key("PAUSE"):
        return "ASSERTION_NOT_MET", "NOT_RUN"
    observed = anchor = None
    pause = "ASSERTION_NOT_MET"
    for _ in range(6):
        sleep(.75)
        observed = snapshot()
        if observed.title != "TITLE_MATCH" or observed.record_tag != record_tag:
            break
        if MEDIA["pause_edge"](before, observed, clock() - started):
            anchor = observed
            stamp = clock()
            sleep(.95)
            observed = snapshot()
            if observed.record_tag == record_tag and MEDIA["paused_hold"](anchor, observed, clock() - stamp):
                pause = "VERIFIED"
            break
    if (anchor is None or observed.record_tag != record_tag or not MEDIA["paused_consistent"](anchor, observed)
            or not MEDIA["pause_edge"](before, observed, clock() - started) or not owns()):
        return "ASSERTION_NOT_MET", "NOT_RUN"
    # If a hold could not be proved, PLAY is cleanup for this still-owned
    # paused fixture, not a passing resume result. Track checks remain separate.
    if direct_ready is not None:
        # Do not use a second toggle for cleanup after an unverified hold.
        # Force-stop at the case boundary already owns cleanup.
        if pause != "VERIFIED" or not observed_fullscreen("RESUME"):
            return pause, "NOT_RUN"
    latest = route_snapshot()
    if (latest is None or latest.record_tag != record_tag or
            (direct_ready is None and not latest.button_route)
            or not MEDIA["paused_consistent"](observed, latest)
            or latest.owner is None or int(pid) != latest.owner[0]
            or (pause == "VERIFIED" and abs(latest.position - observed.position) > 60)
            or (direct_ready is not None and not owns())):
        if direct_ready is not None:
            gate("RESUME_FULLSCREEN_TARGET_CHANGED")
        return pause, "NOT_RUN"
    if direct_ready is not None:
        gate("RESUME_VOD_DPAD_CENTER")
    observed = latest
    started = clock()
    try:
        played = key("PLAY")
        if pause != "VERIFIED":
            return pause, "NOT_RUN"
        if not played:
            return pause, "ASSERTION_NOT_MET"
        resumed = None
        stamp = None
        for _ in range(10):
            sleep(.85)
            now = snapshot()
            seen = clock()
            if now.title != "TITLE_MATCH" or now.record_tag != record_tag:
                break
            if resumed is None:
                if MEDIA["resume_edge"](observed, now, seen - started):
                    resumed, stamp = now, seen
                continue
            proof = MEDIA["publication_pair"](resumed, now, seen - stamp, anchored=True)
            if proof == "POSITION_ADVANCED" and owns():
                return pause, "VERIFIED"
            if proof != "POSITION_PUBLICATION_STALE":
                break
    except (tv["Stop"], OSError, ValueError):
        # A failed play command/read cannot erase an already witnessed hold.
        pass
    return pause, "ASSERTION_NOT_MET" if pause == "VERIFIED" else "NOT_RUN"


def one(tv,family,files,open_server,controls,report,sleep,clock,*,tracks_only=False,visual=False,
        transport_only=False,transport_dpad=False):
    require((not (tracks_only or transport_only) or family=="MKV") and
            (not transport_only or not (tracks_only or visual)) and
            (not transport_dpad or transport_only), "MEDIA_MKV_SCOPE")
    require("mkv_release" not in tv or family=="MKV" and transport_dpad,"MKV_RELEASE_SCOPE")
    title,path,kind=FORMATS[family]
    sh=tv["shell"]; wait=tv["wait"]; pkg=tv["PKG"]
    wait_no_previous=lambda: MEDIA["parse"](sh("dumpsys","media_session"),title).status=="SESSION_MISSING"
    def snapshot(*, timeout=20):
        return MEDIA["parse"](sh("dumpsys","media_session",timeout=timeout),title)
    sh("am","force-stop",pkg)
    try:
        wait(wait_no_previous,"PREVIOUS_SESSION_STILL_PRESENT",8)
        if "adaptive_seed" in tv:
            seed=tv["adaptive_seed"]()
            require(type(seed) is str and seed in tv["adaptive_codes"],"ADAPTIVE_SEED_WIRE_SCOPE")
            report(family,"BACK_HOME_REASON",seed)
            require(seed=="VERIFIED","ADAPTIVE_HOME_BEFORE_VIEW_NOT_WITNESSED")
        with open_server(tv,files) as (server,address):
            match=LOCAL.fullmatch(address)
            require(match and int(match[1])<=65535 and set(server.files)==set(files) and
                    not server.hits,"SYNTHETIC_SERVER_SCOPE")
            launch=sh("am","start","-W","-a","android.intent.action.VIEW","-d",address+path,"-t",kind,
                      "--es","title",title,"-n",pkg+"/.ui.activity.ExternalActivity",timeout=26,check=False)
            require(launch.returncode==0 and re.findall(r"(?m)^Status: (\w+)\r?$",launch.stdout)==["ok"]
                    and not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",launch.stdout),
                    "MEDIA_VIEW_NOT_ACKNOWLEDGED")
            report(family,"VIEW","ACK")
            wait(tv["foreground"],"MEDIA_VIDEO_FOREGROUND_UNPROVEN",20)
            report(family,"FOREGROUND","VERIFIED")
            wait(lambda:requested(family,server.media_delivery.eligible(family)),
                 "NEW_SEGMENTS_NOT_WITNESSED",26)
            if "mkv_release" in tv:
                wait(lambda:server.media_delivery.initial_body(path),"MKV_INITIAL_BODY_NOT_WITNESSED",12)
            report(family,"REQUESTS","VERIFIED")
            def first():
                began=clock()
                got=snapshot()
                return (got,began) if MEDIA["same_control_target"](got) else None
            a,stamp=wait(first,"EXACT_TITLE_PLAYING_NOT_WITNESSED",20)
            owner,record_tag=a.owner,a.record_tag
            retired=False

            def retire_target(reason, *, field="SESSION_OWNER"):
                nonlocal retired
                if not retired:
                    report(family,field,reason)
                    retired=True
                return False

            def verify_record(sample):
                if retired:
                    return False
                if sample.owner is None or owner is None:
                    return retire_target("UNAVAILABLE")
                if sample.owner != owner:
                    return retire_target("CHANGED")
                if sample.active is not True:
                    return retire_target("INACTIVE" if sample.active is False else "ACTIVE_UNAVAILABLE")
                # A new MediaSession can be published by the same UID and PID.
                # The tag is held in memory; only a fixed reason is reported.
                if record_tag is None or sample.record_tag is None:
                    return retire_target("RECORD_UNAVAILABLE",field="SESSION_CONTINUITY")
                if sample.record_tag != record_tag:
                    return retire_target("RECORD_CHANGED",field="SESSION_CONTINUITY")
                return True

            if not verify_record(a):
                report(family,"POSITION","POSITION_NOT_CONFIRMED")
                return False

            def owned_snapshot(*, timeout=20):
                if not retired:
                    sample=snapshot(timeout=timeout)
                    if verify_record(sample):
                        # The same process can move to a different video. After a
                        # witnessed discontinuity, later matching dumps cannot
                        # revive this trial or authorize another UI command.
                        if sample.title != "TITLE_MATCH":
                            retire_target("TITLE_CHANGED" if sample.title == "TITLE_OTHER" else "TITLE_UNAVAILABLE",
                                         field="SESSION_CONTINUITY")
                        elif sample.status in ("NONE","STOPPED","ERROR"):
                            retire_target("TERMINAL",field="SESSION_CONTINUITY")
                        else:
                            return sample
                return MEDIA["Read"]("TITLE_UNVERIFIED","SESSION_OWNER_UNVERIFIED",None)

            # On API 30 the shell dump does not extrapolate playback position.
            # Keep bounded repeated reads only for an unchanged publication.
            anchored = False
            polls = 6  # Observe an anchor within 8.1 s; no automatic seek.
            while polls:
                polls -= 1
                sleep(1.35)
                b=snapshot()
                seen=clock()
                require(tv["foreground"](),"MEDIA_VIDEO_FOREGROUND_UNPROVEN")
                if not verify_record(b):
                    proof="POSITION_NOT_CONFIRMED"
                    break
                proof=MEDIA["publication_pair"](a,b,seen-stamp,anchored=anchored)
                if proof=="POSITION_PUBLICATION_INVALID":
                    report(family,"POSITION_GUARD",MEDIA["invalid_publication_class"](a,b,seen-stamp,anchored=anchored))
                if proof == "POSITION_PUBLICATION_STALE":
                    if anchored:
                        proof = "POSITION_SECOND_PUBLICATION_PENDING"
                    continue
                if proof == "POSITION_ADVANCED" and not anchored:
                    # We did not witness how old the initial publication
                    # was. The first observed update is only an anchor.
                    a,stamp,anchored=b,seen,True
                    if family == "MKV":
                        # Give the second publication its own bounded budget.
                        # Six reads allow up to 8.1s sampling; publisher delta,
                        # speed, owner, timestamp and lag thresholds are unchanged.
                        report(family,"POSITION_ANCHOR","LATE" if polls < 4 else "EARLY")
                        polls=6
                    proof="POSITION_SECOND_PUBLICATION_PENDING"
                    continue
                break
            report(family,"POSITION",proof)
            require(proof=="POSITION_ADVANCED","EXACT_PLAY_ADVANCE_NOT_WITNESSED")
            report(family,"PLAYBACK","VERIFIED")
            if family!="MKV":
                if "adaptive_release" in tv:
                    code=tv["adaptive_release"](owned_snapshot,
                        lambda:requested(family,server.media_delivery.eligible(family)),
                        server.media_delivery.traffic, family=family, position_proved=True)
                    require(type(code) is str and code in tv["adaptive_codes"],"ADAPTIVE_BACK_WIRE_SCOPE")
                    report(family,"BACK_REASON",code)
                    report(family,"BACK_RELEASE","VERIFIED" if code=="VERIFIED" else "ASSERTION_NOT_MET")
                    require(code=="VERIFIED","ADAPTIVE_BACK_RELEASE_NOT_WITNESSED")
                if family=="HLS" and "hls_picture" in tv:
                    decision=tv["hls_picture"](owned_snapshot,lambda:server.media_delivery.eligible("HLS"))
                    seen=decision=="HLS_PICTURE_TWO_PHASES_VERIFIED"
                    require(type(decision) is str and re.fullmatch(r"HLS_PICTURE_[A-Z0-9_]{1,45}",decision),
                            "HLS_PICTURE_WIRE_SCOPE")
                    report(family,"PICTURE_REASON",decision)
                    report(family,"PICTURE_PAIR","VERIFIED" if seen else "ASSERTION_NOT_MET")
                    require(seen,"HLS_PICTURE_NOT_WITNESSED")
                return True
            if not tracks_only:
                def transport_gate(value):
                    report(family,"TRANSPORT_GATE",value)
                try:
                    if transport_dpad and (controls is None or not controls("FULL")):
                        transport_gate("VOD_FULLSCREEN_NOT_ENTERED")
                        pause, resume = "NOT_RUN", "NOT_RUN"
                    else:
                        ready=(lambda:controls("OWNED_FULLSCREEN",timeout=6)) if transport_dpad else None
                        pause, resume = mkv_transport(tv, owned_snapshot, sleep, clock, retire_target,
                                                      gate=transport_gate,direct_ready=ready)
                except (tv["Stop"], OSError, ValueError):
                    pause, resume = "ASSERTION_NOT_MET", "NOT_RUN"
                report(family,"PAUSE",pause)
                report(family,"RESUME",resume)
                if transport_only:
                    if pause != "VERIFIED" or resume != "VERIFIED":return False
                    if "mkv_release" in tv:
                        code=tv["mkv_release"](owned_snapshot,lambda:server.media_delivery.initial_body(path),
                                               server.media_delivery.traffic,controls)
                        require(type(code) is str and code in tv["mkv_release_codes"],"MKV_RELEASE_WIRE_SCOPE")
                        report(family,"BACK_REASON",code)
                        report(family,"BACK_RELEASE","VERIFIED" if code=="VERIFIED" else "ASSERTION_NOT_MET")
                        return code=="VERIFIED"
                    return True

            def current():
                return MEDIA["same_control_target"](owned_snapshot())

            def audio_reopen_ready():
                # A successful track click can legitimately restart the audio
                # renderer before the same session republishes PLAYING. Wait
                # only here, using bounded reads, never a second UI mutation.
                deadline=clock()+3
                pending=False
                try:
                    for attempt in range(5):
                        left=deadline-clock()
                        if left<.1:
                            break
                        sample=owned_snapshot(timeout=min(1.25,left))
                        if retired:
                            return ControlEvidence(False,"TARGET_CHANGED")
                        if clock()>=deadline:
                            break
                        if MEDIA["same_control_target"](sample):
                            # Still require the exact prior media owner and
                            # a fresh foreground check before reopening.
                            if sh("pidof",pkg,timeout=2)!=str(owner[0]):
                                retire_target("PID_MISMATCH")
                                return ControlEvidence(False,"TARGET_CHANGED")
                            if not tv["foreground"]():
                                retire_target("FOREGROUND_CHANGED",field="SESSION_CONTINUITY")
                                return ControlEvidence(False,"TARGET_CHANGED")
                            if clock()>=deadline:
                                break
                            if pending:
                                report(family,"AUDIO_REOPEN","PLAYING_RECOVERED")
                            return ControlEvidence(True,"VERIFIED")
                        interim={"BUFFERING":"BUFFERING","CONNECTING":"CONNECTING","PLAYING":"RATE_UNAVAILABLE"}.get(sample.status)
                        if interim is None:
                            report(family,"AUDIO_REOPEN","NON_TRANSIENT_STATE")
                            return ControlEvidence(False,"PLAYBACK_NOT_READY")
                        if not pending:
                            report(family,"AUDIO_REOPEN",interim)
                            pending=True
                        if attempt==4:
                            break
                        sleep(min(.45,max(0,deadline-clock())))
                except (tv["Stop"],OSError,ValueError):
                    return ControlEvidence(False,"PLAYBACK_PROBE_UNAVAILABLE")
                report(family,"AUDIO_REOPEN","RECOVERY_NOT_WITNESSED")
                return ControlEvidence(False,"PLAYBACK_NOT_READY")

            def prepare_subtitle_reset():
                # The additional normal UI actions are only for the narrow lane.
                # Do not extend the MKV case or use an untagged playback record.
                if tv.get("remaining", lambda: 0)() < SUBTITLE_RESET_RESERVE:
                    return None
                reset_retired=False
                def reset_current():
                    nonlocal reset_retired
                    if reset_retired:
                        return False
                    sample=owned_snapshot(timeout=5)
                    if not MEDIA["same_control_target"](sample):
                        reset_retired=True
                        return False
                    return True
                return lambda mode: controls(mode,timeout=6), reset_current

            # A separate pinned visual trial may run after this track probe.
            if not visual:report(family,"SUBTITLE_CUE","NOT_RUN")
            if controls is None or not current() or not controls("FULL"):
                for key in (("AUDIO","TEXT","AUDIO_SELECT","AUDIO_READBACK","TEXT_SELECT","TEXT_READBACK")
                            if tracks_only else ("AUDIO","TEXT")):
                    report(family,key,"NOT_RUN")
                return None if controls is None else False

            outcomes={}
            for label in ("AUDIO","TEXT"):
                if not current():
                    report(family,label,"NOT_RUN")
                    if tracks_only:
                        report(family,label+"_SELECT","NOT_RUN")
                        report(family,label+"_READBACK","NOT_RUN")
                    outcomes[label]=False
                    continue
                observed={} if tracks_only else None
                ok,(stage,reason)=track_flow(controls,current,label,observed=observed,
                                             prepare_reset=prepare_subtitle_reset if tracks_only else None,
                                             reopen_ready=audio_reopen_ready if tracks_only and label=="AUDIO" else None)
                if tracks_only:
                    for action in ("SELECT","READBACK"):
                        report(family,label+"_"+action,observed.get(action,"NOT_RUN"))
                # Print only the first bounded stage/reason, never UiAutomation
                # stdout, node text, or device data. The v6 artifact is unchanged.
                report(family,label+"_GATE",stage+":"+reason)
                report(family,label,"VERIFIED" if ok else "ASSERTION_NOT_MET")
                outcomes[label]=ok

            if tracks_only:
                return all(outcomes.values())
            if not all(outcomes.values()) or pause != "VERIFIED" or resume != "VERIFIED":
                return False
            # Preserve proven playback and controls, but the broader case is
            # not complete without a real subtitle-display check.
            return None
    finally:
        tv.get("cleanup_shell",sh)("am","force-stop",pkg,timeout=10)

PACKAGE = "org.fingmi593.wholeproof"
ENGINE_MODES = ("ENGINE_SWITCH_MPV","ENGINE_SWITCH_EXO","ENGINE_CHECK_MPV","ENGINE_CHECK_EXO")
P10_ENGINE_MODE = "P10_OPEN_ENGINE"
P10_CLOCK_MODE = "P10_CLOCK"
P10_ENGINE_REFUSALS = frozenset((
    "P10_ENGINE_OWNER_UNWITNESSED","P10_ENGINE_MENU_UNWITNESSED","P10_ENGINE_STRIP_UNWITNESSED",
    "P10_ENGINE_FOCUS_UNWITNESSED","P10_ENGINE_OPEN_UNWITNESSED","P10_ENGINE_PICKER_UNWITNESSED",
    "P10_ENGINE_HELPER_UNAVAILABLE"))
ENGINE_REFUSALS = frozenset("ENGINE_MODE_REFUSED ENGINE_FULLSCREEN_UNWITNESSED ENGINE_MENU_KEY_REFUSED ENGINE_CURRENT_CHIP_UNWITNESSED ENGINE_STRIP_FOCUS_REFUSED ENGINE_STRIP_KEY_REFUSED ENGINE_STRIP_MOVE_UNWITNESSED ENGINE_PICKER_OPEN_KEY_REFUSED ENGINE_PICKER_UNWITNESSED ENGINE_MPV_OPTION_UNWITNESSED ENGINE_PICKER_MOVE_KEY_REFUSED ENGINE_TARGET_FOCUS_UNWITNESSED ENGINE_APPLY_KEY_REFUSED ENGINE_READBACK_CLOSE_KEY_REFUSED ENGINE_RETURN_UNWITNESSED ENGINE_REMOTE_UNAVAILABLE".split())
GUIDE_MODES = ("LG_PLAYER","LG_LIST","LG_ROWS","LG_MIDNIGHT_ROWS","LG_SECOND_LIST","LG_SECOND_ROWS","LR_PAST")
KEEP_MODES = ("KP_ADD","KP_REMOVE","KP_HOME_OPEN","KP_CARD_PRESENT","KP_CARD_OPEN","KP_EMPTY")
V10_MANUAL_MODES=("V10_OP_OFF","V10_OP_ONE","V10_OP_AUTO","V10_ED_OFF","V10_ED_ONE","V10_ED_AUTO")
V10_MANUAL_REFUSALS={"SCOPE","INITIAL_NOT_STABLE","INITIAL_OWNER_UNAVAILABLE","INITIAL_OWNER_CHANGED",
                     "INITIAL_PROJECTION_UNWITNESSED","INITIAL_VIEW_UNSTABLE",
                     "POST_OP_SHORTCUT_FOCUS_UNWITNESSED","POST_OP_SHORTCUT_VIEW_UNWITNESSED","OWNER_CHANGED","BAD_FOCUS","BAD_STATE",
                    "UNEXPECTED_TRANSITION","NO_ACK","POST_KEY_TIME","BAD_MODE","DEADLINE","SIBLING_NOT_AUTO",
                    "PRE_KEY_OWNER_UNAVAILABLE","PRE_KEY_VIEW_CHANGED","POST_KEY_OWNER_UNAVAILABLE","POST_KEY_VIEW_UNWITNESSED",
                    "POST_MENU_VIEW_UNWITNESSED","POST_FOCUS_MOVE_VIEW_UNWITNESSED","POST_VALUE_VIEW_UNWITNESSED",
                    "FINAL_OWNER_UNAVAILABLE","FINAL_VIEW_CHANGED"}

A07_LOCAL_GRID_MODES=("A07_LOCAL_GRID_EARLY","A07_LOCAL_GRID_LATE","A07_LOCAL_EMPTY_FILE_ERROR","A07_LOCAL_EMPTY_EXIT_READY")

MODES = (*A07_LOCAL_GRID_MODES,*V10_MANUAL_MODES,"REPEAT_ARM","V10_REDRAW_ROWS","FULL","AUDIO","TEXT","ASELECT","ACHECK","TSELECT","TCHECK","TARM","TRESET","TOFF","ACLOSE","TCLOSE","CUEEMPTY","CUEOVERLAY","LNAV","LIVE_EXIT_READY","LIVE_LINE_SELECT","LIVE_LINE_READ","LIVE_LINE_SELECT_DPAD","LIVE_LINE_READ_DPAD","LIVE_LINE_SELECT_OPEN","LIVE_LINE_READ_OPEN","LIVE_LINE_SELECT_REMOTE","LIVE_LINE_READ_REMOTE","OWNED_FULLSCREEN","VOD_DETAIL","A04_DETAIL_NORTH","A04_DETAIL_SOUTH","OFFSET_READ_ONLY","QUEUE_NEXT","QUEUE_PREV","PALETTE_EARLY","PALETTE_LATE","GRID_PHASE_EARLY","GRID_PHASE_LATE","VOD_PAGER","ENGINE_SETTING","RENDER_SETTING","STORAGE_EMPTY_EDITOR","SPEED_TOGGLE","GRID_DIAG_EARLY","GRID_DIAG_LATE","COMMENT_TINT","COMMENT_TINT_DETAIL","AV1_CAPS","MPV_HARDWARE_PREPARE","MPV_HARDWARE_READ",*GUIDE_MODES,*KEEP_MODES,*ENGINE_MODES,P10_ENGINE_MODE,P10_CLOCK_MODE)
SUBTITLE_PRESELECTED = "TRACK_SUBTITLE_PRESELECTED"
CLOSE_WITNESS = "TRACK_CLOSE_WITNESSED"
CLOSE_REFUSALS = frozenset({"TRACK_CLOSE_WRONG_SURFACE", "TRACK_CLOSE_CHANGED", "TRACK_CLOSE_KEY_REFUSED",
                            "TRACK_CLOSE_UNCONFIRMED", "TRACK_CLOSE_NOT_READY", "TRACK_CLOSE_UNAVAILABLE"})
SUBTITLE_RESET_RESERVE = 80  # Seven remaining commands, each with a <=5s read + <=6s helper.

# These are the helper's literal marks, plus its bounded ChipStrip states. Do
# not forward arbitrary status values even though the helper APK is attested.
TRACK_REFUSALS = frozenset({
    "TRACK_FOREGROUND_CHANGED", "TRACK_CHIP_CHANGED", "TRACK_CHIP_CLICK_REFUSED",
    "TRACK_NOT_FULLSCREEN", "TRACK_MENU_KEY_REFUSED", "TRACK_STRIP_CHANGED",
    "TRACK_STRIP_SCROLL_REFUSED", "TRACK_SCROLL_UNCONFIRMED", "TRACK_NO_TARGET", "TRACK_WRONG_SURFACE",
    "TRACK_PRESS_UNSAFE", "TRACK_FINISHED",
    *("TRACK_DEADLINE_" + phase for phase in ("WAIT", "SHOW_PANEL", "RIGHT", "LEFT")),
})

class ControlEvidence(NamedTuple):
    verified: bool
    reason: str

    def __bool__(self):
        return self.verified


class SpeedActionEvidence(NamedTuple):
    verified: bool
    reason: str
    guest_ms: int | None = None

    def __bool__(self):
        return self.verified


LINE_CONTROL_REFUSALS=frozenset(("LIVE_LINE_WRONG_WINDOW","LIVE_LINE_PANEL_UNWITNESSED","LIVE_LINE_CHIP_UNWITNESSED",
    "LIVE_LINE_ALIAS_UNWITNESSED","LIVE_LINE_TEXT_NOT_AVAILABLE","LIVE_LINE_ALIAS_MISMATCH",
    "LIVE_LINE_CHIP_NOT_ENABLED","LIVE_LINE_CHIP_ACTION_UNAVAILABLE","LIVE_LINE_CHIP_OUTSIDE_CONTROL_BOUNDS","LIVE_LINE_SNAPSHOT_UNSTABLE","LIVE_LINE_DPAD_FOCUS_UNWITNESSED","LIVE_LINE_ACTION_REFUSED","LIVE_LINE_MENU_KEY_REFUSED","LIVE_LINE_SURFACE_NOT_WITNESSED",
    "LIVE_LINE_REMOTE_SURFACE_UNWITNESSED", "LIVE_LINE_REMOTE_FOCUS_CHANGED", "LIVE_LINE_REMOTE_TAB_REFUSED", "LIVE_LINE_REMOTE_LONG_OK_REFUSED", "LIVE_LINE_REMOTE_FOCUS_UNWITNESSED", "LIVE_LINE_REMOTE_UNAVAILABLE"))

def speed_action_packet(result, *, line=False):
    if result.returncode!=0:return SpeedActionEvidence(False,"COMMAND_FAILED")
    raw=result.stdout
    if not isinstance(raw,str) or len(raw)>512:return SpeedActionEvidence(False,"PROTOCOL")
    lines=raw.replace("\r\n","\n").removesuffix("\n").split("\n")
    if len(lines)!=4 or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return SpeedActionEvidence(False,"PROTOCOL")
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        bounded=lines[0].removeprefix("INSTRUMENTATION_STATUS: probe=")
        if lines[0].startswith("INSTRUMENTATION_STATUS: probe="):
            if line and bounded in LINE_CONTROL_REFUSALS:
                return SpeedActionEvidence(False,bounded)
            if not line and bounded in TRACK_REFUSALS:
                return SpeedActionEvidence(False,"SPEED_CHIP_NOT_WITNESSED")
    if lines[2:]!=["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return SpeedActionEvidence(False,"PROTOCOL")
    prefix="LIVE_LINE_PRIVATE" if line else "SPEED_PRIVATE"
    m=re.fullmatch(r"INSTRUMENTATION_STATUS: probe="+prefix+r";([1-9][0-9]{0,10})",lines[0])
    return SpeedActionEvidence(True,"VERIFIED",int(m[1])) if m else SpeedActionEvidence(False,"PROTOCOL")


class DetailSnapshot(NamedTuple):
    window: int
    order: tuple
    direction: str
    focus: tuple | None
    shape: tuple


class DetailControlEvidence(NamedTuple):
    verified: bool
    reason: str
    detail: DetailSnapshot | None = None

    def __bool__(self):
        return self.verified


DETAIL_VIEW_PREFIX = {"VOD_DETAIL":"","A04_DETAIL_NORTH":"A04_N:","A04_DETAIL_SOUTH":"A04_S:"}
DETAIL_ROWS = ("flag","quality","episode","array","part","quick")
DETAIL_EPISODES = ("Atlas Episode One","Atlas Episode Two","Atlas Episode Three")
DETAIL_DIRECTIONS = {"L":"←","R":"→"}
DETAIL_REFUSALS = frozenset(("VOD_DETAIL_NOT_READY","VOD_DETAIL_CHANGED","VOD_DETAIL_UNAVAILABLE"))
DETAIL_COORD = r"(?:0|[1-9][0-9]{0,3})"
DETAIL_RECT = re.compile(r",".join([DETAIL_COORD]*4))


def detail_rect(wire):
    if DETAIL_RECT.fullmatch(wire) is None:
        raise ValueError
    left,top,right,bottom = map(int,wire.split(","))
    if not (0<=left<right<=4096 and 0<=top<bottom<=4096):
        raise ValueError
    return (left,top,right,bottom)


def detail_contains(outer,inner):
    return outer[0]<=inner[0] and outer[1]<=inner[1] and inner[2]<=outer[2] and inner[3]<=outer[3]


def detail_snapshot(probe):
    mark,window,order,arrow,focus,shape=probe.split(";")
    if (mark!="VOD_DETAIL_READY" or re.fullmatch(r"[1-9][0-9]{0,9}",window) is None or
            int(window)>2147483647 or sorted(order)!=["1","2","3"] or arrow not in DETAIL_DIRECTIONS):
        raise ValueError
    order=tuple(DETAIL_EPISODES[int(token)-1] for token in order)
    shape=tuple(detail_rect(token) for token in shape.split("/"))
    if (len(shape)!=8 or not all(detail_contains(shape[1],box) for box in shape[5:]) or
            not all(detail_contains(shape[2],box) for box in shape[3:5]) or
            shape[3][2]>shape[4][0] or any(a[2]>b[0] for a,b in zip(shape[5:],shape[6:]))):
        raise ValueError
    if focus=="N":
        focus=None
    else:
        row,code,coords=focus.split(",",2)
        if row not in (*DETAIL_ROWS,"video"):
            raise ValueError
        box=detail_rect(coords)
        inside={"episode":shape[1],"array":shape[2]}
        if row in inside and not detail_contains(inside[row],box):
            raise ValueError
        if row=="video" and (code!="O" or box[3]>shape[1][1]):
            raise ValueError
        if code=="O":
            name=""
        elif row=="array" and code in ("S",arrow,"G"):
            name={"S":"倒序",arrow:DETAIL_DIRECTIONS[arrow],"G":"1-3"}[code]
            if (code=="S" and box!=shape[3]) or (code==arrow and box!=shape[4]):
                raise ValueError
        elif row=="episode" and code in ("E1","E2","E3"):
            name=DETAIL_EPISODES[int(code[1])-1]
            if box!=shape[5+order.index(name)]:
                raise ValueError
        else:
            raise ValueError
        focus=(row,name,box)
    return DetailSnapshot(int(window),order,DETAIL_DIRECTIONS[arrow],focus,shape)


def parse_detail_control_output(result, *, mode="VOD_DETAIL"):
    if mode not in DETAIL_VIEW_PREFIX:
        return DetailControlEvidence(False,"PROTOCOL")
    if result.returncode != 0:
        return DetailControlEvidence(False,"COMMAND_FAILED")
    raw=result.stdout
    if not isinstance(raw,str) or len(raw)>1024:
        return DetailControlEvidence(False,"PROTOCOL")
    lines=[line.removesuffix("\r") for line in raw.removesuffix("\n").split("\n")]
    if (len(lines)!=4 or not lines[0].startswith("INSTRUMENTATION_STATUS: probe=")
            or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1"):
        return DetailControlEvidence(False,"PROTOCOL")
    probe=lines[0].removeprefix("INSTRUMENTATION_STATUS: probe=")
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"] and probe in DETAIL_REFUSALS:
        return DetailControlEvidence(False,probe)
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        try:
            marker=DETAIL_VIEW_PREFIX[mode]
            if probe.startswith(marker):
                return DetailControlEvidence(True,"VERIFIED",detail_snapshot(probe[len(marker):]))
        except ValueError:
            pass
    return DetailControlEvidence(False,"PROTOCOL")


class PagerSnapshot(NamedTuple):
    header:bool
    top:int
    cards:tuple[int,int,int,int]


class PagerControlEvidence(NamedTuple):
    verified:bool
    reason:str
    snapshot:PagerSnapshot|None=None
    def __bool__(self):return self.verified

def pager_packet(result):
    if getattr(result,"returncode",None)!=0:
        return PagerControlEvidence(False,"COMMAND_FAILED")
    raw=result.stdout
    if type(raw) is not str or len(raw)>400:return PagerControlEvidence(False,"PROTOCOL")
    lines=raw.splitlines()
    if len(lines)!=4 or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return PagerControlEvidence(False,"PROTOCOL")
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        for label in ("VOD_PAGER_NOT_READY","VOD_PAGER_UNAVAILABLE"):
            if lines[0]=="INSTRUMENTATION_STATUS: probe="+label:
                return PagerControlEvidence(False,label)
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        found=re.fullmatch(r"INSTRUMENTATION_STATUS: probe=VOD_PAGER_FIXED;([HN]);(0|[1-9][0-9]{0,3});([12]),([12]),([12]),([0-9]|[12][0-9]|3[0-5])",lines[0])
        if found is not None:
            header,top,*items=found.groups()
            q=tuple(map(int,items))
            if q[0]<=q[2]<=q[1] and int(top)<=4096:
                return PagerControlEvidence(True,"VERIFIED",PagerSnapshot(header=="H",int(top),q))
    return PagerControlEvidence(False,"PROTOCOL")

class EngineSettingEvidence(NamedTuple):
    verified:bool
    reason:str
    engine:str|None=None

    def __bool__(self):return self.verified

def engine_setting_packet(result):
    raw=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)!=0:
        return EngineSettingEvidence(False,"COMMAND_FAILED")
    if not isinstance(raw,str) or len(raw)>300:
        return EngineSettingEvidence(False,"PROTOCOL")
    lines=raw.splitlines()
    if len(lines)!=4 or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return EngineSettingEvidence(False,"PROTOCOL")
    entry=lines[0]
    if lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        for value in ("EXO","MPV"):
            if entry=="INSTRUMENTATION_STATUS: probe=ENGINE_SETTING_"+value:
                return EngineSettingEvidence(True,"VERIFIED",value)
    elif lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"] and entry in (
        "INSTRUMENTATION_STATUS: probe=ENGINE_SETTING_NOT_WITNESSED","INSTRUMENTATION_STATUS: probe=ENGINE_SETTING_UNAVAILABLE"):
        return EngineSettingEvidence(False,"NOT_WITNESSED")
    return EngineSettingEvidence(False,"PROTOCOL")

GRID_PHASES=("GRID_PHASE_EARLY","GRID_PHASE_LATE")
GRID_REFUSALS=frozenset(("GRID_OWNER_UNWITNESSED","GRID_CAPTURE_UNAVAILABLE","GRID_NOT_WITNESSED","GRID_ALTERNATE_PHASE"))


def grid_packet(mode,result):
    if result.returncode!=0:return ControlEvidence(False,"COMMAND_FAILED")
    out=result.stdout
    if mode not in GRID_PHASES or not isinstance(out,str) or len(out)>512:
        return ControlEvidence(False,"PROTOCOL")
    lines=out.replace("\r\n","\n").removesuffix("\n").split("\n")
    prefix="INSTRUMENTATION_STATUS: probe="
    if len(lines)!=4 or not lines[0].startswith(prefix) or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return ControlEvidence(False,"PROTOCOL")
    mark=lines[0][len(prefix):]
    if mark==mode and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return ControlEvidence(True,"VERIFIED")
    if mark in GRID_REFUSALS and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return ControlEvidence(False,mark)
    return ControlEvidence(False,"PROTOCOL")


FORMAT_DIAGNOSTIC={
    "GRID_DIAG_EARLY": frozenset(("GRID_DIAG_DARK_CROP","GRID_DIAG_NONMATCHING_CROP",
        "GRID_DIAG_SHIFTED_EXPECTED","GRID_DIAG_OPPOSITE_PATTERN","GRID_DIAG_EXACT_PATTERN")),
    "MPV_HARDWARE_PREPARE":frozenset(("MPV_HARDWARE_PREFERENCE_READBACK",)),
    "MPV_HARDWARE_READ":frozenset(("MPV_HARDWARE_PREFERENCE_READBACK",)),
    "AV1_CAPS": frozenset(("AV1_HW_AND_SW_ADVERTISED","AV1_HW_ADVERTISED","AV1_SW_ADVERTISED",
        "AV1_UNCLASSIFIED_ADVERTISED","AV1_NOT_ADVERTISED")),
}
FORMAT_DIAGNOSTIC["GRID_DIAG_LATE"]=FORMAT_DIAGNOSTIC["GRID_DIAG_EARLY"]

class FormatDiagnostic(NamedTuple):
    observation: str | None
    reason: str

    def __bool__(self):
        # An advisory classification cannot satisfy any earlier media gate.
        return False


def empty_storage_packet(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or not isinstance(raw,str) or not 0<len(raw)<=512:
        return ControlEvidence(False,"PROTOCOL")
    lines=raw.splitlines()
    good=lines==["INSTRUMENTATION_STATUS: probe=STORAGE_EMPTY_CONFIG_EDITOR",
                 "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED",
                 "INSTRUMENTATION_CODE: -1"]
    return ControlEvidence(good,"VERIFIED" if good else "UNWITNESSED")


def render_preference_packet(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or not isinstance(raw,str) or not 0<len(raw)<=512:
        return FormatDiagnostic(None,"PROTOCOL")
    lines=raw.splitlines()
    for choose in ("RENDER_PREF_SURFACE","RENDER_PREF_TEXTURE"):
        if lines==["INSTRUMENTATION_STATUS: probe="+choose,"INSTRUMENTATION_STATUS_CODE: 1",
                   "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
            return FormatDiagnostic(choose,"VERIFIED")
    return FormatDiagnostic(None,"UNWITNESSED")


def format_diagnostic_packet(mode,reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or mode not in FORMAT_DIAGNOSTIC or not isinstance(raw,str) or not 0<len(raw)<=512:
        return FormatDiagnostic(None,"PROTOCOL")
    pre="INSTRUMENTATION_STATUS: probe="
    tail=("INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")
    lines=raw.splitlines()
    if len(lines)!=4 or tuple(lines[1:])!=tail or not lines[0].startswith(pre):
        return FormatDiagnostic(None,"UNWITNESSED")
    code=lines[0][len(pre):]
    return FormatDiagnostic(code,"ADVISORY_ONLY") if code in FORMAT_DIAGNOSTIC[mode] else FormatDiagnostic(None,"PROTOCOL")


def v10_manual_packet(mode,result):
    raw=getattr(result,"stdout",None)
    if getattr(result,"returncode",None)!=0:return ControlEvidence(False,"COMMAND_FAILED")
    if mode not in V10_MANUAL_MODES or not isinstance(raw,str) or not 0<len(raw)<=512:
        return ControlEvidence(False,"PROTOCOL")
    parts=raw.splitlines()
    pfx="INSTRUMENTATION_STATUS: probe="
    if len(parts)!=4 or not parts[0].startswith(pfx) or parts[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return ControlEvidence(False,"PROTOCOL")
    marker=parts[0][len(pfx):]
    if marker=="V10_MANUAL_CONTROL_"+mode.removeprefix("V10_")+"_VERIFIED" and parts[2:]==[
            "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return ControlEvidence(True,"VERIFIED")
    bad=marker.removeprefix("V10_MANUAL_CONTROL_REFUSED_")
    if marker.startswith("V10_MANUAL_CONTROL_REFUSED_") and bad in V10_MANUAL_REFUSALS and parts[2:]==[
            "INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return ControlEvidence(False,bad)
    return ControlEvidence(False,"PROTOCOL")


def parse_control_output(mode, result):
    if mode in A07_LOCAL_GRID_MODES:
        raw=getattr(result,"stdout",None)
        return (getattr(result,"returncode",None)==0 and isinstance(raw,str) and 0<len(raw)<=512
                and raw.splitlines()==["INSTRUMENTATION_STATUS: probe="+mode,
                  "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED",
                  "INSTRUMENTATION_CODE: -1"])
    if mode==P10_CLOCK_MODE:
        return runpy.run_path(str(Path(__file__).resolve().with_name("p10-external")/"p10-frame-clock.py"))["packet"](result)
    if mode=="V10_REDRAW_ROWS":
        return runpy.run_path(str(Path(__file__).resolve().with_name("v10-manual-redraw")/"redraw-wire.py"))["parse"](result)
    if mode in V10_MANUAL_MODES:
        return v10_manual_packet(mode,result)
    if mode in FORMAT_DIAGNOSTIC:
        return format_diagnostic_packet(mode,result)
    if mode in GRID_PHASES:
        return grid_packet(mode,result)
    if mode=="ENGINE_SETTING":
        return engine_setting_packet(result)
    if mode=="RENDER_SETTING":
        return render_preference_packet(result)
    if mode=="STORAGE_EMPTY_EDITOR":
        return empty_storage_packet(result)
    if mode in ("COMMENT_TINT","COMMENT_TINT_DETAIL"):
        raw=getattr(result,"stdout",None)
        if getattr(result,"returncode",None)!=0 or not isinstance(raw,str) or not 0<len(raw)<=512:
            return FormatDiagnostic(None,"PROTOCOL")
        parts=raw.splitlines()
        tones=(("EMPTY","OLD","NEW","MIXED_OR_OVERSIZED") if mode=="COMMENT_TINT" else
               ("EMPTY","OLD_BAND","NEW_BAND","TWO_BANDS","GREEN_UNSCOPED","RED_UNSCOPED","MIXED_UNSCOPED"))
        for tone in tones:
            receipt=mode+"_"+tone
            if parts==["INSTRUMENTATION_STATUS: probe="+receipt,"INSTRUMENTATION_STATUS_CODE: 1",
                      "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
                return FormatDiagnostic(receipt,"VERIFIED")
        return FormatDiagnostic(None,"UNWITNESSED")
    if mode in ("SPEED_TOGGLE","LIVE_LINE_SELECT","LIVE_LINE_SELECT_DPAD","LIVE_LINE_SELECT_OPEN","LIVE_LINE_SELECT_REMOTE"):
        return speed_action_packet(result,line=mode!="SPEED_TOGGLE")
    if mode=="LIVE_LINE_READ_REMOTE":
        if result.returncode!=0:return ControlEvidence(False,"COMMAND_FAILED")
        raw=result.stdout
        if not isinstance(raw,str) or not 0<len(raw)<=512:
            return ControlEvidence(False,"PROTOCOL")
        packet=raw.splitlines()
        prefix="INSTRUMENTATION_STATUS: probe="
        if len(packet)!=4 or not packet[0].startswith(prefix) or packet[1]!="INSTRUMENTATION_STATUS_CODE: 1":
            return ControlEvidence(False,"PROTOCOL")
        signal=packet[0][len(prefix):]
        if signal=="LIVE_LINE_ALTERNATE_LABEL" and packet[2:]==[
                "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
            return ControlEvidence(True,"VERIFIED")
        if signal in LINE_CONTROL_REFUSALS and packet[2:]==[
                "INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
            return ControlEvidence(False,signal)
        return ControlEvidence(False,"PROTOCOL")
    if mode=="VOD_PAGER":
        return pager_packet(result)
    if mode=="OFFSET_READ_ONLY":
        return runpy.run_path(str(Path(__file__).resolve().with_name("p08-offset")/"offset-wire.py"))["parse"](result)
    if mode in DETAIL_VIEW_PREFIX:
        return parse_detail_control_output(result,mode=mode)
    if mode not in MODES:
        return ControlEvidence(False,"PROTOCOL")
    if result.returncode != 0:
        return ControlEvidence(False,"COMMAND_FAILED")
    raw=result.stdout
    if mode not in MODES or not isinstance(raw,str) or len(raw)>16*1024:
        return ControlEvidence(False,"PROTOCOL")
    # Android 11's am instrument -r ends each sendStatus bundle with its
    # status code, then emits the separate finish result and final code.
    lines=[line.removesuffix("\r") for line in raw.split("\n")]
    if any(line.startswith("onError: commandError=") for line in lines):
        return ControlEvidence(False,"PROTOCOL")
    fields=[line.removeprefix("INSTRUMENTATION_") for line in lines if line.startswith("INSTRUMENTATION_")]
    track=mode in ("AUDIO","TEXT")
    close=mode in ("ACLOSE","TCLOSE")
    marked={
        "CUEEMPTY":"TRACK_CUE_EMPTY","CUEOVERLAY":"TRACK_CUE_OVERLAY",
        "LNAV":"LIVE_NAV_READY","LIVE_EXIT_READY":"LIVE_EXIT_CLEAR","OWNED_FULLSCREEN":"OWNED_FULLSCREEN_READY",
        "LIVE_LINE_READ":"LIVE_LINE_ALTERNATE_LABEL",
        "LIVE_LINE_READ_DPAD":"LIVE_LINE_ALTERNATE_LABEL",
        "LIVE_LINE_READ_OPEN":"LIVE_LINE_ALTERNATE_LABEL",
    }.get(mode)
    if mode=="REPEAT_ARM":
        marked="REPEAT_SELECTED_READBACK"
    if mode in ("QUEUE_NEXT","QUEUE_PREV"):
        marked="QUEUE_KEY_SENT"
    if mode in ("PALETTE_EARLY","PALETTE_LATE"):
        marked=mode
    if mode in ENGINE_MODES:
        marked="ENGINE_REMOTE_WITNESSED"
    if mode==P10_ENGINE_MODE:
        marked="P10_ENGINE_PICKER_WITNESSED"
    if mode in GUIDE_MODES:
        marked="LIVE_GUIDE_STATE_WITNESSED"
    if mode in KEEP_MODES:
        marked="KEEP_STATE_WITNESSED"
    refusals={
        "LIVE_EXIT_READY":{"LIVE_EXIT_NOT_READY","LIVE_EXIT_UNAVAILABLE"},
        "LIVE_LINE_READ":LINE_CONTROL_REFUSALS,
        "LIVE_LINE_READ_DPAD":LINE_CONTROL_REFUSALS,
        "LIVE_LINE_READ_OPEN":LINE_CONTROL_REFUSALS,
        "LNAV":{"LIVE_NAV_CHANGED","LIVE_NAV_PANEL_CHANGED","LIVE_NAV_KEY_REFUSED","LIVE_NAV_NOT_READY","LIVE_NAV_UNAVAILABLE"},
        "OWNED_FULLSCREEN":{"OWNED_FULLSCREEN_NOT_READY","OWNED_FULLSCREEN_CHANGED","OWNED_FULLSCREEN_UNAVAILABLE"},
        "CUEEMPTY":{"TRACK_CUE_NOT_WITNESSED","TRACK_CUE_UNAVAILABLE"},
        "CUEOVERLAY":{"TRACK_CUE_NOT_WITNESSED","TRACK_CUE_UNAVAILABLE"},
    }.get(mode,())
    if mode in ENGINE_MODES:
        refusals=ENGINE_REFUSALS
    if mode==P10_ENGINE_MODE:
        refusals=P10_ENGINE_REFUSALS
    if mode in ("PALETTE_EARLY","PALETTE_LATE"):
        refusals={"PALETTE_OWNER_UNWITNESSED","PALETTE_CAPTURE_UNAVAILABLE","PALETTE_NOT_WITNESSED",
                  "PALETTE_ALTERNATE_PHASE","PALETTE_DARK_SAMPLE","PALETTE_ONLY_CENTER_INSET","PALETTE_COMPONENTS_PERMUTED"}
    if mode=="REPEAT_ARM":
        refusals={"REPEAT_BUDGET","REPEAT_KNOWN_RAIL_NOT_WITNESSED","REPEAT_OWNER_CHANGED","REPEAT_FOCUS_CHANGED",
                  "REPEAT_STATE_NOT_NEW","REPEAT_KEY_NOT_ACKNOWLEDGED","REPEAT_INPUT_STALE","REPEAT_HELPER_UNAVAILABLE"}
    if mode in ("QUEUE_NEXT","QUEUE_PREV"):
        refusals={"QUEUE_MODE_REFUSED","QUEUE_FULLSCREEN_UNWITNESSED","QUEUE_MENU_KEY_REFUSED",
                  "QUEUE_ACTIONS_UNWITNESSED","QUEUE_FOCUS_UNWITNESSED","QUEUE_ARROW_REFUSED",
                  "QUEUE_MOVE_UNWITNESSED","QUEUE_CENTER_REFUSED","QUEUE_HELPER_UNAVAILABLE"}
    if mode in GUIDE_MODES:
        refusals={"LIVE_GUIDE_STATE_NOT_WITNESSED","LIVE_GUIDE_STATE_UNAVAILABLE"}
        if mode=="LG_SECOND_ROWS":
            refusals.update("LIVE_GUIDE_SECOND_"+part for part in
                            ("PLAYER_CONTEXT","CHANNEL_PANE","PROGRAMME_PANE","ROW_NODE_COUNT","PANE_OR_COUNT",
                             "TITLE_PAIR","TIME_FORMAT","ROW_BOUNDS"))
        if mode=="LG_LIST":
            refusals.update("LIVE_GUIDE_LIST_"+detail for detail in
                            ("DRAWER_ABSENT","SHAPE_UNAVAILABLE","STATION_UNWITNESSED","FOCUS_UNWITNESSED"))
    if mode in KEEP_MODES:
        refusals={"KEEP_STATE_NOT_WITNESSED","KEEP_STATE_WINDOW_CHANGED","KEEP_STATE_ACTION_REFUSED","KEEP_STATE_UNAVAILABLE"}
    probe=None
    if (track or close or marked or mode=="TARM") and len(fields)==4 and fields[0].startswith("STATUS: probe=") and fields[1]=="STATUS_CODE: 1":
        probe=fields[0].removeprefix("STATUS: probe=")
        fields=fields[2:]
    if fields==["RESULT: signal=WITNESSED","CODE: -1"]:
        if (track and probe=="TRACK_CHIP_CLICKED") or (close and probe==CLOSE_WITNESS) or (marked and probe==marked) or (not track and not close and not marked and probe is None):
            return ControlEvidence(True,"VERIFIED")
    elif fields==["RESULT: signal=NO_MATCH","CODE: 0"]:
        if probe is None:
            return ControlEvidence(False,"NO_MATCH")
        if (track and probe in TRACK_REFUSALS) or (close and probe in CLOSE_REFUSALS) or probe in refusals or (mode=="TARM" and probe==SUBTITLE_PRESELECTED):
            return ControlEvidence(False,probe)
    return ControlEvidence(False,"PROTOCOL")

def track_flow(controls,current,label,*,observed=None,prepare_reset=None,reopen_ready=None):
    select,readback={"AUDIO":("ASELECT","ACHECK"),"TEXT":("TSELECT","TCHECK")}[label]
    if label=="TEXT" and prepare_reset is not None:
        select="TARM"
    first_failure=None
    def visit(stage,command,*,preflight=False):
        nonlocal first_failure
        # Confirm the playing fixture again after each preceding UI command.
        if stage != "CLOSE":
            readiness=(reopen_ready() if stage=="REOPEN" and label=="AUDIO" and reopen_ready is not None
                       else ControlEvidence(current(),"TARGET_CHANGED"))
            if not readiness:
                if first_failure is None:
                    first_failure=(stage,readiness.reason)
                return readiness
        outcome=controls(command)
        if outcome.reason==SUBTITLE_PRESELECTED:
            if command=="TARM" and preflight:
                # The helper saw the subtitle on but did not change it.
                return outcome
            outcome=ControlEvidence(False,"NO_MATCH")
        if observed is not None and stage in ("SELECT","READBACK"):
            observed[stage]="VERIFIED" if outcome else "ASSERTION_NOT_MET"
        if not outcome and first_failure is None:
            first_failure=(stage,outcome.reason)
        return outcome
    opened=visit("OPEN",label)
    selected=opened and visit("SELECT",select,preflight=label=="TEXT" and prepare_reset is not None)
    if opened and selected.reason==SUBTITLE_PRESELECTED:
        scoped=prepare_reset()
        if scoped is None:
            return False, ("RESET","PRECONDITION")
        controls,current=scoped
        selected=(visit("RESET","TRESET") and visit("RESET_REOPEN","TEXT") and
                  visit("RESET_READBACK","TOFF") and visit("SELECT",select))
    confirmed=selected and visit("REOPEN",label) and visit("READBACK",readback)
    # Preserve existing cleanup after a refused selection, but never send it
    # when the exact synthetic title no longer owns playback.
    closed=False
    if opened:
        if current():
            closed=visit("CLOSE","ACLOSE" if label=="AUDIO" else "TCLOSE")
        elif first_failure is None:
            first_failure=("CLOSE","TARGET_CHANGED")
    return bool(confirmed and closed), first_failure or ("COMPLETE","VERIFIED")

@contextmanager
def helper(tv,pair,who):
    ci=tv["CI"]
    path=pair/"media-helper.apk"
    stamp=pair/"media-helper.json"
    if not path.exists() and not stamp.exists():
        yield None
        return
    info=ci["read_fixed"](stamp,512)
    import json
    import hashlib
    pin=json.loads(info.decode("ascii"),object_pairs_hook=ci["unique"])
    require(type(pin) is dict and set(pin)=={"identity","size","sha256"} and pin["identity"]==who and
            type(pin["size"]) is int and 0<pin["size"]<=128*1024,"MEDIA_HELPER_IDENTITY")
    data=ci["read_fixed"](path,pin["size"])
    require(len(data)==pin["size"] and pin["sha256"]==hashlib.sha256(data).hexdigest(),"MEDIA_HELPER_DIGEST")
    sh=tv["shell"]; adb=tv["adb"]
    require(not sh("pm","list","packages",PACKAGE),"MEDIA_HELPER_PREEXISTING")
    res=adb("install","-t","--streaming","--no-incremental",str(path),timeout=35,check=False)
    require(res.returncode==0 and "Success" in res.stdout.splitlines(),"MEDIA_HELPER_INSTALL")
    try:
        installed=re.fullmatch(r"package:(/data/app/[\w+/~.=-]+/base\.apk)",sh("pm","path",PACKAGE))
        require(installed is not None,"MEDIA_HELPER_PATH")
        checksum=re.fullmatch(r"([a-f0-9]{64})[ \t]+\*?"+re.escape(installed[1]),sh("sha256sum",installed[1]))
        require(checksum is not None and checksum[1]==pin["sha256"],"MEDIA_HELPER_INSTALLED_HASH")
        def instrument(mode, *, timeout=13):
            require(mode in MODES,"MEDIA_HELPER_MODE")
            res=sh("am","instrument","-w","-r","-e","mode",mode,PACKAGE+"/.WholeProof",check=False,timeout=timeout)
            return parse_control_output(mode,res)
        yield instrument
    finally:
        tv["require"]("Success" in adb("uninstall",PACKAGE,timeout=30),"MEDIA_HELPER_UNINSTALL")

if __name__=="__main__":
    sys.exit("Only the isolated, APK-attested runner may invoke these tests.")
