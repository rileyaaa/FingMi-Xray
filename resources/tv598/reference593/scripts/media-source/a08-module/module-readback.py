"""Ordinary disposable API30 stock module list, with no module/package actions."""
from dataclasses import dataclass
import re
import socket
import time
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="A08_MODULE_ADMISSION"
PHASES=("A08_OWNED_MODULE_LIST","A08_MISSING_BDJ_CANNOT_TEST","A08_BACK_TO_ORIGINAL_HOME")
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
WIN=re.compile(r"[0-9a-f]{1,16}\Z")
BASE_APK=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)\Z")
# Exact roles and English labels from the pinned TV layout/resources.
ROWS=(("mpv","MPV"),("ocr","OCR"),("bdj","BD-J"))
LABELS={"Not installed":"ABSENT","Not available yet":"UNAVAILABLE",
        "Operation failed":"CATALOG_FAILURE","Download":"DOWNLOAD_ACTION"}
MODULE_PKG="com.fongmi.runtime.bdj"
DESCRIPTION="Opens interactive BD-J menus on Blu-ray ISO images."
ACTIVE=300
CLEAN=55

def must(value,why):
    if not value:
        raise ValueError(why)

def owned(win,activity):
    return (type(win) is tuple and len(win)==3 and win[1]==PKG and
            isinstance(win[0],str) and WIN.fullmatch(win[0]) and
            win[2] in (".ui.activity."+activity,PKG+".ui.activity."+activity))

def leaf(n,role):
    return n.get("resource-id")==PKG+":id/"+role

def one(items):
    items=tuple(items)
    return items[0] if len(items)==1 else None

def box(n):
    m=re.fullmatch(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]",n.get("bounds",""))
    if m:
        x,y,u,v=map(int,m.groups())
        if 0<=x<u<=4096 and 0<=y<v<=4096:return (x,y,u,v)
    return None

def inside(x,y):
    return x is not None and y is not None and x[0]<=y[0]<y[2]<=x[2] and x[1]<=y[1]<y[3]<=x[3]

def nodes(raw):
    if type(raw) is not str or len(raw)>180000 or "<!" in raw:return None
    try:doc=ET.fromstring(raw)
    except ET.ParseError:return None
    if (doc.tag!="hierarchy" or len(doc)!=1 or doc[0].tag!="node" or doc[0].get("package")!=PKG or
            any(n.get("focused")=="true" and n.get("package")!=PKG for n in doc.iter("node"))):
        return None
    return [n for n in doc.iter("node") if n.get("package")==PKG and box(n) and n.get("visible-to-user","true")=="true"]

def enabled(n):return n.get("enabled")=="true"
def clickable(n):return enabled(n) and n.get("focusable")=="true" and n.get("clickable")=="true"

@dataclass(frozen=True)
class ModuleEvidence:
    owner:tuple
    focused:str
    frame:tuple
    missing:str
    unresolved:str

