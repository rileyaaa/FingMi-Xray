"""TV-only playback interruption and virtual Wi-Fi recovery proofs for the isolated AVD."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
import http.server
import json
import re
import threading
import time
from urllib.parse import parse_qsl, urlsplit
from xml.etree.ElementTree import ParseError

PKG = "com.fongmi.android.tv"
MEDIA_TITLE = "AtlasStandby"
WIFI_TITLE = "AtlasNetwork"
HELD = "/held/AtlasStandby.mp4"
REOPENED = "/reopened/AtlasStandby.mp4"
CONFIG = "/wifi-source.json"
API = "/wifi-api.json"
CATEGORY_BODY = "/synthetic-recovered-category"
CATEGORY_AFTER = "Atlas Wi-Fi Recovered"
PLAYER_CATEGORY = "Atlas Direct Media"
PLAYER_VOD_ID = "atlas-wifi-play"
PLAYER_CATEGORY_BODY = "/synthetic-player-category"
PLAYER_DETAIL_BODY = "/synthetic-player-detail"
PLAYLIST = "/wifi-media.m3u8"
SEGMENTS = tuple(f"/s{i:02}.ts" for i in range(8))
FIRST = set(SEGMENTS[:3])
REST = set(SEGMENTS[3:])
SOURCE = "Atlas Recovery Source"
INITIAL = "Atlas Network Baseline"
RECOVERED = "Atlas Network Recovered"
WINDOW = re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 " + re.escape(PKG) +
                    r"/(?:(?:" + re.escape(PKG) + r")?\.ui\.activity\.)(HomeActivity|VodActivity|VideoActivity)\}[ \t]*$", re.M)
PID = re.compile(r"[1-9][0-9]{0,9}\Z")


@dataclass
class Journal:
    clock: object = time.monotonic
    lock: object = field(default_factory=threading.Lock)
    entered: set = field(default_factory=set)
    complete: set = field(default_factory=set)
    begins: dict = field(default_factory=dict)
    delivered_start: dict = field(default_factory=dict)
    fence: float | None = None
    fresh: set = field(default_factory=set)
    fresh_entered: set = field(default_factory=set)
    post_body: set = field(default_factory=set)
    release_at: float | None = None
    gate: object = field(default_factory=threading.Event)
    phase: str = "INITIAL"

    def begin(self, path):
        with self.lock:
            now=self.clock()
            self.entered.add(path)
            self.begins.setdefault(path,now)
            if self.fence is not None and now>=self.fence:
                self.fresh_entered.add(path)
            return now,self.phase

    def delivered(self, path, start):
        with self.lock:
            self.complete.add(path)
            self.delivered_start.setdefault(path,start)
            if self.fence is not None and start >= self.fence:
                self.fresh.add(path)
            if self.release_at is not None and self.clock()>=self.release_at:
                self.post_body.add(path)

    def view(self, field):
        with self.lock:
            return frozenset(getattr(self, field))

    def restore(self, *, release=True):
        with self.lock:
            if self.fence is not None:
                raise ValueError("RECOVERY_FENCE_USED")
            self.fence = self.clock()
            self.phase = "RESTORED"
        if release:
            self.release()

    def release(self):
        with self.lock:
            if self.release_at is not None or self.fence is None:
                raise ValueError("RECOVERY_RELEASE_SCOPE")
            self.release_at=self.clock()
            self.gate.set()


class DirectCatalogJournal:
    """Bridge existing exact TV catalog gates to this fixture's known HTTP replies."""
    paths={"category":PLAYER_CATEGORY_BODY,"detail":PLAYER_DETAIL_BODY}

    def __init__(self,journal):
        self.http=journal

    def gate(self,name):
        path=self.paths[name]
        with self.http.lock:
            if path in self.http.begins:
                raise ValueError("RECOVERY_CATEGORY_PREEXISTING")
            return self.http.clock()

    def follows(self,name,cutoff):
        path=self.paths[name]
        with self.http.lock:
            return self.http.begins.get(path,-1)>=cutoff and self.http.delivered_start.get(path,-1)>=cutoff


def json_bytes(document):
    return json.dumps(document, ensure_ascii=True, separators=(",", ":")).encode("ascii")


