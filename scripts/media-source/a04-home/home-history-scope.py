"""A04 normal test lane boundary, designed for an already-booted disposable API30."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
import math
import os
import re
import socket
import stat
import threading
import time
from xml.etree import ElementTree as ET

PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
SCOPE="A04_HOME_HISTORY"
PINS=(
    ("synthetic-sidecar-neutral.mp4",27184,"392eccb303def67baa34f631e9d7cd3ff0feb89c7e80d0fbf0c06c00055c487b"),
    ("tv593-ordinary-speed-clock.mp4",182910,"53cb420b722426303bf5b0a625c94509b9bd253b4ce2e3ef0d402d7815556c1b"),
)
MIN_SECONDS=530.
MAX_SECONDS=1120.
CLEAN_SECONDS=65.
APP_PATH=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)\Z")

class Refusal(ValueError):pass

def must(ok,code):
    if not ok:raise Refusal(code)

def scope_valid(scope,deadline,clock):
    return (type(scope) is tuple and len(scope)==5 and scope[:4]==(SCOPE,ABI,30,"1") and type(scope[2]) is int
            and type(scope[4]) is str and re.fullmatch(r"[a-f0-9]{64}",scope[4]) is not None and
            type(deadline) is float and math.isfinite(deadline) and MIN_SECONDS<=deadline-clock()<=MAX_SECONDS and
            {n for _,n in socket.if_nameindex()}=={"lo"})

def stock(sh,pin):
    must(tuple(sh("getprop",name,timeout=3) for name in
               ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))==("30","1","1"),"A04_CASE_GUEST")
    raw=sh("pm","path",PKG,timeout=4)
    path=APP_PATH.fullmatch(raw) if type(raw) is str else None
    must(path is not None and ".." not in path[1] and
         sh("sha256sum",path[1],timeout=5).split()==[pin,path[1]],"A04_CASE_INSTALLED_BYTES")
    package=sh("dumpsys","package",PKG,timeout=4)
    def fields(k):return re.findall(r"(?m)^[ \t]*"+k+r"=([^ \t\r\n]+)",package)
    must(fields("versionCode")==["593"] and fields("versionName")==["5.9.3"] and fields("primaryCpuAbi")==[ABI],
         "A04_CASE_APK_IDENTITY")
    pid=sh("pidof",PKG,timeout=3)
    must(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",pid),"A04_CASE_STOCK_OWNER")
    return pid

def clips(folder):
    must(isinstance(folder,Path) and folder.is_absolute() and folder.is_dir() and
         folder.resolve(strict=True)==folder,"A04_CASE_FIXTURE_ROOT")
    picked=[]
    for name,length,checksum in PINS:
        path=folder/name
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as opened:
            before=os.fstat(opened.fileno())
            must(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==os.getuid()
                 and before.st_size==length,"A04_CASE_FIXTURE_PATH")
            data=opened.read(length+1)
            after=os.fstat(opened.fileno())
            must((before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)==
                 (after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size) and
                 len(data)==length and data[4:8]==b"ftyp" and sha256(data).hexdigest()==checksum,
                 "A04_CASE_FIXTURE_BYTES")
            picked.append(data)
    must(len(picked)==2 and picked[0]!=picked[1],"A04_CASE_FIXTURE_IDENTITY")
    return tuple(picked)

@contextmanager
def listener(fixture,vod,assets,clock):
    with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as http:
        origin=f"http://127.0.0.1:{http.server_port}"
        http.fixture=fixture["Catalogue"](origin,assets)
        http.journal=fixture["Seen"](clock=clock)
        worker=threading.Thread(target=http.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        try:yield origin,http.server_port,http.journal
        finally:
            http.shutdown()
            worker.join(2.)
            must(not worker.is_alive(),"A04_CASE_FIXTURE_CLEANUP")

def wrappers(tv,storage,cut,hard,nonce,pid,clock):
    must(type(nonce) is str and re.fullmatch(r"[a-f0-9]{16}",nonce),"A04_CASE_TEMP_SCOPE")
    def limit(entry,bound,*args,timeout=8,**kw):
        left=bound-clock()
        must(left>.35,"A04_CASE_BOUND")
        out=tv[entry](*args,timeout=min(timeout,left-.12),**kw)
        must(clock()<bound,"A04_CASE_BOUND")
        return out
    def shell(*args,timeout=8,**kw):return limit("shell",cut,*args,timeout=timeout,**kw)
    def wait(fn,reason,seconds):
        left=cut-clock()
        must(left>.35,"A04_CASE_BOUND")
        def checked():
            must(clock()<cut,"A04_CASE_BOUND")
            out=fn()
            must(clock()<cut,"A04_CASE_BOUND")
            return out
        return tv["wait"](checked,reason,min(seconds,left-.12))
    def cleanup_shell(*args,timeout=8,**kw):return limit("shell",hard,*args,timeout=timeout,**kw)
    guest={**tv,"shell":shell,"wait":wait,"require":must}
    class Owned(storage["Driver"]):
        def check(self):
            must(clock()<cut,"A04_CASE_BOUND")
        def snapshot(self,pkg=PKG,cls=None):
            self.check()
            must(pkg==PKG and cls in ("HomeActivity","SettingActivity","VodActivity"),"A04_CASE_UI_SCOPE")
            self.latest_observation="OWNER_DRIVER_BEFORE_UNWITNESSED"
            owner=self.owns(pkg,cls)
            if owner is None:return None
            must(cut-clock()>19.,"A04_CASE_UI_BUDGET")
            self.serial+=1
            tmp=f"/data/local/tmp/atlas-a04-{nonce}-{self.serial}.xml"
            for flag in ("-e","-L"):
                known=shell("test",flag,tmp,timeout=2,check=False)
                must(known.returncode==1 and not known.stdout.strip(),"A04_CASE_UI_PREEXISTING")
            try:
                self.latest_observation="DUMP_NO_ACK"
                r=shell("uiautomator","dump",tmp,timeout=12,check=False)
                if r.returncode or r.stdout.strip()!="UI hierchary dumped to: "+tmp:return None
                self.latest_observation="XML_READ"
                raw=shell("cat",tmp,timeout=3,check=False)
                if raw.returncode or type(raw.stdout) is not str or not 0<len(raw.stdout)<=180000 or "<!" in raw.stdout:
                    return None
                self.latest_observation="XML_MALFORMED"
                try:tree=ET.fromstring(raw.stdout)
                except ET.ParseError:return None
                self.latest_observation="XML_FOCUS_SCOPE"
                if (tree.tag!="hierarchy" or len(tree)!=1 or tree[0].get("package")!=PKG or
                    any(n.get("focused")=="true" and n.get("package")!=PKG for n in tree.iter("node"))):
                    return None
                self.latest_observation="XML_EMPTY"
                nodes=storage["clean_nodes"](raw.stdout,PKG)
                if not nodes:return None
                self.latest_observation="OWNER_DRIVER_AFTER_UNWITNESSED"
                if self.owns(pkg,cls)!=owner:return None
                self.latest_observation="CURRENT"
                return storage["Surface"](owner,nodes)
            finally:
                clean=cleanup_shell("rm","-f",tmp,timeout=4,check=False)
                must(clean.returncode==0 and not clean.stdout.strip(),"A04_CASE_UI_CLEANUP")
    driver=Owned(guest,cut);driver.pid=pid
    return guest,driver,lambda *a,**kw:limit("adb",hard,*a,**kw)

def run(tv,modules,controls,emit,*,scope,deadline,nonce,fixture_root,clock=time.monotonic):
    must(scope_valid(scope,deadline,clock) and callable(controls) and callable(emit),"A04_CASE_SCOPE")
    assets=clips(fixture_root)
    cut=deadline-CLEAN_SECONDS
    pid=stock(tv["shell"],scope[-1])
    guest,d,clean_adb=wrappers(tv,modules["storage"],cut,deadline,nonce,pid,clock)
    def control(*args,timeout=8):
        must(cut-clock()>timeout+.35,"A04_CASE_HELPER_CUT")
        out=controls(*args,timeout=timeout)
        must(clock()<cut,"A04_CASE_HELPER_CUT")
        return out
    expected=modules["keys"]["PHASES"]
    collected=[]
    def stash(code):
        must(clock()<cut and len(collected)<len(expected) and code==expected[len(collected)],"A04_CASE_PHASE_ORDER")
        collected.append(code)
    exact=modules["host"]["Normal"](guest,modules["vod"],modules["category"],modules["progress"],
                                    modules["keys"],modules["proof"],modules["v06"]["RELEASE"],
                                    modules["v06"]["service_observation"],d,control,cut=cut,clock=clock)
    # The existing V06 reverse guard removes only its own verified forwarding.
    with listener(modules["fixture"],modules["vod"],assets,clock) as (origin,port,journal):
        with modules["v06"]["reverse"]({**guest,"adb":clean_adb},port):
            ok=exact.run(origin,journal,stash)
    must(ok is True and tuple(collected)==expected and clock()<deadline,"A04_CASE_RUNTIME_OR_CLEANUP")
    def final_shell(*args,timeout=4,**kw):
        left=deadline-clock()
        must(left>.35,"A04_CASE_FINAL_SCOPE")
        out=tv["shell"](*args,timeout=min(timeout,left-.12),**kw)
        must(clock()<deadline,"A04_CASE_FINAL_SCOPE")
        return out
    must(stock(final_shell,scope[-1])==pid and clock()<deadline,"A04_CASE_FINAL_SCOPE")
    for phase in collected:
        must(clock()<deadline,"A04_CASE_REPORT_DEADLINE")
        emit(phase)
    return True