def describe(owner,raw,note=lambda reason:None):
    def refuse(why):
        note(why);return None
    if not owned(owner,"ModuleActivity"):return refuse("OWNER")
    views=nodes(raw)
    if not views:return refuse("ROOT")
    heading=one(n for n in views if n.get("text")=="Modules")
    # ModuleActivity.render disables clicks on the *global Check* while any
    # optional module is checking. Its focusable state can still be the real
    # passive navigation anchor; there is no action on Check in this case.
    check=one(n for n in views if leaf(n,"check") and n.get("text")=="Check" and
              enabled(n) and n.get("focusable")=="true")
    if heading is None or check is None:return refuse("HEADER")
    stack=[("check",check)]
    missing=""
    unresolved="NO_STATUS"
    for role,caption in ROWS:
        row=one(n for n in views if leaf(n,role) and clickable(n))
        if row is None:return refuse("CARD_ROLE")
        rowarea=box(row)
        title=one(n for n in row.iter("node") if leaf(n,"title") and n.get("text")==caption and n in views)
        if title is None or not inside(rowarea,box(title)):return refuse("CARD_LABEL")
        if role=="bdj":
            badges=[n for n in row.iter("node") if leaf(n,"status") and n in views and inside(rowarea,box(n))]
            busy=[n for n in row.iter("node") if leaf(n,"progress") and n in views and inside(rowarea,box(n))]
            if len(badges)==1 and not busy and badges[0].get("content-desc") in LABELS:
                missing=LABELS[badges[0].get("content-desc")]
                unresolved=""
            elif len(busy)==1 and not badges and busy[0].get("content-desc")=="Checking…":
                unresolved="CHECKING"
            elif badges or busy:
                unresolved="UNKNOWN_STATE"
        stack.append((role,row))
    # Stacked cards never overlap in the exact module list. UI pixels alone
    # cannot disambiguate a card; the real focused role must be unique.
    places=tuple(box(n) for _,n in stack)
    if any(a[3]>b[1] for a,b in zip(places,places[1:])):return refuse("GEOMETRY")
    if any(max(a[0],b[0])>=min(a[2],b[2]) for a,b in zip(places[1:],places[2:])):return refuse("GEOMETRY")
    focus=one(n for n in views if n.get("focused")=="true")
    role=one(k for k,n in stack if n is focus)
    return ModuleEvidence(owner,role,places,missing,unresolved) if role is not None else refuse("FOCUS")

def safe_dialog(owner,raw,kind):
    views=nodes(raw)
    if not owned(owner,"ModuleActivity") or not views:return None
    title=one(n for n in views if leaf(n,"title") and n.get("text")=="BD-J")
    desc=one(n for n in views if leaf(n,"description") and n.get("text")==DESCRIPTION)
    if title is None or desc is None or title is desc or box(title)[3]>box(desc)[1]:return None
    # The missing module has no actionable Test/Download/Remove/native work.
    # Stock first-entry refresh may show failure in an offline guest. Require
    # the exact finite row and dialog kind; never export its error message.
    if kind not in LABELS.values() or any(any(leaf(n,r) for r in ("remove","health","progress","check"))
                                         and enabled(n) for n in views):return None
    action=[n for n in views if leaf(n,"test") and enabled(n)]
    status=[n for n in views if leaf(n,"status") and enabled(n)]
    error=[n for n in views if leaf(n,"error") and enabled(n)]
    download=None
    if kind=="DOWNLOAD_ACTION":
        # The row's optional Download action uses the same Android ID as
        # Test. A failed auto-catalog check can leave this action available
        # even though Test is disallowed. Read it, but never send input to it.
        if len(action)!=1 or action[0].get("text")!="Download" or not clickable(action[0]):return None
        download=action[0]
        if status or error:
            if (len(status)!=1 or status[0].get("text")!="Operation failed" or
                len(error)!=1 or not error[0].get("text","").startswith("Failed: ")):return None
    elif action:return None
    elif kind=="ABSENT":
        if status or error or any(leaf(n,"statusRow") and enabled(n) for n in views):return None
    elif len(status)!=1 or LABELS.get(status[0].get("text"))!=kind or (
         kind=="CATALOG_FAILURE" and (len(error)!=1 or not error[0].get("text","").startswith("Failed: ")) or
         kind=="UNAVAILABLE" and error):return None
    if any(n is not download and clickable(n) and n.get("text") in ("Download","Update","Restart","Test","Remove","Check")
           for n in views):return None
    return (owner,box(title),box(desc),kind)

def steady(read,wait,why):
    last=None
    def both():
        nonlocal last
        got=read()
        if got is not None and got==last:return got
        last=got;return None
    return wait(both,why,28)