@contextmanager
def server(tv, *, mode, clip=None, hls=None):
    req = tv["require"]
    req(mode in ("cancel", "wifi_home", "wifi_player"), "RECOVERY_FIXTURE_SCOPE")
    if mode == "cancel":
        req(type(clip) is bytes and 8 <= len(clip) <= 6 * 1024**2 and clip[4:8] == b"ftyp", "RECOVERY_MP4_INVALID")
    elif mode == "wifi_player":
        req(type(hls) is dict and set(hls) == {"/index.m3u8", *SEGMENTS} and
            all(type(blob) is bytes and 0 < len(blob) <= 3 * 1024**2 for blob in hls.values()), "RECOVERY_HLS_INVALID")
    fixture = Journal()

    class Route(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def log_error(self, *_):
            pass

        def do_GET(self):
            self.respond(True)

        def do_HEAD(self):
            self.respond(False)

        def respond(self, send_body):
            path = self.path
            internal=(CATEGORY_BODY,PLAYER_CATEGORY_BODY,PLAYER_DETAIL_BODY)
            if mode in ("wifi_home","wifi_player") and path.startswith(API+"?") and len(path)<=256:
                try:
                    query=urlsplit(path)
                    pairs=parse_qsl(query.query,keep_blank_values=True,strict_parsing=True,max_num_fields=3)
                except ValueError:
                    pairs=[]
                if pairs and not query.fragment and len(pairs)==len(dict(pairs)):
                    values=dict(pairs)
                    if mode=="wifi_home" and values=={"ac":"detail","t":"2","pg":"1"}:
                        path=CATEGORY_BODY
                    elif mode=="wifi_player" and values=={"ac":"detail","t":"1","pg":"1"}:
                        path=PLAYER_CATEGORY_BODY
                    elif mode=="wifi_player" and values=={"ac":"detail","ids":PLAYER_VOD_ID}:
                        path=PLAYER_DETAIL_BODY
            if path not in allowed or self.path in internal:
                self.send_error(404)
                return
            # Only a real byte-bearing request can authorize a checkpoint.
            stamp, phase = fixture.begin(path) if send_body else (0.0, "INITIAL")
            payload = allowed[path]
            if path in (API,*internal):
                newer = phase=="RESTORED" or path==CATEGORY_BODY
                if mode=="wifi_player":
                    category={"type_id":"1","type_name":PLAYER_CATEGORY}
                    item={"vod_id":PLAYER_VOD_ID,"vod_name":WIFI_TITLE,"vod_pic":origin+"/atlas.png"}
                    if path==PLAYER_DETAIL_BODY:
                        item.update(vod_play_from="AtlasHLS",vod_play_url="Atlas Recovery$"+origin+PLAYLIST)
                else:
                    category={"type_id":"2" if newer else "1","type_name":CATEGORY_AFTER if newer else "Atlas Wi-Fi Baseline"}
                    item={"vod_id":"atlas-wifi","vod_name":RECOVERED if newer else INITIAL,"vod_pic":origin+"/atlas.png"}
                payload=json_bytes({"class":[category],"page":1,"pagecount":1,"limit":10,"total":1,"list":[item]})
            if send_body and path in blocked and not fixture.gate.wait(32 if mode=="wifi_player" else 20):
                # No fallback to external content. Open old connections are
                # always distinct from the publication fence of restored ones.
                self.send_error(503)
                return
            low, high = 0, len(payload) - 1
            requested = self.headers.get_all("Range", [])
            if requested:
                m = re.fullmatch(r"bytes=([0-9]{1,9})-([0-9]{0,9})", requested[0]) if len(requested) == 1 else None
                if not m or path in (CONFIG, API, *internal, PLAYLIST, "/atlas.png"):
                    self.send_error(416)
                    return
                low, high = int(m[1]), min(high, int(m[2] or high))
                if low > high:
                    self.send_error(416)
                    return
            content = ("application/json" if path in (CONFIG, API, *internal) else "image/png" if path == "/atlas.png" else
                       "application/x-mpegURL" if path == PLAYLIST else "video/mp2t" if path in SEGMENTS else "video/mp4")
            try:
                self.send_response(206 if requested else 200)
                self.send_header("Content-Type", content)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(high - low + 1))
                if requested:
                    self.send_header("Content-Range", f"bytes {low}-{high}/{len(payload)}")
                self.end_headers()
                if send_body:
                    self.wfile.write(payload[low:high+1])
                    self.wfile.flush()
                    # HLS and JSON count only after full body coverage. For
                    # the MP4 prove a completed response and independently
                    # require timed playback; players may use HTTP ranges.
                    if path in (HELD, REOPENED) or (low == 0 and high == len(payload) - 1):
                        fixture.delivered(path, stamp)
            except (BrokenPipeError, ConnectionResetError):
                pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Route) as host:
        local_port = f"tcp:{host.server_port}"
        reverse = mode == "cancel"
        origin = f"http://{'127.0.0.1' if reverse else '10.0.2.2'}:{host.server_port}"
        if reverse:
            tv["adb"]("reverse", "--no-rebind", local_port, local_port, timeout=10)
            allowed, blocked = {HELD: clip, REOPENED: clip}, {HELD}
        else:
            # 10.0.2.2 is the official emulator alias for this isolated
            # host loopback, not ADB reverse or an Internet source.
            req(not tv["adb"]("reverse", "--list").strip(), "RECOVERY_UNEXPECTED_REVERSE")
            if mode == "wifi_home":
                VOD = tv["vod_fixture"]
                allowed = {CONFIG: json_bytes({"sites": [{"key": "atlaswifi", "name": SOURCE, "type": 1,
                                                          "api": origin + API, "searchable": 0}]}),
                           API: b"", CATEGORY_BODY:b"", "/atlas.png": VOD["synthetic_poster"]()}
                blocked = set()
            else:
                allowed = {PLAYLIST: hls["/index.m3u8"], **{p: hls[p] for p in SEGMENTS},
                           CONFIG:json_bytes({"sites":[{"key":"atlaswifi","name":SOURCE,"type":1,"api":origin+API,
                                                       "changeable":0,"searchable":0,"quickSearch":0}]}),
                           API:b"",PLAYER_CATEGORY_BODY:b"",PLAYER_DETAIL_BODY:b"",
                           "/atlas.png":tv["vod_fixture"]["synthetic_poster"]()}
                blocked = REST
        th = threading.Thread(target=host.serve_forever, daemon=True)
        th.start()
        try:
            yield origin, fixture
        finally:
            fixture.gate.set()
            try:
                host.shutdown()
                th.join(timeout=4)
                req(not th.is_alive(), "RECOVERY_FIXTURE_NOT_CLOSED")
            finally:
                if reverse:
                    tv["adb"]("reverse", "--remove", local_port, timeout=10)


