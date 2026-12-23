"""Stock logo browser + Observer, true authored PNG pixels, bounded fake ADB only."""
from pathlib import Path
import runpy,struct,zlib
from xml.etree import ElementTree as E
from types import SimpleNamespace as Reply
from functools import lru_cache
import unittest

D=Path(__file__).resolve().parent
T=runpy.run_path(str(D/"focus-bounded-logo-pair.py"))
M=runpy.run_path(str(D/"l06-scoped-observer.py"),init_globals={"T":T})
PNG=runpy.run_path(str(D/"logo-png-contract.py"),init_globals={"P":T})
L=PNG["L"];pkg=T["PKG"];g=(1280,640)
A=(88,150,184,222);B=(88,241,184,313)
mk=lambda w:"["+",".join(map(str,w[:2]))+"]["+",".join(map(str,w[2:]))+"]"
key=T["Identity"](530,"aabb","c612","owned-media-record","Fixture0")

@lru_cache(maxsize=6)
def image(wrong=-1):
    w,h=g
    a=bytearray(h*(1+3*w))
    for index,(x,y,u,v) in enumerate((A,B)):
        scale_x=(u-x)//4;scale_y=(v-y)//3
        colors=L["PATTERNS"][wrong if wrong in (0,1) else index]
        for line in range(y,v):
            start=line*(1+3*w)+1+3*x
            a[start:start+3*(u-x)]=b"".join(bytes(colors[(line-y)//scale_y*4+i])*scale_x for i in range(4))
    return L["PNG"]+L["png_chunk"](b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+L["png_chunk"](b"IDAT",zlib.compress(a))+L["png_chunk"](b"IEND",b"")

def tree(n,*,other=False):
    top=E.Element("hierarchy",rotation="1")
    def node(parent,g,role=None,**extra):
        a={"package":pkg,"enabled":"true","bounds":mk(g),**extra}
        if role is not None:a["resource-id"]=pkg+":id/"+role
        return E.SubElement(parent,"node",a)
    root=node(top,(0,0,*g))
    drawer=node(root,(20,100,550,510),"recycler");pane=node(drawer,(62,117,539,499),"channel")
    for i,box in enumerate((A,B)):
        row=node(pane,(70,box[1]-4,519,box[3]+4),None,focusable="true",clickable="true",focused=str(i==n).lower())
        node(row,box,"logo",**{"class":"android.widget.ImageView"})
        node(row,(200,box[1]+8,456,box[3]-8),"name",text="Wrong" if other and i==1 else T["LABELS"][i])
    return E.tostring(top,encoding="unicode")

class Stop(Exception):pass
class Guest:
    def __init__(self,lead=.4,query=.125,hold=1.,fault=""):
        self.clock_value=100.+lead;self.orig=100.
        self.q=query;self.hold=hold;self.focus=0;self.fault=fault
        self.obs=0;self.frames=0;self.keys=[];self.actual_png_checks=0
        self.adds=[];self.removes=[];self.temp={}
    def now(self):return self.clock_value
    def sleep(self,z):self.clock_value+=z
    def sh(self,*a,timeout,check=True):
        if a==("sh","-c",M["QUICK_COMMAND"]):
            self.sleep(self.q);self.obs+=1
            if self.fault=="foreign-first" and self.obs==2:return "other"
            w="  mCurrentFocus=Window{aabb u0 "+pkg+"/.ui.activity.LiveActivity}\n"
            if self.fault=="foreign-after" and self.obs==3:w=w.replace("aabb","ddeb")
            ac="   mResumedActivity: ActivityRecord{c612 u0 "+pkg+"/.ui.activity.LiveActivity t9}\n"
            raw="Media sessions, one synthetic current "+37*"z"
            return M["QUICK_MARK"].join(("530",w,ac,raw,"530",w,ac))
        if len(a)==5 and a[0]=="sh" and a[3]=="l06-no-existing":
            self.sleep(.018)
            return Reply(returncode=int(a[-1] in self.temp),stdout="")
        if a[0]=="uiautomator":
            self.adds.append(a[-1]);self.temp[a[-1]]=tree(self.focus,other=self.fault=="wrong-cell")
            self.sleep(min(self.hold,timeout))
            if self.hold>timeout or self.fault=="lost-ack":
                raise Stop("ADB_SHELL_TIMEOUT")
            return Reply(returncode=0,stdout="UI hierchary dumped to: "+a[-1])
        if a[0]=="cat":
            self.sleep(.025)
            return Reply(returncode=0,stdout=self.temp[a[-1]])
        if a[0]=="rm":
            self.sleep(.025)
            self.removes.append(a[-1]);self.temp.pop(a[-1],None)
            return Reply(returncode=0,stdout="")
        raise AssertionError(a)
    def disp(self,when):
        self.sleep(.06)
        return g
    def cap(self,geom,until):
        self.sleep(.13);self.frames+=1
        return image(1 if self.fault=="wrong-first-pixels" else 0 if self.fault=="wrong-pixels" else -1)
    def verify(self,n,k,seq):
        return Reply(owner=(530,10168,0),status="PLAYING",title="TITLE_MATCH",active=True,speed=1.,
            position=1500,published=1100,updated=1100,record_tag="owned-media-record")
    def content(self,label):
        return label in T["LABELS"] and self.fault!="no-http"
    def press(self,wire,until,adapter):
        if adapter.quick(until)!=key:return False
        self.sleep(.032);self.keys.append(wire)
        self.focus=1 if wire=="DPAD_DOWN" else 0
        if self.fault=="stuck-focus":self.focus=0
        return adapter.quick(until)==key

def walk(lead=.4,query=.125,hold=1.,fault=""):
    guest=Guest(lead,query,hold,fault)
    actor=M["Observer"]({"shell":guest.sh,"Stop":Stop},{"parse":lambda raw,which:guest.verify(raw,which,None)},
                              530,10168,guest.disp,guest.cap,118.,131.,clock=guest.now,bundled=True)
    def pixels(raw,scope,number,layout):
        guest.actual_png_checks+=1
        return PNG["pixels"](raw,scope,number,layout)
    io=Reply(quick=actor.quick,screen=actor.screen,geometry=actor.geometry,frame=actor.frame,
        read_focus=actor.read_focus,own_focus=actor.own_focus,complete=guest.content,
        no_alternate_media=lambda:fault!="wrong-media",
        key=lambda wire,until:guest.press(wire,until,actor))
    try:
        status=T["browse"](io,key,guest.orig,113.,clock=guest.now,sleep=guest.sleep,raster_check=pixels)
    except (ValueError,Stop) as e:status=str(e)
    return status,guest

class Spec(unittest.TestCase):
    def test_true_both_png_patterns_only_at_owned_rows(self):
        shape=T["inspect"](key,tree(0),g)
        for idx in (0,1):
            self.assertTrue(PNG["pixels"](image(),shape,idx,g))
        self.assertFalse(PNG["pixels"](image(0),shape,1,g))
    def test_normal_one_down_one_up_not_center(self):
        result,d=walk(lead=.10,query=.075,hold=1.0)
        self.assertEqual(result,"L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE")
        self.assertEqual(d.keys,["DPAD_DOWN","DPAD_UP"])
        self.assertEqual((d.actual_png_checks,d.frames,d.removes==d.adds,d.temp),(4,4,True,{}))
    def test_absent_http_wrong_pixels_wrong_owner_no_post_measure_key(self):
        for fault in ("no-http","wrong-first-pixels","foreign-first","foreign-after","wrong-cell"):
            with self.subTest(fault=fault):
                r,d=walk(lead=.1,query=.075,fault=fault)
                self.assertFalse(r.endswith("VISIBLE"));self.assertEqual(d.keys,[])
                self.assertFalse(d.temp)
    def test_wrong_second_color_never_advances_on_a_body_name_alone(self):
        r,d=walk(lead=.1,query=.075,fault="wrong-pixels")
        self.assertEqual(r,"L06_DUAL_LOGO_PIXELS_UNWITNESSED")
        self.assertEqual(d.keys,["DPAD_DOWN"])
        self.assertEqual(d.actual_png_checks,3)
        self.assertEqual(d.removes,d.adds)
    def test_failed_or_late_capture_cleans_owned_leaf_even_without_ack(self):
        r,d=walk(lead=.1,query=.075,fault="lost-ack")
        self.assertFalse(r.endswith("VISIBLE"));self.assertEqual(d.keys,[])
        self.assertEqual(r,"L06_OBSERVER_STOCK_TREE_TIMEOUT")
        self.assertEqual((d.adds,d.temp),(d.removes,{}))
    def test_stress_signed_owner_and_no_timeout_extension(self):
        marked=[]
        for q in (.095,.105,.115,.125,.13,.135,.145,.16):
            r,d=walk(lead=.17,query=q,hold=1.0)
            marked.append((q,r,d.obs,len(d.keys)))
        sc=next(v for q,v,*_ in marked if q==.13)
        self.assertEqual(sc,"L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE")
        self.assertFalse(marked[-1][1].endswith("VISIBLE"))
        print("L06_WINDOW_CLOCK_MATRIX",marked)

if __name__=="__main__":unittest.main(verbosity=2)
