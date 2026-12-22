"""Real FFmpeg and socket, synthetic Android/window/history; no device or credentials."""
from hashlib import sha256
from pathlib import Path
import os,runpy,subprocess,time,unittest
from contextlib import nullcontext
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obs
from unittest.mock import patch
from xml.etree import ElementTree as ET
D=Path(__file__).resolve().parent
F=runpy.run_path(str(D/"fixture.py"));J=runpy.run_path(str(D/"journey.py"))
H=runpy.run_path(str(D/"history.py"));A=runpy.run_path(str(D/"android.py"))
V=runpy.run_path(str(D.parent/"tv-ci-vod.py"))
T=F["TITLES"];P=F["PATHS"];S=V["PKG"]

class Guest:
    def __init__(self,f,address,mode):
        self.c=f;self.origin=address;self.mode=mode;self.h={};self.incognito=False
        self.pid="8361";self.watches=[];self.reads=[];self.cold=[];self.t=1000.
    def current_pid(self):return self.pid
    def view(self,i):
        p=self.c.arm(i)
        assert p==P[F["PLAN"][i]] and self.c.permit(p)
        with urlopen(self.origin+p,timeout=2) as data:
            assert data.read()==self.c.media
        end=time.monotonic()+.8
        while time.monotonic()<end and not self.c.witnessed(p):time.sleep(.01)
        assert self.c.witnessed(p)
        k=T[F["PLAN"][i]]
        self.watches.append(k);self.t+=57
        if self.mode=="no release" and i==2:return False
        if self.incognito:
            if self.mode!="incorrect retain":self.h.pop(k,None)
            if self.mode=="global clear":self.h.clear()
            if self.mode=="incorrect store":self.h[k]=1
        elif self.mode!="no store":self.h[k]=2
        return self.c.close(p,True)
    def preferences(self,mode,pid):return self.incognito==mode and pid==self.pid
    def set_incognito(self,old,new,pid):
        assert self.preferences(old,pid) and self.c.quiet()
        self.incognito=new;self.t+=24
        return True
    def history(self,names,pid):
        assert self.pid==pid and self.c.quiet()
        self.reads.append((pid,names))
        self.t+=12
        return frozenset(self.h)
    def cold_reopen(self,pid):
        assert self.pid==pid and self.c.quiet()
        if self.mode=="same pid":return pid
        self.cold.append(pid);self.pid=str(1+int(pid));self.t+=17;return self.pid
    def finish(self,pid):return pid==self.pid and self.c.quiet()

R=A["W"]["deps"]()
ABSENT="\n".join((R.runtime["MEDIA_HEAD"],"","0 sessions listeners.","Global priority session is null",
   "User Records:","Record for full_user=0","  Volume key long-press listener: null",
   "  Volume key long-press listener package: null","  Media key listener: null",
   "  Media key listener package: null","  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
   "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
   "  Last MediaButtonReceiver: null","  Media button session is null",
   "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)",""))
SERVICE=("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")