@dataclass(frozen=True)
class Owner:
    pid: int
    token: str
    kind: str


def window(tv, kind):
    raw = tv["shell"]("dumpsys", "window", timeout=5)
    observed = [x for x in raw.splitlines() if x.lstrip().startswith("mCurrentFocus=")]
    match = WINDOW.fullmatch(observed[0]) if len(observed) == 1 else None
    if match is None or match[2] != kind:
        return None
    pid = tv["shell"]("pidof", PKG, timeout=4)
    return Owner(int(pid), match[1], kind) if PID.fullmatch(pid) else None


def key(tv, name):
    tv["require"](name == "BACK", "RECOVERY_KEY_UNSCOPED")
    got = tv["shell"]("input", "dpad", "keyevent", "KEYCODE_BACK", check=False, timeout=6)
    tv["require"](got.returncode == 0 and isinstance(got.stdout, str) and not got.stdout.strip(),
                  "RECOVERY_BACK_NOT_DISPATCHED")


def open_media(tv, origin, path, title):
    got = tv["shell"]("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", origin + path, "-t",
                      "application/x-mpegURL" if path == PLAYLIST else "video/mp4", "--es", "title", title, "-n",
                      PKG + "/.ui.activity.ExternalActivity", timeout=26, check=False)
    tv["require"](got.returncode == 0 and re.findall(r"(?m)^Status: (\w+)\r?$", got.stdout) == ["ok"],
                  "RECOVERY_VIEW_NOT_ACKNOWLEDGED")
    return tv["wait"](lambda: window(tv, "VideoActivity"), "RECOVERY_VIDEO_NOT_FOREGROUND", 20)


def media_read(tv, title):
    return tv["proof"]["parse"](tv["shell"]("dumpsys", "media_session", timeout=5), title)


