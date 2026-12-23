from hashlib import sha256
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
from xml.etree.ElementTree import Element,SubElement
from collections import Counter
R=Path(__file__).resolve().parent
A=run_path(str(R/"direct-watch.py")); F=A["F"];APP=A["APP"];T=A["TITLE"]
h=("9d",APP,".ui.activity.HomeActivity"); v=("a1",APP,".ui.activity.VideoActivity")
nonce="abcdef1234567890";a,m,p,r,l=F["fixture_paths"](nonce)
loc=(a,m,p,r,((m,sha256(l).hexdigest()),(p,F["PIN"])))
def packet(mode="ok",*,post=False):
    def add(o,k,rect,**kw):
        a={"resource-id":APP+":id/"+k,"package":APP,"bounds":rect,"enabled":"true",**kw}
        return SubElement(o,"node",a) if o is not None else Element("node",a)
    root=add(None,"progressLayout","[0,0][1280,720]")
    video=add(root,"video","[20,22][531,309]",**{"class":"android.widget.FrameLayout"},
              clickable="true",focusable="true",focused="true" if mode!="untargeted" else "false")
    name=add(root,"name","[550,22][1255,79]",text=T if mode!="wrong-name" else "Other")
    s=add(root,"scroll","[20,340][1230,660]")
    row=add(s,"episode","[20,438][1200,523]")
    if mode=="overlay":add(video,"control","[20,198][531,309]")
    if mode=="extra-video":add(root,"video","[607,110][1160,350]")
    if mode=="fake-child":root.remove(name);video.append(name)
    if mode=="untargeted" or post:
        video.set("focused","false")
        add(row,"episodeText","[36,440][130,500]",focused="true",focusable="true")
    return N(owner=("b4",*v[1:]) if mode=="wrong-owner" else v,nodes=list(root.iter("node")))
good=A["local_detail"](packet(),v,prekey=True);assert good
assert A["local_detail"](packet(post=True),v,prekey=False)
for k in ("wrong-name","overlay","extra-video","fake-child","untargeted","wrong-owner"):
    assert A["local_detail"](packet(k),v,prekey=True) is None,k
def parse(raw,title):
    m=raw.split()
    name="TITLE_MATCH" if title in LABELS else "TITLE_OTHER"
    return N(title=name,status="PLAYING",active=True,owner=(5233,APP,0),record_tag=m[0],
        speed=1.,updated=int(m[1]),position=int(m[2]))
class Fake:
    def __init__(self,bad):
        self.bad=bad;self.t=10.;self.pid="5233";self.current=v;self.fullscreen=bad=="already"
        self.resumed_detail=False;self.shot=0;self.steps=[];self.calls=Counter()
    def now(self):return self.t
    def owns(self,pkg,cls):
        return self.current if self.current[1]==pkg and self.current[2].endswith("."+cls) else None
    def snapshot(self,pkg,cls):
        x=self.bad if self.bad in ("wrong-name","overlay") else "ok"
        if self.resumed_detail and self.bad=="no-post-detail":return None
        return packet(x,post=self.resumed_detail)
    def sh(self,*a,timeout):
        if a==("pidof",APP):return self.pid
        if a==("cat","/proc/uptime"):return f"{self.t:.2f} 45.92"
        if a==("sha256sum",p):return ("f"*64 if self.bad=="changed-file" else F["PIN"])+"  "+p
        if a==("dumpsys","media_session"):
            self.calls["publication"]+=1
            n=self.calls["publication"];late=n>1
            if late:self.t=max(self.t,52.)
            pos=45000 if late else 3000; stamp=round(self.t*1000)
            if self.bad=="stagnant" and late:pos=3000
            tag="other" if self.bad=="record-changed" and late else "same"
            return f"{tag} {stamp} {pos}"
        raise AssertionError(a[0])
    def controls(self,case,timeout):
        if case=="OWNED_FULLSCREEN":return self.fullscreen
        self.shot+=1
        if self.bad=="switch-after-shutter" and self.shot==1:self.current=h
        return case in (A["EARLY"],A["LATE"]) and self.bad!="missed-frame"
    def key(self,owner,key):
        assert owner==v and key=="DPAD_CENTER" and not self.fullscreen
        self.fullscreen=True;self.steps.append("ENTER")
    def back(self,owner):
        assert owner==v and self.current==v
        self.steps.append("BACK")
        if self.fullscreen:self.fullscreen=False;self.resumed_detail=True
        else:self.current=h
    def screen(self,cls):
        ok=self.owns(APP,cls)
        if ok is None:raise ValueError("BAD_SCREEN")
        return ok
    def wait(self,probe,error,seconds):
        for _ in range(4):
            out=probe()
            if out:return out
            self.t+=.4
        raise ValueError(error)
    def release(self):return self.bad!="not-released"

for bad,keys,proof in (
 ("good",["ENTER","BACK","BACK"],True),("already",["BACK","BACK"],True),
 ("wrong-name",[],False),("overlay",[],False),("missed-frame",["ENTER"],False),
 ("record-changed",["ENTER"],False),("stagnant",["ENTER"],False),("switch-after-shutter",["ENTER"],False),
 ("changed-file",["ENTER"],False),("no-post-detail",["ENTER","BACK"],False),("not-released",["ENTER","BACK","BACK"],False),
):
    f=Fake(bad);emit=[]
    try:out=A["watch"](f,f,{"parse":parse},f.controls,f.release,loc,(h,v,9000),lambda:True,clock=f.now,cut=800.,emit=emit.append)
    except ValueError as e:out=str(e)
    assert f.steps==keys,(bad,f.steps,out)
    assert (out==A["EXIT"])==proof,(bad,out)
    assert emit==([A["FACT"]] if proof or bad in ("not-released","no-post-detail") else []),(bad,emit)
print("A07_DIRECT_VOD_WITNESS_MODEL 11/11; ordinary File View/frame-proof doubles, no Android claims")
print("A07_DIRECT_DETAIL_ROLE 8/8; same Video window, real focused video, actual visible owned title, no guessed key")
