"""Ordinary stock MKV return, below the existing synthetic-mkv admission."""
from pathlib import Path
from secrets import token_hex
import re
import runpy
from xml.etree import ElementTree as ET

D=Path(__file__).resolve().parents[1]
A=runpy.run_path(str(D/"adaptive-release/adaptive-release.py"))
M=A["M"]
PKG,VIDEO=A["PKG"],A["VIDEO"]
RESULTS=A["RESULTS"] | {"COMPACT_NOT_WITNESSED","FULL_NOT_WITNESSED","XML_CLEANUP_FAILED"}
MAX_RESUME_POSITION=45_000  # fixed fixture: 66 s, not a natural-end exit
BOX=re.compile(r"\[(\d{1,5}),(\d{1,5})\]\[(\d{1,5}),(\d{1,5})\]")

def box(n):
    match=BOX.fullmatch(n.get("bounds",""))
    if not match:return None
    l,t,r,b=map(int,match.groups())
    return (l,t,r,b) if l<r and t<b else None

def contains(a,b):
    return bool(a and b and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3])

def one(xs):
    xs=list(xs)
    return xs[0] if len(xs)==1 else None

def compact(raw):
    # Do not infer compactness from a fullscreen probe's failure or a WMS
    # token alone. This is the original stock 400x225dp video and adjacent
    # title in the same progressLayout, and a genuine app input focus.
    if type(raw) is not str or not 0<len(raw)<=180000 or "<!" in raw or "\0" in raw:return None
    try:x=ET.fromstring(raw)
    except ET.ParseError:return None
    if x.tag!="hierarchy" or x.get("rotation")!="0" or len(x)!=1 or x[0].get("package")!=PKG:
        return None
    rows=list(x[0].iter("node"))
    if not rows or len(rows)>700:return None
    def own(n):return n.get("package")==PKG and n.get("enabled")=="true" and box(n) is not None
    def rid(n,k):return n.get("resource-id")==PKG+":id/"+k
    structural={"progressLayout","video","name","control","action","error","center"}
    if any(rid(n,k) and not own(n) for n in rows for k in structural):
        return None
    if any(rid(n,k) for n in rows for k in ("control","action","error","center")):
        return None
    layout=one(n for n in rows if rid(n,"progressLayout"))
    if layout is None or not contains(box(x[0]),box(layout)):return None
    root=box(layout)
    if (root[2]-root[0]) < (root[3]-root[1])*1.25:return None
    video=one(n for n in rows if rid(n,"video"))
    name=one(n for n in rows if rid(n,"name"))
    focus=one(n for n in rows if n.get("focused")=="true")
    if (video is None or name is None or focus is None or not own(focus)
            or focus.get("focusable")!="true" or focus not in layout.iter("node")
            or video not in list(layout) or name not in list(layout)
            or name.get("text")!="AtlasMKVProof" or video.get("focusable")!="true"
            or video.get("class")!="android.widget.FrameLayout"):
        return None
    v,n=box(video),box(name)
    if (not all(contains(root,b) for b in (v,n,box(focus)))
            or not (root[0]<v[0]<v[2]<=n[0]<n[2]<=root[2])
            or not (v[1]<=n[1]<v[3])
            or not .18<=(v[2]-v[0])/(root[2]-root[0])<=.65
            or not 1.60<=(v[2]-v[0])/(v[3]-v[1])<=1.96):
        return None
    return root,v,n,focus.get("resource-id"),box(focus)

class Tail:
    def __init__(self,probe,shell):
        self.probe,self.cleanup_shell=probe,shell
        self.video=None
        self.sent=False
        self.cleanup_failed=False

    def foreground(self):
        p=self.probe
        if p.home is None:return False
        try:
            got=p.own(VIDEO,min(p.cut,p.now()+4.0))
            if got is None or got.pid!=p.home.pid or got.task!=p.home.task:return False
            if self.video is None:self.video=got
            return self.video==got
        except (p.tv["Stop"],ValueError,OSError):
            return False

    def _hierarchy(self,cut):
        p=self.probe
        leaf="/data/local/tmp/tv593-mkv-read-"+token_hex(12)+".xml"
        # Unique name, exact single new file and independent cleanup reserve.
        if p.cut-p.now()<18 or not p.still(self.video,cut):return None
        try:
            q=p.call("uiautomator","dump",leaf,limit=cut,timeout=12,check=False)
            if q.returncode!=0 or q.stdout.strip()!="UI hierchary dumped to: "+leaf:return None
            read=p.call("cat",leaf,limit=cut,timeout=2.5,check=False)
            return compact(read.stdout) if read.returncode==0 and p.still(self.video,cut) else None
        finally:
            try:
                rm=self.cleanup_shell("rm","-f",leaf,timeout=3,check=False)
                self.cleanup_failed |= rm.returncode!=0
            except (p.tv["Stop"],ValueError,OSError):
                self.cleanup_failed=True

    def _owned_playing(self,reader):
        row=reader(timeout=2.5)
        p=self.probe
        if (not M["same_control_target"](row) or row.owner is None or row.owner[0]!=self.video.pid
                or row.owner[2]!=0 or row.active is not True or row.updated is None
                or not row.record_tag or row.position is None or row.position>=MAX_RESUME_POSITION):
            return None
        return row

    def back(self,reader,complete,traffic,controls):
        p=self.probe
        if p.cut-p.now()<40 or self.sent:return "BUDGET_NOT_RUN"
        try:
            if not self.foreground() or complete() is not True:
                return "OWNER_NOT_WITNESSED"
            before=self._owned_playing(reader)
            if before is None:return "PLAYING_NOT_WITNESSED"
            # The original, same-package read-only helper proves real focus in
            # the unobstructed full-screen video. Do not infer it from title.
            if not controls("OWNED_FULLSCREEN",timeout=6):
                return "FULL_NOT_WITNESSED"
            active=self._owned_playing(reader)
            if (active is None or active.owner!=before.owner or active.record_tag!=before.record_tag
                    or active.updated<before.updated or active.position<before.position or not self.foreground()):
                return "PLAYING_NOT_WITNESSED"
            self.sent=True
            q=p.call("input","dpad","keyevent","KEYCODE_BACK",timeout=3,check=False)
            if q.returncode!=0 or q.stdout.strip():return "KEY_NOT_ACKNOWLEDGED"
            hit=self._hierarchy(min(p.cut-19.,p.now()+17.))
            if self.cleanup_failed:return "XML_CLEANUP_FAILED"
            if hit is None:return "COMPACT_NOT_WITNESSED"
            now=self._owned_playing(reader)
            if (now is None or now.owner!=active.owner or now.record_tag!=active.record_tag
                    or now.updated<active.updated or now.position<active.position or not self.foreground()):
                return "PLAYING_NOT_WITNESSED"
            def same(*,timeout):
                row=reader(timeout=timeout)
                return row if row.owner==now.owner and row.record_tag==now.record_tag and \
                    row.updated is not None and row.updated>=now.updated and row.position is not None and \
                    now.position<=row.position<MAX_RESUME_POSITION else M["Read"]("TITLE_UNVERIFIED","SESSION_OWNER_UNVERIFIED",None)
            # Remaining owner and quiet-release proof exactly matches ordinary
            # adaptive Back; MKV enters only via this guarded, compact path.
            return p.back(same,complete,traffic,family="MKV",position_proved=True,checked_video=self.video)
        except (p.tv["Stop"],ValueError,OSError):
            return "XML_CLEANUP_FAILED" if self.cleanup_failed else "READ_NOT_WITNESSED"
