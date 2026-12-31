"""Fixed TV-only loopback catalog and owned episode readback for the 593 CI harness."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import http.server
import json
import re
import struct
import threading
import time
import zlib
from urllib.parse import parse_qsl, urlsplit

SHOW = "Atlas Series 593"
SOURCE = "Atlas TV Source"
CATEGORY = "Atlas Movies"
EPISODES = ("Atlas Episode One", "Atlas Episode Two", "Atlas Episode Three")
CONFIG = "/atlas-source.json"
API = "/atlas-api.json"
POSTER = "/atlas-poster.png"
CATEGORY_POSTER = "/atlas-category-poster.png"
MEDIA = ("/atlas-ep01.mp4", "/atlas-ep02.mkv", "/atlas-ep03.mp4")
HOST = re.compile(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}\Z")
MAX_MEDIA = 6 * 1024 ** 2


def wire(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def synthetic_poster():
    def chunk(tag, body):
        return struct.pack(">I",len(body))+tag+body+struct.pack(">I",zlib.crc32(tag+body))
    width,height=24,36
    raster=b"".join(b"\0"+bytes((32,90,140+x%8))*width for x in range(height))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
            +chunk(b"IDAT",zlib.compress(raster))+chunk(b"IEND",b""))


@dataclass
class Journal:
    clock: object = time.monotonic
    first: dict = field(default_factory=dict)
    latest: dict = field(default_factory=dict)
    latest_media_start: dict = field(default_factory=dict)
    latest_full_media: dict = field(default_factory=dict)
    lock: object = field(default_factory=threading.Lock)
    catalog_started: dict = field(default_factory=dict)

    def start_catalog(self, kind, begin):
        if kind in ("category","detail"):
            with self.lock:
                self.catalog_started[kind]=min(begin,self.catalog_started.get(kind,begin))

    def complete(self, kind, begin):
        if kind not in ("config", "home", "category", "detail", "search", "category_poster", *MEDIA):
            return
        with self.lock:
            self.first.setdefault(kind, begin)
            self.latest[kind]=max(begin,self.latest.get(kind,begin))

    def has(self, kind):
        with self.lock:
            return kind in self.first

    def gate(self, kind):
        with self.lock:
            if kind in self.first or kind in self.catalog_started:
                raise ValueError("VOD_MEDIA_ALREADY_REQUESTED")
            return self.clock()

    def follows(self, kind, gate):
        with self.lock:
            return kind in self.first and gate <= self.first[kind] and gate<=self.catalog_started.get(kind,gate)

    def untouched_media_gate(self, kind):
        if kind not in MEDIA:
            raise ValueError("VOD_MEDIA_SCOPE")
        with self.lock:
            if kind in self.latest_media_start or kind in self.first:
                raise ValueError("VOD_MEDIA_ALREADY_REQUESTED")
            return self.clock()

    def complete_media_file(self, kind, begin):
        if kind in MEDIA:
            with self.lock:
                self.latest_full_media[kind]=max(begin,self.latest_full_media.get(kind,begin))

    def full_file_after(self, kind, gate):
        with self.lock:
            # Do not credit a prior partial or in-flight request to the key.
            return (self.first.get(kind,-1)>=gate and
                    self.latest_full_media.get(kind,-1)>=gate)

    def newly_completed(self, kind, gate):
        with self.lock:
            return self.latest.get(kind,-1)>gate

    def start_media(self, kind, begin):
        if kind in MEDIA:
            with self.lock:
                self.latest_media_start[kind]=max(begin,self.latest_media_start.get(kind,begin))

    def newly_started(self, kind, gate):
        with self.lock:
            return self.latest_media_start.get(kind,-1)>gate



class Fixture:
    def __init__(self, origin, mp4, mkv, poster, *, third_mp4=None):
        if not HOST.fullmatch(origin) or int(origin.rsplit(":", 1)[1]) > 65535:
            raise ValueError("VOD_FIXTURE_SCOPE")
        if (not all(type(x) is bytes and 8 <= len(x) <= MAX_MEDIA for x in (mp4, mkv, poster))
                or mp4[4:8] != b"ftyp" or not mkv.startswith(bytes.fromhex("1a45dfa3"))
                or not poster.startswith(b"\x89PNG\r\n\x1a\n") or len(poster) > 1024 * 1024):
            raise ValueError("VOD_FIXTURE_BYTES")
        if third_mp4 is not None and (type(third_mp4) is not bytes or not 8<=len(third_mp4)<=MAX_MEDIA
                                      or third_mp4[4:8]!=b"ftyp" or third_mp4==mp4):
            raise ValueError("VOD_FIXTURE_THIRD_BYTES")
        self.media = dict(zip(MEDIA,(mp4,mkv,mp4 if third_mp4 is None else third_mp4)))
        self.poster = poster
        self.config = wire({"sites":[{"key":"atlas593","name":SOURCE,"type":1,
                                     "api":origin+API,"searchable":1,"quickSearch":1}]})
        self.entry = {"vod_id":"atlas-series","vod_name":SHOW,"vod_pic":origin+POSTER,
                      "vod_remarks":"Synthetic 593 TV","type_id":"1","type_name":CATEGORY}
        self.detail = {**self.entry,"vod_content":"Local synthetic television episode test only.",
                       "vod_play_from":"AtlasFixture",
                       "vod_play_url":"#".join(label+"$"+origin+path for label,path in zip(EPISODES,MEDIA))}
        self.rows = {"class":[{"type_id":"1","type_name":CATEGORY}],
                     "page":1,"pagecount":1,"limit":12,"total":1,"list":[self.entry]}
        # This URL is never in the Home result. Its body receipt can
        # distinguish a category image request from Home's image cache.
        self.category = {**self.rows,"list":[{**self.entry,"vod_pic":origin+CATEGORY_POSTER}]}

    def route(self, request):
        if not isinstance(request,str) or len(request)>512 or not request.startswith("/") or request.startswith("//"):
            return None
        try:
            url=urlsplit(request)
            pairs=parse_qsl(url.query, keep_blank_values=True, strict_parsing=True, max_num_fields=4)
        except ValueError:
            return None
        if url.scheme or url.netloc or url.fragment or len(dict(pairs))!=len(pairs):
            return None
        q=dict(pairs)
        if url.path == API:
            if not q:
                kind, data="home",self.rows
            elif q == {"ac":"detail","ids":"atlas-series"}:
                kind, data="detail",{**self.rows,"list":[self.detail]}
            elif q == {"ac":"detail","t":"1","pg":"1"}:
                kind, data="category",self.category
            elif q in ({"wd":SHOW},{"wd":SHOW,"pg":"1"},{"ac":"detail","wd":SHOW,"pg":"1"},
                       {"ac":"detail","wd":SHOW}):
                kind, data="search",self.rows
            else:
                return None
            return kind,"application/json",wire(data),False
        if q:
            return None
        if url.path == CONFIG:
            return "config","application/json",self.config,False
        if url.path == POSTER:
            return "poster","image/png",self.poster,False
        if url.path == CATEGORY_POSTER:
            return "category_poster","image/png",self.poster,False
        if url.path in self.media:
            return url.path,("video/x-matroska" if url.path.endswith(".mkv") else "video/mp4"),self.media[url.path],True
        return None


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, body):
        got=self.server.fixture.route(self.path)
        if got is None:
            self.send_error(404);return
        kind,mime,data,bounded=got
        begin=self.server.journal.clock()
        limits=self.headers.get_all("Range",[])
        low,high=0,len(data)-1
        if limits:
            match=re.fullmatch(r"bytes=([0-9]{1,10})-([0-9]{0,10})",limits[0])
            if not bounded or len(limits)!=1 or not match:
                self.send_error(416);return
            low,high=int(match[1]),min(high,int(match[2]) if match[2] else high)
            if low>high:
                self.send_error(416);return
        payload=body and (not limits or high>low)
        if payload:
            self.server.journal.start_catalog(kind,begin)
            self.server.journal.start_media(kind,begin)
        self.send_response(206 if limits else 200)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(high-low+1))
        if limits:
            self.send_header("Content-Range",f"bytes {low}-{high}/{len(data)}")
        self.end_headers()
        if not body:
            return
        try:
            self.wfile.write(data[low:high+1])
        except (BrokenPipeError, ConnectionResetError):
            return
        if payload:
            self.server.journal.complete(kind,begin)
            if bounded:
                optional_span=getattr(self.server.journal,"complete_span",None)
                if optional_span is not None:
                    optional_span(kind,begin,low,high+1,len(data))
            if low==0 and high+1==len(data):
                self.server.journal.complete_media_file(kind,begin)


PKG="com.fongmi.android.tv"
ALLOWED_ROWS=("flag","quality","episode","array","part","quick")
SORT=frozenset(("倒序","Reverse"))
DIR=frozenset(("←","→"))
RECT=re.compile(r"\[([0-9]{1,5}),([0-9]{1,5})\]\[([0-9]{1,5}),([0-9]{1,5})\]")

def one(rows):
    rows=list(rows)
    return rows[0] if len(rows)==1 else None


def bounds(node):
    found=RECT.fullmatch(node.get("bounds",""))
    if found is None:
        return None
    a,b,c,d=map(int,found.groups())
    return (a,b,c,d) if a<c and b<d else None


def belongs(node, resource):
    return node.get("package")==PKG and node.get("resource-id")==PKG+":id/"+resource


def app_label(root, resource, labels):
    return one(node for node in root if belongs(node,resource) and node.get("text") in labels
               and bounds(node) is not None and node.get("enabled")=="true")


@dataclass(frozen=True)
class Detail:
    order: tuple
    direction: str
    focus: tuple|None
    shape: tuple


def inspect_detail(nodes):
    title=app_label(nodes,"name",{SHOW})
    if title is None:
        return None
    containers={}
    for row in ALLOWED_ROWS:
        value=one(n for n in nodes if belongs(n,row) and bounds(n) is not None)
        if value is not None:
            containers[row]=value
        elif sum(belongs(n,row) and bounds(n) is not None for n in nodes)>1:
            return None  # An ambiguous owner is never an absent owner.
    if not {"episode","array"}<=containers.keys():
        return None
    episode=containers["episode"]
    entries=[]
    for node in episode.iter("node"):
        if belongs(node,"text") and node.get("text") in EPISODES and node.get("enabled")=="true":
            rect=bounds(node)
            if rect is not None:
                entries.append((rect,node.get("text")))
    if sorted(label for _,label in entries)!=sorted(EPISODES):
        return None
    entries.sort()
    if any(a[2]>b[0] for (a,_),(b,_) in zip(entries,entries[1:])):
        return None
    array=containers["array"]
    action=app_label(array.iter("node"),"text",SORT)
    direction=app_label(array.iter("node"),"text",DIR)
    if action is None or direction is None or bounds(action)[2]>bounds(direction)[0]:
        return None
    focused=one(n for n in nodes if n.get("package")==PKG and n.get("focused")=="true"
                and n.get("enabled")=="true" and bounds(n) is not None)
    owner=None
    if focused is not None:
        container=one(row for row,elem in containers.items() if any(n is focused for n in elem.iter("node")))
        if container is not None:
            owner=(container,focused.get("text",""),bounds(focused))
    return Detail(tuple(label for _,label in entries),direction.get("text"),owner,
                  (bounds(title),bounds(episode),bounds(array),bounds(action),bounds(direction),
                   *(rect for rect,_ in entries)))


class Rehearsal:
    """One mutation per phase, with exact previous and next visual readback."""
    def __init__(self, first):
        if first.order!=EPISODES or first.direction!="→":
            raise ValueError("VOD_DETAIL_BASELINE")
        self.last=first
        self.stage=0
        self.pending=False
        self.retired=False

    def match(self, prior, second):
        if prior!=second or prior.order!=self.last.order or prior.direction!=self.last.direction:
            return False
        if prior.focus is None:
            return False
        if self.stage<2:
            return prior.focus[:2]==("array",self.last.direction)
        if self.stage<4:
            return prior.focus[0]=="array" and prior.focus[1] in SORT
        return self.stage==4 and prior.focus[:2]==("episode",EPISODES[1])

    def authorize(self, sample, confirmation):
        if self.retired or self.pending or self.stage>4 or not self.match(sample,confirmation):
            self.retired=True
            raise ValueError("VOD_DETAIL_OWNER_UNVERIFIED")
        self.pending=True

    def accept(self, after):
        if self.retired or not self.pending:
            self.retired=True
            raise ValueError("VOD_DETAIL_ACTION_UNVERIFIED")
        self.pending=False
        if self.stage<2:
            expected=(self.last.order,"←" if self.stage==0 else "→")
        elif self.stage<4:
            expected=(tuple(reversed(EPISODES)) if self.stage==2 else EPISODES,self.last.direction)
        else:
            raise ValueError("VOD_DETAIL_TRANSITION_DONE")
        if after is None or (after.order,after.direction)!=expected:
            self.retired=True
            raise ValueError("VOD_DETAIL_UNCONFIRMED_TRANSITION")
        self.last=after
        self.stage+=1


@contextmanager
def catalog_server(tv, mp4, mkv, *, third_mp4=None):
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        server.fixture=Fixture(origin,mp4,mkv,synthetic_poster(),third_mp4=third_mp4)
        server.journal=Journal()
        port=f"tcp:{server.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield origin,server.journal
        finally:
            try:
                server.shutdown()
                worker.join(timeout=2)
            finally:
                tv["adb"]("reverse","--remove",port,check=False)


MENU=frozenset(("Vod","點播","点播"))
HOME_LABELS={
    "vod":MENU,"live":frozenset(("Live","直播")),"search":frozenset(("Search","搜尋","搜索")),
    "keep":frozenset(("Keep","收藏")),"connect":frozenset(("Connect","連線","连接")),
    "setting":frozenset(("Setting","設定","设置")),
}
MENU_ROW="androidx.leanback.widget.HorizontalGridView"
CATALOG_WINDOWS={name:re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "
                               +re.escape(PKG)+r"/(?:(?:"+re.escape(PKG)+r")?\.ui\.activity\.)"
                               +name+r"\}[ \t]*$")
                 for name in ("HomeActivity","VodActivity","VideoActivity")}
EMPTY_CATEGORY=frozenset(("Nothing here 👀","這裡什麼都沒有 👀","这里什麽都没有 👀"))


def visible(node):
    return bounds(node) is not None and node.get("visible-to-user")!="false"


def in_rect(outer, inner):
    return (outer is not None and inner is not None and outer[0]<=inner[0]<inner[2]<=outer[2]
            and outer[1]<=inner[1]<inner[3]<=outer[3])


def resource(nodes, name):
    return one(n for n in nodes if belongs(n,name) and visible(n))


def exact_text(nodes, name, labels):
    n=one(n for n in nodes if belongs(n,name) and n.get("text") in labels and visible(n))
    return n if n is not None and n.get("enabled")=="true" else None


@dataclass(frozen=True)
class CatalogPick:
    shape: tuple
    label: object=field(compare=False,repr=False)
    owner: object=field(compare=False,repr=False)


def scoped_pick(scope, name, labels, extra):
    # The exact visible label is the tap target; the clickable parent
    # is corroboration, not an alternative unnamed target.
    label=exact_text(scope.iter("node"),name,labels)
    if label is None or not in_rect(bounds(scope),bounds(label)):
        return None
    parents={child:n for n in scope.iter("node") for child in n if child.tag=="node"}
    n=label
    for _ in range(5):
        if (n is scope or n is None or n.get("package")!=PKG or not visible(n)
                or n.get("enabled")!="true"):
            return None
        if n.get("clickable")=="true":
            if not in_rect(bounds(scope),bounds(n)) or not in_rect(bounds(n),bounds(label)):
                return None
            return CatalogPick((*extra,label.get("text"),bounds(scope),bounds(n),bounds(label)),label,n)
        n=parents.get(n)
    return None


@dataclass(frozen=True)
class HomeState:
    surface: tuple
    roles: tuple
    shapes: tuple
    focus: str|None


def home_state(nodes, *, source=SOURCE):
    title=resource(nodes,"title")
    grid=resource(nodes,"recycler")
    if (title is None or title.get("text")!=source or title.get("enabled")!="true" or grid is None
            or bounds(title)[3]>bounds(grid)[1]):
        return None
    pick=scoped_pick(grid,"text",MENU,(bounds(title),))
    if pick is None:
        return None
    all_menu=set(grid.iter("node"))
    # Some accessibility providers expose the underlying RecyclerView
    # class instead of HorizontalGridView. Its exact Leanback row id
    # is still safe when every direct branch below is a named function.
    rows=[n for n in all_menu if n.get("package")==PKG and visible(n)
          and (n.get("class")==MENU_ROW or belongs(n,"row_content"))
          and pick.owner in set(n.iter("node"))]
    row=one(rows)
    if row is None or not in_rect(bounds(grid),bounds(row)):
        return None
    # Every visible direct branch of the same known HorizontalGridView
    # must identify exactly one standard function. An unnamed sibling,
    # nested competing menu or off-row focus cannot authorize a move.
    items=[]
    for branch in row:
        if branch.tag!="node" or not visible(branch):
            continue
        if branch.get("package")!=PKG or not in_rect(bounds(row),bounds(branch)):
            return None
        in_branch=set(branch.iter("node"))
        found=[(role,candidate) for role,labels in HOME_LABELS.items()
               if (candidate:=scoped_pick(row,"text",labels,())) is not None
               and candidate.owner in in_branch]
        if len(found)!=1 or found[0][1].owner.get("focusable")!="true":
            return None
        role,candidate=found[0]
        items.append((role,candidate))
    items.sort(key=lambda item:bounds(item[1].owner)[0])
    roles=tuple(role for role,_ in items)
    if not roles or roles[0]!="vod" or roles!=tuple(role for role in HOME_LABELS if role in roles):
        return None
    boxes=[bounds(i.owner) for _,i in items]
    if any(a[2]>b[0] or min(a[3],b[3])-max(a[1],b[1])<1 for a,b in zip(boxes,boxes[1:])):
        return None
    focuses=[n for n in nodes if n.get("focused")=="true"]
    focus=one(focuses)
    role=None
    if focus is title and title.get("focusable")=="true":
        role="title"
    else:
        role=next((role for role,candidate in items if focus is candidate.owner),None)
    return HomeState((bounds(title),bounds(grid),bounds(row)),roles,tuple(p.shape for _,p in items),role)


def current_window(tv,activity):
    lines=[line for line in tv["shell"]("dumpsys","window").splitlines()
           if line.lstrip().startswith("mCurrentFocus=")]
    hit=CATALOG_WINDOWS[activity].fullmatch(lines[0]) if len(lines)==1 else None
    return hit[1] if hit is not None else None


def dpad_key(tv,key,reason="VOD_HOME_KEY_ACK_UNAVAILABLE"):
    # One completed shell dispatch (not acceptance by the app). Anything
    # ambiguous ends the trial; no alternate gesture or second activation.
    status=tv["shell"]("input","dpad","keyevent","KEYCODE_"+key,timeout=6,check=False)
    tv["require"](status.returncode==0 and isinstance(status.stdout,str) and not status.stdout.strip(),reason)


def acquire_home_vod(tv, inspect, verify, report):
    req=tv["require"]
    prior=tv["wait"](inspect,"VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",12)
    confirm=inspect()
    req(confirm is not None and confirm==prior,"VOD_HOME_MENU_CHANGED")
    report("HOME_SOURCE_MENU")
    anchor=prior
    # Five normal neighbours and at most one title-to-row move.
    for _ in range(7):
        req(prior.focus is not None,"VOD_HOME_FOCUS_UNWITNESSED")
        if prior.focus=="vod":
            report("HOME_VOD_FOCUS")
            return
        if prior.focus=="title":
            key,want="DPAD_DOWN",None
        else:
            i=prior.roles.index(prior.focus)
            req(i>0,"VOD_HOME_FOCUS_UNWITNESSED")
            key,want="DPAD_LEFT",prior.roles[i-1]
        verify()
        dpad_key(tv,key)
        after=inspect()
        req(after is not None and after.surface==anchor.surface and after.roles==anchor.roles and
            (after.focus in after.roles if want is None else after.focus==want),
            "VOD_HOME_FOCUS_MOVE_UNWITNESSED")
        confirm=inspect()
        req(confirm is not None and confirm==after,"VOD_HOME_MENU_CHANGED")
        prior=after
    raise tv["Stop"]("VOD_HOME_NAVIGATION_BOUND")


@dataclass(frozen=True)
class CategoryState:
    layout: tuple
    card: CatalogPick
    focus: str|None


def category_card(nodes, *, category=CATEGORY, show=SHOW):
    pager=resource(nodes,"pager")
    if pager is None:
        return "LAYOUT",None
    underneath=set(pager.iter("node"))
    header=resource((n for n in nodes if n not in underneath),"recycler")
    if header is None:
        return "LAYOUT",None
    tab=exact_text(header.iter("node"),"text",{category})
    if tab is None or not in_rect(bounds(header),bounds(tab)):
        return "TAB",None
    grid=resource(underneath,"recycler")
    empty=exact_text(underneath,"text",EMPTY_CATEGORY)
    if grid is None and empty is not None and in_rect(bounds(pager),bounds(empty)):
        return "EMPTY",None
    if grid is None or not in_rect(bounds(pager),bounds(grid)) or empty is not None:
        return "LAYOUT",None
    card=scoped_pick(grid,"name",{show},(bounds(header),bounds(tab),bounds(pager)))
    if card is None or card.owner.get("focusable")!="true":
        return "CARD",None
    # Exact single active view: a selected category or another visible card
    # is not the focused exact card. Never infer focus from a touch position.
    here=one(n for n in nodes if n.get("focused")=="true")
    focus=("card" if here is card.owner else "tab" if here is tab and tab.get("focusable")=="true" else None)
    return "READY",CategoryState((bounds(header),bounds(tab),bounds(pager),bounds(grid)),card,focus)


@dataclass(frozen=True)
class DetailOwner:
    pid: str
    window: str

    def verify(self,tv,phase):
        # Keep the shell's real Window token and process from the original
        # category entry. Never reacquire either at a later read or key.
        tv["require"](tv["shell"]("pidof",PKG)==self.pid,phase+"_PID")
        tv["require"](current_window(tv,"VideoActivity")==self.window,phase+"_WINDOW")


def catalog_navigation(tv, journal, report, *, source=SOURCE, category=CATEGORY, show=SHOW):
    req=tv["require"]
    pid=tv["shell"]("pidof",PKG)
    req(re.fullmatch(r"[1-9][0-9]{0,9}",pid),"VOD_CATALOG_PID")
    def owns(activity):
        return current_window(tv,activity) and tv["shell"]("pidof",PKG)==pid
    def owned_window(activity, token):
        req(current_window(tv,activity)==token and tv["shell"]("pidof",PKG)==pid,
            "VOD_CATALOG_OWNER_CHANGED")
    def gate(kind,reason):
        try:
            return journal.gate(kind)
        except ValueError:
            raise tv["Stop"](reason) from None

    window=current_window(tv,"HomeActivity")
    req(window is not None,"VOD_HOME_WINDOW_UNWITNESSED")
    def verify_home():
        owned_window("HomeActivity",window)
    def inspect_home():
        verify_home()
        actual=home_state(tv["ui"](),source=source)
        verify_home()
        return actual

    acquire_home_vod(tv,inspect_home,verify_home,report)
    verify_home()
    category_gate=gate("category","VOD_CATEGORY_PREEXISTING")
    dpad_key(tv,"DPAD_CENTER")
    tv["wait"](lambda:owns("VodActivity"),"VOD_CATALOG_NOT_OPEN",12)
    report("CATALOG_OPEN")
    tv["wait"](lambda:owns("VodActivity") and journal.follows("category",category_gate),
               "VOD_CATEGORY_RESPONSE_UNWITNESSED",12)
    report("CATEGORY_RESPONSE")

    category_window=current_window(tv,"VodActivity")
    req(category_window is not None,"VOD_CATALOG_OWNER_CHANGED")
    def verify_card():
        owned_window("VodActivity",category_window)

    last="LAYOUT"
    def card():
        nonlocal last
        verify_card()
        last,result=category_card(tv["ui"](),category=category,show=show)
        verify_card()
        return result
    try:
        first=tv["wait"](card,"VOD_CATEGORY_CARD_WAIT",12)
    except tv["Stop"] as error:
        if str(error)!="VOD_CATEGORY_CARD_WAIT":
            raise
        reason={"LAYOUT":"VOD_CATEGORY_LAYOUT_UNWITNESSED","TAB":"VOD_CATEGORY_TAB_UNWITNESSED",
                "EMPTY":"VOD_CATEGORY_APP_EMPTY","CARD":"VOD_CATEGORY_CARD_UNWITNESSED"}[last]
        if last=="CARD" and journal.follows("category_poster",category_gate):
            reason="VOD_CATEGORY_POSTER_REQUESTED_CARD_UNWITNESSED"
        raise tv["Stop"](reason) from None
    confirmed=card()
    req(confirmed is not None and confirmed==first,"VOD_CATEGORY_CARD_CHANGED")
    report("CATEGORY_EXACT_CARD")
    req(confirmed.focus in ("tab","card"),"VOD_CATEGORY_CARD_FOCUS_UNWITNESSED")
    if confirmed.focus=="tab":
        verify_card()
        dpad_key(tv,"DPAD_DOWN","VOD_CARD_KEY_ACK_UNAVAILABLE")
        focused=card()
        req(focused is not None and focused.layout==confirmed.layout and focused.focus=="card",
            "VOD_CATEGORY_CARD_FOCUS_MOVE_UNWITNESSED")
        req(card()==focused,"VOD_CATEGORY_CARD_CHANGED")
    report("CATEGORY_CARD_FOCUS")
    verify_card()
    detail_gate=gate("detail","VOD_DETAIL_PREEXISTING")
    dpad_key(tv,"DPAD_CENTER","VOD_CARD_KEY_ACK_UNAVAILABLE")
    token=tv["wait"](lambda:current_window(tv,"VideoActivity") if tv["shell"]("pidof",PKG)==pid else None,
                     "VOD_DETAIL_SCREEN_UNWITNESSED",15)
    owner=DetailOwner(pid,token)
    owner.verify(tv,"VOD_DETAIL_OWNER_CHANGED")
    report("DETAIL_OPEN")
    def fresh_response():
        owner.verify(tv,"VOD_DETAIL_OWNER_CHANGED")
        return journal.follows("detail",detail_gate)
    tv["wait"](fresh_response,"VOD_DETAIL_RESPONSE_UNWITNESSED",12)
    owner.verify(tv,"VOD_DETAIL_OWNER_CHANGED")
    report("DETAIL_RESPONSE")
    return owner


def show_catalog(tv, origin, journal, report, *, before_catalog=None):
    req=tv["require"]
    tv["settings"]()
    tv["open_option"]("vod")
    entry=tv["playlist_entry"]("VOD_BEFORE_INPUT")
    # The fixture is scoped to a disposable fresh app. Refuse if this
    # editor belongs to a non-empty different origin.
    addr=origin+CONFIG
    empty={"", "Please enter the config…", "請輸入配置…", "请输入配置…"}
    req(entry.get("text","") in (empty|{addr}),"VOD_SOURCE_INPUT_NOT_FRESH")
    if entry.get("text","")!=addr:
        tv["tap"](entry)
        tv["shell"]("input","text","h")
        tv["shell"]("input","text",addr[7:])
    req(tv["playlist_entry"]("VOD_AFTER_INPUT").get("text")==addr,"VOD_SOURCE_NOT_CONFIRMED")
    tv["open_option"]("positive")
    tv["wait"](lambda:journal.has("config"),"VOD_NO_CONFIG_RESPONSE",15)
    tv["key"]("BACK")
    tv["wait"](lambda:tv["focus"]("HomeActivity") and journal.has("home"),"VOD_NOT_ON_OWNED_HOME",20)
    if before_catalog is not None:
        before_catalog()
        req(tv["focus"]("HomeActivity"),"VOD_PREPLAY_NO_HOME")
    return catalog_navigation(tv,journal,report)


def choose_dpad(tv, inspect, target_row, names):
    """All controls are exact names in known rows. No menu drives blind playback."""
    req=tv["require"]
    target_i=ALLOWED_ROWS.index(target_row)
    for _ in range(7):
        got=inspect()
        req(got is not None and got.focus is not None,"VOD_NO_OWNED_DETAIL_FOCUS")
        row,text,rect=got.focus
        req(row in ALLOWED_ROWS,"VOD_NO_OWNED_DETAIL_FOCUS")
        if row==target_row and text in names:
            pair=inspect()
            req(pair==got,"VOD_TARGET_NOT_STABLE")
            return got,pair
        old=ALLOWED_ROWS.index(row)
        if row!=target_row:
            key="DPAD_DOWN" if old<target_i else "DPAD_UP"
        elif row=="array":
            # Both actions have owned geometry before using horizontal navigation.
            destination=got.shape[3] if names==SORT else got.shape[4]
            req(text in (*SORT,*DIR,"1-3") and rect[0]!=destination[0],"VOD_ARRAY_FOCUS_UNKNOWN")
            key="DPAD_LEFT" if rect[0]>destination[0] else "DPAD_RIGHT"
        elif row=="episode" and text in EPISODES and len(names)==1:
            wanted=next(iter(names))
            key="DPAD_LEFT" if got.order.index(text)>got.order.index(wanted) else "DPAD_RIGHT"
        else:
            raise tv["Stop"]("VOD_UNHANDLED_FOCUS")
        tv["key"](key)
        after=inspect()
        req(after is not None and after.focus is not None and after.focus!=got.focus
            and (after.order,after.direction)==(got.order,got.direction),"VOD_NAVIGATION_UNCONFIRMED")
        next_row,_,next_box=after.focus
        req(next_row in ALLOWED_ROWS,"VOD_NAVIGATION_UNCONFIRMED")
        new=ALLOWED_ROWS.index(next_row)
        if row!=target_row:
            req(old<new<=target_i if key=="DPAD_DOWN" else target_i<=new<old,"VOD_NAVIGATION_UNCONFIRMED")
        else:
            req(old==new and (next_box[0]>rect[0] if key=="DPAD_RIGHT" else next_box[0]<rect[0]),
                "VOD_NAVIGATION_UNCONFIRMED")
    raise tv["Stop"]("VOD_TARGET_NOT_REACHED")


def observed_episode(raw, label, proof, *, paused=False, ended=False):
    if label not in EPISODES or (paused and ended):
        return None
    hits=list(re.finditer(r"(?m)^[ \t]*package=([^\r\n]*)\r?$",raw))
    wanted=[i for i,line in enumerate(hits) if line[1].strip()==PKG]
    if len(wanted)!=1:
        return None
    i,=wanted
    section=raw[hits[i].end():(hits[i+1].start() if i+1<len(hits) else len(raw))]
    lines=re.findall(r"(?m)^[ \t]*metadata: [^\n]*?\bdescription=([^\r\n]*)\r?$",section)
    if len(lines)!=1:
        return None
    fields=[value.strip() for value in lines[0].split(",")]
    if not fields or fields[0]!=SHOW or (set(fields[1:])&set(EPISODES))!={label}:
        return None
    sample=proof["parse"](raw,SHOW)
    if ended:
        # Media3 1.11.1 LegacyConversions maps STATE_ENDED to legacy STOPPED.
        # Never interpret PAUSED or a missing session as natural EOF.
        valid=sample.status=="STOPPED" and sample.title=="TITLE_MATCH"
    else:
        valid=(sample.status=="PAUSED" and sample.title=="TITLE_MATCH") if paused else proof["same_control_target"](sample)
    if (not valid or sample.owner is None or (sample.active is not True and not ended)
            or sample.record_tag is None or sample.position is None or sample.updated is None):
        return None
    return sample


def advance_episode(tv, proof, label, owner, request):
    anchor=None
    def two():
        nonlocal anchor
        owner.verify(tv,"VOD_PLAY_OWNER_CHANGED")
        if not request():
            return False
        sample=observed_episode(tv["shell"]("dumpsys","media_session"),label,proof)
        owner.verify(tv,"VOD_PLAY_OWNER_CHANGED")
        now=time.monotonic()
        if sample is None:
            return False
        tv["require"](sample.owner[0]==int(owner.pid),"VOD_RECORD_OWNER_MISMATCH")
        if anchor is None:
            anchor=(sample,now)
            return False
        first,stamp=anchor
        tv["require"]((sample.owner,sample.record_tag)==(first.owner,first.record_tag),"VOD_RECORD_REPLACED")
        return proof["publication_pair"](first,sample,now-stamp)=="POSITION_ADVANCED"
    tv["wait"](two,"VOD_EPISODE_NOT_ADVANCING",20)


def direct_detail(tv, owner, controls, note=lambda _:None):
    # The detail screen already has an exact app Activity/window token and
    # process from the catalog action. The scoped helper is read-only and
    # adds same-window UiAutomation structure, never an idle tree dump.
    registration=None
    reported_registration=False
    def verify():
        owner.verify(tv,"VOD_DETAIL_OWNER_CHANGED")
    def inspect():
        nonlocal registration,reported_registration
        verify()
        answer=controls("VOD_DETAIL",timeout=8)
        verify()
        if not answer:
            reason=getattr(answer,"reason","VOD_DETAIL_NOT_READY")
            if reason=="VOD_DETAIL_NOT_READY":return None
            if reason not in ("VOD_DETAIL_CHANGED","VOD_DETAIL_UNAVAILABLE","PROTOCOL","COMMAND_FAILED"):
                reason="VOD_DETAIL_HELPER_REFUSED"
            raise tv["Stop"](reason)
        view=answer.detail
        tv["require"](view is not None and type(view.window) is int and view.window>0,
                      "VOD_DETAIL_HELPER_REFUSED")
        # One `am instrument` connection at a time. Android 11 may remove
        # and re-register the same Activity's accessibility connection, so
        # its accessibility ID is meaningful in the helper's two samples,
        # not as a persistent WindowManager token across helper sessions.
        if registration is not None and registration!=view.window and not reported_registration:
            note("ACCESSIBILITY_REGISTRATION_CHANGED")
            reported_registration=True
        registration=view.window
        return Detail(view.order,view.direction,view.focus,view.shape)
    def key(name):
        verify()
        dpad_key(tv,name,"VOD_DETAIL_KEY_ACK_UNAVAILABLE")
    return inspect,key


def prime_detail(tv, first, inspect, key, report):
    if first.focus is None or first.focus[:2]!=("video",""):
        return
    # The real renderDetail path focuses the preview itself, whose TV
    # layout explicitly targets the flag row on Down for this one fixture.
    req=tv["require"]
    req(inspect()==first,"VOD_DETAIL_PREVIEW_CHANGED")
    key("DPAD_DOWN")
    seen=inspect()
    req(seen is not None and seen.focus is not None and seen.focus[0]=="flag" and
        (seen.order,seen.direction)==(first.order,first.direction),"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED")
    req(inspect()==seen,"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED")
    report("DETAIL_FLAG_FOCUS")


def run(tv, proof, mp4, mkv, report, *, controls, note=lambda _:None):
    # tv-ci-media-proof.parse must explicitly allow this one synthetic title.
    with catalog_server(tv,mp4,mkv) as (origin,journal):
        owner=show_catalog(tv,origin,journal,report)
        inspect,key=direct_detail(tv,owner,controls,note)
        navigation={**tv,"key":key}
        start=tv["wait"](inspect,"VOD_INITIAL_ORDER_UNAVAILABLE",12)
        trial=Rehearsal(start)
        report("CATALOG_DETAIL")
        prime_detail(tv,start,inspect,key,report)
        # Render both play directions and both list orders, with live focus
        # readback and one activation per change; no blind repeat on failure.
        for stage in ("PLAY_REVERSE","PLAY_FORWARD","SORT_REVERSE","SORT_FORWARD"):
            names={trial.last.direction} if stage.startswith("PLAY") else SORT
            prior,after=choose_dpad(navigation,inspect,"array",names)
            trial.authorize(prior,after)
            key("DPAD_CENTER")
            tv["wait"](lambda:((s:=inspect()) is not None and
                (s.direction,s.order)!=(trial.last.direction,trial.last.order)),"VOD_DETAIL_UNCHANGED",8)
            trial.accept(inspect())
            report(stage)
        prior,after=choose_dpad(navigation,inspect,"episode",{EPISODES[1]})
        trial.authorize(prior,after)
        gate=journal.gate(MEDIA[1])
        key("DPAD_CENTER")
        advance_episode(tv,proof,EPISODES[1],owner,lambda:journal.follows(MEDIA[1],gate))
        report("EPISODE_TWO_PLAYING")
        tv["exit_player"]("TV","VOD_DETAIL")