def prove_progress(tv, owner, title, received, *, min_pos=0, after=None, note=lambda _:None):
    proof = tv["proof"]
    anchor = None
    last="NEW_BODY_UNWITNESSED"
    fresh_error=False
    latest={"NONE","STOPPED","PAUSED","PLAYING","BUFFERING","CONNECTING","ERROR","SESSION_MISSING",
            "SESSION_AMBIGUOUS","STATE_UNKNOWN","STATE_MISSING","STATE_AMBIGUOUS"}

    def sampling():
        nonlocal anchor,last,fresh_error
        tv["require"](window(tv, owner.kind) == owner, "RECOVERY_VIDEO_OWNER_CHANGED")
        if not received():
            return None
        p = media_read(tv, title)
        now = time.monotonic()
        tv["require"](window(tv, owner.kind) == owner, "RECOVERY_VIDEO_OWNER_CHANGED")
        if (after is not None and p.status=="ERROR" and p.title=="TITLE_MATCH" and
                p.owner is not None and p.owner[0]==owner.pid and p.updated is not None and p.updated>after and
                not fresh_error):
            note("FRESH_OWNED_ERROR_SAMPLE_AFTER_BODY")
            fresh_error=True
        if (not proof["same_control_target"](p) or p.active is not True or p.position is None or
                p.owner is None or p.owner[0] != owner.pid or not p.record_tag or p.updated is None):
            last="SAMPLE_"+p.status if p.status in latest else "SAMPLE_UNVERIFIED"
            return None
        if after is not None and p.updated<=after:
            last="OLD_PLAYING_PUBLICATION"
            return None
        if anchor is None:
            tv["require"](p.position>=min_pos,"RECOVERY_POSITION_RESET_ON_FIRST_PLAYING")
            anchor = (p, now)
            last="ANCHOR_ONLY"
            return None
        old, stamped = anchor
        tv["require"]((p.owner, p.record_tag) == (old.owner, old.record_tag), "RECOVERY_RECORD_CHANGED")
        decision = proof["publication_pair"](old, p, now - stamped)
        last=decision
        tv["require"](decision!="POSITION_MOVED_BACK","RECOVERY_POSITION_MOVED_BACK")
        return p if decision == "POSITION_ADVANCED" else None

    try:
        return tv["wait"](sampling, "RECOVERY_PLAY_CLOCK_UNWITNESSED", 20)
    except tv["Stop"] as error:
        if str(error)=="RECOVERY_PLAY_CLOCK_UNWITNESSED":note(last)
        raise


def inactive(sample):
    if sample.status == "SESSION_MISSING":
        return True
    if sample.status == "PAUSED":
        return sample.position is not None and sample.owner is not None
    return sample.active is False and sample.status in ("NONE", "STOPPED", "ERROR")


def cancel_buffer(tv, clip, report):
    req, wait = tv["require"], tv["wait"]
    req(window(tv, "HomeActivity") is not None, "RECOVERY_HOME_UNAVAILABLE")
    with server(tv, mode="cancel", clip=clip) as (origin, journal):
        player = open_media(tv, origin, HELD, MEDIA_TITLE)
        wait(lambda: HELD in journal.view("entered"), "RECOVERY_HELD_REQUEST_MISSING", 10)
        req(HELD not in journal.view("complete") and window(tv, player.kind) == player, "RECOVERY_HOLD_NOT_ISOLATED")
        p = media_read(tv, MEDIA_TITLE)
        req(p.status not in ("PLAYING", "SESSION_AMBIGUOUS"), "RECOVERY_PLAYED_WITHOUT_BODY")
        report("HELD_REQUEST")
        key(tv, "BACK")
        home = wait(lambda: window(tv, "HomeActivity"), "RECOVERY_BACK_NOT_HOME", 12)
        req(home.pid == player.pid and HELD not in journal.view("complete"), "RECOVERY_BACK_REPLACED_OR_LATE")
        report("CANCEL_RETURNED_HOME")
        journal.restore()
        first = time.monotonic()

        def quiet():
            req(window(tv, home.kind) == home, "RECOVERY_LATE_HOME_OWNER_CHANGED")
            q=media_read(tv,MEDIA_TITLE)
            req(q.status != "PLAYING", "RECOVERY_LATE_OLD_PLAYBACK")
            return inactive(q) and time.monotonic() - first >= 1.5

        wait(quiet, "RECOVERY_LATE_SAMPLE_MISSING", 5)
        req(REOPENED not in journal.view("entered"), "RECOVERY_REOPEN_PREEXISTING")
        report("STALE_REPLY_NO_PLAYBACK")
        new = open_media(tv, origin, REOPENED, MEDIA_TITLE)
        req(new.pid == home.pid and new.token != player.token, "RECOVERY_REOPEN_OWNER_INVALID")
        prove_progress(tv, new, MEDIA_TITLE, lambda: REOPENED in journal.view("fresh"))
        report("REOPEN_PLAYBACK_ADVANCED")
        key(tv, "BACK")
        done = wait(lambda: window(tv, "HomeActivity"), "RECOVERY_FINAL_HOME_MISSING", 12)
        req(done.pid == home.pid, "RECOVERY_FINAL_HOME_RESTARTED")
        wait(lambda: inactive(media_read(tv,MEDIA_TITLE)), "RECOVERY_FINAL_STILL_PLAYING", 8)
        report("FINAL_STOP")


