"""A candidate read of an already-attested synthetic TV rail; does not start Android."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as ET
import math,re,subprocess,time

D=Path(__file__).resolve().parent
K=run_path(str(D/"normal-scale-picker.py"))
PKG=K["PREFIX"]
RESUMED=re.compile(r"^[ \t]*mResumedActivity: ActivityRecord\{([0-9a-f]{1,20}) u0 "
                   + re.escape(PKG)+r"/(?:\.|"+re.escape(PKG)+r"\.)ui\.activity\.VideoActivity t[1-9][0-9]{0,6}\}$",re.M)
def need(ok,v):
    if not ok:raise ValueError(v)

def scoped_reader(tv,vod,proof,*,apk,pid,uid,episode,nonce,installed,limit,release_limit,clock=time.monotonic):
    """No writable outside the one owned synthetic app tmp lease. Caller verifies install and helper."""
    need(type(apk) is str and re.fullmatch(r"[0-9a-f]{64}",apk) and type(pid) is int and pid>0
         and type(uid) is int and 10000<=uid<=19999 and episode==vod["EPISODES"][1]
         and type(nonce) is str and re.fullmatch(r"[0-9a-f]{16}",nonce)
         and type(limit) is type(release_limit) is float and math.isfinite(limit) and math.isfinite(release_limit)
         and 16<=limit-clock()<=100 and 4<=release_limit-limit<=20,"P05_RAIL_SCOPE")
    sh=tv["shell"]; count=0
    def bounded(*a,timeout=3,check=True,finish=limit):
        slack=finish-clock()
        need(slack>.25,"P05_RAIL_TIME")
        r=sh(*a,timeout=min(timeout,slack-.12),check=check)
        need(clock()<finish,"P05_RAIL_TIME")
        return r
    need(callable(installed) and installed(bounded,PKG)==apk,"P05_RAIL_WRONG_INSTALL")
    v={**tv,"shell":bounded}
    def identity(state):
        before=bounded("pidof",PKG)
        window=vod["current_window"](v,"VideoActivity")
        records=RESUMED.findall(bounded("dumpsys","activity","activities",timeout=4))
        r=vod["observed_episode"](bounded("dumpsys","media_session",timeout=4),episode,proof,paused=state=="PAUSED")
        after=bounded("pidof",PKG)
        need(type(before) is str and before==after==str(pid) and isinstance(window,str)
             and windowsafe(window) and len(records)==1 and r is not None and
             r.owner==(pid,uid,0) and isinstance(r.record_tag,str) and bool(r.record_tag) and r.active is True
             and r.status==state and (state=="PAUSED" or r.speed==1.)
             and type(r.position) is int and type(r.updated) is int and r.position>=0 and r.updated>0,
             "P05_RAIL_UNOWNED")
        return records[0],window,r.record_tag,r.position,r.updated
    def windowsafe(x):return re.fullmatch(r"[A-Za-z0-9]{1,20}",x) is not None
    def path_ok_not_existing(f):
        for flag in ("-e","-L"):
            a=bounded("test",flag,f,timeout=2,check=False)
            need(a.returncode==1 and a.stdout.strip()=="","P05_RAIL_NOT_OWNED_TEMP")
    def parse_shape(xml):
        need(type(xml) is str and 20<=len(xml)<=130000 and "<!" not in xml,"P05_RAIL_XML")
        try:root=ET.fromstring(xml)
        except ET.ParseError:raise ValueError("P05_RAIL_XML") from None
        need(root.tag=="hierarchy" and len(root)==1 and root[0].get("package")==PKG,"P05_RAIL_ROOT")
        elements=tuple(root.iter("node"))
        need(1<=len(elements)<=1100 and all(n.get("package")==PKG for n in elements),"P05_RAIL_XML")
        strict=tuple((n.get("resource-id",""),n.get("class",""),n.get("bounds",""))
                     for n in (root[0],*tuple(root[0])[:12]))
        # Layout fingerprint, not a framework root ID. Timing and WMS own
        # are checked before and after; actual eligibility also needs the
        # strict role graph and focus from the current XML.
        return sha256(repr(strict).encode()).hexdigest()[:16]
    def sample(state="PAUSED"):
        nonlocal count
        need(state in ("PAUSED","PLAYING"),"P05_RAIL_PLAYER_STATE")
        began=clock()
        before=identity(state)
        need(count<16,"P05_RAIL_SAMPLE_BOUND")
        count+=1
        tmp="/data/local/tmp/atlas-p05-scale-"+nonce+"-"+str(count)+".xml"
        path_ok_not_existing(tmp)
        have=False
        try:
            r=bounded("uiautomator","dump",tmp,timeout=12,check=False)
            have=(r.returncode==0 and type(r.stdout) is str
                  and r.stdout.strip()=="UI hierchary dumped to: "+tmp)
            need(have,"P05_RAIL_XML_UNWITNESSED")
            r=bounded("cat",tmp,timeout=3,check=False)
            need(r.returncode==0,"P05_RAIL_XML_UNWITNESSED")
            xml=r.stdout
            shape=parse_shape(xml)
            after=identity(state)
            need(before[:3]==after[:3],"P05_RAIL_OWNER_CHANGED")
            delta=after[3]-before[3]
            publication=after[4]-before[4]
            if state=="PAUSED":
                need(abs(delta)<=160 and publication>=0,"P05_RAIL_OWNER_CHANGED")
            else:
                span=(clock()-began)*1000.
                # Require a continuous 1x publication on this exact player.
                # Repeated publications are usable only at the identical position.
                need((publication==delta==0) or
                     (0<publication<=span+1250 and 0<=delta and
                      abs(delta-publication)<=max(300.,.28*publication)),
                     "P05_RAIL_PLAYING_PUBLICATION")
            return K["Owner"](after[0],after[1],shape,after[2],pid,episode,state),xml
        finally:
            if have:
                clean=bounded("rm","-f",tmp,timeout=3,check=False,finish=release_limit)
                need(clean.returncode==0 and clean.stdout.strip()=="","P05_RAIL_TEMP_RELEASE")
    return sample
