"""Leanback A05/A07: cold, isolated API30, ordinary settings and file-picker actions only."""
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
from pathlib import Path
import re
import runpy
import socket
import tempfile
from threading import Lock, Thread
from urllib.parse import parse_qsl, urlsplit
import time
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
SYS="com.android.settings"
ROOT="/sdcard/00-AtlasStorage593"
BK="/sdcard/TV/backup"
AJSON="atlas-settings.json"
ALTERNATE="atlas-canceled.json"
BAD="atlas-invalid.tv"
POSTER="/atlas-storage-qa.png"
LABELS=("Atlas Storage One","Atlas Storage Two")
CATALOG_QUERY={"ac":"detail","t":"1","pg":"1"}
MEDIA_TITLES=("Atlas Storage One Card","Atlas Storage Two Card")
RESTORED=("A07_PERMISSION_DENIED_UNCHANGED","A07_PERMISSION_GRANTED_AND_LOCAL_PICK",
          "A07_PICKER_CANCEL_RETAINS_SOURCE","A05_SITE_ONE_COLD_READBACK",
          "A05_SITE_TWO_COLD_READBACK","A05_GOOD_BACKUP_CREATED","A05_RESTORE_COLD_READBACK",
          "A05_BAD_BACKUP_RETAINS_RESTORED_STATE")
PID=re.compile(r"[1-9][0-9]{0,9}")
DATE=re.compile(r"20[2-9][0-9]-[01][0-9]-[0-3][0-9]")
WIN=re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-f]{1,16}) u0 ([a-zA-Z0-9_.]+)/(\.?[a-zA-Z0-9_.$]+)\}[ \t]*$",re.M)
BOUND=re.compile(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]")
# UrlUtil.toLocalUrl strips Path.root() on the widget's normal file result.
SOURCE_URL=f"file://00-AtlasStorage593/{AJSON}"
LABEL_FILES={"FongMi-Xray","FingMi-Xray","影視","影视"}
SYSTEM_LABELS={"Allow access to manage all files","允許管理所有檔案","允许管理所有文件"}
SYSTEM_ACTION="android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION"
RESTORE_MESSAGES={
    True:("Restore successful","還原成功","恢复成功"),
    False:("Restore failed","還原失敗","恢复失败"),
}

A05_MIN_ACTIVE=500
A05_ACTIVE=540
A05_HELPER_RESERVE=55
A05_OUTER_RESERVE=25
# Forecast checkpoints, not new evidence. Keep both full cold readbacks.
A05_BACKUP_TAIL=265
A05_NORMAL_TAIL=205
A05_BAD_TAIL=120
BAD_BODY=b"Atlas synthetic invalid ordinary backup\n"


def solid(cond,label):
    if not cond: raise ValueError(label)


def wire(x):return json.dumps(x,separators=(",",":")).encode("ascii")


def source(origin,other=False):
    solid(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) and int(origin.rsplit(":",1)[1])<=65535,
          "STORAGE_FIXTURE_LOOPBACK_ONLY")
    tags=("Canceled One","Canceled Two") if other else LABELS
    return wire({"sites":[{"key":f"atlas_storage_{i}", "name":name,"type":1,"api":origin+f"/site/{i}",
                           "searchable":0,"quickSearch":0} for i,name in enumerate(tags)]})


def site_response(i,origin):
    # Stock type-1 SiteApi.fetchPic requests extra details if the first
    # home card has no photo. The fixture must provide its fixed, valid
    # same-origin poster; a bare list with missing metadata is not ready.
    solid(type(i) is int and i in (0,1) and
          re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) and
          int(origin.rsplit(":",1)[1])<=65535,"STORAGE_FIXTURE_SITE_SCOPE")
    return wire({"class":[{"type_id":"1","type_name":LABELS[i]}],
                 "list":[{"vod_id":f"atlas_storage_{i}","vod_name":MEDIA_TITLES[i],"type_id":"1",
                          "vod_pic":origin+POSTER}],
                 "page":1,"pagecount":1,"limit":1,"total":1})


@contextmanager
def serve(tv):
    seen=[]; lock=Lock()
    picture=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-vod.py")))["synthetic_poster"]()
    class Synth(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            began=time.monotonic()
            if self.path==POSTER:
                i=None
                body,mime=picture,"image/png"
            else:
                try:
                    url=urlsplit(self.path)
                    fields=parse_qsl(url.query,strict_parsing=True,keep_blank_values=True,max_num_fields=3)
                except ValueError:
                    self.send_error(404)
                    return
                found=re.fullmatch(r"/site/([01])",url.path)
                if (found is None or url.scheme or url.netloc or url.fragment or
                        len(dict(fields))!=len(fields) or
                        (url.query and dict(fields)!=CATALOG_QUERY)):
                    self.send_error(404)
                    return
                i=int(found[1])
                kind="category" if fields else "home"
                body,mime=site_response(i,origin),"application/json"
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body); self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):
                return
            if i is not None:
                # Record the start of a successfully completed body, not
                # the late completion of a request from a prior app process.
                with lock:seen.append((i,kind,began))
    with ThreadingHTTPServer(("127.0.0.1",0),Synth) as server:
        port=f"tcp:{server.server_port}"
        origin=f"http://127.0.0.1:{server.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port,timeout=5)
        t=Thread(target=server.serve_forever,kwargs={"poll_interval":.08},daemon=True);t.start()
        def completed(i,since,kind="home"):
            with lock:return any(k==i and route==kind and at>=since for k,route,at in seen)
        try:yield origin,completed
        finally:
            server.shutdown(); t.join(timeout=1)
            tv["adb"]("reverse","--remove",port,timeout=5,check=False)