def _default_link(raw):
    # API30 ConnectivityService emits a single numeric netId or literal
    # "none", then an independent exact NetworkAgentInfo for that netId.
    if not isinstance(raw, str) or len(raw) > 256 * 1024:
        return None
    statuses = re.findall(r"(?m)^[ \t]*Active default network: (none|[1-9][0-9]{0,9})[ \t]*$", raw)
    if len(statuses) != 1:
        return None
    current = statuses[0]
    if current == "none":
        return "OFFLINE",None
    agent = [line.strip() for line in raw.splitlines() if line.lstrip().startswith("NetworkAgentInfo{")
             and f" network{{{current}}}" in line]
    if len(agent) != 1:
        return None
    info = agent[0]
    wifi = (re.search(r"\bTransports:\s+WIFI\s+Capabilities:", info) is not None and
            re.search(r"\bInterfaceName:\s+wlan[0-9]+\b", info) is not None and
            "state: CONNECTED/CONNECTED" in info)
    return (("WIFI" if wifi else "OTHER"),current)


def default_network(raw):
    link=_default_link(raw)
    return link[0] if link is not None else None


def relation(before, after):
    if not before or not after or before[0]!="WIFI" or after[0]!="WIFI":
        return "DEFAULT_NETWORK_ID_UNWITNESSED"
    return "DEFAULT_WIFI_SAME_NETWORK" if before[1]==after[1] else "DEFAULT_WIFI_NEW_NETWORK"


class Wifi:
    def __init__(self,tv):
        self.tv=tv
        self.link=None
        self.before_loss=None

    def check(self):
        self.link=_default_link(self.tv["shell"]("dumpsys", "connectivity", timeout=6))
        return self.link[0] if self.link is not None else None

    def observed(self, state, label, seconds=14):
        return self.tv["wait"](lambda: self.check()==state, label, seconds)

    def action(self, radio, enabled):
        sh=self.tv["shell"]
        got=sh("svc", radio, "enable" if enabled else "disable", check=False, timeout=6)
        self.tv["require"](got.returncode==0 and isinstance(got.stdout,str) and not got.stdout.strip(),
                          "RECOVERY_WIFI_CONTROL_UNAVAILABLE")

    def drop(self):
        self.tv["require"](self.check()=="WIFI", "RECOVERY_WIFI_CHANGED_BEFORE_DROP")
        self.before_loss=self.link
        self.action("wifi",False)
        self.observed("OFFLINE","RECOVERY_NO_DEFAULT_LOSS")
        time.sleep(1.0)  # Product default-network loss debounce is 850 ms.
        self.tv["require"](self.check()=="OFFLINE","RECOVERY_LOSS_NOT_STABLE")

    def connect(self, fence):
        self.tv["require"](self.check()=="OFFLINE","RECOVERY_RECONNECT_BASELINE_UNVERIFIED")
        fence()
        self.action("wifi",True)
        self.observed("WIFI","RECOVERY_NO_WIFI_RETURN",19)
        return relation(self.before_loss,self.link)


