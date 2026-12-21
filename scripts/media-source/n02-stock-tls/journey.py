"""One Android TV ordinary HTTPS refusal journey, no device permission changes.

The runner must supply an attested same-job stock driver, local TLS service,
and private UI observations. A socket that just closes is never good enough.
"""
from dataclasses import dataclass
import re
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
PREFIX=PKG+":id/"
TITLE="Atlas593"
EXPECTED_ERRORS=frozenset(("Network Connection Failed","IO Unspecified"))
STEPS=("N02_STOCK_CERTIFICATE_ALERT","N02_COMPACT_PLAYER_ERROR_WITHOUT_SOURCE","N02_NORMAL_HOME_AND_NO_SERVICE")
VISIBLE_ADDR=re.compile(r"(?:https?://|127[.]0[.]0[.]1|atlas-593-tls[.]mp4)",re.I)
TOK=re.compile(r"[0-9a-fA-F]{1,16}\Z")
RECT=re.compile(r"\[([0-9]{1,5}),([0-9]{1,5})\]\[([0-9]{1,5}),([0-9]{1,5})\]\Z")

@dataclass(frozen=True)
class Home:
    pid:int
    window:str

@dataclass(frozen=True)
class Player:
    pid:int
    window:str

@dataclass(frozen=True)
class UI:
    viewport:tuple
    frame:tuple
    title:tuple
    error:tuple
    label:tuple
    code:str

def require(where,reason):
    if not where:raise ValueError("N02_"+reason)

def bounds(node):
    raw=RECT.fullmatch(node.get("bounds",""))
    if raw is None:return None
    a,b,c,d=map(int,raw.groups())
    return (a,b,c,d) if a<c and b<d else None

def within(outer,n):
    return (outer is not None and n is not None and outer[0]<=n[0]<n[2]<=outer[2]
            and outer[1]<=n[1]<n[3]<=outer[3])

def error_view(xml):
    if (type(xml) is not str or not 0<len(xml)<180000 or "\0" in xml or "<!" in xml or VISIBLE_ADDR.search(xml)):
        return None
    try:r=ET.fromstring(xml)
    except ET.ParseError:return None
    if r.tag!="hierarchy" or len(r)!=1 or r[0].get("package")!=PKG:return None
    all_nodes=[n for n in r[0].iter("node") if bounds(n)]
    if not all_nodes or any(n.get("package")!=PKG for n in all_nodes):return None
    if any(VISIBLE_ADDR.search(n.get(k,"")) for n in all_nodes for k in ("text","content-desc")):return None
    def one(ns,ident):
        l=[n for n in ns if n in all_nodes and n.get("resource-id")==PREFIX+ident]
        return l[0] if len(l)==1 else None
    root=one(all_nodes,"progressLayout")
    if root is None:return None
    children=list(root.iter("node"))
    v,name=one(children,"video"),one(children,"name")
    if v is None or name is None or name.get("text")!=TITLE:return None
    branch=list(v.iter("node"));error=one(branch,"error")
    if error is None or error.get("enabled")!="true":return None
    widget=one(branch,"widget")
    if widget is None or error not in list(widget.iter("node")):return None
    label=one(list(error.iter("node")),"text")
    if label is None or label.get("text") not in EXPECTED_ERRORS:return None
    if any(n.get("resource-id") in {PREFIX+"control",PREFIX+"action",PREFIX+"seek_preview"}
           for n in children if bounds(n)):return None
    area,frame,t,e,p=map(bounds,(root,v,name,error,label))
    if not all((within(area,frame),within(area,t),within(frame,e),within(e,p))):return None
    if t[0]<frame[2] or frame[1]>t[1] or t[1]>=frame[3]:return None
    if (frame[2]-frame[0])*100>=(area[2]-area[0])*96 and (frame[3]-frame[1])*100>=(area[3]-area[1])*96:return None
    # Retain only a small allowlisted label; never the source or XML.
    return UI(area,frame,t,e,p,label.get("text"))

def run(g,cert,emit,deadline,*,identical_stock):
    require(identical_stock is True and type(deadline) is float and 80<=deadline-g.now()<=1120,"SCOPE")
    home=g.home()
    require(type(home) is Home and 0<home.pid<2**31 and TOK.fullmatch(home.window) and
            g.home()==home and g.double_idle_home(home),"HOME_OWNER")
    cert.arm()
    require(g.normal_view_only_once(home) is True,"NORMAL_VIEW_NOT_ACKNOWLEDGED")
    stop=min(deadline-35,g.now()+25)
    pair=None
    while g.now()<stop:
        if cert.observed_cert_rejection():
            who=g.video()
            if type(who) is Player and who.pid==home.pid and TOK.fullmatch(who.window) and who.window!=home.window:
                ui=error_view(g.private_xml(who,stop))
                if ui is not None and g.video()==who:
                    if pair==(who,ui) and g.now()<stop:
                        require(cert.observed_cert_rejection() and g.proved_no_playing(who) is True,"REJECTION_NOT_ISOLATED")
                        emit(STEPS[0])
                        emit(STEPS[1])
                        break
                    pair=(who,ui)
                else:pair=None
            else:pair=None
        else:
            s=cert.read()
            require(not (s.tls_ready or s.application or s.completed),"TLS_REFUSAL_NOT_OBSERVED")
        g.sleep(.35)
    else:
        # No clear peer alert is distinct from visible error evidence.
        raise ValueError("N02_VISIBLE_ERROR_NOT_WITNESSED" if cert.observed_cert_rejection() else "N02_CERT_ALERT_NOT_WITNESSED")
    who,shape=pair
    require(g.video()==who and error_view(g.private_xml(who,min(deadline-11,g.now()+8)))==shape and g.video()==who,
            "ERROR_OWNER_CHANGED_NO_BACK")
    require(g.normal_back_once(who) and g.wait_exact_home_release(home,deadline)
            and cert.observed_cert_rejection() and g.now()<deadline,"NORMAL_BACK_OR_RELEASE_NOT_WITNESSED")
    emit(STEPS[2])
    return True