def box(n):
    hit=BOUND.fullmatch(n.get("bounds",""))
    if hit is None:return None
    l,t,r,b=map(int,hit.groups())
    return (l,t,r,b) if 0<=l<r<=4096 and 0<=t<b<=4096 else None


def unique(ls):
    a=list(ls)
    return a[0] if len(a)==1 else None


def name(n):return n.get("text","")
def rid(n,x,pkg=PKG):return n.get("resource-id")==f"{pkg}:id/{x}"
def text(x):return lambda n:name(n)==x


def clean_nodes(raw,pkg):
    if not isinstance(raw,str) or len(raw)>400_000 or "<!DOCTYPE" in raw or "<!ENTITY" in raw:
        return []
    s=raw.find("<hierarchy")
    e=raw.find("</hierarchy>",s+1)
    if s<0 or e<0 or raw.find("<hierarchy",s+1)>=0:return []
    try: root=ET.fromstring(raw[s:e+len("</hierarchy>")])
    except ET.ParseError:return []
    return [n for n in root.iter("node") if n.get("package")==pkg and n.get("enabled")=="true"
            and n.get("visible-to-user","true")=="true" and box(n)]


def sig(node):
    return (node.get("resource-id"),name(node),box(node))


def descendant(parent,node):return any(n is node for n in parent.iter("node"))


def action_node(nodes,select):
    exact=unique(n for n in nodes if select(n))
    if exact is None:return None
    # Nested TXT labels are never clicked directly; require one deepest owned focusable row.
    owners=[n for n in nodes if n.get("focusable")=="true" and n.get("clickable")=="true" and descendant(n,exact)]
    return unique(n for n in owners if not any(n is not q and descendant(n,q) for q in owners))


def axis(src,dst):
    l,t,r,b=src; L,T,R,B=dst
    x_sep=max(L-r,l-R)
    y_sep=max(T-b,t-B)
    # Android takes directional beams, not center distance. A wide row
    # below a short row is Down when they have a horizontal projection.
    # The old center-distance-only rule could go Right to an unrelated
    # sibling and then Left back, even with two correct snapshots.
    if x_sep<0<=y_sep:
        return "DPAD_DOWN" if T>=b else "DPAD_UP"
    if y_sep<0<=x_sep:
        return "DPAD_RIGHT" if L>=r else "DPAD_LEFT"
    if x_sep<0 and y_sep<0:
        return None  # do not try to select a competing overlapped action
    dx,dy=(L+R-l-r),(T+B-t-b)
    if not dx and not dy:return None
    return ("DPAD_RIGHT" if dx>0 else "DPAD_LEFT") if abs(dx)>abs(dy) else ("DPAD_DOWN" if dy>0 else "DPAD_UP")


FOCUS_STEPS=frozenset(("CFG_OPEN","CFG_CLOSE","PICK_OPEN","PICK_CANCEL","DIR","SOURCE_FILE",
                       "SITE_LIST","SITE_PICK","BACKUP","RESTORE","RESTORE_PICK","PLAYER",
                       "COMMENTS","LOAD","AUTO"))


def focused_action(surface,select):
    if surface is None:return None
    target=action_node(surface.nodes,select)
    focus=unique(n for n in surface.nodes if n.get("focused")=="true" and n.get("focusable")=="true")
    return (target,focus) if target is not None and focus is not None else None


def permission_target(raw):
    if not isinstance(raw,str) or len(raw)>1024*1024:
        return False
    targets=re.findall(r"(?im)^[ \t]*(?:Intent |intent=)\{[^\n}]*act="+re.escape(SYSTEM_ACTION)+
                       r"[ \t][^\n}]*?dat=package:([A-Za-z0-9_.]+)(?=[ }])",raw)
    return set(targets)=={PKG}