class Actor:
    def __init__(self,base,clip,issue=""):
        self.base,self.clip,self.issue=base,clip,issue
        self.t=100.;self.pid="555";self.title=None;self.tick=self.t;self.events=[];self.opened=None
    def now(self):return self.t
    def sleep(self,t):self.t+=t
    def shell(self,*args,timeout=3,check=True):
        self.t+=.05
        if args==("dumpsys","window"):
            win,page=("45e","VideoActivity") if self.title else ("1234","HomeActivity")
            if self.title is not None and self.issue=="moved window" and self.t-self.tick>=3.:
                win="46a"
            return f"  mCurrentFocus=Window{{{win} u0 {S}/.ui.activity.{page}}}\n"
        if args==("pidof",S):return self.pid
        if args==("cat","/proc/uptime"):return f"{self.t:.2f} 0.00"
        if args==("dumpsys","media_session"):
            if self.title is None:return ABSENT.rsplit("Audio playback",1)[0] if self.issue=="cut release" and self.events else ABSENT
            tag="androidx.media3.session.id."
            title="Different clip" if self.issue=="wrong title" else self.title
            elapsed=0 if self.issue=="frozen" else int((self.t-self.tick)*1000)
            stamp=int(self.t*1000)-32
            return "\n".join((R.runtime["MEDIA_HEAD"],"","User Records:",f"    {tag} {S}/{tag} (userId=0)",
              f"      ownerPid={self.pid}, ownerUid=10168, userId=0",f"      package={S}","      active=true",
              f"      metadata: description={title}, null, null",
              f"      state=PlaybackState {{state=3, position={960+elapsed}, speed=1.0, updated={stamp}}}",""))
        if args==("dumpsys","activity","services",A["W"]["SERVICE"]):
            return "\n".join(SERVICE if self.issue!="service retained" or not self.events else (SERVICE[0],"  retained"))
        if args[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            path=args[6].removeprefix(self.base)
            assert not check and self.title is None and path in P
            i=P.index(path)
            assert args[7:]==("-t","video/mp4","--es","title",T[i],"-n",R.runtime["EXTERNAL"])
            self.events.append(("VIEW",i)); self.title=T[i]; self.opened=path; self.tick=self.t
            req=Request(self.base+path,headers={"Range":"bytes=0-1000"} if self.issue=="partial bytes" else {})
            with urlopen(req,timeout=2) as f:data=f.read()
            assert data==self.clip.media if self.issue!="partial bytes" else len(data)==1001
            if self.issue!="partial bytes":
                stop=time.monotonic()+.8
                while not self.clip.witnessed(path) and time.monotonic()<stop:time.sleep(.004)
            return Obs(returncode=0,stdout="Status: ok\nComplete")
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            assert self.title is not None and not check
            self.events.append(("BACK",P.index(self.opened)));self.title=self.opened=None
            return Obs(returncode=0,stdout="")
        raise AssertionError(args)

def make_history(names,defect=None):
    root=ET.Element("hierarchy");doc=ET.SubElement(root,"node",{"package":S,"bounds":"[0,0][640,480]"})
    def node(parent,role,bounds,**extra):
        return ET.SubElement(parent,"node",{"package":S,"resource-id":S+":id/"+role,"bounds":bounds,
            "enabled":"true","focusable":"false","clickable":"false","long-clickable":"false",**extra})
    node(doc,"title","[0,0][640,40]",text="FongMi-Xray")
    grid=node(doc,"recycler","[0,40][640,480]",**{"class":"androidx.leanback.widget.VerticalGridView"})
    row=node(grid,"row_content","[7,85][635,390]",**{"class":"androidx.leanback.widget.HorizontalGridView"})
    for i,name in enumerate(names):
        x=20+int(i)*145+(75 if defect=="scrolled" else 0)
        if defect=="clipped" and i==1:x=546
        w=node(row,"card",f"[{x},120][{x+133},365]")
        for k in ("clickable","focusable","long-clickable"):w.set(k,"true")
        if defect=="recommendation" and i==0:w.set("long-clickable","false")
        if defect=="foreign" and i==0:w.set("package","other.host")
        node(w,"name",f"[{x+5},322][{x+124},355]",text=name)
        if defect=="delete":node(w,"delete",f"[{x+50},146][{x+90},176]")
    if defect=="other row":node(grid,"name","[32,45][180,74]",text=T[1])
    if defect=="other title":doc[0].set("text","Another Home")
    return tuple(root.iter("node"))

class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("A06_INCOGNITO_USE_CHECKED_CLIP")=="1":
            path=D.parent/"n04-sustained/atlas-five-minute-synthetic.mp4"
            assert path.is_file() and not path.is_symlink() and path.stat().st_size==F["SEALED"][0]
            cls.mp4=path.read_bytes()
            cls.pin=len(cls.mp4),sha256(cls.mp4).hexdigest()
            assert cls.pin==F["SEALED"],"synthetic checkout media pin"
            return
        with TemporaryDirectory(prefix="synthetic-a06-view-") as d:
            path=Path(d)/"clip.mp4"
            subprocess.run(["/usr/bin/ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                "testsrc2=size=192x108:rate=12","-t","4","-an","-threads","1","-c:v","libx264","-y",str(path)],
                check=True,timeout=15)
            cls.mp4=path.read_bytes()
        cls.pin=len(cls.mp4),sha256(cls.mp4).hexdigest()
    def transport(self):return F["Clip"](self.mp4,self.pin)
    def test_bridge_terminal_proof_waits_for_reverse_and_rechecked_stock(self):
        bridge=runpy.run_path(str(D/"bridge.py"))
        C=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
        abi,case=bridge["ABI"],bridge["CASE"]
        apk="3"*64;leaf="/data/app/~~own/known/base.apk"
        identity={"run":"528811","attempt":"1","source":"9"*40,"job":"android-test"}
        for issue in ("","late route","late bytes","wrong toggle"):
            with self.subTest(issue=issue),TemporaryDirectory() as d:
                rc=C["Receipt"](Path(d)/"held",identity)
                rc.start(regression=True,a06_incognito=True)
                for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):rc.advance(step)
                rc.install(abi,"STARTED")
                rc.install(abi,"VERIFIED",apk_sha256=apk)
                rc.case(abi,case,"STARTED")
                guest=None;paired=None;removed=[];observed=[]
                def fake_actor(_tv,_prefs,_storage,_vod,clip,origin,_cut,pid,**_):
                    nonlocal guest
                    guest=Guest(clip,origin,"incorrect store" if issue=="wrong toggle" else "")
                    guest.pid=pid
                    return guest
                def shell(*args,timeout):
                    if args[0]=="getprop":return bridge["PLATFORM"][bridge["SDK"].index(args[1])]
                    if args[0]=="pm":return "package:"+leaf
                    if args[0]=="sha256sum":return ("4"*64 if removed and issue=="late bytes" else apk)+"  "+leaf
                    if args[0]=="pidof":return guest.pid if guest else "8361"
                    raise AssertionError(args)
                def adb(*args,timeout):
                    nonlocal paired
                    assert args[0]=="reverse"
                    if args[1]=="--list":return "" if paired is None else "synthetic "+paired+" "+paired+"\n"
                    if args[1]=="--no-rebind":
                        assert paired is None and args[2]==args[3]
                        paired=args[2];return ""
                    assert args[1:] == ("--remove",paired)
                    removed.append(1)
                    if issue!="late route":paired=None
                    return ""
                tv={"PKG":S,"shell":shell,"adb":adb}
                raw=bridge["run"].__globals__
                admit=bridge["admitted"]
                with patch.dict(raw,F=dict(bridge["F"],SEALED=self.pin,Clip=lambda _:self.transport()),
                                A={"Guest":fake_actor},
                                admitted=lambda *a,**k:admit(*a,**k,interfaces=lambda:[(1,"lo")])):
                    def read_phase(phase):
                        observed.append(phase)
                        self.assertEqual(tuple(rc.load()["tests"][abi]["proof"][case]),tuple(observed))
                        if phase==J["PHASES"][-1]:self.assertIsNone(paired)
                    def run():
                        return bridge["run"](C,tv,rc,abi=abi,apk_sha=apk,version=96,deadline=1940.,
                            media=self.mp4,clock=lambda:guest.t if guest else 1000.,observer=read_phase)
                    if not issue:self.assertIs(run(),True)
                    else:
                        with self.assertRaises(ValueError):run()
                self.assertEqual(removed,[1])
                self.assertEqual(tuple(observed),J["PHASES"][:3 if not issue else 1 if issue=="wrong toggle" else 2])
    def witness_body(self,clip,path):
        end=time.monotonic()+.8
        while time.monotonic()<end and not clip.witnessed(path):time.sleep(.004)
        self.assertTrue(clip.witnessed(path))
    def test_new_same_url_body_is_not_inherited(self):
        c=self.transport()
        with F["listen"](c,lambda _:nullcontext()) as addr:
            self.assertEqual(c.arm(0),P[0]);self.assertTrue(c.permit(P[0]))
            with urlopen(Request(addr+P[0],method="HEAD"),timeout=2) as q:self.assertEqual(q.read(),b"")
            self.assertFalse(c.witnessed(P[0]))
            with urlopen(Request(addr+P[0],headers={"Range":"bytes=0-1023"}),timeout=2) as q:
                self.assertEqual(len(q.read()),1024)
            self.assertFalse(c.close(P[0],True))
            with urlopen(Request(addr+P[0],headers={"Range":"bytes=1024-"}),timeout=2) as q:q.read()
            self.witness_body(c,P[0])
            self.assertTrue(c.close(P[0],True))
            self.assertEqual(c.arm(1),P[1]);self.assertTrue(c.permit(P[1]))
            with urlopen(addr+P[1],timeout=2) as q:q.read()
            self.witness_body(c,P[1])
            self.assertTrue(c.close(P[1],True))
            self.assertEqual(c.arm(2),P[0]);self.assertTrue(c.permit(P[0]))
            with urlopen(Request(addr+P[0],headers={"Range":"bytes=0-4095"}),timeout=2) as q:q.read()
            self.assertFalse(c.witnessed(P[0]),"same URL must use only this new epoch")
            with urlopen(Request(addr+P[0],headers={"Range":"bytes=4096-"}),timeout=2) as q:q.read()
            self.witness_body(c,P[0])
            self.assertTrue(c.close(P[0],True))
    def test_unpermitted_early_and_foreign_path_refused(self):
        c=self.transport()
        with F["listen"](c,lambda _:nullcontext()) as addr:
            self.assertEqual(c.arm(0),P[0])
            with self.assertRaises(HTTPError) as e:urlopen(addr+P[0],timeout=2)
            self.assertEqual(e.exception.code,409)
            self.assertFalse(c.permit(P[0]));self.assertTrue(c.bad)
        c=self.transport()
        with F["listen"](c,lambda _:nullcontext()) as addr:
            self.assertEqual(c.arm(0),P[0]);self.assertTrue(c.permit(P[0]))
            with self.assertRaises(HTTPError) as e:urlopen(addr+P[1],timeout=2)
            self.assertEqual(e.exception.code,409);self.assertTrue(c.bad)
    def test_body_never_close_with_inflight_or_unowned_release(self):
        c=self.transport();c.arm(0);c.permit(P[0]);ticket=c.request(P[0],True)
        self.assertFalse(c.close(P[0],True))
        c.finish(ticket,0,len(c.media)-1,True)
        self.assertFalse(c.close(P[0],False));self.assertTrue(c.close(P[0],True))
        c.finish(ticket,0,len(c.media)-1,True)
        self.assertTrue(c.bad);self.assertFalse(c.quiet())
    def test_exact_normal_sequence_and_privacy_negatives(self):
        for mode,stages in (("",3),("incorrect retain",1),("global clear",1),("incorrect store",1),
                            ("no store",0),("same pid",1),("no release",1)):
            with self.subTest(mode=mode):
                c=self.transport();out=[]
                with F["listen"](c,lambda _:nullcontext()) as addr:
                    g=Guest(c,addr,mode)
                    run=lambda:J["run"](g,out.append,deadline=1940.,clock=lambda:g.t)
                    if stages==3:
                        self.assertTrue(run());self.assertEqual(tuple(g.watches),(T[0],T[1],T[0],T[2],T[2]))
                        self.assertEqual(tuple(g.cold),("8361","8362"));self.assertEqual(g.h,{T[1]:2,T[2]:2})
                    else:
                        with self.assertRaisesRegex(ValueError,"A06_INCOGNITO_"):run()
                    self.assertEqual(tuple(out),J["PHASES"][:stages])
    def test_visible_anchored_history_requires_positive_B(self):
        for names in (T[:2],T[1:2],T[1:]):
            with self.subTest(names=names):
                self.assertEqual(H["state"](V,make_history(names)).names,frozenset(names))
        for names,defect in [((T[0],),None),((T[1],T[1]),None),*[(T[:2],d) for d in
                ("delete","other row","other title","clipped","recommendation","foreign","scrolled")]]:
            with self.subTest(names=names,defect=defect):self.assertIsNone(H["state"](V,make_history(names,defect)))
    def test_actual_owned_view_adapter_one_new_full_body_and_release_per_epoch(self):
        clip=self.transport()
        with F["listen"](clip,lambda _:nullcontext()) as base:
            an=Actor(base,clip)
            for i,part in enumerate(F["PLAN"]):
                io=A["build_view"](R,{"shell":an.shell},clip,base,an.t+58.,i,clock=an.now,sleep=an.sleep)
                self.assertTrue(A["ordinary"](io,R,i))
            self.assertEqual(an.events,[(event,i) for i in F["PLAN"] for event in ("VIEW","BACK")])
            self.assertTrue(clip.quiet())
    def test_actual_adapter_wrong_partial_or_retained_never_verified(self):
        for kind,want,keys in (("wrong title","VIEW_BODY_OR_FIRST_PUBLICATION",("VIEW",)),
              ("partial bytes","VIEW_BODY_OR_FIRST_PUBLICATION",("VIEW",)),
              ("frozen","VIEW_SECOND_PUBLICATION",("VIEW",)),("moved window","VIEW_SECOND_PUBLICATION",("VIEW",)),
              ("service retained","VIEW_RELEASE_ONE",("VIEW","BACK")),("cut release","VIEW_RELEASE_ONE",("VIEW","BACK"))):
            with self.subTest(kind=kind):
                clip=self.transport()
                with F["listen"](clip,lambda _:nullcontext()) as base:
                    g=Actor(base,clip,kind)
                    io=A["build_view"](R,{"shell":g.shell},clip,base,g.t+58.,0,clock=g.now,sleep=g.sleep)
                    with self.assertRaisesRegex(ValueError,"^A06_INCOGNITO_"+want+"$"):
                        A["ordinary"](io,R,0)
                    self.assertEqual(tuple(k for k,i in g.events),keys)
    def test_bad_budget_no_device_input(self):
        with self.assertRaisesRegex(ValueError,"JOURNEY_START_BUDGET"):
            J["run"](object(),lambda x:None,deadline=250.5,clock=lambda:100.5)
if __name__=="__main__":unittest.main(verbosity=2)