@contextmanager
def only_wifi(tv):
    # No caller may pass this from an interactive or user device. The batch
    # is reachable only after API30 boot, scoped marker, isolated namespace,
    # disposable signing/install and verified expected source/run identity.
    req=tv["require"]
    radio=Wifi(tv)
    sh=tv["shell"]
    initial=sh("settings","get","global","wifi_on")
    data=sh("settings","get","global","mobile_data")
    req(initial=="1" and data in ("0","1"),"RECOVERY_RADIO_PREFLIGHT_UNAVAILABLE")
    try:
        if data=="1":radio.action("data",False)
        tv["wait"](lambda:sh("settings","get","global","mobile_data")=="0",
                   "RECOVERY_ALTERNATE_NETWORK_NOT_DISABLED",8)
        radio.observed("WIFI","RECOVERY_WIFI_BASELINE_UNAVAILABLE",17)
        yield radio
    finally:
        if sh("settings","get","global","wifi_on")!="1":radio.action("wifi",True)
        if sh("settings","get","global","mobile_data")!=data:radio.action("data",data=="1")
        tv["wait"](lambda:sh("settings","get","global","wifi_on")=="1" and
                   sh("settings","get","global","mobile_data")==data,"RECOVERY_RADIO_RESTORE_FAILED",10)


def show_source(tv,origin,journal):
    req,wait=tv["require"],tv["wait"]
    tv["settings"]()
    tv["open_option"]("vod")
    field=tv["playlist_entry"]("WIFI_SOURCE_BEFORE")
    address=origin+CONFIG
    # Only this fixed test provider may be entered, on the disposable TV
    # app's expected configuration editor. No other source is overwritten.
    empty={"","Please enter the config…","請輸入配置…","请输入配置…"}
    req(field.get("text", "") in empty|{address},"RECOVERY_FIXTURE_CONFIG_NOT_FRESH")
    if field.get("text","") != address:
        tv["tap"](field)
        tv["shell"]("input","text","h")
        tv["shell"]("input","text",address[7:])
    req(tv["playlist_entry"]("WIFI_SOURCE_AFTER").get("text")==address,"RECOVERY_FIXTURE_CONFIG_UNVERIFIED")
    tv["open_option"]("positive")
    wait(lambda: CONFIG in journal.view("complete"),"RECOVERY_WIFI_CONFIG_UNRECEIVED",14)
    tv["key"]("BACK")
    home=wait(lambda:window(tv,"HomeActivity"),"RECOVERY_WIFI_HOME_MISSING",18)
    wait(lambda:API in journal.view("complete"),"RECOVERY_INITIAL_HOME_UNRECEIVED",12)
    return home


def wifi_home(tv,report):
    req,wait=tv["require"],tv["wait"]
    VOD=tv["vod_fixture"]
    with only_wifi(tv) as radio,server(tv,mode="wifi_home") as (origin,journal):
        home=show_source(tv,origin,journal)
        def verify():
            req(window(tv,"HomeActivity")==home,"RECOVERY_WIFI_HOME_OWNER_CHANGED")
        def read_home():
            verify()
            state=VOD["home_state"](tv["ui"](),source=SOURCE)
            verify()
            return state
        wait(read_home,"RECOVERY_BASELINE_HOME_MENU_UNWITNESSED",11)
        report("BASELINE_HOME_SOURCE_AND_BODY")
        radio.drop()
        verify()
        report("ANDROID_NO_DEFAULT")
        radio.connect(journal.restore)
        report("ANDROID_WIFI_RETURNED")
        wait(lambda:API in journal.view("fresh"),"RECOVERY_HOME_NOT_REFETCHED",18)
        report("SAME_HOME_PROVIDER_REFETCHED")
        # Avoid a false miss for cards outside the Home viewport. The next
        # catalog screen obtains categories from the current Home Result,
        # so the new exact synthetic tab plus body proves real republication.
        VOD["acquire_home_vod"](tv,read_home,verify,lambda _:None)
        verify()
        req(CATEGORY_BODY not in journal.view("entered"),"RECOVERY_CATEGORY_PREEXISTING")
        VOD["dpad_key"](tv,"DPAD_CENTER","RECOVERY_CATEGORY_KEY_UNACKNOWLEDGED")
        def category_window():
            if tv["shell"]("pidof",PKG)==str(home.pid):
                return VOD["current_window"](tv,"VodActivity")
        category=wait(category_window,"RECOVERY_CATEGORY_NOT_OPEN",12)
        wait(lambda:CATEGORY_BODY in journal.view("fresh"),"RECOVERY_NO_REPUBLISHED_CATEGORY_REQUEST",12)
        def tab():
            req(category_window()==category,"RECOVERY_CATEGORY_OWNER_CHANGED")
            nodes=tv["ui"]()
            req(category_window()==category,"RECOVERY_CATEGORY_OWNER_CHANGED")
            return len([n for n in nodes if n.get("resource-id")==PKG+":id/text" and
                        n.get("text")==CATEGORY_AFTER and VOD["visible"](n)])==1
        wait(tab,"RECOVERY_NEW_CATEGORY_NOT_VISIBLE",12)
        report("HOME_REPUBLISHED_NEW_CATEGORY")