def restore_toast(raw,pid,success):
    if not isinstance(raw,str) or len(raw)>512_000 or not isinstance(pid,str) or not PID.fullmatch(pid):
        return False
    # API30 TextToastRecord prints the app PID/package and one visible message.
    # Never export the token, notification dump, UID or any other toast text.
    options="|".join(re.escape(x) for x in RESTORE_MESSAGES[success])
    hits=re.findall(r"(?m)^[ \t]*TextToastRecord\{[0-9a-f]+ "+pid+":"+re.escape(PKG)+
                    r"/u0a[0-9]+ token=[^\n]{1,180}? text=("+options+r") duration=1\}[ \t]*$",raw)
    return len(hits)==1


@dataclass(frozen=True)
class Surface:
    owner: tuple
    nodes: list


class Driver:
    def __init__(self,tv,until):
        self.tv,self.sh,self.wait,self.req,self.until=tv,tv["shell"],tv["wait"],tv["require"],until
        self.pid=""
        self.serial=0
        self.grant_possible=False
        self.a05_read=False

    def check(self):self.req(time.monotonic()<self.until,"STORAGE_TIME_EXPIRED")

    def window(self):
        raw=self.sh("dumpsys","window",timeout=4)
        hits=WIN.findall(raw)
        return tuple(hits[0]) if len(hits)==1 else None

    def owns(self,pkg,cls=None):
        win=self.window()
        if win is None or win[1]!=pkg or (cls and win[2].rsplit(".",1)[-1]!=cls):return None
        if pkg==PKG and self.sh("pidof",PKG,timeout=3)!=self.pid:return None
        return win

    def snapshot(self,pkg=PKG,cls=None):
        self.check()
        a=self.owns(pkg,cls)
        if a is None:return None
        timeout=4
        if self.a05_read:
            # API30 DumpCommand itself can wait ten seconds for idle.
            # The old four-second host cutoff can kill a valid read.
            # Never extend the active deadline or count a late value.
            left=self.until-time.monotonic()
            self.req(left>=7,"STORAGE_A05_UI_READ_BUDGET_UNWITNESSED")
            timeout=min(12,left-5)
        self.serial+=1
        # No XML, window tokens, settings fields or raw data are retained/reported.
        data=f"/data/local/tmp/atlas593-storage-{self.serial}.xml"
        try:
            outcome=self.sh("uiautomator","dump",data,timeout=timeout,check=False)
            if self.a05_read:self.check()
            if outcome.returncode!=0:return None
            cat_timeout=min(3,self.until-time.monotonic()) if self.a05_read else 3
            if self.a05_read:self.req(cat_timeout>0,"STORAGE_A05_UI_READ_BUDGET_UNWITNESSED")
            raw=self.sh("cat",data,timeout=cat_timeout,check=False)
            if self.a05_read:self.check()
            nodes=clean_nodes(raw.stdout,pkg) if raw.returncode==0 else []
        finally:
            removed=self.sh("rm","-f",data,timeout=3,check=False)
            if self.a05_read:self.req(removed.returncode==0,"STORAGE_A05_UI_FILE_CLEANUP_UNWITNESSED")
        result=Surface(a,nodes) if nodes and self.owns(pkg,cls)==a else None
        if self.a05_read:self.check()
        return result

    def screen(self,cls):
        return self.wait(lambda:self.owns(PKG,cls),"STORAGE_SURFACE_UNWITNESSED",10)

    def key(self,owner,key):
        self.check()
        self.req(self.owns(owner[1])==owner,"STORAGE_FOCUS_OWNER_CHANGED")
        self.req(key in {"DPAD_UP","DPAD_DOWN","DPAD_LEFT","DPAD_RIGHT","DPAD_CENTER","BACK"},"STORAGE_KEY_SCOPE")
        call=self.sh("input","dpad","keyevent","KEYCODE_"+key,timeout=4,check=False)
        self.req(call.returncode==0 and not call.stdout.strip(),"STORAGE_KEY_NOT_ACKNOWLEDGED")

    def back(self,owner):self.key(owner,"BACK")

    def click(self,select,*,pkg=PKG,cls=None,anchor=None,step=None):
        self.req(step is None or step in FOCUS_STEPS,"STORAGE_FOCUS_STAGE_SCOPE")
        code=lambda base: ("STORAGE_"+step+"_"+base) if step else ("STORAGE_"+base)
        seen=set()
        for _ in range(10):
            surface=self.wait(lambda:self.snapshot(pkg,cls),code("UI_NOT_WITNESSED"),8)
            self.req(anchor is None or surface.owner==anchor,"STORAGE_PERMISSION_TARGET_CHANGED")
            pair=focused_action(surface,select)
            self.req(pair is not None,code("FOCUS_UNWITNESSED"))
            target,focus=pair
            footprint=sig(target),sig(focus)
            self.req(footprint not in seen,code("FOCUS_CYCLE"))
            fresh=self.snapshot(pkg,cls)
            current=focused_action(fresh,select)
            self.req(fresh is not None and fresh.owner==surface.owner and current is not None and
                     (sig(current[0]),sig(current[1]))==footprint,code("FOCUS_CHANGED"))
            if target is focus:
                self.key(surface.owner,"DPAD_CENTER")
                return
            seen.add(footprint)
            key=axis(box(focus),box(target))
            self.req(key is not None,code("FOCUS_UNWITNESSED"))
            self.key(surface.owner,key)
            # An acknowledged key isn't a focus transition. Read a changed
            # same-window focus without repeating a key or "clicking" it.
            # A resource/text with only its bounds changed may be a scrolled
            # view; that isn't enough to show focus reached another node.
            def moved():
                sample=self.snapshot(pkg,cls)
                if sample is None:return False
                self.req(sample.owner==surface.owner,code("FOCUS_OWNER_CHANGED"))
                pair=focused_action(sample,select)
                if pair is None:return False
                candidate=sig(pair[1])
                return candidate[:2]!=footprint[1][:2] or pair[0] is pair[1] and candidate!=footprint[1]
            self.wait(moved,code("FOCUS_NO_PROGRESSION"),6)
        raise ValueError(code("FOCUS_BUDGET"))

    def has(self,select,cls=None):
        a=self.snapshot(PKG,cls)
        return a is not None and unique(n for n in a.nodes if select(n)) is not None

    def permission_switch(self):
        # Deliberately exclude older TV Settings, generic special-access list
        # and all alternate shells. Only the verified app's normal UI qualifies.
        first=self.wait(lambda:self.owns(SYS),"STORAGE_PERMISSION_SURFACE_NOT_RUN",10)
        raw=self.sh("dumpsys","activity","activities",timeout=4)
        self.req(first[2].rsplit(".",1)[-1]=="Settings$AppManageExternalStorageActivity" and
                 permission_target(raw),"STORAGE_PERMISSION_TARGET_NOT_RUN")
        def sample():
            s=self.snapshot(SYS)
            if s is None or s.owner!=first or not any(name(n) in LABEL_FILES for n in s.nodes):return None
            label=unique(n for n in s.nodes if name(n) in SYSTEM_LABELS)
            widget=unique(n for n in s.nodes if n.get("checkable")=="true" and
                         n.get("checked") in ("true","false") and
                         n.get("class")=="android.widget.Switch")
            if label is None or widget is None:return None
            owned_row=unique(n for n in s.nodes if n.get("focusable")=="true" and n.get("clickable")=="true"
                             and descendant(n,label) and descendant(n,widget))
            return (s,widget,owned_row) if owned_row is not None else None
        return first,sample

    def permit(self,grant):
        first,sample=self.permission_switch()
        onset=self.wait(sample,"STORAGE_PERMISSION_SWITCH_NOT_RUN",8)
        self.req(onset[1].get("checked")=="false","STORAGE_PERMISSION_NOT_PRISTINE")
        if grant:
            self.grant_possible=True
            self.click(lambda n:n.get("class")=="android.widget.Switch" and n.get("checkable")=="true",pkg=SYS,anchor=first)
            self.wait(lambda:(hit if (hit:=sample()) is not None and hit[1].get("checked")=="true" else None),
                      "STORAGE_PERMISSION_GRANT_UNWITNESSED",8)
        self.back(first)
        self.screen("FileActivity")

    def revoke(self):
        # This only opens the same normal visible Android Settings screen.
        # The only permission change is a confirmed user's D-pad toggle on
        # this disposable package's own row. Never use package/AppOps writes.
        if self.owns(SYS) is None:
            opened=self.sh("am","start","-W","-a",SYSTEM_ACTION,"-d","package:"+PKG,timeout=5,check=False)
            self.req(opened.returncode==0 and "Status: ok" in opened.stdout.splitlines(),
                     "STORAGE_CLEANUP_PERMISSION_SCREEN")
        first,sample=self.permission_switch()
        witness=self.wait(sample,"STORAGE_CLEANUP_PERMISSION_SWITCH",5)
        if witness[1].get("checked")=="true":
            self.click(lambda n:n.get("class")=="android.widget.Switch" and n.get("checkable")=="true",pkg=SYS,anchor=first)
            self.wait(lambda:(x if (x:=sample()) is not None and x[1].get("checked")=="false" else None),
                      "STORAGE_CLEANUP_REVOCATION_UNWITNESSED",6)
        self.back(first)
        return True

    def reopen(self):
        self.screen("HomeActivity")
        old=self.pid
        self.sh("am","force-stop",PKG,timeout=6)
        self.wait(lambda:not self.sh("pidof",PKG,timeout=3,check=False).stdout.strip(),
                  "STORAGE_COLD_OLD_PROCESS_RETAINED",7)
        since=time.monotonic()
        self.pid=self.tv["start"]()
        self.req(PID.fullmatch(self.pid) and self.pid!=old,"STORAGE_COLD_PID_UNWITNESSED")
        self.screen("HomeActivity")
        return since

    def settings(self):
        self.screen("HomeActivity")
        self.tv["settings"]()
        return self.screen("SettingActivity")

    def editor_value(self):
        # The same source editor's values must bracket its own read and the
        # existing test-only UiAutomation check. An unknown read has no
        # semantic value (and must not win wait simply by being a tuple).
        self.screen("SettingActivity")
        self.click(lambda n:rid(n,"vod"),step="CFG_OPEN")
        assertion=self.tv.get("storage_empty_editor")
        known={"","Please enter the config…","請輸入配置…","请输入配置…"}
        def observe():
            s=self.snapshot(PKG)
            item=unique(n for n in s.nodes if rid(n,"text") and n.get("class")=="android.widget.EditText") if s else None
            return (s.owner,name(item)) if item is not None else None
        if assertion is None:
            first=self.wait(observe,"STORAGE_CONFIG_VALUE_UNWITNESSED",8)
            self.req(observe()==first,"STORAGE_CONFIG_VALUE_CHANGED")
        else:
            held=None
            def checked():
                nonlocal held
                before=observe()
                if before is None:
                    held=None;return None
                owner,value=before
                if value in known:
                    # One successful helper receipt already checks the same
                    # owned editor twice and reads the explicit showing-hint
                    # flag. Never normalize an unwitnessed or typed hint.
                    if not assertion("STORAGE_EMPTY_EDITOR",timeout=5):
                        held=None;return None
                    after=observe()
                    if after is None or after[0]!=owner or after[1] not in known or self.owns(PKG,"SettingActivity")!=owner:
                        held=None;return None
                    return owner,""
                # A non-empty value is never promoted by the hint helper.
                # Recheck the exact raw value in memory, but report only its
                # scoped classification below (not the value).
                if before!=held:
                    held=before;return None
                return before
            first=self.wait(checked,"STORAGE_EDITOR_STATE_UNWITNESSED",16)
        value=first[1]
        self.click(lambda n:rid(n,"negative"),step="CFG_CLOSE")
        self.screen("SettingActivity")
        return (value,) if assertion is None or value in ("",SOURCE_URL) else ("OTHER_SOURCE",)

    def choose(self):
        self.screen("SettingActivity")
        self.click(lambda n:rid(n,"vod"),step="CFG_OPEN")
        self.wait(lambda:self.has(lambda n:rid(n,"choose")),"STORAGE_CONFIG_DIALOG_UNWITNESSED",10)
        self.click(lambda n:rid(n,"choose"),step="PICK_OPEN")

    def cancel(self):
        self.back(self.screen("FileActivity"))
        self.wait(lambda:self.has(lambda n:rid(n,"negative")),"STORAGE_CONFIG_RETURN_UNWITNESSED",8)
        self.click(lambda n:rid(n,"negative"),step="PICK_CANCEL")

    def value(self):
        s=self.snapshot(PKG,"SettingActivity")
        v=unique(n for n in s.nodes if rid(n,"vodUrl")) if s else None
        return None if v is None else (name(v),)

    def site(self,index):
        self.click(lambda n:rid(n,"vodHome"),cls="SettingActivity",step="SITE_LIST")
        self.wait(lambda:self.has(text(LABELS[index])),"STORAGE_SITE_DIALOG_UNWITNESSED",10)
        self.click(text(LABELS[index]),step="SITE_PICK")
        self.wait(lambda:not self.has(text(LABELS[index])),"STORAGE_SITE_DIALOG_NOT_CONSUMED",8)
        self.back(self.screen("SettingActivity"))
        self.screen("HomeActivity")

    def cold_site(self,index,seen):
        self.req(type(index) is int and index in (0,1),"STORAGE_COLD_SITE_SCOPE")
        self.check()
        since=self.reopen()
        self.req(type(since) is float and 0.<since<=time.monotonic(),"STORAGE_COLD_START_CLOCK_UNWITNESSED")
        self.wait(lambda:seen(index,since),"STORAGE_COLD_SITE_FRESH_BODY_UNWITNESSED",15)
        home=self.screen("HomeActivity")
        vod=runpy.run_path(str(Path(__file__).with_name("tv-ci-vod.py")))

        def verify_home():
            self.req(self.owns(PKG,"HomeActivity")==home,"STORAGE_COLD_HOME_OWNER_CHANGED")

        def home_sample():
            verify_home()
            surface=self.snapshot(PKG,"HomeActivity")
            if surface is None:return None
            self.req(surface.owner==home,"STORAGE_COLD_HOME_OWNER_CHANGED")
            nodes=surface.nodes
            # The active home title is the selected site name, not an arbitrary
            # reachable text node. Check the real mounted clickable card too.
            title=vod["resource"](nodes,"title")
            grid=vod["resource"](nodes,"recycler")
            if (title is None or grid is None or name(title)!=LABELS[index] or
                    title.get("enabled")!="true" or box(title)[3]>box(grid)[1]):
                return None
            self.req(not any(rid(n,"name") and name(n)==MEDIA_TITLES[1-index] for n in nodes),
                     "STORAGE_COLD_OTHER_SITE_CARD")
            card=vod["scoped_pick"](grid,"name",{MEDIA_TITLES[index]},(box(title),))
            candidate=card.shape if card is not None and card.owner.get("focusable")=="true" else None
            expected=sum(rid(n,"name") and name(n)==MEDIA_TITLES[index] for n in nodes)
            # An exact visible string outside the proper card hierarchy or a
            # duplicate is not merely 'offscreen'; don't navigate past it.
            self.req(expected==(1 if candidate is not None else 0),"STORAGE_COLD_CARD_AMBIGUOUS")
            menu=vod["home_state"](nodes,source=LABELS[index])
            return (candidate,menu) if candidate is not None or menu is not None else None

        anchor=self.wait(home_sample,"STORAGE_COLD_SITE_HOME_UI_UNWITNESSED",12)
        if anchor[0] is not None:
            confirm=home_sample()
            self.req(confirm is not None and confirm[0]==anchor[0],"STORAGE_COLD_HOME_CARD_CHANGED")
            return

        # The HomeActivity recommendations live after the function/history
        # rows. A fresh Home result can therefore render below the viewport.
        # Traverse the real owned function row using the established D-pad
        # witness. VodActivity starts with Home's currently published Result.
        def inspect_menu():
            sample=home_sample()
            return None if sample is None else sample[1]
        self.req(not seen(index,since,"category"),"STORAGE_COLD_CATEGORY_PREEXISTING")
        vod["acquire_home_vod"]({**self.tv,"wait":self.wait},inspect_menu,verify_home,lambda _:None)
        final=inspect_menu()
        self.req(final is not None and final.focus=="vod" and final==inspect_menu(),
                 "STORAGE_COLD_VOD_FOCUS_UNWITNESSED")
        gate=time.monotonic()
        self.req(not seen(index,since,"category"),"STORAGE_COLD_CATEGORY_PREEXISTING")
        self.key(home,"DPAD_CENTER")
        category=self.screen("VodActivity")

        def inspect_category():
            self.req(self.owns(PKG,"VodActivity")==category,"STORAGE_COLD_CATEGORY_OWNER_CHANGED")
            sample=self.snapshot(PKG,"VodActivity")
            if sample is None:return None
            self.req(sample.owner==category,"STORAGE_COLD_CATEGORY_OWNER_CHANGED")
            self.req(not any(rid(n,"name") and name(n)==MEDIA_TITLES[1-index] for n in sample.nodes),
                     "STORAGE_COLD_OTHER_SITE_CARD")
            if not seen(index,gate,"category"):return None
            kind,card=vod["category_card"](sample.nodes,category=LABELS[index],show=MEDIA_TITLES[index])
            return card if kind=="READY" else None

        card=self.wait(inspect_category,"STORAGE_COLD_CATEGORY_CARD_UNWITNESSED",16)
        self.req(inspect_category()==card,"STORAGE_COLD_CATEGORY_CARD_CHANGED")
        self.back(category)
        self.check()
        self.wait(lambda:self.owns(PKG,"HomeActivity")==home,"STORAGE_COLD_HOME_RETURN_UNWITNESSED",10)

    def restore(self,filename,*,expect_success,strict=False):
        owner=self.screen("SettingActivity") if strict else None
        self.click(lambda n:rid(n,"restore"),cls="SettingActivity",step="RESTORE",anchor=owner)
        match=lambda n:rid(n,"text") and name(n)==filename
        if strict:
            def known_dialog():
                ui=self.snapshot(PKG,"SettingActivity")
                return ui.owner if ui is not None and ui.owner!=owner and unique(n for n in ui.nodes if match(n)) is not None else None
            dialog=self.wait(known_dialog,"STORAGE_RESTORE_ITEM_UNWITNESSED",10)
        else:
            dialog=None
            self.wait(lambda:self.has(match),"STORAGE_RESTORE_ITEM_UNWITNESSED",10)
        def terminal():
            if strict:
                self.check()
                self.req(self.sh("pidof",PKG,timeout=3)==self.pid,"STORAGE_RESTORE_PID_CHANGED")
            evidence=self.sh("dumpsys","notification",timeout=3)
            if strict:
                self.req(self.sh("pidof",PKG,timeout=3)==self.pid,"STORAGE_RESTORE_PID_CHANGED")
                self.check()
            return restore_toast(evidence,self.pid,expect_success)
        self.req(not terminal(),"STORAGE_RESTORE_TOAST_PREEXISTING")
        self.click(match,step="RESTORE_PICK",cls="SettingActivity" if strict else None,anchor=dialog)
        # Without a terminal failure, restarting might cancel a still-queued
        # malformed backup read and fake proof that nothing was written.
        self.wait(terminal,"STORAGE_RESTORE_CALLBACK_UNWITNESSED",9)
        self.wait(lambda:self.value() is not None and not self.has(match),"STORAGE_RESTORE_NOT_CONSUMED",12)
        if strict:
            self.req(self.owns(PKG,"SettingActivity")==owner,"STORAGE_RESTORE_WINDOW_CHANGED")
            self.check()


