from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
import ast
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
W=run_path(str(HERE/"compact-aspect-wire.py"));actor=run_path(str(HERE/"owned-scale-device.py"))
P=actor["PILOT"]
MODE={("Original",False):W["ORIGINAL"],("Original",True):W["SET_FILL"],("Fill",False):W["FILL"]}
VP=(0,0,1280,640)
V=(1,1,1279,639)
geometry="0,0,1280,640;1,1,1279,639"
def reply(data,*,ok=True,ret=0):
    return SimpleNamespace(returncode=ret,stdout="\n".join(("INSTRUMENTATION_STATUS: probe="+data,
            "INSTRUMENTATION_STATUS_CODE: 1",f"INSTRUMENTATION_RESULT: signal={'WITNESSED' if ok else 'NO_MATCH'}",
            f"INSTRUMENTATION_CODE: {'-1' if ok else '0'}"))+"\n")

class Fake:
    # Stock publication shape and advancing device clock, not Android runtime.
    def __init__(self,mode="Original",fail=None):
        self.t=20.;self.command=[];self.state="PLAYING";self.pos=4100;self.updated=15200
        self.target=mode;self.fail=fail;self.owner_pid=427;self.pending=False;self.viewport=False
    def clock(self):return self.t
    def session(self):
        self.t+=.11
        if self.state=="PLAYING" and self.pending:
            self.pos+=925
            self.updated+=750
        if self.fail=="owner" and "write" in self.command:self.owner_pid=482
        return P["Pub"](self.owner_pid,10338,"8c","8d","test","Atlas only",self.state,self.updated,self.pos)
    def full(self):return True
    def key(self,k,name):
        assert k=="DPAD_CENTER" and name in ("FULLSCREEN_PAUSE","FULLSCREEN_RESUME")
        self.command.append(name)
        self.state="PAUSED" if name.endswith("PAUSE") else "PLAYING"
        self.updated+=700
        if name.endswith("RESUME"):self.pending=True
        return True
    def anchor_viewport(self):
        self.command.append("viewport")
        assert self.state=="PAUSED"
        self.viewport=True
        return self.fail!="viewport"
    def wait(self,fn,why,sec):
        end=self.t+sec
        while self.t<end:
            a=fn()
            if a:return a
            self.t+=.12
        raise ValueError(why)
    def compact(self,name,write):
        assert self.state=="PLAYING" and self.viewport and mode_choices(name,write)
        self.command.append("write" if write else "read")
        if self.fail=="compact":raise ValueError("P05_COLD_COMPACT_UNWITNESSED")
        if name!=self.target:return None
        if write:self.target="Fill"
        return self.target
    def run(self,mode,write=False):return P["control"](self,mode,write=write,deadline=self.t+55.,clock=self.clock)
def mode_choices(name,write):return (name,write) in MODE
class Test(unittest.TestCase):
    def test_mode_receipts_and_finite_shape(self):
        self.assertEqual(W["packet"](W["VIEW"],reply(W["HEAD"]+"VIEW;"+geometry)),
                         (W["VIEW"],"","",0,0,VP,V))
        for (expected,change),mode in MODE.items():
            want="Fill" if change else expected;sent=24500 if change else 0
            packet=W["HEAD"]+f"{expected};{want};{int(change)};{sent};"+geometry
            self.assertEqual(W["packet"](mode,reply(packet)),(mode,expected,want,int(change),sent,VP,V))
    def test_wrong_proof_and_malformed_packet(self):
        for value in ("Original;Fill;0;23000","Original;Fill;1;0","Fill;Original;1;23000",
                      "Original;Zoom;1;23000","Original;Fill;1;-2","Original;Fill;1;002300",
                      "Original;Fill;1;23456;extra"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                W["packet"](W["SET_FILL"],reply(W["HEAD"]+value+";"+geometry))
        with self.assertRaisesRegex(ValueError,"FOCUS_UNWITNESSED"):
            W["packet"](W["FILL"],reply(W["STOP"]+"_FOCUS_UNWITNESSED",ok=False))
        with self.assertRaisesRegex(ValueError,"_PACKET"):
            W["packet"](W["FILL"],reply(W["STOP"]+"_ARBITRARY_EXTERNAL",ok=False))
    def test_ownership_and_shape_cannot_widen(self):
        for geom in ("0,0,1280,640;0,0,1281,640","0,0,1280,640;0,0,1000,640",
                     "0,0,1280,640;0,0,1280,15","0,0,12900,640;0,0,1280,640"):
            with self.subTest(geom=geom),self.assertRaisesRegex(ValueError,"_GEOMETRY"):
                W["packet"](W["VIEW"],reply(W["HEAD"]+"VIEW;"+geom))
    def test_independent_warm_default_then_single_ordinary_write(self):
        f=Fake();self.assertEqual(f.run("Original")[0],"Original")
        self.assertEqual(f.run("Original",True)[0],"Fill");self.assertEqual(f.command.count("write"),1)
        self.assertEqual(f.command[:4],["FULLSCREEN_PAUSE","viewport","FULLSCREEN_RESUME","read"])
    def test_cold_read_no_scale_activation(self):
        f=Fake("Fill");self.assertEqual(f.run("Fill")[0],"Fill")
        self.assertEqual(f.command,["FULLSCREEN_PAUSE","viewport","FULLSCREEN_RESUME","read"])
        f=Fake("Original")
        with self.assertRaisesRegex(ValueError,"SCALE_UNWITNESSED"):f.run("Fill")
        self.assertNotIn("write",f.command)
    def test_missing_viewport_stops_before_resuming_or_pressing(self):
        f=Fake(fail="viewport")
        with self.assertRaisesRegex(ValueError,"PAUSED"):f.run("Original",True)
        self.assertEqual(f.command,["FULLSCREEN_PAUSE","viewport"])
    def test_moving_owner_is_not_pass(self):
        f=Fake(fail="owner")
        with self.assertRaises(ValueError):f.run("Original",True)
        self.assertEqual(f.command.count("write"),1)
    def test_actual_active_actor_dispatch_has_no_xml_path(self):
        p=HERE/"owned-scale-device.py";node=ast.parse(p.read_text(),filename=str(p))
        src=ast.unparse(node)
        self.assertNotIn("read_rail",src);self.assertNotIn("scoped_reader",src)
        self.assertNotIn("uiautomator",src);self.assertNotIn("OPEN_RAIL",src)
        self.assertIn("compact_packet(WIRE['VIEW']",src)
        self.assertIn("begin <= sent <= finish",src)
        java=(ROOT/"p05-tv-aspect/ScaleWhole.java").read_text()
        self.assertIn("if(!first.equals(next)",java)
        self.assertIn('boolean write="PV_COLD_SET_FILL".equals(mode);',java)
        self.assertIn("ScaleActor.run(d,start,write,d.now()+7300)",java)
if __name__=="__main__":unittest.main()
