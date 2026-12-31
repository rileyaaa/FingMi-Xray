"""V06 synthetic TV catalog-isolation sidecar. There is no device-launch CLI."""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,re,runpy,socket,threading,time
import xml.etree.ElementTree as ET

RELEASE=runpy.run_path(str(Path(__file__).with_name("session-release.py")))

CASE="V06_PROFILE"
PKG="com.fongmi.android.tv"
STEPS=("A_POSITION_STORED","B_FRESH_PLAYBACK","B_DISTINCT_POSITION_AND_HISTORY",
       "TWO_PROFILE_FAVORITES","A_HISTORY_RESUMES","NORMAL_EXIT")
PROFILES=("north","south")
NAMES={"north":"Atlas North TV","south":"Atlas South TV"}
MOVIE="Atlas Series 593"
TITLE="Atlas Movies"
SAME_KEY="atlas-profile-shared"
SAME_ID="atlas-series"
BOOT="/atlas-profiles.json"
CLIP="/clip.mp4"
PINS={"north":("synthetic-sidecar-neutral.mp4",27184,"392eccb303def67baa34f631e9d7cd3ff0feb89c7e80d0fbf0c06c00055c487b"),
      "south":("tv593-ordinary-speed-clock.mp4",182910,"53cb420b722426303bf5b0a625c94509b9bd253b4ce2e3ef0d402d7815556c1b")}
EPISODE={"north":"Atlas Episode One","south":"Atlas Episode Two"}
# The existing SDK30 VOD_DETAIL helper recognizes all three fixed episode
# controls and their sort/direction row, never a single-item approximation.
DETAIL_EPISODES=("Atlas Episode One","Atlas Episode Two","Atlas Episode Three")
ALTERNATES=("/unused-one.mp4","/unused-two.mp4","/unused-three.mp4")
MIN_SECONDS=875
MAX_SECONDS=1120
RESERVE=60
ENTRY={"","Please enter the config…","請輸入配置…","请输入配置…"}

class Refused(ValueError):pass
def need(test,code):
    if not test:raise Refused("V06_PROFILE_"+code)

def data(obj):return json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode("ascii")

def clips_from_checkout(media_source):
    """Reuse two existing public, synthetic QA clips; do not stage new binaries."""
    root=Path(media_source).resolve(strict=True)
    source=root/"fixtures"
    need(source.is_dir() and source.resolve(strict=True)==source,"FIXTURE_SOURCE")
    found={}
    for profile,(file,length,digest) in PINS.items():
        p=source/file
        need(not p.is_symlink() and p.is_file() and p.stat().st_size==length,"FIXTURE_SOURCE")
        with p.open("rb") as channel:
            body=channel.read(length+1)
        need((len(body),sha256(body).hexdigest())==(length,digest),"FIXTURE_INPUT")
        found[profile]=body
    return found

class Journal:
    def __init__(self,vod):
        self.sites={p:vod["Journal"]() for p in PROFILES}
        self.lock=threading.Lock()
        self.events=[]
    def gate(self):return time.monotonic_ns()
    def begin(self,profile,name):
        seq=self.gate()
        with self.lock:
            if len(self.events)>=192:raise Refused("V06_PROFILE_WIRE_BOUNDS")
            at=len(self.events);self.events.append((profile,name,seq,None))
        return at
    def done(self,at):
        with self.lock:
            p,name,first,_=self.events[at]
            self.events[at]=(p,name,first,self.gate())
    def observed(self,profile,name,gate):
        with self.lock:
            hits=[(p,start,end) for p,k,start,end in self.events if start>gate and k==name]
            return any(p==profile and end is not None and end>start for p,start,end in hits) and all(p==profile for p,_,_ in hits)
    def settled(self,profile,name,gate):
        # A receiver can finish reading just before the server records its
        # flushed body. Wait for that exact event, never credit a start.
        cut=time.monotonic()+.8
        while True:
            if self.observed(profile,name,gate):return True
            if time.monotonic()>=cut:return False
            time.sleep(.01)

class Fixture:
    def __init__(self,origin,clips,vod):
        self.origin=origin
        self.clips=clips
        self.poster=vod["synthetic_poster"]()
        self.config=data({"urls":[{"name":NAMES[p],"url":origin+"/"+p+"/config.json"} for p in PROFILES]})
    def resolve(self,verb,raw,span):
        if verb!="GET" or not isinstance(raw,str) or len(raw)>260 or not raw.isascii():
            return None
        if raw==BOOT and not span:return "depot","depot",self.config,"application/json",200,None
        m=re.fullmatch(r"/(north|south)(/[^?#]*)(?:\?([^#]*))?",raw)
        if not m:return None
        p,path,qs=m.groups()
        def value(kind,value):
            return p,kind,data(value),"application/json",200,None
        if path=="/config.json" and qs is None and not span:
            return value("config",{"sites":[{"key":SAME_KEY,"name":NAMES[p],"type":1,
                         "api":self.origin+"/"+p+"/api.json","searchable":1}]})
        if path in ("/poster.png","/category.png") and qs is None and not span:
            return p,"poster" if path=="/poster.png" else "category_poster",self.poster,"image/png",200,None
        if path in (CLIP,*ALTERNATES) and qs is None:
            ep=DETAIL_EPISODES[ALTERNATES.index(path)] if path in ALTERNATES else None
            if ep==EPISODE[p]:return None
            kind="media" if path==CLIP else "alternate_media"
            blob=self.clips[p]
            if not span:return p,kind,blob,"video/mp4",200,None
            hit=re.fullmatch(r"bytes=([0-9]{1,9})-([0-9]{0,9})",span)
            if not hit:return None
            a=int(hit[1]);b=min(int(hit[2]) if hit[2] else len(blob)-1,len(blob)-1)
            if not a<=b:return None
            return p,kind,blob[a:b+1],"video/mp4",206,f"bytes {a}-{b}/{len(blob)}"
        if path!="/api.json" or span:return None
        from urllib.parse import parse_qsl
        try:
            items=parse_qsl(qs or "",strict_parsing=True,max_num_fields=4)
        except ValueError:return None
        q=dict(items)
        if len(q)!=len(items):return None
        card={"vod_id":SAME_ID,"vod_name":MOVIE,"vod_remarks":"Synthetic atlas shelf",
              "vod_pic":self.origin+"/"+p+"/poster.png","type_id":"1","type_name":TITLE}
        if not q:which="home"
        elif q=={"ac":"detail","t":"1","pg":"1"}:
            which="category"
            card["vod_pic"]=self.origin+"/"+p+"/category.png"
        elif q=={"ac":"detail","ids":SAME_ID}:
            which="detail"
            default=EPISODE[p]
            ordered=(default,*(label for label in DETAIL_EPISODES if label!=default))
            # Keep each ordinary control independently addressable. The two
            # non-target URLs reuse existing bytes, but are never accepted as
            # proof of the chosen episode; ordinary preloading is not proof.
            entries=[(label,CLIP if label==default else ALTERNATES[DETAIL_EPISODES.index(label)])
                     for label in ordered]
            card.update(vod_content="Private synthetic fixture",vod_play_from="Atlas Profile",
                        vod_play_url="#".join(label+"$"+self.origin+"/"+p+path for label,path in entries))
        else:return None
        return value(which,{"class":[{"type_id":"1","type_name":TITLE}],
                            "page":1,"pagecount":1,"limit":10,"total":1,"list":[card]})

