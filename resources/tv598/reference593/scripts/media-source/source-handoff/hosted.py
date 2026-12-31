"""Existing loopback-only TV follow-up harness; same attested stock package."""
from hashlib import sha1
from pathlib import Path
import re,runpy,time,xml.etree.ElementTree as ET
PKG="com.fongmi.android.tv"
PID=re.compile("[1-9][0-9]{0,9}")
SHA=re.compile("[a-f0-9]{64}")

def require(ok,code):
    if not ok:raise ValueError("TV_ORDINARY_SOURCE_"+code)

def installed(shell,expected):
    if not isinstance(expected,str) or not SHA.fullmatch(expected):return False
    original=shell("pm","path",PKG,timeout=4)
    m=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)",original)
    if not m or ".." in m[1]:return False
    content=shell("sha256sum",m[1],timeout=5)
    return (content.split()==[expected,m[1]] and
            shell("pm","path",PKG,timeout=4)==original)

def ordinary_guest(tv,storage,pid,cut):
    # Normal stock V06 focus driver; no extra helper or App entry.
    sh=tv["shell"]
    def shell(*args,timeout=20,**kw):
        left=cut-time.monotonic()
        require(left>.4,"ACTIVE_CUTOFF")
        try:return sh(*args,timeout=min(left-.1,timeout),**kw)
        finally:require(time.monotonic()<cut,"ACTIVE_CUTOFF")
    def wait(fn,reason,seconds):
        left=cut-time.monotonic()
        require(left>.4,"ACTIVE_CUTOFF")
        def check():
            x=fn()
            require(time.monotonic()<cut,"ACTIVE_CUTOFF")
            return x
        return tv["wait"](check,reason,min(seconds,left))
    class Owned(storage["Driver"]):
        def snapshot(self,pkg=PKG,cls=None):
            require(pkg==PKG and cls in ("HomeActivity","SettingActivity","VodActivity"),"UI_SCOPE")
            before=self.owns(pkg,cls)
            if before is None:return None
            require(cut-time.monotonic()>=19,"UI_BUDGET")
            name="/data/local/tmp/atlas593-source-"+str(time.monotonic_ns())+".xml"
            try:
                out=self.sh("uiautomator","dump",name,timeout=12,check=False)
                if out.returncode or out.stdout.strip()!="UI hierchary dumped to: "+name:return None
                raw=self.sh("cat",name,timeout=3,check=False)
                if raw.returncode or len(raw.stdout)>180000 or "<!" in raw.stdout:return None
                try:root=ET.fromstring(raw.stdout)
                except ET.ParseError:return None
                if (root.tag!="hierarchy" or len(root)!=1 or root[0].get("package")!=PKG or
                        any(n.get("focused")=="true" and n.get("package")!=PKG for n in root.iter("node"))):return None
                visible=storage["clean_nodes"](raw.stdout,PKG)
            finally:
                # Only this self-created file; separate cleanup time survives the active cutoff.
                done=sh("rm","-f",name,timeout=3,check=False)
                require(done.returncode==0,"UI_CLEANUP")
            return storage["Surface"](before,visible) if visible and self.owns(pkg,cls)==before else None
    guest={**tv,"shell":shell,"wait":wait}
    d=Owned(guest,cut);d.pid=pid
    return guest|{"profile_driver":d}

def run(tv,abi,pin,folder,report,*,deadline):
    require(folder.resolve(strict=True)==Path(__file__).resolve().parent.parent and
            type(deadline) is float and 480<=deadline-time.monotonic()<=630 and
            abi=="arm64-v8a" and isinstance(pin,str) and SHA.fullmatch(pin),"STOCK_BINDING")
    pid=tv["shell"]("pidof",PKG,timeout=4)
    require(isinstance(pid,str) and PID.fullmatch(pid),"STOCK_PID")
    def read(relative):
        return runpy.run_path(str(folder/relative))
    storage=read("tv-ci-source-storage.py")
    stock=read("v06-profile/profile-journey.py")
    vod=read("tv-ci-vod.py")
    vehicle=ordinary_guest(tv,storage,pid,deadline-60)
    normal=stock["Normal"](vehicle,vod,None,storage,None,None,pid,deadline-60,None)
    clips=stock["clips_from_checkout"](folder)
    source=(folder/"tv-source.py").read_bytes()
    oid=sha1(f"blob {len(source)}\0".encode()+source,usedforsecurity=False).hexdigest()
    manifest=dict(abi=abi,attempt=1,api=30,apk=pin,generator=oid)
    runner=read("source-handoff/entry.py")
    outcome=runner["run"](vehicle,stock,vod,clips,normal,manifest,report,
                             deadline=deadline,installed=installed)
    require(outcome==runner["FINAL"],"FINAL_NOT_WITNESSED")
    report(outcome)
    return True
