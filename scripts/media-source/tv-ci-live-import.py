"""Ordinary Leanback playlist imports. A future explicit L04_IMPORT lane may call run()."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import runpy
import secrets
import socket
import subprocess
from threading import Lock, Thread
import time

HERE=Path(__file__).resolve().parent
PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="L04_IMPORT"
HEADER="X-Atlas-Playlist-Fixture"
VALUE="atlas-synthetic-m3u"
REJECTED="Atlas synthetic update rejected"
RECORDS=("L04_TXT_IMPORTED_AND_PLAYING","L04_M3U_HEADER_AND_PLAYING",
         "L04_BAD_UPDATE_REJECTION_QUEUED","L04_OLD_SOURCE_RESELECTED_AND_PLAYING")
EMPTY_RECORDS=("L04_ZERO_BYTE_UPDATE_REJECTION_QUEUED","L04_OLD_SOURCE_RESELECTED_AFTER_EMPTY")
BLANK_RECORDS=("L04_BLANK_UPDATE_REJECTION_QUEUED","L04_OLD_SOURCE_RESELECTED_AFTER_BLANK")
EDIT_RECORDS=("L04_EXISTING_EDIT_CANCEL_KEPT_SELECTION","L04_EXISTING_EDIT_REJECTION_QUEUED",
              "L04_EXISTING_EDIT_COLD_DEFAULT_KEPT","L04_EXISTING_EDIT_COLD_REPLAY_RELEASED")
EDIT_LABELS={"Edit","修改"}
BLANK="blank"
CANCELLED="cancelled_edit"
LOAD_ERRORS=("Configuration get failed","配置取得失敗","配置取得失败")
EDITOR_HINTS={"","Please enter the config…","請輸入配置…","请输入配置…"}
TXT,M3U,BAD,EMPTY,TPLAY,MPLAY="txt","m3u","bad","empty","txt_media","m3u_media"
LABELS={TPLAY:"Atlas593",MPLAY:"AtlasStandby"}
FILES={TXT:"atlas.txt",M3U:"atlas.m3u",BAD:"rejected.txt",EMPTY:"empty.txt",
       TPLAY:"a.mp4",MPLAY:"b.mp4",BLANK:"blank.txt",CANCELLED:"cancelled.txt"}
SCOPE=re.compile(r"[a-f0-9]{16}")
PID=re.compile(r"[1-9][0-9]{0,9}")
RANGE=re.compile(r"bytes=([0-9]{1,7})-([0-9]{0,7})")
RID=PKG+":id/"
PLAY_SECONDS=34.
ACTIVE=600.
CLEANUP=60.
ENV_RESERVE=15.
MIN_REMAINING=ACTIVE+CLEANUP+ENV_RESERVE


def require(ok,code):
    if not ok: raise ValueError(code)

IMPORT_FILES=frozenset(FILES[k] for k in (TXT,M3U,BAD,EMPTY,BLANK,CANCELLED))

def exact_import_source(source,nonce):
    # Match the actual finite test names (including atlas.m3u), not a
    # permissive URL grammar. This lane can never submit a real source.
    if type(source) is not str or type(nonce) is not str or SCOPE.fullmatch(nonce) is None:
        return False
    hit=re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/atlas-import-"+nonce+r"/([a-z0-9.]+)",source)
    return hit is not None and 1024<=int(hit[1])<=65535 and hit[2] in IMPORT_FILES


def clip():
    mp4=subprocess.check_output(
        ("ffmpeg","-v","error","-nostdin","-f","lavfi","-i","testsrc2=s=96x64:r=8:d=34",
         "-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-map_metadata","-1",
         "-movflags","frag_keyframe+empty_moov","-f","mp4","pipe:1"),
        stderr=subprocess.DEVNULL,timeout=15)
    require(4096<len(mp4)<=1024*1024 and mp4[4:8]==b"ftyp","L04_IMPORT_SYNTHETIC_MP4")
    return mp4


class Fixture:
    def __init__(self, port, nonce, mp4, clock):
        require(type(port) is int and 1024<=port<=65535 and
                type(nonce) is str and SCOPE.fullmatch(nonce),"L04_IMPORT_LOOPBACK")
        self.base=f"http://127.0.0.1:{port}"
        self.paths={label:f"/atlas-import-{nonce}/{leaf}" for label,leaf in FILES.items()}
        self.route={url:key for key,url in self.paths.items()}
        self.clock,self.lock=clock,Lock()
        self.data={
            TXT:f"Atlas News,#genre#\r\nAtlas593,{self.url(TPLAY)}\r\n".encode("ascii"),
            M3U:(f'#EXTM3U\n#EXTINF:-1 group-title="Atlas News",AtlasStandby\n'
                 f'#EXTHTTP:{{"{HEADER}":"{VALUE}"}}\n{self.url(MPLAY)}\n').encode("ascii"),
            BAD:b'{"msg":"Atlas synthetic update rejected"}',
            EMPTY:b"",
            BLANK:b" \t\r\n ",
            CANCELLED:b'{"msg":"Atlas cancelled draft must not load"}',
            TPLAY:mp4,MPLAY:mp4,
        }
        self.gates={}
        self.visits={key:0 for key in FILES}
        self.next_id=0

    def url(self,key):
        return self.base+self.paths[key]

    def fence(self,key):
        with self.lock:
            self.next_id+=1
            self.gates[key]={"seq":self.next_id,"at":self.clock(),"parts":(),
                             "complete":None,"header_refused":False}
            return self.next_id

    def visit(self,key):
        with self.lock:
            self.visits[key]+=1

    def count(self,key):
        with self.lock:
            return self.visits[key]

    def begin(self,key,header):
        with self.lock:
            r=self.gates.get(key)
            allowed=header==([VALUE] if key==MPLAY else [])
            if r and not allowed:
                r["header_refused"]=True
            return (None if not r else (r["seq"],self.clock()),allowed)

    def finish(self,key,ticket,span):
        if ticket is None:
            return
        with self.lock:
            r=self.gates.get(key)
            now=self.clock()
            if not r or r["seq"]!=ticket[0] or not r["at"]<ticket[1]<=now:
                return
            if key not in LABELS:
                r["complete"]=r["complete"] or now
                return
            merged=[]
            for a,b in sorted((*r["parts"],span)):
                if merged and a<=merged[-1][1]:
                    merged[-1]=merged[-1][0],max(b,merged[-1][1])
                else:
                    merged.append((a,b))
            require(len(merged)<=32,"L04_IMPORT_RANGE_BUDGET")
            r["parts"]=tuple(merged)
            if r["parts"]==((0,len(self.data[key])),):
                r["complete"]=r["complete"] or now

    def done(self,key,seq,before):
        with self.lock:
            r=self.gates.get(key)
            return bool(r and seq==r["seq"] and r["complete"] is not None and
                        r["at"]<r["complete"]<=before and not r["header_refused"])


class Http(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(4)
        super().setup()
    def log_message(self,*args):
        pass
    def do_GET(self):
        self.respond(True)
    def do_HEAD(self):
        self.respond(False)
    def respond(self,get):
        proof=self.server.fixture
        kind=proof.route.get(self.path)
        if kind is None:
            self.send_error(404)
            return
        proof.visit(kind)
        raw=proof.data[kind]
        ticket,allowed=proof.begin(kind,self.headers.get_all(HEADER,[])) if get else (None,True)
        if not allowed:
            self.send_error(412)
            return
        ranges=self.headers.get_all("Range",[])
        lo,hi=0,len(raw)
        if ranges:
            match=RANGE.fullmatch(ranges[0])
            if len(ranges)!=1 or match is None or kind not in LABELS:
                self.send_error(416);return
            lo=int(match[1])
            hi=min(hi,int(match[2])+1) if match[2] else hi
            if lo>=hi:
                self.send_error(416);return
        self.send_response(206 if ranges else 200)
        mime="video/mp4" if kind in LABELS else "application/json" if kind in {BAD,CANCELLED} else "text/plain"
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(hi-lo))
        if ranges:
            self.send_header("Content-Range",f"bytes {lo}-{hi-1}/{len(raw)}")
        self.end_headers()
        if get:
            try:
                self.wfile.write(raw[lo:hi]); self.wfile.flush()
            except OSError:
                return
            proof.finish(kind,ticket,(lo,hi))


class Bound:
    def window(self, seconds):
        return Bound(self.tv,min(self.until,self.read_stop,self.clock()+seconds),self.clock,self.sleep)

    def __init__(self,tv,until,clock,sleep):
        self.tv,self.until,self.clock,self.sleep=tv,until,clock,sleep
        self.read_stop=until
    def op(self,entry,*args,timeout=4,ack=None,**kwargs):
        left=self.until-self.clock()
        require(left>=.25,"L04_IMPORT_DEADLINE")
        require(ack is None or kwargs.get("check",True) is True,"L04_IMPORT_ACK_SCOPE")
        out=self.tv[entry](*args,timeout=min(timeout,left-.10),**kwargs)
        if ack is not None:ack(out)  # only for resources; never for grading
        require(self.clock()<self.until,"L04_IMPORT_DEADLINE")
        return out
    def wait(self,predicate,code,seconds):
        stop=min(self.until,self.read_stop,self.clock()+seconds)
        while self.clock()+.25<=stop:
            old=self.read_stop
            self.read_stop=stop
            try:
                out=predicate()
            except ValueError as exc:
                if str(exc)=="L04_IMPORT_DEADLINE" and self.clock()+.25>=stop:
                    break
                raise
            finally:
                self.read_stop=old
            if out and self.clock()<stop:
                return out
            self.sleep(min(.45,max(0,stop-self.clock())))
        raise ValueError(code)
    def sh(self,*a,**k):return self.op("shell",*a,**k)
    def adb(self,*a,**k):return self.op("adb",*a,**k)
    def view(self):
        return {**self.tv,"shell":self.sh,"adb":self.adb,"wait":self.wait}


@contextmanager
def server(active,clean,nonce,mp4):
    with ThreadingHTTPServer(("127.0.0.1",0),Http) as h:
        h.fixture=Fixture(h.server_port,nonce,mp4,active.clock)
        port="tcp:"+str(h.server_port)
        def remaps(io):
            return [cols[-1] for line in io.adb("reverse","--list",timeout=4).splitlines()
                    if len(cols:=line.split())>=2 and cols[-2]==port]
        require(not remaps(active),"L04_IMPORT_REVERSE_PREEXISTING")
        owned=False
        def claim(out):
            nonlocal owned
            require(type(out) is str and out in ("",str(h.server_port)),"L04_IMPORT_REVERSE_ACK")
            owned=True
        worker=None
        try:
            active.adb("reverse","--no-rebind",port,port,timeout=5,ack=claim)
            require(remaps(active)==[port],"L04_IMPORT_REVERSE_NOT_WITNESSED")
            worker=Thread(target=h.serve_forever,kwargs={"poll_interval":.1},daemon=True)
            worker.start()
            yield h.fixture
        finally:
            if worker is not None:
                h.shutdown();worker.join(timeout=2)
            rows=remaps(clean)
            if owned and rows==[port]:
                clean.adb("reverse","--remove",port,timeout=5)
                rows=remaps(clean)
            require(not rows,"L04_IMPORT_REVERSE_CLEANUP")


def label(node,rid,values=None):
    return node.get("resource-id")==RID+rid and (values is None or node.get("text","") in values)


def valid_dump(raw):
    if type(raw) is not str or not 0<len(raw)<=262144:
        return False
    lines=raw.splitlines()
    return lines[0]=="MEDIA SESSION SERVICE (dumpsys media_session)" and lines.count("User Records:")==1


def rejected_toast(raw,pid,*,empty=False):
    if type(raw) is not str or len(raw)>512_000 or not PID.fullmatch(pid):
        return False
    # NMS's text dump only exposes queued ToastRecord entries. Even the
    # same-PID record is not a receipt for rendered text or displayed pixels.
    lines=raw.splitlines()
    # API30 dumps its first Toast Queue immediately after the service
    # state line. The queue header/records use two/four spaces; do not
    # recognize a matching-looking notification in any other section.
    sections=[i for i,row in enumerate(lines) if row=="  Toast Queue:"]
    if len(sections)!=1 or sections[0]<1 or lines[sections[0]-1]!="Current Notification Manager state:":
        return False
    i=sections[0]+1
    end=i
    while end<len(lines) and lines[end].strip():end+=1
    if end==len(lines):return False  # truncated dump / unknown section boundary
    queue="\n".join(lines[i:end])
    expected="(?:"+"|".join(map(re.escape,LOAD_ERRORS))+")"
    if not empty:
        expected+=r"(?:\n|\\n)"+re.escape(REJECTED)
    pattern=(r"(?m)^ {4}TextToastRecord\{[0-9a-f]+ "+pid+":"+re.escape(PKG)
             +r"/u0a[0-9]+ token=[^\r\n]{1,160}? text="+expected
             +r" duration=1\}[ \t]*$")
    return len(re.findall(pattern,queue))==1


def driver(storage,proof,active,clean,nonce,*,existing_edit=False):
    require(type(existing_edit) is bool,"L04_IMPORT_EDIT_READ_SCOPE")
    # Storage navigation's generic 6/8 s polling limits can otherwise cut
    # off stock API30 DumpCommand before its own 10 s idle window. Give one
    # bounded full read the existing 17 s inner window, not an extra key.
    def scoped_wait(predicate,code,seconds):
        if existing_edit and code in {"STORAGE_UI_NOT_WITNESSED","STORAGE_FOCUS_NO_PROGRESSION",
                                      "L04_IMPORT_EXISTING_EDIT_NOT_WITNESSED"}:
            seconds=max(seconds,18.)
        return active.wait(predicate,code,seconds)

    class Tv(storage["Driver"]):
        next_action=None
        next_long=False

        def snapshot(self,pkg=PKG,cls=None):
            self.check()
            # Android 11 DumpCommand waits up to 10 seconds for the
            # accessibility service to become idle. Bound the entire read,
            # leave the Java timeout intact, and never use a late tree.
            read=active.window(17.0)
            original_sh=self.sh
            self.sh=read.sh
            try:
                surface=self.read_surface(read,pkg,cls)
                require(read.clock()<read.until,"L04_IMPORT_UI_SAMPLE_EXPIRED")
                return surface
            finally:
                self.sh=original_sh

        def read_surface(self,read,pkg,cls):
            owner=self.owns(pkg,cls)
            if owner is None:return None
            self.serial+=1
            p=f"/data/local/tmp/atlas-import-{nonce}-{self.serial}.xml"
            for mode in ("-e","-L"):
                test=read.sh("test",mode,p,check=False,timeout=3)
                require(test.returncode==1 and not test.stdout.strip(),"L04_IMPORT_XML_NAME_OWNED")
            try:
                stop_type=active.tv.get("Stop",ValueError)
                try:
                    dump=read.sh("uiautomator","dump",p,check=False,timeout=12)
                except stop_type as exc:
                    if str(exc)=="ADB_SHELL_TIMEOUT":
                        raise ValueError("L04_IMPORT_UI_DUMP_HOST_TIMEOUT") from None
                    raise
                out=dump.stdout.strip()
                if dump.returncode or out.startswith("ERROR:"):
                    if out=="ERROR: could not get idle state.":
                        raise ValueError("L04_IMPORT_UI_ANDROID_NOT_IDLE")
                    if out=="ERROR: null root node returned by UiTestAutomationBridge.":
                        raise ValueError("L04_IMPORT_UI_ANDROID_NULL_ROOT")
                    raise ValueError("L04_IMPORT_UI_DUMP_UNWITNESSED")
                raw=read.sh("cat",p,check=False,timeout=3)
                if raw.returncode:return None
                nodes=storage["clean_nodes"](raw.stdout,pkg)
                if not nodes:return None
                require(self.owns(pkg,cls)==owner,"L04_IMPORT_UI_OWNER_CHANGED")
                return storage["Surface"](owner,nodes)
            finally:
                clean.sh("rm","-f",p,timeout=3)

        def key(self,owner,key):
            if key=="DPAD_CENTER" and self.next_long:
                require(self.next_action is None and self.owns(PKG,"SettingActivity")==owner,
                        "L04_IMPORT_EDIT_LONG_OWNER_CHANGED")
                self.next_long=False  # one stock long press, never retry
                out=self.sh("input","dpad","keyevent","--longpress","KEYCODE_DPAD_CENTER",check=False,timeout=4)
                require(out.returncode==0 and not out.stdout.strip(),"L04_IMPORT_EDIT_LONG_NOT_ACKNOWLEDGED")
            elif key=="DPAD_CENTER" and self.next_action is not None:
                require(self.owns(PKG)==owner,"L04_IMPORT_ACTION_WINDOW_CHANGED")
                witness,self.next_action=self.next_action,None
                witness()
                # The source clock fence is now after the final owner check,
                # immediately before this one real D-pad key.
                out=self.sh("input","dpad","keyevent","KEYCODE_DPAD_CENTER",check=False,timeout=4)
                require(out.returncode==0 and not out.stdout.strip(),"L04_IMPORT_ACTION_NOT_ACKNOWLEDGED")
            else:
                super().key(owner,key)

        def choose(self,rule,cls,arm=None,*,stage=None,anchor=None,long_press=False):
            allowed=("LIVE_MENU","SOURCE_CONFIRM","LIVE_HISTORY","HISTORY_ROW","SOURCE_EDIT","SOURCE_CANCEL")
            require(stage is None or stage in allowed,"L04_IMPORT_FOCUS_STAGE_SCOPE")
            require(not long_press or (stage=="SOURCE_EDIT" and cls=="SettingActivity" and anchor is not None and arm is None),
                    "L04_IMPORT_EDIT_KEY_SCOPE")
            require(self.next_action is None and not self.next_long,"L04_IMPORT_ACTION_CONFLICT")
            self.next_action=arm
            self.next_long=long_press
            try:
                if anchor is None:self.click(rule,cls=cls)
                else:self.click(rule,cls=cls,anchor=anchor)
                require(self.next_action is None and not self.next_long,"L04_IMPORT_ACTION_MISSING")
            except ValueError as exc:
                known=("STORAGE_FOCUS_NO_PROGRESSION","STORAGE_FOCUS_UNWITNESSED","STORAGE_FOCUS_CHANGED",
                       "STORAGE_FOCUS_OWNER_CHANGED","STORAGE_FOCUS_CYCLE","STORAGE_UI_NOT_WITNESSED")
                code=str(exc)
                if stage is not None and code in known:
                    raise ValueError("L04_IMPORT_"+stage+"_"+code.removeprefix("STORAGE_")) from None
                if existing_edit and stage is not None and code=="L04_IMPORT_UI_DUMP_HOST_TIMEOUT":
                    raise ValueError("L04_IMPORT_"+stage+"_UI_DUMP_HOST_TIMEOUT") from None
                raise
            finally:
                self.next_action=None
                self.next_long=False

        def option(self,id,cls,*,stage=None):
            return self.choose(lambda n:label(n,id),cls,stage=stage)

        def home_function(self,goal,arm=None):
            require((goal=="setting" and arm is None) or (goal=="live" and callable(arm)),
                    "L04_IMPORT_HOME_GOAL_SCOPE")
            # Exact stock function-row parser already exercised by normal TV
            # VOD navigation. Function cards have anonymous focusable roots;
            # comparing the roots' resource IDs/text alone loses real moves.
            parser=runpy.run_path(str(HERE/"tv-ci-vod.py"))["home_state"]
            home=self.screen("HomeActivity")
            short=".ui.activity.HomeActivity"
            require(home[2] in (short,PKG+short),"L04_IMPORT_HOME_WRONG_ACTIVITY")
            roles_ok=(("vod","search","keep","connect","setting"),
                      ("vod","live","search","keep","connect","setting"))
            def inspect():
                s=self.snapshot(PKG,"HomeActivity")
                if s is None:return None
                require(s.owner==home,"L04_IMPORT_HOME_OWNER_CHANGED")
                q=parser(s.nodes,source="FongMi-Xray")
                return q if q is not None and q.roles in roles_ok else None
            anchor=self.wait(inspect,"L04_IMPORT_HOME_FUNCTION_ROW_NOT_WITNESSED",19)
            require(goal in anchor.roles,"L04_IMPORT_HOME_FUNCTION_NOT_VISIBLE")
            def settle(focus):
                previous=None
                def read():
                    nonlocal previous
                    q=inspect()
                    if q is None or q.surface!=anchor.surface or q.roles!=anchor.roles or q.focus not in focus:
                        previous=None
                        return None
                    if previous==q:return q
                    previous=q
                    return None
                return self.wait(read,"L04_IMPORT_HOME_FOCUS_NOT_WITNESSED",28)
            current=settle((*anchor.roles,"title"))
            for _ in range(len(anchor.roles)+1):
                if current.focus==goal:
                    require(self.next_action is None,"L04_IMPORT_ACTION_CONFLICT")
                    self.next_action=arm
                    try:
                        self.key(home,"DPAD_CENTER")
                        require(self.next_action is None,"L04_IMPORT_ACTION_MISSING")
                    finally:
                        self.next_action=None
                    return
                if current.focus=="title":
                    key="DPAD_DOWN"
                    expected=anchor.roles
                else:
                    i=anchor.roles.index(current.focus)
                    offset=1 if i<anchor.roles.index(goal) else -1
                    key="DPAD_RIGHT" if offset==1 else "DPAD_LEFT"
                    expected=(anchor.roles[i+offset],)
                self.key(home,key)
                current=settle(expected)
            raise ValueError("L04_IMPORT_HOME_NAVIGATION_LIMIT")

        def home_settings(self):
            self.home_function("setting")
            setting=self.screen("SettingActivity")
            short=".ui.activity.SettingActivity"
            require(setting[2] in (short,PKG+short),"L04_IMPORT_SETTINGS_WRONG_ACTIVITY")

        def editor(self):
            self.screen("SettingActivity")
            self.option("live","SettingActivity",stage="LIVE_MENU")
            self.wait(lambda:self.editor_view(),"L04_IMPORT_LIVE_EDITOR",19)

        def editor_view(self):
            s=self.snapshot(PKG,"SettingActivity")
            if s is None:return None
            fields=[n for n in s.nodes if label(n,"text") and n.get("class")=="android.widget.EditText"]
            return (s.owner,fields[0]) if len(fields)==1 else None

        def editor_focus(self,base):
            # The stock dialog often already owns real input focus. Center
            # on the EditText would open the IME and leave the observed
            # window. Use only a witnessed D-pad focus transition if needed.
            if base[1].get("focused")=="true":return base
            seen=set()
            def field(n):return label(n,"text") and n.get("class")=="android.widget.EditText"
            for _ in range(5):
                s=self.snapshot(PKG,"SettingActivity")
                require(s is not None and s.owner==base[0],"L04_IMPORT_EDITOR_WINDOW_CHANGED")
                pick=storage["focused_action"](s,field)
                require(pick is not None,"L04_IMPORT_EDITOR_FOCUS")
                target,current=pick
                if current is target:return (s.owner,target)
                tag=(storage["sig"](target),storage["sig"](current))
                require(tag not in seen,"L04_IMPORT_EDITOR_FOCUS_CYCLE")
                seen.add(tag)
                fresh=self.snapshot(PKG,"SettingActivity")
                next_pick=storage["focused_action"](fresh,field) if fresh is not None else None
                require(fresh is not None and fresh.owner==base[0] and next_pick is not None and
                        tuple(map(storage["sig"],next_pick))==tag,"L04_IMPORT_EDITOR_FOCUS_CHANGED")
                next_key=storage["axis"](storage["box"](current),storage["box"](target))
                require(next_key is not None,"L04_IMPORT_EDITOR_FOCUS")
                self.key(s.owner,next_key)
                def moved():
                    point=self.snapshot(PKG,"SettingActivity")
                    if point is None:return False
                    require(point.owner==base[0],"L04_IMPORT_EDITOR_WINDOW_CHANGED")
                    items=storage["focused_action"](point,field)
                    return items is not None and (items[0] is items[1] or storage["sig"](items[1])[:2]!=tag[1][:2])
                self.wait(moved,"L04_IMPORT_EDITOR_FOCUS_NO_PROGRESSION",20)
            raise ValueError("L04_IMPORT_EDITOR_FOCUS_BUDGET")

        def fill_pending_source(self,source,old):
            base=self.editor_focus(self.wait(self.editor_view,"L04_IMPORT_EDITOR_FOCUS",20))
            text=base[1].get("text","")
            hint = text in EDITOR_HINTS and "" in old
            require(base[1].get("focused")=="true" and (text in old or hint),
                    "L04_IMPORT_EDITOR_WRONG_PROFILE")
            require(exact_import_source(source,nonce),"L04_IMPORT_URL_SCOPE")
            require(len(text)<=104,"L04_IMPORT_EDITOR_TEXT_LIMIT")
            if text and not hint:
                require(self.owns(PKG,"SettingActivity")==base[0],"L04_IMPORT_EDITOR_WINDOW_CHANGED")
                self.sh("input","keyboard","keyevent","KEYCODE_MOVE_END",
                        *(["KEYCODE_DEL"]*len(text)),timeout=8)
            def same(expected):
                x=self.editor_view()
                return bool(x and x[0]==base[0] and x[1].get("focused")=="true" and
                            (x[1].get("text","") in EDITOR_HINTS if expected=="" else
                             x[1].get("text","")==expected))
            # A UIAutomator string can be an EditText hint or typed text.
            # The next exact "h" → "http://" readback must disambiguate
            # before typing the rest; a typed hint cannot authorize submit.
            require(same(""),"L04_IMPORT_EDITOR_NOT_EMPTY")
            self.sh("input","text","h",timeout=5)
            require(same("http://"),"L04_IMPORT_EDITOR_SCHEME_NOT_WITNESSED")
            self.sh("input","text",source[7:],timeout=8)
            require(same(source),"L04_IMPORT_EDITOR_READBACK")
            return base[0]

        def confirm_source(self,owner,source,arm):
            def before_submit():
                final=self.editor_view()
                require(final is not None and final[0]==owner and final[1].get("text","")==source,
                        "L04_IMPORT_EDITOR_CHANGED_BEFORE_CONFIRM")
                arm()
            self.choose(lambda n:label(n,"positive"),"SettingActivity",before_submit,stage="SOURCE_CONFIRM")

        def enter(self,source,old,arm):
            self.editor()
            self.confirm_source(self.fill_pending_source(source,old),source,arm)

        def existing_edit(self,expected,source):
            outer=self.screen("SettingActivity")
            self.selected(expected,lambda:True)
            self.choose(lambda n:label(n,"live"),"SettingActivity",stage="SOURCE_EDIT",anchor=outer,long_press=True)
            def seen():
                sample=self.snapshot(PKG,"SettingActivity")
                if sample is None or sample.owner==outer:return None
                fields=[n for n in sample.nodes if label(n,"text",{expected}) and n.get("class")=="android.widget.EditText"]
                edit=[n for n in sample.nodes if label(n,"positive",EDIT_LABELS)]
                return sample.owner if len(fields)==1 and len(edit)==1 else None
            editor=self.wait(seen,"L04_IMPORT_EXISTING_EDIT_NOT_WITNESSED",16)
            require(seen()==editor,"L04_IMPORT_EXISTING_EDIT_WINDOW_UNSTABLE")
            owner=self.fill_pending_source(source,{expected})
            require(owner==editor,"L04_IMPORT_EXISTING_EDIT_WINDOW_CHANGED")
            return owner

        def cancel_existing_edit(self,owner,source):
            before=self.editor_view()
            require(before is not None and before[0]==owner and before[1].get("text","")==source,
                    "L04_IMPORT_EXISTING_CANCEL_WRONG_DRAFT")
            self.choose(lambda n:label(n,"negative"),"SettingActivity",stage="SOURCE_CANCEL",anchor=owner)

        def cold_existing_default(self):
            self.screen("HomeActivity")
            old=self.pid
            self.sh("am","force-stop",PKG,timeout=6)
            self.wait(lambda:not self.sh("pidof",PKG,timeout=3,check=False).stdout.strip(),
                      "L04_IMPORT_EXISTING_OLD_PROCESS_RETAINED",7)
            output=self.sh("am","start","-W","-a","android.intent.action.MAIN","-c",
                           "android.intent.category.LAUNCHER","-f","0x10200000",
                           "-n",PKG+"/.ui.activity.HomeActivity",timeout=35)
            require(output.splitlines().count("Status: ok")==1,"L04_IMPORT_EXISTING_HOME_START")
            current=self.sh("pidof",PKG,timeout=3)
            require(PID.fullmatch(current) and old!=current,"L04_IMPORT_EXISTING_NEW_PID")
            self.pid=current
            self.screen("HomeActivity")

        def selected(self,expected,loaded):
            self.wait(lambda: loaded() and self.has(lambda n:label(n,"liveUrl",{expected}),"SettingActivity")
                      and not self.editor_view(),"L04_IMPORT_SELECTED_SOURCE_UNWITNESSED",30)

        def choose_history(self,expected,arm):
            self.screen("SettingActivity")
            self.option("liveHistory","SettingActivity",stage="LIVE_HISTORY")
            target=lambda n:label(n,"text",{expected})
            self.wait(lambda:self.has(target,"SettingActivity"),"L04_IMPORT_HISTORY_ROW_UNWITNESSED",12)
            self.choose(target,"SettingActivity",arm,stage="HISTORY_ROW")

        def back_to_home(self):
            self.back(self.screen("SettingActivity"))
            self.screen("HomeActivity")

        def rejected(self,*,empty=False):
            own=self.owns(PKG,"SettingActivity")
            if own is None:return False
            raw=self.sh("dumpsys","notification",timeout=4)
            return self.owns(PKG,"SettingActivity")==own and rejected_toast(raw,self.pid,empty=empty)

        def play(self,expected,received,arm):
            self.home_function("live",arm)
            owner=self.screen("LiveActivity")
            first=None
            def sample():
                nonlocal first
                before=active.clock()
                require(self.owns(PKG,"LiveActivity")==owner,"L04_IMPORT_LIVE_WINDOW_CHANGED")
                raw=self.sh("dumpsys","media_session",timeout=4)
                require(self.owns(PKG,"LiveActivity")==owner,"L04_IMPORT_LIVE_WINDOW_CHANGED")
                if not valid_dump(raw) or not received(before):
                    return False
                a=proof["parse"](raw,expected)
                if not (a.active is True and a.owner is not None and a.owner[0]==int(self.pid) and
                        a.owner[2]==0 and a.record_tag and a.status=="PLAYING" and a.title=="TITLE_MATCH" and
                        a.speed==1. and a.position is not None and a.updated is not None):
                    return False
                if first is None:
                    first=a,before
                    return False
                prior,when=first
                require((a.owner,a.record_tag)==(prior.owner,prior.record_tag),
                        "L04_IMPORT_SESSION_CHANGED")
                return proof["publication_pair"](prior,a,before-when)=="POSITION_ADVANCED"
            self.wait(sample,"L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",33)
            return owner

        def exit_live(self,owner):
            for _ in range(4):
                if self.owns(PKG,"HomeActivity") is not None:
                    break
                require(self.owns(PKG,"LiveActivity")==owner,"L04_IMPORT_EXIT_WINDOW_CHANGED")
                self.back(owner)
                active.sleep(.7)
            def stopped():
                win=self.owns(PKG,"HomeActivity")
                if win is None:return False
                raw=self.sh("dumpsys","media_session",timeout=4)
                if not valid_dump(raw) or self.owns(PKG,"HomeActivity")!=win:return False
                sample=proof["parse"](raw,LABELS[TPLAY])
                return sample.status=="SESSION_MISSING" or (sample.active is False and
                           sample.status in {"NONE","STOPPED"})
            self.wait(stopped,"L04_IMPORT_NORMAL_RELEASE_UNWITNESSED",14)

    return Tv({**active.view(),"wait":scoped_wait},active.until)


def wait_rejection(d, received, body_missing, toast_missing, *, empty=False):
    seen_response=False
    def sample():
        nonlocal seen_response
        if not seen_response:
            seen_response=bool(received())
        return seen_response and (d.rejected(empty=True) if empty else d.rejected())
    try:
        d.wait(sample,toast_missing,20)
    except ValueError as error:
        if str(error)==toast_missing and not seen_response:
            raise ValueError(body_missing) from None
        raise


def exercise(d, fixture, report, *, check_empty=False, m3u_only=False):
    require(type(m3u_only) is bool and not (m3u_only and check_empty),"L04_IMPORT_SCOPED_PROGRAM")
    marked={}
    def arm(key):
        return lambda:marked.__setitem__(key,fixture.fence(key))
    def done(key,when=None):
        return key in marked and fixture.done(key,marked[key],fixture.clock() if when is None else when)
    def playback(key,phase):
        d.back_to_home()
        lease=d.play(LABELS[key],lambda at:done(key,at),arm(key))
        d.exit_live(lease)
        report(phase)
    if not m3u_only:
        d.home_settings()
        d.enter(fixture.url(TXT),{""},arm(TXT))
        d.selected(fixture.url(TXT),lambda:done(TXT))
        playback(TPLAY,RECORDS[0])

    d.home_settings()
    d.enter(fixture.url(M3U),{""} if m3u_only else {fixture.url(TXT)},arm(M3U))
    d.selected(fixture.url(M3U),lambda:done(M3U))
    playback(MPLAY,RECORDS[1])

    d.home_settings()
    require(not d.rejected(),"L04_IMPORT_REJECTION_PREEXISTING")
    d.enter(fixture.url(BAD),{fixture.url(M3U)},arm(BAD))
    wait_rejection(d,lambda:done(BAD),"L04_IMPORT_BAD_RESPONSE_BODY_NOT_WITNESSED",
                   "L04_IMPORT_ERROR_TOAST_NOT_WITNESSED")
    report(RECORDS[2])
    # Settings does not automatically roll back its selection; reselect the
    # exact known-good prior entry through the ordinary history UI.
    d.choose_history(fixture.url(M3U),arm(M3U))
    d.selected(fixture.url(M3U),lambda:done(M3U))
    playback(MPLAY,RECORDS[3])

    if check_empty:
        d.home_settings()
        require(not d.rejected(empty=True),"L04_IMPORT_EMPTY_REJECTION_PREEXISTING")
        d.enter(fixture.url(EMPTY),{fixture.url(M3U)},arm(EMPTY))
        wait_rejection(d,lambda:done(EMPTY),"L04_IMPORT_EMPTY_RESPONSE_NOT_WITNESSED",
                       "L04_IMPORT_EMPTY_TOAST_NOT_WITNESSED",empty=True)
        report(EMPTY_RECORDS[0])
        d.choose_history(fixture.url(M3U),arm(M3U))
        d.selected(fixture.url(M3U),lambda:done(M3U))
        playback(MPLAY,EMPTY_RECORDS[1])
    return True


def exercise_recovery(d, fixture, report):
    # Establish the known-good setting without scoring M3U playback again.
    # Only the rejected replacement and the normal history selection get
    # new proof. No playlist is injected into app storage.
    marked={}
    def arm(key):
        return lambda:marked.__setitem__(key,fixture.fence(key))
    def done(key,when=None):
        return key in marked and fixture.done(key,marked[key],fixture.clock() if when is None else when)
    d.home_settings()
    d.enter(fixture.url(M3U),{""},arm(M3U))
    d.selected(fixture.url(M3U),lambda:done(M3U))
    require(not d.rejected(),"L04_IMPORT_REJECTION_PREEXISTING")
    d.enter(fixture.url(BAD),{fixture.url(M3U)},arm(BAD))
    wait_rejection(d,lambda:done(BAD),"L04_IMPORT_BAD_RESPONSE_BODY_NOT_WITNESSED",
                   "L04_IMPORT_ERROR_TOAST_NOT_WITNESSED")
    report(RECORDS[2])
    d.choose_history(fixture.url(M3U),arm(M3U))
    d.selected(fixture.url(M3U),lambda:done(M3U))
    d.back_to_home()
    owned=d.play(LABELS[MPLAY],lambda at:done(MPLAY,at),arm(MPLAY))
    d.exit_live(owned)
    report(RECORDS[3])
    return True


def exercise_existing_edit(d, fixture, report):
    old,changed,cancelled=fixture.url(M3U),fixture.url(BAD),fixture.url(CANCELLED)
    marked={}
    def arm(key):
        return lambda:marked.__setitem__(key,fixture.fence(key))
    def done(key,when=None):
        return key in marked and fixture.done(key,marked[key],fixture.clock() if when is None else when)
    d.home_settings()
    d.enter(old,{""},arm(M3U))
    d.selected(old,lambda:done(M3U))

    before=fixture.count(CANCELLED)
    owner=d.existing_edit(old,cancelled)
    d.cancel_existing_edit(owner,cancelled)
    cutoff=fixture.clock()+1.25
    def no_submit():
        require(fixture.count(CANCELLED)==before,"L04_IMPORT_CANCEL_SENT_REQUEST")
        return fixture.clock()>=cutoff
    d.selected(old,no_submit)
    require(fixture.count(CANCELLED)==before,"L04_IMPORT_CANCEL_SENT_REQUEST")
    report(EDIT_RECORDS[0])

    require(not d.rejected(),"L04_IMPORT_REJECTION_PREEXISTING")
    owner=d.existing_edit(old,changed)
    d.confirm_source(owner,changed,arm(BAD))
    wait_rejection(d,lambda:done(BAD),"L04_IMPORT_BAD_RESPONSE_BODY_NOT_WITNESSED",
                   "L04_IMPORT_ERROR_TOAST_NOT_WITNESSED")
    report(EDIT_RECORDS[1])

    # A failed attempt can still be the warm in-memory selection. The
    # long-edit fix promises the restart default, not an automatic UI rollback.
    d.back_to_home()
    d.cold_existing_default()
    d.home_settings()
    d.selected(old,lambda:True)
    report(EDIT_RECORDS[2])

    d.back_to_home()
    playing=d.play(LABELS[MPLAY],lambda t:done(MPLAY,t),arm(MPLAY))
    d.exit_live(playing)
    require(fixture.count(CANCELLED)==before,"L04_IMPORT_CANCEL_SENT_REQUEST")
    report(EDIT_RECORDS[3])
    return True


def exercise_blank(d, fixture, report):
    # No fresh core/engine/source is injected here. This starts at the owned
    # Home returned by the successful regular M3U/TXT settings journey.
    marked={}
    def arm(key):
        return lambda:marked.__setitem__(key,fixture.fence(key))
    def done(key,when=None):
        return key in marked and fixture.done(key,marked[key],fixture.clock() if when is None else when)
    d.home_settings()
    require(not d.rejected(empty=True),"L04_IMPORT_BLANK_REJECTION_PREEXISTING")
    d.enter(fixture.url(BLANK),{fixture.url(M3U)},arm(BLANK))
    wait_rejection(d,lambda:done(BLANK),"L04_IMPORT_BLANK_RESPONSE_BODY_NOT_WITNESSED",
                   "L04_IMPORT_BLANK_TOAST_NOT_WITNESSED",empty=True)
    report(BLANK_RECORDS[0])
    d.choose_history(fixture.url(M3U),arm(M3U))
    d.selected(fixture.url(M3U),lambda:done(M3U))
    d.back_to_home()
    owned=d.play(LABELS[MPLAY],lambda at:done(MPLAY,at),arm(MPLAY))
    d.exit_live(owned)
    report(BLANK_RECORDS[1])
    return True


def run(tv,report,*,version,apk_sha256,deadline,check_empty=False,clock=time.monotonic,sleep=time.sleep):
    r=tv["REPORT"]; b=r.load(); row=b["tests"].get(ABI,{})
    extra=170. if check_empty else 0.
    require(type(version) is int and type(check_empty) is bool and type(deadline) is float and
            MIN_REMAINING+extra<=deadline-clock()<=1120 and
            {x for _,x in socket.if_nameindex()}=={"lo"} and b["v"]==version and
            b["phase"]=="ANDROID_READY" and b["identity"]==r.who and r.who["attempt"]=="1" and
            set(b["tests"])=={ABI} and row.get("install")=="VERIFIED" and
            type(apk_sha256) is str and re.fullmatch(r"[0-9a-f]{64}",apk_sha256) and
            row.get("apk_sha256")==apk_sha256 and row["cases"].get(CASE)=="STARTED","L04_IMPORT_NOT_RUN_SCOPE")
    start=clock()
    active=Bound(tv,start+ACTIVE+extra,clock,sleep)
    clean=Bound(tv,start+ACTIVE+CLEANUP+extra,clock,sleep)
    require(tuple(active.sh("getprop",x,timeout=4) for x in
                  ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))==("30","1","1"),
            "L04_IMPORT_NOT_RUN_GUEST")
    nonce=secrets.token_hex(8)
    storage=runpy.run_path(str(HERE/"tv-ci-source-storage.py"))
    proof=runpy.run_path(str(HERE/"tv-ci-media-proof.py"))
    d=driver(storage,proof,active,clean,nonce)
    d.pid=active.sh("pidof",PKG,timeout=4)
    require(PID.fullmatch(d.pid) is not None,"L04_IMPORT_NOT_RUN_OWNER")
    with server(active,clean,nonce,clip()) as catalog:
        passed=exercise(d,catalog,report,check_empty=check_empty)
       # Do not summarize a job-success when cleanup was late.
    require(clock()<clean.until,"L04_IMPORT_CLEANUP_DEADLINE")
    return passed