def journey(d,read_module,absent,report):
    home=d.screen("HomeActivity")
    pid=d.pid
    must(type(pid) is str and PID.fullmatch(pid) and owned(home,"HomeActivity"),"A08_MODULE_HOME_OWNER")
    settings=d.settings()
    must(owned(settings,"SettingActivity") and settings[0]!=home[0] and d.pid==pid,
         "A08_MODULE_SETTINGS_OWNER")
    # Only this Settings row can be affirmed; no Check, Download, Test,
    # Remove, update, restart, install or external URI is ever selected.
    d.click(lambda n:leaf(n,"module") and
            len([x for x in n.iter("node") if x.get("text")=="Modules" and x.get("package")==PKG])==1,
            cls="SettingActivity",anchor=settings)
    module=d.screen("ModuleActivity")
    must(owned(module,"ModuleActivity") and module[0] not in (home[0],settings[0]),"A08_MODULE_LIST_OWNER")
    observations=set()
    def page():
        win,xml=read_module()
        must(d.pid==pid and win==module,"A08_MODULE_LIST_OWNER")
        return describe(win,xml,observations.add)
    try:
        start=steady(page,d.wait,"A08_MODULE_LIST_NOT_WITNESSED")
    except Exception as failure:
        if str(failure)=="A08_MODULE_LIST_NOT_WITNESSED":
            # Finite observation only, no app state or raw text/timing leaves.
            order=("FOCUS","GEOMETRY","CARD_LABEL","CARD_ROLE","HEADER","ROOT","OWNER")
            print("A08_MODULE_LIST_OBSERVATION_"+next((n for n in order if n in observations),"UNSTABLE"),flush=True)
        raise
    must(absent(),"A08_MODULE_PACKAGE_ABSENCE_NOT_WITNESSED")
    if not start.missing:
        # ModuleActivity's first refresh publishes Checking asynchronously
        # before the card's real settled status. Read-only wait under the
        # same focus and geometry, never click Check to force readiness.
        pending_view=start
        seen={start.unresolved}
        def settled_bdj():
            q=page()
            if q is None:
                seen.add("SURFACE");return None
            must((q.owner,q.focused,q.frame)==(pending_view.owner,pending_view.focused,pending_view.frame),
                 "A08_MODULE_READINESS_OWNER")
            if not q.missing:seen.add(q.unresolved);return None
            return q
        try:
            start=steady(settled_bdj,d.wait,"A08_MODULE_BDJ_READINESS_NOT_WITNESSED")
        except Exception as failure:
            if str(failure)=="A08_MODULE_BDJ_READINESS_NOT_WITNESSED":
                order=("UNKNOWN_STATE","NO_STATUS","CHECKING","SURFACE")
                print("A08_MODULE_BDJ_OBSERVATION_"+next((x for x in order if x in seen),"UNSTABLE"),flush=True)
            raise
    must(start.missing,"A08_MODULE_BDJ_READINESS_NOT_WITNESSED")
    report(PHASES[0])
    row_order=("check","mpv","ocr","bdj")
    curr=start
    for _ in range(3):
        if curr.focused=="bdj":break
        wanted=row_order[row_order.index(curr.focused)+1]
        must(page()==curr,"A08_MODULE_FOCUS_CHANGED")
        d.key(module,"DPAD_DOWN")
        def moved():
            q=page()
            return q if q is not None and q.missing==start.missing and q.focused==wanted else None
        curr=steady(moved,d.wait,"A08_MODULE_FOCUS_NOT_WITNESSED")
    must(curr.focused=="bdj" and curr.missing==start.missing and page()==curr and absent(),"A08_MODULE_FOCUS_CHANGED")
    d.key(module,"DPAD_CENTER")
    def catalogued_dialog():
        win,xml=read_module()
        if win==module:return None
        must(d.pid==pid and owned(win,"ModuleActivity") and win[0] not in (home[0],settings[0]),
             "A08_MODULE_DIALOG_OWNER")
        return safe_dialog(win,xml,start.missing)
    popup=steady(catalogued_dialog,d.wait,"A08_MODULE_NO_TEST_NOT_WITNESSED")
    report(PHASES[1])
    d.back(popup[0])
    must(d.screen("ModuleActivity")==module,"A08_MODULE_RETURN_OWNER")
    restored=steady(page,d.wait,"A08_MODULE_REFLOW_NOT_WITNESSED")
    must(restored.missing==start.missing and d.pid==pid and absent(),"A08_MODULE_RETURN_OWNER")
    d.back(module)
    must(d.screen("SettingActivity")==settings,"A08_MODULE_BACK_SETTINGS_OWNER")
    d.back(settings)
    must(d.screen("HomeActivity")==home and d.pid==pid and
         d.owns(PKG,"HomeActivity")==home,"A08_MODULE_BACK_HOME_OWNER")
    report(PHASES[2]);return True