@contextmanager
def files(tv,scratch,origin):
    sh,req,adb=(tv[i] for i in ("shell","require","adb"))
    owned=[]
    exists=lambda p:sh("test","-e",p,timeout=3,check=False).returncode==0
    req(not exists(ROOT),"STORAGE_FIXTURE_DIR_NOT_FRESH")
    sh("mkdir",ROOT,timeout=4)
    try:
        with tempfile.TemporaryDirectory(dir=scratch,prefix="atlas-storage-") as work:
            temp=Path(work)
            def put(path,data):
                name=path.rsplit("/",1)[-1]
                req((path==ROOT+"/"+name and name in (AJSON,ALTERNATE) or path==BK+"/"+BAD)
                    and not exists(path),
                    "STORAGE_FIXTURE_FILE_REPLACEMENT")
                local=temp/name
                local.write_bytes(data)
                owned.append(path)
                adb("push",str(local),path,timeout=10)
            put(ROOT+"/"+AJSON,source(origin))
            put(ROOT+"/"+ALTERNATE,source(origin,other=True))
            yield exists,put,owned
    finally:
        for path in reversed(owned):sh("rm","-f",path,timeout=4,check=False)
        sh("rmdir",ROOT,timeout=4,check=False)


def run(tv,scratch,report,*,abi,confirmed_isolated=False,seconds=240,only_a05=False,deadline=None):
    """To be called only by the signed, fresh, private hosted Android lane."""
    req=tv["require"]; sh=tv["shell"]
    req(type(only_a05) is bool and type(seconds) is int and confirmed_isolated is True and abi=="arm64-v8a",
        "STORAGE_RUNTIME_SCOPE")
    now=time.monotonic()
    if only_a05:
        # The caller supplies its authentic whole-run monotonic cutoff.
        # Leave file/reverse/permission cleanup separate from the active gate,
        # and still leave the caller's uninstall/emulator shutdown margin.
        req(A05_MIN_ACTIVE<=seconds<=A05_ACTIVE and type(deadline) is float and
            now+seconds+A05_HELPER_RESERVE+A05_OUTER_RESERVE<=deadline<=now+1120,
            "STORAGE_A05_START_BUDGET_NOT_RUN")
    else:
        req(100<=seconds<=300 and deadline is None,"STORAGE_RUNTIME_SCOPE")
    active=now+seconds
    cleanup_end=active+A05_HELPER_RESERVE
    req({name for _,name in socket.if_nameindex()}=={"lo"} and sh("getprop","ro.build.version.sdk")=="30"
        and sh("getprop","ro.kernel.qemu")=="1","STORAGE_RUNTIME_SCOPE")
    d=Driver(tv,active)
    d.a05_read=only_a05
    note=tv.get("storage_progress_note",lambda _:None)
    def observe_stage(code):
        if only_a05:note(code)
    def witness(stage):
        if only_a05:d.check()
        report(stage)
    def remaining(minimum,reason):
        if only_a05:
            d.check()
            req(active-time.monotonic()>=minimum,reason)
    d.pid=sh("pidof",PKG)
    req(PID.fullmatch(d.pid),"STORAGE_PID_UNWITNESSED")
    completed=False
    try:
        with serve(tv) as (origin,seen),files(tv,scratch,origin) as (exists,put,owned):
            d.settings()
            old=d.editor_value()
            req(old==("",),"STORAGE_SOURCE_NOT_PRISTINE")
            if not only_a05:
                d.choose()
                d.permit(False)
                d.cancel()
                req(d.editor_value()==old,"STORAGE_DENIAL_CHANGED_SOURCE")
                report(RESTORED[0])
            d.choose()
            d.permit(True)
            d.click(text("00-AtlasStorage593"),cls="FileActivity",step="DIR")
            d.click(text(AJSON),cls="FileActivity",step="SOURCE_FILE")
            d.wait(lambda:(s if (s:=d.value()) and s[0]==SOURCE_URL else None),"STORAGE_LOCAL_SOURCE_UNWITNESSED",15)
            if not only_a05:
                saved=d.value()
                report(RESTORED[1])
                d.choose()
                d.screen("FileActivity")
                d.cancel()
                req(d.editor_value()==saved,"STORAGE_CANCEL_CHANGED_SOURCE")
                report(RESTORED[2])
            d.site(0)
            d.cold_site(0,seen)
            witness(RESTORED[3])
            d.settings()
            d.site(1)
            d.cold_site(1,seen)
            witness(RESTORED[4])
            d.settings()
            day=sh("date","+%F",timeout=4)
            req(DATE.fullmatch(day),"STORAGE_BACKUP_CLOCK")
            clean=day+".tv"
            archive=BK+"/"+clean
            req(not exists(archive) and not exists(BK+"/"+BAD),"STORAGE_BACKUP_ALREADY_EXISTS")
            d.click(lambda n:rid(n,"backup"),cls="SettingActivity",step="BACKUP")
            # Own exactly the new synthetic backup produced in this fresh guest.
            owned.append(archive)  # exact path was absent before the only app backup attempt
            d.wait(lambda:sh("test","-s",archive,timeout=4,check=False).returncode==0,"STORAGE_BACKUP_NOT_WRITTEN",12)
            def digest(path=archive):
                got=sh("sha256sum",path,timeout=4)
                m=re.fullmatch(r"([0-9a-f]{64})[ \t]+\*?"+re.escape(path),got)
                return m[1] if m is not None else None
            original=digest()
            req(original is not None and (not only_a05 or digest()==original),"STORAGE_BACKUP_DIGEST_UNWITNESSED")
            witness(RESTORED[5])
            remaining(A05_BACKUP_TAIL,"STORAGE_A05_RESTORE_TAIL_BUDGET_UNWITNESSED")
            observe_stage("STORAGE_A05_RETURN_SITE_STARTED")
            d.site(0)
            observe_stage("STORAGE_A05_RETURN_SITE_SELECTED")
            d.cold_site(0,seen)
            observe_stage("STORAGE_A05_RETURN_SITE_COLD_READBACK")
            remaining(A05_NORMAL_TAIL,"STORAGE_A05_NORMAL_TAIL_BUDGET_UNWITNESSED")
            d.settings()
            req(digest()==original,"STORAGE_BACKUP_REPLACED")
            observe_stage("STORAGE_A05_GOOD_RESTORE_STARTED")
            if only_a05:d.restore(clean,expect_success=True,strict=True)
            else:d.restore(clean,expect_success=True)
            observe_stage("STORAGE_A05_GOOD_RESTORE_CALLBACK")
            d.back(d.screen("SettingActivity"))
            d.cold_site(1,seen)
            if only_a05:req(digest()==original,"STORAGE_BACKUP_REPLACED_AFTER_RESTORE")
            witness(RESTORED[6])
            remaining(A05_BAD_TAIL,"STORAGE_A05_BAD_TAIL_BUDGET_UNWITNESSED")
            bad=BK+"/"+BAD
            put(bad,BAD_BODY)
            if only_a05:
                req(digest(bad)==hashlib.sha256(BAD_BODY).hexdigest(),"STORAGE_BAD_FIXTURE_DIGEST_UNWITNESSED")
                req(digest()==original,"STORAGE_BACKUP_REPLACED_BEFORE_BAD")
            d.settings()
            observe_stage("STORAGE_A05_BAD_RESTORE_STARTED")
            if only_a05:d.restore(BAD,expect_success=False,strict=True)
            else:d.restore(BAD,expect_success=False)
            observe_stage("STORAGE_A05_BAD_RESTORE_CALLBACK")
            d.back(d.screen("SettingActivity"))
            d.cold_site(1,seen)
            if only_a05:req(digest()==original,"STORAGE_BACKUP_REPLACED_AFTER_BAD")
            witness(RESTORED[7])
        completed=True
    finally:
        # Standard uninstall still runs immediately after this last case,
        # even when Android's visible toggle cannot be read or restored.
        if getattr(d,"grant_possible",False):
            note=tv.get("storage_cleanup_note",lambda _:None)
            try:
                # API30 may spend ten seconds on each UIAutomator idle
                # read. A05 already reserves 55 seconds after its active
                # deadline (+ 25 for the outer uninstall); do not discard
                # that reserve at the old generic 18-second ceiling.
                # No stage, permission proof or whole-run cutoff changes.
                if only_a05:
                    d.until=min(cleanup_end,time.monotonic()+A05_HELPER_RESERVE)
                    d.check()
                else:
                    d.until=min(d.until+18,time.monotonic()+18)
                revoked=d.revoke()
                if only_a05:d.check()
            except (OSError,ValueError,tv.get("Stop",ValueError)):
                revoked=False
            note("STORAGE_PERMISSION_UI_OFF" if revoked else "STORAGE_PERMISSION_UI_OFF_UNWITNESSED")
            # Preserve a prior substantive error. A newly isolated A05 run
            # must not claim complete acceptance without ordinary revocation;
            # enclosing cleanup still uninstalls the disposable package.
            if completed and only_a05:
                req(revoked,"STORAGE_CLEANUP_REVOCATION_UNWITNESSED")
    return True


def run_a05(tv,scratch,report,*,abi,confirmed_isolated=False,seconds=A05_ACTIVE,deadline=None):
    """Fresh, independently timed A05. No credit from an earlier Android run."""
    return run(tv,scratch,report,abi=abi,confirmed_isolated=confirmed_isolated,seconds=seconds,
               only_a05=True,deadline=deadline)
