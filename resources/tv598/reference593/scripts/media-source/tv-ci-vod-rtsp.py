"""Staged test-only adapter for an existing isolated Android TV runner (not a launcher)."""
from contextlib import contextmanager
import http.server
import re
import socket
import threading
from pathlib import Path
import runpy
import time

FIXTURE=runpy.run_path(str(Path(__file__).with_name("tv-ci-rtsp-fixture.py")))
PATH,clip,serve=(FIXTURE[k] for k in ("PATH","clip","serve"))

VALID_SCHEMES = ("rtsp", "rtspt")
RTSP_LOOP = re.compile(r"rtsp://127\.0\.0\.1:([1-9][0-9]{0,4})\Z")
PLAY_EPISODE = 1


def local_media(origin, scheme):
    match = RTSP_LOOP.fullmatch(origin)
    if scheme not in VALID_SCHEMES or match is None or not 1024 <= int(match[1]) <= 65535:
        raise ValueError("RTSP_CASE_SCOPE")
    return f"{scheme}://127.0.0.1:{match[1]}" + PATH


def media_observed(journal, before, scheme):
    # Exactly one new SETUP and PLAY plus two seconds of new complete frames.
    # This gate says data reached the app socket; require app clock separately.
    with journal.lock:
        # ADB reverse only carries TCP. Plain RTSP may use TCP immediately
        # or retry once after the synthetic server's normal 461 (UDP not
        # available on this fixture). RTSPT must select interleaved directly.
        expected={"rtsp":(0,1),"rtspt":(0,)}.get(scheme,())
        return ((journal.setup,journal.played)==(before[0]+1,before[1]+1) and
                journal.frames>=before[2]+24 and journal.refused_udp-before[3] in expected)


def media_snapshot(journal):
    with journal.lock:
        return journal.setup, journal.played, journal.frames, journal.refused_udp, journal.described

def decline(journal,before,scheme):
    with journal.lock:
        setup,play,frames,udp,described=(journal.setup-before[0],journal.played-before[1],
            journal.frames-before[2],journal.refused_udp-before[3],journal.described-before[4])
        if described<1:
            if journal.accepted_tcp==0:return "RTSP_FIXTURE_NO_NEW_TCP_CONNECTION"
            if journal.describe_seen>0:return "RTSP_FIXTURE_DESCRIBE_WITHOUT_VALID_REPLY"
            if journal.options_replied>0:return "RTSP_FIXTURE_OPTIONS_ONLY"
            return "RTSP_FIXTURE_TCP_WITHOUT_VALID_METHOD"
        if setup!=1:return "RTSP_FIXTURE_TCP_SETUP_NOT_WITNESSED"
        if play!=1:return "RTSP_FIXTURE_PLAY_NOT_WITNESSED"
        if frames<24:return "RTSP_FIXTURE_RTP_FRAMES_INCOMPLETE"
        if udp not in {"rtsp":(0,1),"rtspt":(0,)}.get(scheme,()):return "RTSP_FIXTURE_TRANSPORT_POLICY_UNWITNESSED"
        return "RTSP_FIXTURE_RTP_SENT_BUT_STOCK_CLOCK_UNWITNESSED"


@contextmanager
def reverse_owned(tv, number):
    req=tv["require"]
    req(type(number) is int and 1024 <= number <= 65535, "RTSP_REVERSE_SCOPE")
    port = f"tcp:{number}"
    def destinations():
        entries=tv["adb"]("reverse", "--list", timeout=5)
        return [row[-1] for line in entries.splitlines() if len(row:=line.split())>=2 and row[-2]==port]
    req(destinations() == [], "RTSP_REVERSE_PREEXISTING")
    try:
        tv["adb"]("reverse", "--no-rebind", port, port, timeout=5)
        req(destinations() == [port], "RTSP_REVERSE_UNVERIFIED")
        yield
    finally:
        # A timeout during the add can still have created the exact mapping.
        # In this dedicated private ADB, only remove the post-confirmed pair.
        live=destinations()
        if live == [port]:
            tv["adb"]("reverse", "--remove", port, timeout=5, check=False)
            req(destinations() == [], "RTSP_REVERSE_NOT_REMOVED")
        else:
            req(live == [], "RTSP_REVERSE_OWNER_UNKNOWN")


@contextmanager
def catalog(tv, vod, mp4, mkv, target):
    expected=re.fullmatch(r"rtspt?://127[.]0[.]0[.]1:([1-9][0-9]{0,4})"+re.escape(PATH),target)
    if expected is None or not 1024<=int(expected[1])<=65535:
        raise ValueError("RTSP_CATALOG_TARGET_SCOPE")
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), vod["Handler"]) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        f = vod["Fixture"](origin, mp4, mkv, vod["synthetic_poster"]())
        # Keep the ordinary stock preview playable; only the selected item
        # changes scheme. Never intentionally trigger a preceding 404.
        f.media.pop(vod["MEDIA"][PLAY_EPISODE])
        f.detail["vod_play_url"] = "#".join(label+"$"+(target if index==PLAY_EPISODE else origin+vod["MEDIA"][index])
                     for index,label in enumerate(vod["EPISODES"]))
        server.fixture, server.journal = f, vod["Journal"]()
        with reverse_owned(tv, server.server_port):
            worker = threading.Thread(target=server.serve_forever, daemon=True, kwargs={"poll_interval": .05})
            worker.start()
            try:
                yield origin, server.journal
            finally:
                server.shutdown()
                worker.join(2)