def configured_player(tv, origin, journal, report):
    req=tv["require"]
    VOD=tv["vod_fixture"]
    home=show_source(tv,origin,journal)
    original=VOD["catalog_navigation"](tv,DirectCatalogJournal(journal),lambda _:None,
                                        source=SOURCE,category=PLAYER_CATEGORY,show=WIFI_TITLE)
    player=window(tv,"VideoActivity")
    req(player is not None and player.pid==home.pid and str(player.pid)==original.pid and player.token==original.window,
        "RECOVERY_CONFIGURED_PLAYER_OWNER_UNWITNESSED")
    report("DIRECT_NO_FALLBACK_SOURCE_OPEN")
    return player


def player_error_class(tv,owner):
    allowed={"Network Connection Failed":"IO_NETWORK_CONNECTION_FAILED",
             "Network Connection Timeout":"IO_NETWORK_CONNECTION_TIMEOUT",
             "IO Unspecified":"IO_UNSPECIFIED","Manifest Malformed":"MANIFEST_MALFORMED",
             "Container Malformed":"CONTAINER_MALFORMED","Bad HTTP Status":"BAD_HTTP_STATUS",
             "Invalid HTTP Content Type":"INVALID_HTTP_CONTENT_TYPE"}
    if window(tv,owner.kind)!=owner:
        return "ERROR_UI_NOT_OWNED"
    try:
        nodes=tv["ui"]()
    except (tv["Stop"],OSError,ParseError):
        return "ERROR_UI_UNAVAILABLE"
    if window(tv,owner.kind)!=owner:
        return "ERROR_UI_NOT_OWNED"
    box=[n for n in nodes if n.get("resource-id")==PKG+":id/error"]
    if len(box)!=1:return "ERROR_UI_UNAVAILABLE"
    messages=[n for n in box[0].iter("node") if n.get("resource-id")==PKG+":id/text" and n.get("package")==PKG]
    if len(messages)!=1:return "ERROR_UI_UNAVAILABLE"
    note=messages[0].get("text","")
    return allowed.get(note,"BAD_HTTP_STATUS" if re.fullmatch(r"HTTP [45][0-9]{2}",note) else "ERROR_OTHER")


@contextmanager
def optional_recovery_trace(tv,owner,note,*,enabled):
    if not enabled:
        yield
        return
    # These two snapshots cannot change the functional proof or reissue an
    # input. The hosted caller alone sets this flag after isolated install.
    from pathlib import Path
    import runpy
    trace=runpy.run_path(str(Path(__file__).with_name("tv-ci-n01-witness.py")))
    def one():
        if window(tv,owner.kind)!=owner:
            return None
        raw=tv["adb"](*trace["logcat_args"](str(owner.pid)),timeout=4)
        return trace["snapshot"](raw,str(owner.pid)) if window(tv,owner.kind)==owner else None
    try:
        before=one()
    except (tv["Stop"], OSError, ValueError):
        before=None
    try:
        yield
    finally:
        result="N01_TRACE_UNAVAILABLE"
        if before is not None:
            try:
                after=one()
                result=("N01_TRACE_OWNER_CHANGED" if after is None else
                        trace["classify"](before,after,active_owner=True))
            except (tv["Stop"], OSError, ValueError):
                pass
        note(result)