class Wire(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(2)
    def do_HEAD(self):self.send_error(405)
    def do_GET(self):
        spans=self.headers.get_all("Range",[])
        doc=self.server.fixture.resolve(self.command,self.path,spans[0] if len(spans)==1 else "invalid" if spans else None)
        if doc is None:self.send_error(404);return
        p,name,body,kind,status,span=doc
        try:
            token=self.server.journal.begin(p,name);remote=time.monotonic()
            sub=self.server.journal.sites.get(p)
            if sub:sub.start_catalog(name,remote)
            self.send_response(status)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store")
            self.send_header("Connection","close")
            if span:self.send_header("Content-Range",span)
            self.end_headers()
            self.wfile.write(body);self.wfile.flush()
            self.close_connection=True
            if name=="media" and len(body)<128:return
            self.server.journal.done(token)
            if sub:sub.complete(name,remote)
        except (Refused,OSError,TimeoutError):return

@contextmanager
def server(vod,clips):
    journal=Journal(vod)
    with ThreadingHTTPServer(("127.0.0.1",0),Wire) as listener:
        origin=f"http://127.0.0.1:{listener.server_port}"
        listener.fixture=Fixture(origin,clips,vod);listener.journal=journal
        worker=threading.Thread(target=listener.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        try:yield origin,listener.server_port,journal
        finally:
            listener.shutdown();worker.join(timeout=2)
            need(not worker.is_alive(),"SERVER_CLEANUP")

@contextmanager
def reverse(tv,port):
    adb=tv["adb"]
    own="tcp:"+str(port)
    before=adb("reverse","--list",timeout=4)
    need(type(before) is str and not before.strip(),"REVERSE_ALREADY_USED")
    try:
        adb("reverse","--no-rebind",own,own,timeout=4)
        cur=adb("reverse","--list",timeout=4).split()
        need(len(cur)==3 and cur[1:]==[own,own],"REVERSE_UNWITNESSED")
        yield
    finally:
        cur=adb("reverse","--list",timeout=4).split()
        if len(cur)==3 and cur[1:]==[own,own]:adb("reverse","--remove",own,timeout=4)
        need(adb("reverse","--list",timeout=4)==before,"REVERSE_CLEANUP")

@dataclass(frozen=True)
class Playback:
    pid:str
    window:str
    record:str
    profile:str
    episode:str
    first:int
    position:int
    media_user:int=0

def record(value,p):
    return (type(value) is Playback and value.profile==p and value.episode==EPISODE[p] and
            re.fullmatch(r"[1-9][0-9]{0,9}",value.pid) and value.window and value.record and
            type(value.first) is int and type(value.position) is int and 0<=value.first<value.position<=75000)

def stages(g,j,origin,report):
    """Observation order. A normal adapter must provide each real screen/window witness."""
    t=j.gate();g.setup(origin+BOOT)
    g.home("north")
    need(j.settled("depot","depot",t) and j.settled("north","home",t),"BOOT_BODY_UNWITNESSED")
    t=j.gate();a=g.fresh("north",18000,24500,t)
    need(record(a,"north") and a.first<=4500 and 18000<=a.position<=24500 and j.settled("north","detail",t)
         and j.settled("north","media",t),"A_POSITION_UNWITNESSED")
    g.home_history("north")
    report(STEPS[0])
    t=j.gate();g.switch("north","south");g.home("south")
    need(j.settled("south","home",t),"B_SWITCH_BODY_UNWITNESSED")
    t=j.gate();b=g.fresh("south",3000,8500,t)
    need(record(b,"south") and b.pid==a.pid and b.window!=a.window and b.first<=4500
         and j.settled("south","detail",t) and j.settled("south","media",t),"B_NOT_FRESH")
    report(STEPS[1])
    need(3000<=b.position<=8500 and a.position-b.position>=9500,"B_POSITION_UNWITNESSED")
    g.home_history("south");report(STEPS[2])
    need(g.favorites("south")==PROFILES,"FAVORITES_SCOPE_UNWITNESSED")
    report(STEPS[3])
    t=j.gate();g.switch("south","north");g.home("north")
    need(j.settled("north","home",t),"A_SWITCH_BODY_UNWITNESSED")
    g.home_history("north")
    t=j.gate();z=g.resume("north",t)
    need(record(z,"north") and z.pid==a.pid and z.window not in (a.window,b.window)
         and a.position-1800<=z.first<=a.position+4500 and z.first>b.position+7200
         and j.settled("north","detail",t) and j.settled("north","media",t),"A_RESUME_UNWITNESSED")
    report(STEPS[4])
    need(g.finish("north") is True and g.favorites("north")==PROFILES,"NORMAL_EXIT_UNWITNESSED")
    report(STEPS[5]);return True

def release_snapshot(raw,proof,playback):
    # API30 MediaSessionService emits AudioPlayerStateMonitor only *after*
    # the full user stack. A truncated mock/ADB dump showing an empty
    # stack, or a global-priority/secondary-user record, cannot prove release.
    if type(raw) is not str or not 0<len(raw)<=700000 or "\0" in raw:return None
    lines=raw.splitlines()
    if (lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or
            [line for line in lines if line.startswith("Global priority session is ")]!=["Global priority session is null"] or
            lines.count("User Records:")!=1 or
            [line for line in lines if line.startswith("Record for full_user=")]!=["Record for full_user=0"] or
            lines.count("Audio playback (lastly played comes first)")!=1):return None
    stacks=[(i,m) for i,line in enumerate(lines) if
            (m:=re.fullmatch(r"  Sessions Stack - have (0|[1-9][0-9]{0,3}) sessions:",line))]
    if len(stacks)!=1:return None
    (stack,n),=stacks
    footer=lines.index("Audio playback (lastly played comes first)")
    if not (lines.index("Global priority session is null")<lines.index("User Records:")<
            lines.index("Record for full_user=0")<stack<footer):return None
    packages=[i for i,line in enumerate(lines) if re.fullmatch(r"[ \t]*package=[A-Za-z0-9_.]+[ \t]*",line)]
    if len(packages)!=int(n[1]) or any(not stack<i<footer for i in packages):return None
    item=proof["parse"](raw,MOVIE)
    if item.status=="SESSION_MISSING":return ("MISSING",)
    if (item.status in ("STOPPED","NONE") and item.active is False and
            item.owner is not None and item.owner[0]==int(playback.pid) and
            item.record_tag==playback.record):
        return ("STOPPED",item.owner,item.record_tag)
    return None


def release_observation(raw,proof,playback):
    """Only a finite reason for a failed witness; never a new success path."""
    result=release_snapshot(raw,proof,playback)
    if result:return result,"RELEASE_ACCEPTED"
    if type(raw) is not str or not 0<len(raw)<=700000 or "\0" in raw:
        return None,"DUMP_INVALID"
    lines=raw.splitlines()
    if lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("Audio playback (lastly played comes first)")!=1:
        return None,"DUMP_BOUNDARY"
    if ([line for line in lines if line.startswith("Global priority session is ")]!=["Global priority session is null"] or
            lines.count("User Records:")!=1 or
            [line for line in lines if line.startswith("Record for full_user=")]!=["Record for full_user=0"]):
        return None,"STACK_OWNER"
    if (len([x for x in lines if x.startswith("    token=")])==1 and
            len([x for x in lines if x.startswith("    controller=")])==1 and
            len([x for x in lines if re.fullmatch(r"      playbackActive=(?:true|false)",x)])==1):
        return None,"SESSION2_RECORD_PRESENT"
    item=proof["parse"](raw,MOVIE)
    if item.status=="SESSION_MISSING":return None,"STACK_STRUCTURE"
    if item.status=="SESSION_AMBIGUOUS":return None,"OWNED_RECORD_AMBIGUOUS"
    if item.owner is None or item.owner[0]!=int(playback.pid) or item.record_tag!=playback.record:
        return None,"OWNED_RECORD_CHANGED"
    if item.status=="PLAYING":return None,"OWNED_RECORD_PLAYING"
    if item.status=="PAUSED":return None,"OWNED_RECORD_PAUSED"
    if item.status in ("STOPPED","NONE") and item.active is True:return None,"OWNED_RECORD_IDLE_ACTIVE"
    if item.status in ("STOPPED","NONE") and item.active is False:return None,"STACK_STRUCTURE"
    return None,"OWNED_RECORD_STATE_UNKNOWN"


def service_observation(raw):
    # Android 11 ActiveServices dumps the current per-user ServiceRecord
    # before the app/started/connections fields. Do not mistake old ANR or
    # a pending/restarting record for a running own PlaybackService.
    if type(raw) is not str or not 0<len(raw)<=100000 or "\0" in raw:return "SERVICE_NOT_WITNESSED"
    lines=raw.splitlines()
    if lines[0]!="ACTIVITY MANAGER SERVICES (dumpsys activity services)" or any(
            x.startswith("  Last ANR service:") for x in lines):return "SERVICE_NOT_WITNESSED"
    active=None
    matches=[]
    for i,line in enumerate(lines[1:],1):
        if line.startswith("  ") and not line.startswith(("    ","  * ")):
            active = line == "  User 0 active services:"
        if active and re.fullmatch(
                r"  [*] ServiceRecord[{][a-f0-9]+ u0 com[.]fongmi[.]android[.]tv/(?:[.]service[.]PlaybackService|com[.]fongmi[.]android[.]tv[.]service[.]PlaybackService)[}]",line):
            matches.append(i)
    if len(matches)!=1:
        return "SERVICE_NOT_LISTED" if not matches and lines[1:]==["  (nothing)"] else "SERVICE_NOT_WITNESSED"
    i=matches[0]
    if i+2>=len(lines) or not lines[i+1].startswith("    app="):return "SERVICE_NOT_WITNESSED"
    f=re.fullmatch(r"    created=[^ ]+ started=(true|false) connections=(0|[1-9][0-9]{0,3})",lines[i+2])
    if f is None:return "SERVICE_NOT_WITNESSED"
    if lines[i+1]=="    app=null":return "SERVICE_LISTED_NO_PROCESS"
    return {("true",True):"SERVICE_STARTED_AND_BOUND",("true",False):"SERVICE_STARTED",
            ("false",True):"SERVICE_BOUND_ONLY",("false",False):"SERVICE_LISTED_IDLE"}[(f[1],int(f[2])>0)]


def exit_leg(profile,catalog):
    if catalog is None:return "RETURN_A"
    return "FIRST_A" if profile=="north" else "FIRST_B"


@dataclass(frozen=True)
class HistoryFocus:
    card: tuple
    focused: bool
    grid_role: tuple
    toolbar: tuple | None
    toolbar_reported: bool

def same_history_view(before,after):
    if before is None or after is None or before.card[0]!=after.card[0] or before.grid_role!=after.grid_role:
        return False
    old,new=before.card[1],after.card[1]
    if old==new:return True
    # HomeActivity.initEvent() hides the top toolbar when VerticalGridView
    # selects any row other than the first function row. The same recycler
    # expands by precisely that measured toolbar height, not by an arbitrary
    # layout/body change. Card and label remain scoped inside it on both reads.
    bar=before.toolbar
    return (bar is not None and not after.toolbar_reported and after.focused and
            (old[0],old[2],old[3])==(new[0],new[2],new[3]) and
            (bar[0],bar[2],bar[3])==(old[0],old[2],old[1]) and
            bar[1]==new[1]<old[1])

class Normal:
    """Adapter over already attached package-scoped Android 11 QA utilities."""
    def __init__(self,tv,vod,proof,storage,collection,j,pid,cut,controls):
        self.tv,self.v,self.p,self.s,self.k,self.j,self.pid,self.cut,self.controls=tv,vod,proof,storage,collection,j,pid,cut,controls
        self.d=tv["profile_driver"]
        self.latest=None
    def snap(self,kind,win):
        s=self.d.snapshot(PKG,kind)
        return s if s is not None and s.owner==win and self.d.owns(PKG,kind)==win else None
    def stable(self,read,reason,seconds=10):
        a=self.tv["wait"](read,"V06_PROFILE_"+reason,seconds)
        need(read()==a,reason)
        return a
    def menu(self,source,role):
        home=self.d.screen("HomeActivity")
        def read():
            s=self.snap("HomeActivity",home)
            return None if s is None else self.v["home_state"](s.nodes,source=source)
        now=self.stable(read,"HOME_MENU")
        same=(now.surface,now.roles)
        need(role in now.roles,"HOME_ROLE")
        for _ in range(7):
            need(read()==now,"HOME_CHANGED")
            if now.focus==role:
                self.d.key(home,"DPAD_CENTER")
                return home
            if now.focus=="title":key="DPAD_DOWN";want=set(now.roles)
            else:
                need(now.focus in now.roles,"HOME_FOCUS")
                i=now.roles.index(now.focus);dest=now.roles.index(role)
                key="DPAD_RIGHT" if i<dest else "DPAD_LEFT"
                want={now.roles[i+(1 if i<dest else -1)]}
            self.d.key(home,key)
            def moved():
                frame=read()
                if frame is None:return None
                need((frame.surface,frame.roles)==same,"HOME_CHANGED")
                return frame if frame.focus in want else None
            now=self.stable(moved,"HOME_DPAD_NOT_WITNESSED",8)
        raise Refused("V06_PROFILE_HOME_DPAD_LIMIT")
    def field(self,role):
        return lambda n:self.v["belongs"](n,role)
    def setup(self,address):
        need(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}/atlas-profiles[.]json",address),"CONFIG_URL")
        self.menu("FongMi-Xray","setting")
        settings=self.d.screen("SettingActivity")
        self.d.click(self.field("vod"),cls="SettingActivity",anchor=settings)
        def editor():
            s=self.d.snapshot(PKG,"SettingActivity")
            if s is None or s.owner==settings:return None
            n=self.v["one"](n for n in s.nodes if self.field("text")(n) and n.get("class")=="android.widget.EditText")
            if n is None or n.get("focused")!="true" or self.v["resource"](s.nodes,"positive") is None:return None
            return s.owner,n.get("text",""),self.v["bounds"](n)
        base=self.stable(editor,"CONFIG_EDITOR")
        need(base[1] in ENTRY and self.d.owns(PKG)==base[0],"CONFIG_NOT_PRISTINE")
        # The stock ConfigDialog expands an initial h into http://.
        self.tv["shell"]("input","text","h",timeout=4)
        typed=self.stable(lambda:e if (e:=editor()) and e==(base[0],"http://",base[2]) else None,"CONFIG_PREFIX")
        need(self.d.owns(PKG)==typed[0],"CONFIG_OWNER")
        self.tv["shell"]("input","text",address[7:],timeout=4)
        self.stable(lambda:e if (e:=editor()) and e==(base[0],address,base[2]) else None,"CONFIG_TEXT")
        self.d.click(self.field("positive"),cls="SettingActivity",anchor=base[0])
        self.end_settings(settings,"north")
    def end_settings(self,settings,profile):
        def state():
            s=self.snap("SettingActivity",settings)
            x=self.v["resource"](s.nodes,"vodUrl") if s else None
            return NAMES[profile] if x is not None and x.get("text")==NAMES[profile] else None
        self.stable(state,"SETTINGS_SELECTED_PROFILE")
        self.d.back(settings)
        self.home(profile)
    def home(self,profile):
        win=self.d.screen("HomeActivity")
        def read():
            s=self.snap("HomeActivity",win)
            x=self.v["resource"](s.nodes,"title") if s else None
            return win if x is not None and x.get("text")==NAMES[profile] else None
        return self.stable(read,"HOME_SELECTED_PROFILE")
    def switch(self,source,target):
        self.menu(NAMES[source],"setting")
        settings=self.d.screen("SettingActivity")
        self.d.click(self.field("vodHistory"),cls="SettingActivity",anchor=settings)
        def options():
            s=self.d.snapshot(PKG,"SettingActivity")
            if not s or s.owner==settings:return None
            grid=self.v["resource"](s.nodes,"recycler")
            if grid is None:return None
            node=self.v["scoped_pick"](grid,"text",{NAMES[target]},())
            old=self.v["exact_text"](grid.iter("node"),"text",{NAMES[source]})
            return (s.owner,node.shape) if node is not None and old is None else None
        owner,_=self.stable(options,"CONFIG_HISTORY_TARGET")
        self.d.click(lambda n:self.field("text")(n) and n.get("text")==NAMES[target],
                     cls="SettingActivity",anchor=owner)
        self.end_settings(settings,target)
    def history_row(self,profile,home):
        frame=self.snap("HomeActivity",home)
        if frame is None:return None
        grid=self.v["resource"](frame.nodes,"recycler")
        if grid is None:return None
        other=next(x for x in PROFILES if x!=profile)
        need(not any(self.field("remark")(n) and n.get("text")==EPISODE[other] for n in grid.iter("node")),
             "WRONG_PROFILE_IN_HISTORY")
        pick=self.v["scoped_pick"](grid,"remark",{EPISODE[profile]},())
        if pick is None:return None
        title=self.v["exact_text"](pick.owner.iter("node"),"name",{MOVIE})
        site=self.v["exact_text"](pick.owner.iter("node"),"site",{NAMES[profile]})
        if title is None or site is None or pick.owner.get("focusable")!="true":return None
        focused=pick.owner.get("focused")=="true"
        if focused and [n for n in frame.nodes if n.get("focused")=="true"]!=[pick.owner]:return None
        toolbar=self.v["resource"](frame.nodes,"toolbar")
        titlebar=self.v["resource"](frame.nodes,"title")
        if titlebar is not None and titlebar.get("text")!=NAMES[profile]:return None
        bars=self.v["bounds"](toolbar) if toolbar is not None else None
        if not (bars and titlebar is not None and self.v["in_rect"](bars,self.v["bounds"](titlebar))):
            bars=None
        role=(grid.get("resource-id"),grid.get("class"))
        if not all(role):return None
        return HistoryFocus(pick.shape,focused,role,bars,toolbar is not None or titlebar is not None)
    def home_history(self,profile):
        home=self.home(profile)
        return self.stable(lambda:self.history_row(profile,home),"HOME_HISTORY_UNWITNESSED",14)
    def favorites(self,profile):
        home=self.home(profile)
        flow=self.k["CollectionRun"](self.tv,self.v,self.tv["profile_keep"],self.j,self.controls)
        pane=flow.open_keep(self.pid,home[0],profile)
        flow.cards(self.pid,pane,PROFILES)
        flow.normal_back(self.pid,"KeepActivity",pane,"HomeActivity")
        self.home(profile)
        return PROFILES
    def play(self,profile,owner,gate,lower,upper,*,favorite=False):
        label=EPISODE[profile]
        def snap():
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
            raw=self.tv["shell"]("dumpsys","media_session",timeout=4)
            read=self.v["observed_episode"](raw,label,self.p)
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
            if read is None:return None
            need(read.owner[0]==int(self.pid),"MEDIA_PID")
            return read
        early=snap()
        if favorite:
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
            need(self.controls("KP_ADD",timeout=8),"FAVORITE_NOT_COMMITTED")
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
        a=snap()
        if a is None and not self.j.observed(profile,"media",gate):
            inspect,key=self.v["direct_detail"](self.tv,owner,self.controls)
            initial=self.tv["wait"](inspect,"V06_PROFILE_DETAIL_UNWITNESSED",12)
            # Some catalog launches begin playing naturally during UI acquisition.
            # Only select through the witnessed episode control if no live request
            # and no PLAYING snapshot exists immediately before authorization.
            if snap() is None and not self.j.observed(profile,"media",gate):
                self.v["prime_detail"](self.tv,initial,inspect,key,lambda _:None)
                _,after=self.v["choose_dpad"]({**self.tv,"key":key},inspect,"episode",{label})
                if snap() is None and not self.j.observed(profile,"media",gate):
                    need(inspect()==after,"EPISODE_CHANGED")
                    key("DPAD_CENTER")
        a=self.tv["wait"](lambda:(x if (x:=snap()) and self.j.observed(profile,"media",gate) else None),
                          "V06_PROFILE_MEDIA_NOT_PLAYING",20)
        first=a if early is None else early
        need((first.owner,first.record_tag)==(a.owner,a.record_tag) and first.position<=a.position,"FIRST_SESSION_CHANGED")
        start=time.monotonic()
        def moved():
            b=snap()
            if b is None:return None
            need((a.owner,a.record_tag)==(b.owner,b.record_tag),"SESSION_CHANGED")
            return b if self.p["publication_pair"](a,b,time.monotonic()-start)=="POSITION_ADVANCED" else None
        b=self.tv["wait"](moved,"V06_PROFILE_MEDIA_NOT_ADVANCING",8)
        if lower:
            def band():
                b=snap()
                if b is None:return None
                need((a.owner,a.record_tag)==(b.owner,b.record_tag) and b.position<=upper,"SAVE_BAND_EXPIRED")
                return b if b.position>=lower else None
            b=self.tv["wait"](band,"V06_PROFILE_SAVE_POINT_NOT_REACHED",26)
        return Playback(self.pid,owner.window,a.record_tag,profile,label,first.position,b.position,a.owner[2])
    def exit_owned(self,home,owner,catalog=None,*,playback):
        owner.verify(self.tv,"V06_PROFILE_EXIT_OWNER")
        video=self.d.owns(PKG,"VideoActivity")
        need(video and video[0]==owner.window,"EXIT_VIDEO_OWNER")
        # A fullscreen Back returns to the exact detail, not necessarily the
        # previous activity. Once only, then require that real detail before
        # issuing the ordinary finishing Back. No repeated blind BACK.
        full=self.controls("OWNED_FULLSCREEN",timeout=5)
        owner.verify(self.tv,"V06_PROFILE_EXIT_OWNER")
        self.d.back(video)
        if full:
            inspect,_=self.v["direct_detail"](self.tv,owner,self.controls)
            self.stable(inspect,"EXIT_DETAIL_UNWITNESSED",8)
            self.d.back(video)
        if catalog is not None:
            need(self.d.screen("VodActivity")==catalog,"EXIT_CATALOG_OWNER")
            self.d.back(catalog)
        need(self.d.screen("HomeActivity")==home,"EXIT_HOME_OWNER")
        observations=deque(maxlen=3)
        last_playing=None
        consecutive_moves=0
        advanced=False
        leg=exit_leg(playback.profile,catalog)
        def released():
            nonlocal last_playing,consecutive_moves,advanced
            if self.d.owns(PKG,"HomeActivity")!=home:
                last_playing=None
                consecutive_moves=0
                observations.append("HOME_BEFORE_SAMPLE_CHANGED");return None
            raw=self.tv["shell"]("dumpsys","media_session",timeout=4)
            now=time.monotonic()
            if self.d.owns(PKG,"HomeActivity")!=home:
                last_playing=None
                consecutive_moves=0
                observations.append("HOME_AFTER_SAMPLE_CHANGED");return None
            result,category=release_observation(raw,self.p,playback)
            observations.append(category)
            current = self.v["observed_episode"](raw,playback.episode,self.p) if category=="OWNED_RECORD_PLAYING" else None
            if current is None or (current.owner[0],current.record_tag)!=(int(playback.pid),playback.record):
                last_playing=None
                consecutive_moves=0
            elif last_playing is None or last_playing[0].owner!=current.owner:
                last_playing=(current,now)
                consecutive_moves=0
            elif last_playing[0].updated!=current.updated:
                # The first sample could have been published before Back.
                # Require two fresh advances while the original Home is
                # confirmed. The second pair uses wall-time as an anchor.
                verdict=self.p["publication_pair"](last_playing[0],current,now-last_playing[1],
                                      anchored=consecutive_moves>0)
                consecutive_moves=consecutive_moves+1 if verdict=="POSITION_ADVANCED" else 0
                if consecutive_moves>=2:advanced=True
                last_playing=(current,now)
            elif last_playing[0].position!=current.position or last_playing[0].speed!=current.speed:
                last_playing=None
                consecutive_moves=0
            return result
        try:
            self.stable(released,"EXIT_RELEASE_UNWITNESSED",8)
        except Exception as error:
            if str(error)=="V06_PROFILE_EXIT_RELEASE_UNWITNESSED":
                last=next((x for x in reversed(observations) if x!="RELEASE_ACCEPTED"),"NO_STABLE_PAIR")
                if last=="STACK_OWNER" and not advanced:
                    scoped=self.app_release_pair(home,playback)
                    if scoped=="APP_SCOPED_VERIFIED":
                        print("arm64-v8a",CASE,"RELEASE_APP_SCOPED",leg,"VERIFIED",flush=True)
                        return
                    print("arm64-v8a",CASE,"RELEASE_APP_SCOPED_REASON",leg,scoped,flush=True)
                service="SERVICE_NOT_WITNESSED"
                # One read-only public App-scoped system sample. Never take
                # it after the owner changes or at the expense of cleanup.
                try:
                    if self.cut-time.monotonic()>=8 and self.d.owns(PKG,"HomeActivity")==home:
                        raw=self.tv["shell"]("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                        if self.d.owns(PKG,"HomeActivity")==home:
                            service=service_observation(raw)
                except Exception:
                    pass
                clock="CLOCK_ADVANCED_AT_HOME" if advanced else "CLOCK_ADVANCE_NOT_WITNESSED"
                print("arm64-v8a",CASE,"RELEASE_OBSERVATION",leg,last,clock,service,flush=True)
            raise

    def app_release_pair(self,home,playback):
        # An unrelated global/profile session must not keep TV from proceeding,
        # but a complete native dump AND real absent app service are required
        # twice. No keys, no acceptance of owned, incomplete or unknown records.
        started=time.monotonic()
        if self.cut-started<18:return "APP_SCOPED_LOW_BUDGET"
        expected=playback.media_user
        evidence=[]
        for n in range(2):
            if n:time.sleep(.55)
            if time.monotonic()-started>=14:return "APP_SCOPED_TIMEOUT"
            try:
                if self.d.owns(PKG,"HomeActivity")!=home:return "APP_SCOPED_HOME_CHANGED"
                raw=self.tv["shell"]("dumpsys","media_session",timeout=3)
                if self.d.owns(PKG,"HomeActivity")!=home:return "APP_SCOPED_HOME_CHANGED"
                stack=RELEASE["app_absence_status"](raw,expected)
                if stack!="COMPLETE_APP_ABSENT":return stack
                service=self.tv["shell"]("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                if self.d.owns(PKG,"HomeActivity")!=home:return "APP_SCOPED_HOME_CHANGED"
                if service_observation(service)!="SERVICE_NOT_LISTED":return "APP_SCOPED_SERVICE_NOT_ABSENT"
                evidence.append(time.monotonic())
            except Exception:
                return "APP_SCOPED_READ_UNAVAILABLE"
        if len(evidence)==2 and .5<=evidence[1]-evidence[0]<=9 and time.monotonic()-started<14:
            return "APP_SCOPED_VERIFIED"
        return "APP_SCOPED_PAIR_UNSTABLE"

    def fresh(self,profile,lo,hi,gate):
        home=self.home(profile)
        catalog=[]
        def note(phase):
            if phase=="CATALOG_OPEN":catalog.append(self.d.screen("VodActivity"))
        owner=self.v["catalog_navigation"](self.tv,self.j.sites[profile],note,source=NAMES[profile])
        need(len(catalog)==1,"CATALOG_OWNER")
        reading=self.play(profile,owner,gate,lo,hi,favorite=True)
        print("arm64-v8a",CASE,"PRE_BACK_PLAYBACK",exit_leg(profile,catalog[0]),"WITNESSED",flush=True)
        self.exit_owned(home,owner,catalog[0],playback=reading)
        return reading
    def history_focus(self,profile,home,before):
        # Use the same normal TV sequence proven by the standalone History
        # run: first the leftmost VOD function, then one downward move.
        # Returning through Settings can leave focus on the far-right card.
        # That card's Down is not evidence of selecting the sole history item.
        def home_owner():
            need(self.d.owns(PKG,"HomeActivity")==home,"HISTORY_HOME_OWNER_CHANGED")
        def menu():
            home_owner()
            s=self.snap("HomeActivity",home)
            return self.v["home_state"](s.nodes,source=NAMES[profile]) if s else None
        miss="PROFILE_CARD_NOT_WITNESSED"
        def eligible():
            nonlocal miss
            home_owner()
            history=self.history_row(profile,home)
            if history is None:
                miss="PROFILE_CARD_NOT_WITNESSED"
                return None
            # Scope follows the same uniquely identified card on the same
            # exact recycler and window, allowing only the stock toolbar reflow.
            if not same_history_view(before,history):
                miss="PROFILE_CARD_GEOMETRY_CHANGED"
                return None
            if not history.focused:
                miss="OWNED_CARD_NOT_FOCUSED"
                return None
            return history

        if not before.focused:
            self.v["acquire_home_vod"](self.tv,menu,home_owner,lambda _:None)
            ready=self.stable(menu,"HISTORY_DPAD_ANCHOR")
            prior=self.history_row(profile,home)
            need(ready.focus=="vod" and same_history_view(before,prior),"HISTORY_DPAD_ANCHOR")
            if not prior.focused:
                home_owner()
                need(menu()==ready and self.history_row(profile,home)==prior,"HISTORY_TARGET_CHANGED")
                self.d.key(home,"DPAD_DOWN")
                try:
                    found=self.stable(eligible,"HISTORY_FOCUS_NOT_MOVED",8)
                    if found.card[1]!=before.card[1]:
                        print("arm64-v8a",CASE,"HISTORY_RETURN","OWNED_TOOLBAR_COLLAPSED",flush=True)
                    return found
                except Exception as error:
                    if str(error)=="V06_PROFILE_HISTORY_FOCUS_NOT_MOVED":
                        # The last owned sample was already acquired by
                        # eligible(); no separately timed UI dump on failure.
                        print("arm64-v8a",CASE,"HISTORY_RETURN",miss,flush=True)
                    raise
        return self.stable(eligible,"HISTORY_FOCUS",8)

    def resume_play(self,profile,owner,gate,key_started):
        label=EPISODE[profile]
        def snap():
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
            raw=self.tv["shell"]("dumpsys","media_session",timeout=4)
            value=self.v["observed_episode"](raw,label,self.p)
            owner.verify(self.tv,"V06_PROFILE_VIDEO_OWNER")
            if value is not None:
                need(value.owner[0]==int(self.pid),"MEDIA_PID")
            return value
        def first_from_history():
            a=snap()
            elapsed=time.monotonic()-key_started
            need(0<=elapsed<=12,"HISTORY_RESUME_CLOCK_BUDGET")
            if a is None or not self.j.observed(profile,"media",gate):return None
            need(a.speed is not None and .95<=a.speed<=1.05,"HISTORY_RESUME_SPEED")
            # Allow remote/sampling slack; never confuse delayed zero-start
            # with opening at a position the app had already saved.
            need(a.position>elapsed*1100+2200,"HISTORY_RESUME_POSITION_NOT_PROVEN")
            return a
        left=12-(time.monotonic()-key_started)
        need(left>0,"HISTORY_RESUME_CLOCK_BUDGET")
        a=self.tv["wait"](first_from_history,"V06_PROFILE_HISTORY_RESUME_NOT_PLAYING",left)
        start=time.monotonic()
        def moved():
            b=snap()
            if b is None:return None
            need((a.owner,a.record_tag)==(b.owner,b.record_tag),"SESSION_CHANGED")
            return b if self.p["publication_pair"](a,b,time.monotonic()-start)=="POSITION_ADVANCED" else None
        b=self.tv["wait"](moved,"V06_PROFILE_HISTORY_RESUME_NOT_ADVANCING",8)
        return Playback(self.pid,owner.window,a.record_tag,profile,label,a.position,b.position,a.owner[2])

    def resume(self,profile,gate):
        home=self.home(profile)
        before=self.home_history(profile)
        focus=self.history_focus(profile,home,before)
        need(self.history_row(profile,home)==focus,"HISTORY_TARGET_CHANGED")
        key_started=time.monotonic()
        self.d.key(home,"DPAD_CENTER")
        current=self.d.screen("VideoActivity")
        owner=self.v["DetailOwner"](self.pid,current[0])
        left=12-(time.monotonic()-key_started)
        need(left>0,"HISTORY_RESUME_CLOCK_BUDGET")
        self.tv["wait"](lambda:self.j.observed(profile,"detail",gate),"V06_PROFILE_HISTORY_DETAIL_WRONG",left)
        reading=self.resume_play(profile,owner,gate,key_started)
        self.latest=(home,owner,reading,focus)
        return reading
    def restore_home_menu(self,profile,home,history):
        def own():
            need(self.d.owns(PKG,"HomeActivity")==home,"HISTORY_RETURN_HOME_CHANGED")
        def menu():
            own()
            frame=self.snap("HomeActivity",home)
            current=self.v["home_state"](frame.nodes,source=NAMES[profile]) if frame else None
            return current if current is not None and current.focus in current.roles else None
        def target():
            own()
            row=self.history_row(profile,home)
            return row if same_history_view(history,row) and row.focused and not row.toolbar_reported else None
        if (ready:=menu()) is not None:
            need(menu()==ready,"HISTORY_RETURN_MENU_CHANGED")
            return
        row=self.stable(target,"HISTORY_RETURN_CARD_UNWITNESSED",8)
        need(target()==row,"HISTORY_RETURN_CARD_CHANGED")
        # Focus can remain on History after ordinary VideoActivity Back.
        # Back must first prove release; only then go up once to the function
        # row, which makes the source toolbar available for the favorites check.
        self.d.key(home,"DPAD_UP")
        self.stable(menu,"HISTORY_RETURN_MENU_NOT_RESTORED",8)
        print("arm64-v8a",CASE,"HISTORY_RETURN","OWNED_MENU_RESTORED",flush=True)
    def finish(self,profile):
        need(self.latest is not None,"EXIT_NO_OWNER")
        home,owner,reading,focus=self.latest
        self.exit_owned(home,owner,playback=reading)
        self.restore_home_menu(profile,home,focus)
        return True

def run(tv,storage,vod,proof,keep,collection,clips,controls,report,*,scope,deadline):
    """Caller already installed and attested the sole stock ARM64 APK in this job."""
    need(type(scope) is tuple and len(scope)==5 and scope[:4]==(CASE,"arm64-v8a",30,"1")
         and type(scope[2]) is int and type(scope[4]) is str and re.fullmatch("[0-9a-f]{64}",scope[4])
         and type(deadline) is float and MIN_SECONDS<=deadline-time.monotonic()<=MAX_SECONDS
         and {name for _,name in socket.if_nameindex()}=={"lo"} and callable(controls) and callable(report),"SCOPE")
    need(set(clips)==set(PROFILES) and all(type(b) is bytes and b[4:8]==b"ftyp"
         and (len(b),sha256(b).hexdigest())==PINS[p][1:] for p,b in clips.items()),"FIXTURE_INPUT")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30","ANDROID_SCOPE")
    path=sh("pm","path",PKG,timeout=3)
    m=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)",path)
    need(m and ".." not in m[1] and sh("sha256sum",m[1],timeout=5).split()==[scope[4],m[1]],"APK_BYTES")
    package=sh("dumpsys","package",PKG,timeout=4)
    fields=lambda k:re.findall(r"(?m)^[ \t]*"+k+r"=([^ \t\r\n]+)",package)
    need(fields("versionCode")==["593"] and fields("versionName")==["5.9.3"] and
         fields("primaryCpuAbi")==["arm64-v8a"],"APK_VERSION_ABI")
    pid=sh("pidof",PKG,timeout=3)
    need(type(pid) is str and re.fullmatch("[1-9][0-9]{0,9}",pid),"STOCK_PID")
    cut=deadline-RESERVE
    def shell(*a,timeout=20,**kw):
        left=cut-time.monotonic()
        need(left>.4,"ACTIVE_CUTOFF")
        try:
            return sh(*a,timeout=min(left-.1,timeout),**kw)
        finally:
            need(time.monotonic()<cut,"ACTIVE_CUTOFF")
    def wait(fn,reason,seconds):
        available=cut-time.monotonic()
        need(available>.4,"ACTIVE_CUTOFF")
        def check():
            x=fn();need(time.monotonic()<cut,"ACTIVE_CUTOFF");return x
        return tv["wait"](check,reason,min(seconds,available))
    class Owned(storage["Driver"]):
        def snapshot(self,pkg=PKG,cls=None):
            need(pkg==PKG and cls in (None,"HomeActivity","SettingActivity","VodActivity","VideoActivity","KeepActivity"),
                 "UI_SCOPE")
            before=self.owns(pkg,cls)
            if before is None or before[2].rsplit(".",1)[-1] not in (
                "HomeActivity","SettingActivity","VodActivity","VideoActivity","KeepActivity"):return None
            need(cut-time.monotonic()>=19,"UI_BUDGET")
            name="/data/local/tmp/atlas593-v06-"+str(time.monotonic_ns())+".xml"
            try:
                out=self.sh("uiautomator","dump",name,timeout=12,check=False)
                if out.returncode or out.stdout.strip()!="UI hierchary dumped to: "+name:return None
                raw=self.sh("cat",name,timeout=3,check=False)
                if raw.returncode or len(raw.stdout)>180000 or "<!" in raw.stdout:return None
                try:root=ET.fromstring(raw.stdout)
                except ET.ParseError:return None
                if (root.tag!="hierarchy" or len(root)!=1 or root[0].get("package")!=PKG or
                        any(n.get("focused")=="true" and n.get("package")!=PKG for n in root.iter("node"))):return None
                found=storage["clean_nodes"](raw.stdout,PKG)
            finally:
                done=sh("rm","-f",name,timeout=3,check=False)
                need(done.returncode==0,"UI_CLEANUP")
            return storage["Surface"](before,found) if found and self.owns(pkg,cls)==before else None
    def guarded_controls(*args,timeout=8,**kw):
        need(cut-time.monotonic()>timeout+.3,"CONTROL_BUDGET")
        value=controls(*args,timeout=timeout,**kw)
        need(time.monotonic()<cut,"ACTIVE_CUTOFF")
        return value
    guest={**tv,"shell":shell,"wait":wait,"profile_keep":keep}
    d=Owned(guest,cut);d.pid=pid
    guest.update(profile_driver=d,ui=lambda:(s.nodes if (s:=d.snapshot()) else ()))
    marks=[]
    def emit(code):
        need(len(marks)<len(STEPS) and code==STEPS[len(marks)],"RECEIPT_SCOPE")
        marks.append(code)
        if code!="NORMAL_EXIT":report(code)
    with server(vod,clips) as (origin,port,j), reverse(tv,port):
        stages(Normal(guest,vod,proof,storage,collection,j,pid,cut,guarded_controls),j,origin,emit)
    need(tuple(marks)==STEPS,"RECEIPT_INCOMPLETE")
    report("NORMAL_EXIT")
    return True