def run(tv, vod, proof, mp4, mkv, report, *, scheme, controls, finish_at, version):
    req=tv["require"]
    req(scheme in VALID_SCHEMES and callable(controls) and type(version) is int and tv.get("REPORT") is not None,
        "RTSP_CASE_SCOPE")
    req({name for _, name in socket.if_nameindex()} == {"lo"}, "RTSP_LOOPBACK_NAMESPACE_REQUIRED")
    req(type(finish_at) is float and 95 <= finish_at - time.monotonic() <= 180, "RTSP_CASE_BUDGET")
    receipt=tv["REPORT"]
    state=receipt.load()
    arm=state["tests"].get("arm64-v8a",{})
    case={"rtsp":"P04_RTSP","rtspt":"P04_RTSPT"}[scheme]
    req(state["v"]==version and state["identity"]==receipt.who and receipt.who["attempt"]=="1"
        and state["phase"]=="ANDROID_READY" and arm.get("install")=="VERIFIED"
        and arm["cases"].get(case)=="STARTED","RTSP_CASE_SCOPE")
    def budget(seconds):
        left=finish_at-time.monotonic()
        req(left >= 1, "RTSP_CASE_BUDGET")
        return min(seconds,left)
    raw=tv
    def shell(*args,timeout=20,**kw):
        value=raw["shell"](*args,timeout=budget(timeout),**kw)
        budget(1)
        return value
    def wait(fn,label,seconds=20):
        cutoff=min(time.monotonic()+seconds,finish_at)
        def guarded():
            value=fn()
            req(time.monotonic()<=cutoff,label)
            return value
        return raw["wait"](guarded,label,budget(seconds))
    tv={**raw,"shell":shell,"wait":wait}
    blob = clip()
    # Only the ordinary app route to this authored loopback TCP server.
    # This cannot assert Android UDP, TLS, or any route through a proxy.
    with serve(blob, ("tcp",)) as (server, wire):
        target = local_media(server, scheme)
        with reverse_owned(tv, int(server.rsplit(":",1)[-1])), catalog(tv, vod, mp4, mkv, target) as (origin, journal):
            owner=vod["show_catalog"](tv, origin, journal, lambda _:None)
            inspect,key=vod["direct_detail"](tv, owner, controls)
            try:
                first=tv["wait"](inspect,"RTSP_DETAIL_NOT_READY",12)
            except tv["Stop"] as failure:
                if str(failure)!="RTSP_DETAIL_NOT_READY":raise
                preview="RTSP_DETAIL_NOT_READY_WITH_MP4_PREVIEW" if journal.has(vod["MEDIA"][0]) else "RTSP_DETAIL_NOT_READY_BEFORE_MEDIA"
                raise tv["Stop"](preview) from None
            vod["prime_detail"](tv, first, inspect, key, lambda _:None)
            label = vod["EPISODES"][PLAY_EPISODE]
            vod["choose_dpad"]({**tv, "key":key}, inspect, "episode", {label})
            before=media_snapshot(wire)
            with wire.lock:
                attempted=wire.accepted_tcp or wire.options_replied or wire.describe_seen
            req(before == (0,0,0,0,0) and not attempted, "RTSP_PREPLAY_PRESENT")
            req(finish_at-time.monotonic() >= 26, "RTSP_CASE_BUDGET")
            key("DPAD_CENTER")
            report("USER_EPISODE_SELECTED")
            try:
                vod["advance_episode"](tv, proof, label, owner, lambda:media_observed(wire, before, scheme))
            except tv["Stop"] as failure:
                if str(failure)!="VOD_EPISODE_NOT_ADVANCING":raise
                raise tv["Stop"](decline(wire,before,scheme)) from None
            report("OWNED_TITLE_NEW_RTP_AND_CLOCK_ADVANCING")
            # This normal test backs out of its own VideoActivity, not an
            # external intent. Confirm socket was live before sending one key.
            owner.verify(tv,"RTSP_DETAIL_OWNER_REPLACED")
            view=wait(inspect,"RTSP_EXIT_DETAIL_NOT_READY",4)
            req(inspect()==view and label in view.order,"RTSP_EXIT_DETAIL_NOT_READY")
            with wire.lock:
                req(wire.playback_closed==0,"RTSP_CONNECTION_CLOSED_BEFORE_BACK")
            req(budget(14)>=13,"RTSP_EXIT_TIME_BUDGET")
            key("BACK")
            def stopped():
                if shell("pidof",vod["PKG"],timeout=3)!=owner.pid:return False
                if not (vod["current_window"](tv,"VodActivity") or vod["current_window"](tv,"HomeActivity")):return False
                blob=shell("dumpsys","media_session",timeout=4)
                lines=blob.splitlines()
                if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                    return False
                s=proof["parse"](blob,vod["SHOW"])
                released=s.status=="SESSION_MISSING" or (s.active is False and s.status in ("NONE","STOPPED"))
                with wire.lock:
                    return released and wire.playback_closed==1
            wait(stopped,"RTSP_BACK_DID_NOT_RELEASE",9)
            report("NORMAL_BACK_AND_OWNED_RTP_RELEASE")
    return True