def run(tv,settings,storage,report,*,sha,version,deadline,clock=time.monotonic):
    # Caller still owns APK installation/uninstall and exact schema. This
    # sidecar doesn't do anything when the caller has not opened its case.
    receipt=tv["REPORT"]; got=receipt.load(); rows=got.get("tests",{})
    must(got.get("identity")==receipt.who and receipt.who.get("attempt")=="1" and
         receipt.who.get("job")=="android-test" and type(version) is int and got.get("v")==version and
         got.get("phase")=="ANDROID_READY" and got.get("final") is None and set(rows)=={ABI} and
         type(sha) is str and re.fullmatch(r"[0-9a-f]{64}",sha) and rows[ABI].get("apk_sha256")==sha and
         rows[ABI].get("install")=="VERIFIED" and rows[ABI].get("cases")=={CASE:"STARTED"} and
         callable(report) and type(deadline) is float and ACTIVE+CLEAN<=deadline-clock()<=1120 and
         {n for _,n in socket.if_nameindex()}=={"lo"},"A08_MODULE_RUN_SCOPE")
    sh=tv["shell"]
    must(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and
         sh("getprop","ro.build.version.sdk",timeout=3)=="30","A08_MODULE_DEVICE_SCOPE")
    apk=sh("pm","path",PKG,timeout=3)
    leaf=BASE_APK.fullmatch(apk) if type(apk) is str else None
    must(leaf is not None and ".." not in leaf[1],"A08_MODULE_APK_PATH")
    sha_read=sh("sha256sum",leaf[1],timeout=4)
    must(type(sha_read) is str and sha_read.split()==[sha,leaf[1]],"A08_MODULE_APK_HASH")
    active=deadline-CLEAN
    d=settings["settings_reader"](storage,tv,active)
    d.pid=sh("pidof",PKG,timeout=3)
    must(type(d.pid) is str and PID.fullmatch(d.pid),"A08_MODULE_PROCESS")
    def parse(result):
        return result.stdout.strip() if getattr(result,"returncode",1)==0 and type(getattr(result,"stdout",None)) is str else None
    def module_xml():
        owner=d.owns(PKG,"ModuleActivity")
        if not owned(owner,"ModuleActivity"):return (owner,None)
        must(active-clock()>=20,"A08_MODULE_DUMP_BUDGET")
        leafpath=f"/data/local/tmp/atlas593-a08-{time.monotonic_ns()}.xml"
        before=d.sh("test","-e",leafpath,timeout=2,check=False)
        must(before.returncode==1 and not before.stdout.strip(),"A08_MODULE_DUMP_PATH")
        raw=None
        try:
            dumped=d.sh("uiautomator","dump",leafpath,timeout=12,check=False)
            if parse(dumped)=="UI hierchary dumped to: "+leafpath:
                raw=parse(d.sh("cat",leafpath,timeout=2,check=False))
        finally:
            must(clock()+3<deadline,"A08_MODULE_XML_CLEANUP_BUDGET")
            deleted=sh("rm","-f",leafpath,timeout=2,check=False)
            must(getattr(deleted,"returncode",1)==0,"A08_MODULE_XML_CLEANUP")
        after=d.owns(PKG,"ModuleActivity")
        return (after,raw if owner==after else None)
    seen=[]
    def phase(code):
        must(clock()<active and PHASES[len(seen)]==code,"A08_MODULE_PHASE")
        seen.append(code);report(code)
    def absent():
        return parse(d.sh("pm","list","packages","--user","0",MODULE_PKG,timeout=3,check=False))==""
    done=journey(d,module_xml,absent,phase)
    must(done is True and tuple(seen)==PHASES,"A08_MODULE_NOT_COMPLETE")
    return True