def wifi_player(tv,hls,report,*,note=lambda _:None,external=False,synthetic_trace=False):
    req,wait=tv["require"],tv["wait"]
    req(not synthetic_trace or not external,"RECOVERY_TRACE_SCOPE")
    with only_wifi(tv) as radio,server(tv,mode="wifi_player",hls=hls) as (origin,journal),ExitStack() as observer:
        if external:
            home=window(tv,"HomeActivity")
            req(home is not None and not journal.view("entered"),"RECOVERY_VIEW_BASELINE_UNVERIFIED")
            player=open_media(tv,origin,PLAYLIST,WIFI_TITLE)
            req(player.pid==home.pid and player.token!=home.token,"RECOVERY_VIEW_PLAYER_OWNER_UNWITNESSED")
            report("EXTERNAL_VIEW_SOURCE_OPEN")
        else:
            player=configured_player(tv,origin,journal,report)
        before=prove_progress(tv,player,WIFI_TITLE,lambda:PLAYLIST in journal.view("complete") and
                              len(journal.view("complete")&FIRST)>=2)
        req(not (journal.view("complete")&REST),"RECOVERY_FUTURE_SEGMENTS_ALREADY_CACHED")
        report("BASELINE_PLAYER_ADVANCING")
        wait(lambda:journal.view("entered")&REST,"RECOVERY_PLAYER_NO_PENDING_NETWORK_DATA",8)
        if synthetic_trace:
            observer.enter_context(optional_recovery_trace(tv,player,note,enabled=True))
        radio.drop()

        def stalled():
            req(window(tv,"VideoActivity")==player,"RECOVERY_WIFI_VIDEO_OWNER_CHANGED")
            p=media_read(tv,WIFI_TITLE)
            return p if (p.title=="TITLE_MATCH" and p.owner is not None and p.owner[0]==player.pid and
                         p.status in ("BUFFERING","CONNECTING","ERROR")) else None

        paused=wait(stalled,"RECOVERY_PLAYER_DID_NOT_REPORT_NETWORK_STALL",13)
        note({"BUFFERING":"AT_LOSS_STATUS_BUFFERING",
              "CONNECTING":"AT_LOSS_STATUS_CONNECTING",
              "ERROR":"AT_LOSS_STATUS_ERROR"}[paused.status])
        report("ANDROID_NO_DEFAULT_AND_PLAYER_STALLED")
        link=radio.connect(lambda:journal.restore(release=False))
        if link in ("DEFAULT_WIFI_SAME_NETWORK","DEFAULT_WIFI_NEW_NETWORK","DEFAULT_NETWORK_ID_UNWITNESSED"):
            note(link)
        report("ANDROID_WIFI_RETURNED")
        # Nothing from the held segment set may be sent until Android has
        # the Wi-Fi default again. A still-valid TCP connection may resume;
        # fresh bodies and real continuation matter, not TCP churn itself.
        req(not (journal.view("complete")&REST),"RECOVERY_POST_WIFI_BODY_PREEXISTING")
        journal.release()
        try:
            try:
                wait(lambda:bool(journal.view("post_body")&REST),"RECOVERY_POST_WIFI_BODY_UNDELIVERED",18)
            finally:
                note("POST_WIFI_NEW_GET" if journal.view("fresh_entered")&REST else "POST_WIFI_NO_NEW_GET")
            report("POST_WIFI_COMPLETE_MEDIA_BODY")
            cutoff=max(before.updated,paused.updated or 0)
            prove_progress(tv,player,WIFI_TITLE,lambda:bool(journal.view("post_body")&REST),
                           min_pos=max(0,before.position-800),after=cutoff,note=note)
        except tv["Stop"]:
            try:
                if media_read(tv,WIFI_TITLE).status=="ERROR":note(player_error_class(tv,player))
            except (tv["Stop"],OSError):
                note("ERROR_OBSERVATION_UNAVAILABLE")
            raise
        report("SAME_PLAYER_POST_RECONNECT_MEDIA")
        observer.close()  # Take the final witness while this same Player window is still visible.
        key(tv,"BACK")
        expected_exit="HomeActivity" if external else "VodActivity"
        destination=wait(lambda:window(tv,expected_exit),"RECOVERY_WIFI_PLAYER_EXIT_MISSING",10)
        req(destination.pid==player.pid,"RECOVERY_WIFI_PLAYER_EXIT_RESTARTED")
        wait(lambda:inactive(media_read(tv,WIFI_TITLE)),"RECOVERY_WIFI_PLAYER_STILL_PLAYING",8)
        report("FINAL_STOP")
