"""Actual old/new stock code, true sealed fixture TCP, fake isolated ADB only."""
from pathlib import Path
from runpy import run_path
from contextlib import nullcontext
from types import SimpleNamespace as Reply
from xml.etree import ElementTree as E
import unittest
D=Path(__file__).resolve().parent
M=run_path(str(D/"stock-center.py"));S=M["S"];P=M["P"];F=M["F"]
REF=run_path(str(D/"test-stock.py"))
R=S["W"]["deps"]()
TITLE=R.runtime["TITLE"]
APP=S["PKG"]; COMPONENT=APP+"/.ui.activity.VideoActivity"

class Guest(REF["Shell"]):
    def __init__(self,origin,media,clip,mode):
        super().__init__(origin,media,clip,"foreign route")
        self.mode=mode;self.files={};self.dumps=0;self.removes=0
    def advance(self,d):
        super().advance(10 if d==50 and self.mode!="slow" else d)
    def sh(self,*a,timeout,check=True):
        if a==("dumpsys","window","displays"):
            out=super().sh(*a,timeout=timeout,check=check)
            bits=out.splitlines(keepends=True)
            return ("".join(bits[:2])+
              "    init=1080x1920 320dpi cur=1920x1080 app=1920x1080 rng=1080x1080-1920x1920\n"+
              "    deferred=false mLayoutNeeded=false mTouchExcludeRegion=SkRegion()\n"+
              "  mLayoutSeq=124\n"+"".join(bits[2:]))
        if a==("dumpsys","window","windows"):
            self.advance(10)
            if self.mode=="change-pid":pid=6121
            else:pid=self.pid
            rotation="  mRotation=1  mLastOrientation=-1\n waitingForConfig=false"
            if self.mode=="rotation-pending":rotation=rotation.replace("Config=false","Config=true")
            if self.mode=="rotation-duplicate":rotation=rotation+"\n"+rotation
            if self.mode=="rotation-missing-fields":rotation="  mRotation=1"
            return f"""WINDOW MANAGER WINDOWS (dumpsys window windows)
  Window #0 Window{{aabb u0 {COMPONENT}}}:
    mDisplayId=0 rootTaskId=81 mSession=Session{{b119 {pid}:u0a10168}} mClient=android.os.BinderProxy@b827041
    mOwnerUid=10168 showForAllUsers=false package={APP} appop=NONE
    Requested w=1920 h=1080 mLayoutSeq=124
    mActivityRecord=ActivityRecord{{bb0119 u0 {COMPONENT} t81}}
    mViewVisibility=0x0 mHaveFrame=true mObscured=false
    mHasSurface=true isReadyForDisplay()=true mWindowRemovalAllowed=false
    Frames: containing=[0,0][1920,1080] parent=[0,0][1920,1080]
    mFrame=[0,0][1920,1080] last=[0,0][1920,1080]
    WindowStateAnimator{{abcdef {COMPONENT}}}:
      Surface: shown=true layer=3 alpha=1.0 rect=(0.0,0.0) 1920 x 1080 transform=(1.0, 0.0, 0.0, 1.0)
      mDrawState=HAS_DRAWN mLastHidden=false
    mForceSeamlesslyRotate=false seamlesslyRotate: pending=null finishedFrameNumber=21
  mGlobalConfiguration=generic
{rotation}
"""
        if a[0] in ("test","uiautomator","cat","rm") and a[-1].startswith("/data/local/tmp/tv593-p07-"):
            self.advance(10); f=a[-1]
            if a[0]=="test":return Reply(returncode=0 if f in self.files else 1,stdout="")
            if a[0]=="uiautomator":
                assert a[1]=="dump" and f not in self.files
                r=E.Element("hierarchy",{"rotation":"0" if self.mode=="wrong rotation" else "1"})
                bounds="[0,0][1920,1080]"
                w=E.SubElement(r,"node",{"package":APP,"bounds":bounds})
                layout=E.SubElement(w,"node",{"package":APP,"resource-id":APP+":id/progressLayout","bounds":bounds})
                E.SubElement(layout,"node",{"package":APP,"resource-id":APP+":id/video","class":"android.widget.FrameLayout",
                    "bounds":bounds,"enabled":"true","focusable":"true",
                    "focused":"false" if self.mode=="no focus" else "true"})
                if self.mode=="control visible":E.SubElement(layout,"node",{"package":APP,
                        "resource-id":APP+":id/control","bounds":bounds})
                self.files[f]=E.tostring(r,encoding="unicode");self.dumps+=1
                return Reply(returncode=0,stdout="UI hierarchy dumped to: "+f+"\n")
            if a[0]=="cat":return Reply(returncode=0,stdout=self.files[f])
            if a[0]=="rm":
                del self.files[f];self.removes+=1;return Reply(returncode=0,stdout="")
        if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            self.advance(10);self.actions.append(a[-1])
            self.on="PAUSED" if self.on=="PLAYING" else "PLAYING"
            self.pub=self.last=self.t
            return Reply(returncode=0,stdout="")
        if a==("input","dpad","keyevent",P["FORWARD"]) and self.mode=="duplicate":
            answer=super().sh(*a,timeout=timeout,check=check)
            self.pos+=15000;return answer
        return super().sh(*a,timeout=timeout,check=check)

