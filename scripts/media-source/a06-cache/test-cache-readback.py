"""Run the actual UI sidecar against fake Android; no real settings command."""
from dataclasses import dataclass
from pathlib import Path
import runpy
import unittest
import xml.etree.ElementTree as ET
M=runpy.run_path(str(Path(__file__).with_name("cache-readback.py")))
PKG=M["PKG"]
SOURCE="http://127.0.0.1:33629/atlas-import-a060ca43e5931001/atlas.m3u"
HOME=("51",PKG,".ui.activity.HomeActivity")
SET=("88",PKG,".ui.activity.SettingActivity")
OTHER=("89",PKG,".ui.activity.SettingActivity")
R=M["GuideReceipt"]
FIRST=R(1.,2.,"a"*64,True)
ROLES=("vod","live","wall","player","module","size","doh","backup","cache")
def elem(root,role,y,*,focused=False,label=""):
    n=ET.SubElement(root,"node",{"resource-id":PKG+":id/"+role,"focused":"true" if focused else "false",
      "enabled":"true","clickable":"true","focusable":"true","text":label})
    n.set("rect",",".join(map(str,(20,y,350,y+32))))
    return n
def box(n):return tuple(map(int,n.get("rect").split(",")))
@dataclass
class Surface:
    owner:tuple
    nodes:list
class TV:
    def __init__(self,fault=""):
        self.time=20.;self.idx=0;self.pid="161";self.at=HOME;self.setting=0
        self.keys=[];self.proofs=[];self.receipts=[FIRST];self.cleared=False;self.fault=fault
    def clock(self):return self.time
    def wait(self,poll,why,seconds):
        cut=self.time+seconds
        while self.time<cut:
            hit=poll()
            if hit is not None:return hit
            self.time+=.50
        raise ValueError(why)
    def screen(self,expected):
        assert self.at[2].endswith(expected),(self.at,expected)
        return self.at
    def owns(self,*args):return self.at
    def settings(self):
        assert self.at==HOME
        self.at=SET;self.setting+=1;self.idx=0
        return SET
    def snapshot(self,*args):
        root=ET.Element("root")
        for at,k in enumerate(ROLES):
            if abs(at-self.idx)>2:continue
            y=60+47*(at-max(0,self.idx-2))
            own=elem(root,k,y,focused=at==self.idx)
            if k=="live":
                elem(own,"liveUrl",y,label="wrong" if self.fault=="SOURCE_LOST" and self.setting==2 else SOURCE)
            elif k=="cache":
                size="None" if self.cleared or self.fault=="NO_SIZE" else "1.7 KB"
                if self.cleared and self.fault=="STUCK":size="1.7 KB"
                elem(own,"cacheText",y,label=size)
        if self.fault=="EXTRA_FOCUS" and self.idx==8:elem(root,"backup",0,focused=True)
        win=OTHER if self.fault=="CHANGED_OWNER" and self.idx==8 else self.at
        return Surface(win,list(root.iter("node")))
    def key(self,owner,name):
        assert self.at==owner and self.at==SET
        self.keys.append((self.idx,name))
        if name=="DPAD_DOWN":self.idx+=2 if self.fault=="SKIP_ROW" and self.idx==5 else 1
        elif name=="DPAD_CENTER":
            assert self.idx==8 and not self.cleared
            self.cleared=True
            if self.fault=="EARLY_GET":self.receipts.append(R(self.time,self.time+1.,"b"*64,True))
        elif name=="BACK":self.at=HOME
        else:raise AssertionError(name)
    def reopen(self,owner,pid,deadline):
        assert self.at==owner==HOME and pid==self.pid and self.cleared
        start=self.time-4. if self.fault=="EARLY_RETURN" else self.time
        if self.fault!="NO_GET":
            self.receipts.append(R(start,start+(30. if self.fault=="FUTURE_BODY" else 1.),"a"*64 if self.fault=="OLD_BODY" else "b"*64,self.fault!="HALF"))
        self.time+=2
        return self.fault!="NO_RELEASE"
    def run(self):
        return M["run"](self,{"box":box},SOURCE,(True,HOME,FIRST),lambda:self.receipts,self.reopen,
                        self.proofs.append,deadline=420.,clock=self.clock)
class Checks(unittest.TestCase):
    def test_normal_settings_exactly_one_clear_no_download_or_privilege_hint(self):
        f=TV();self.assertTrue(f.run());self.assertEqual(f.proofs,list(M["STEPS"]))
        self.assertEqual(f.keys,[(i,"DPAD_DOWN") for i in range(8)]+[(8,"DPAD_CENTER"),(8,"BACK"),(0,"BACK")])
    def test_negative_close_gate_before_action(self):
        for fault in ("NO_SIZE","EXTRA_FOCUS","CHANGED_OWNER","SKIP_ROW"):
            with self.subTest(fault=fault):
                f=TV(fault)
                with self.assertRaisesRegex(ValueError,"^A06_CACHE_"):f.run()
                self.assertEqual(f.proofs,[])
                self.assertFalse(any(k=="DPAD_CENTER" for _,k in f.keys))
    def test_no_early_or_stale_or_incomplete_fresh_guide(self):
        for fault in ("EARLY_GET","NO_GET","OLD_BODY","NO_RELEASE","HALF","EARLY_RETURN","FUTURE_BODY","STUCK","SOURCE_LOST"):
            with self.subTest(fault=fault):
                f=TV(fault)
                with self.assertRaisesRegex(ValueError,"^A06_CACHE_"):f.run()
                self.assertFalse(M["STEPS"][2] in f.proofs)
                self.assertEqual(f.keys.count((8,"DPAD_CENTER")),1)
    def test_wrong_state_or_short_deadline_has_no_keys(self):
        for source,seed,cut in ((SOURCE,(False,HOME,FIRST),420.),(SOURCE,(True,HOME,FIRST),201.),
            ("http://127.0.0.1:12/atlas-import-a060ca43e5931001/atlas.m3u",(True,HOME,FIRST),420.)):
            f=TV()
            with self.assertRaisesRegex(ValueError,"^A06_CACHE_"):
                M["run"](f,{"box":box},source,seed,lambda:f.receipts,f.reopen,f.proofs.append,deadline=cut,clock=f.clock)
            self.assertEqual((f.keys,f.proofs),([],[]))
if __name__=="__main__":unittest.main(verbosity=2)