class Spec(unittest.TestCase):
    def walk(self,mode,legacy=False):
        media=S["sealed"]()
        clip=S["scoped_clip"](R,media);facts=[]
        with S["W"]["listener"](R,clip,R.fixture["Handler"],lambda _:nullcontext()) as origin:
            g=Guest(origin,media,clip,mode)
            args=({"PKG":APP,"shell":g.sh},origin,600.,clip,R,g.pid)
            kw={"clock":g.clock,"sleep":g.delay}
            device=S["Device"](*args,**kw) if legacy else M["observed"](*args,cleanup_deadline=615.,**kw)
            call=S["P"]["journey"] if legacy else P["journey"]
            try:
                self.assertTrue(call(device,facts.append,deadline=600.,title=TITLE,clock=g.clock))
                out="ALL"
            except ValueError as e:out=str(e)
            self.assertFalse(g.files);self.assertEqual(g.dumps,g.removes)
            return out,g.actions,facts,g.dumps
    def test_stock_global_default_missing_new_normal_route_proof(self):
        old=self.walk("normal",True)
        self.assertEqual(old,("P07_DEDICATED_FIRST_BUTTON_ROUTE_UNWITNESSED",[],[],0))
        result=self.walk("normal")
        self.assertEqual(result,("ALL",["KEYCODE_DPAD_CENTER",P["FORWARD"],P["REWIND"],"KEYCODE_DPAD_CENTER","KEYCODE_BACK"],list(P["PHASES"]),8))
    def test_modal_wrong_rotation_or_pid_refuses_before_any_key(self):
        for bad in ("wrong rotation","change-pid","no focus","control visible","slow",\
                    "rotation-pending","rotation-duplicate","rotation-missing-fields"):
            with self.subTest(bad=bad):
                r=self.walk(bad);self.assertTrue(r[0].startswith("P07_DEDICATED_OWNED_CENTER_"),r[0])
                self.assertEqual(r[1:3],([],[]))
    def test_real_double_distance_still_refused_by_exact_p07_clock(self):
        why,keys,phases,_=self.walk("duplicate")
        self.assertEqual(why,"P07_DEDICATED_SEEK_DISTANCE_FORWARD_THIRTY_SECOND_DELTA")
        self.assertEqual(keys,["KEYCODE_DPAD_CENTER",P["FORWARD"]])
        self.assertEqual(phases,[P["PHASES"][0]])
if __name__=="__main__":unittest.main(verbosity=2)
