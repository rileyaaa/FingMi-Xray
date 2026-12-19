import pathlib,runpy,unittest
from types import SimpleNamespace

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/"test-preload-witness.py"))
F=runpy.run_path(str(ROOT/"play-check.py"))
A,B=T["A"],T["B"]
P=T["P"]; W=F["W"]
def s(*a,**kw):
    x=T["s"](*a,**kw);return W["Read"](x.seen,x.episode,x.window,x.stats)
def wires():return tuple(W["Wire"](x.label,x.begin,x.end,x.full) for x in T["wire"]())
class Fake:
    def __init__(self,kind):
        self.kind=kind;self.now=114.5;self.keys=[];self.steps=[];self.sent=False
        self.A=[(114.5,24500,30000),(115.,24500,30000),(116.5,24500,30000),(117.5,27500,33000)]
        self.B=[(119.,500,35000),(120.,500,35000),(122.,3500,38000)]
    def observe(self,label):
        if label==A and not self.A:return None
        if label==B and (not self.B or not self.sent):return None
        t,pos,stamp=(self.A if label==A else self.B).pop(0)
        self.now=t
        return s(t,label,pos,stamp,tag="ForeignNewRecord" if label==B and self.kind=="foreign" else "AtlasOwned")
    def owner(self):
        if self.kind=="changed_before_key" and self.now>=117.5:
            raise ValueError("DEVICE_OWNER_CHANGED")
    def journal(self):
        base=wires()
        if self.kind=="only_resolver":base=base[:-1]
        if self.kind=="reissued" and self.sent:
            base=(*base,W["Wire"]("play-2",118.2,118.5))
        return tuple(e for e in base if e.end<=self.now)
    def control(self,mode,timeout):
        if mode!="QUEUE_NEXT" or timeout!=9:raise AssertionError(mode)
        self.keys.append(mode)
        self.now+=.35;self.sent=self.kind!="denied_key"
        return SimpleNamespace(reason="VERIFIED" if self.sent else "NO_MATCH")
    def wait(self,fn,msg,secs):
        for _ in range(10):
            if fn():return True
        raise TimeoutError(msg)
    def run(self):
        return F["flow"](observe=self.observe,journal=self.journal,wait=self.wait,control=self.control,emit=self.steps.append,
           owner=self.owner,gate=100.,pid=590,window="6bcafa30",proof=P,clock=lambda:self.now)

class Test(unittest.TestCase):
    def test_default_normal_key_once(self):
        f=Fake("normal");self.assertIs(f.run(),True);self.assertEqual(f.keys,["QUEUE_NEXT"])
        self.assertEqual(f.steps,list(F["STEPS"]))
    def test_partial_no_key(self):
        f=Fake("only_resolver")
        with self.assertRaisesRegex(TimeoutError,"TIMED_BODY_NOT_WITNESSED"):f.run()
        self.assertEqual(f.keys,[]);self.assertEqual(f.steps,list(F["STEPS"][:1]))
    def test_action_after_late_ownership_not_sent(self):
        f=Fake("changed_before_key")
        with self.assertRaisesRegex(ValueError,"OWNER_CHANGED"):f.run()
        self.assertEqual(f.keys,[])
    def test_ack_reissue_or_foreign_after_key_never_final(self):
        for kind,reason in (("denied_key","KEY_UNWITNESSED"),("reissued","RESOLVER_REISSUED"),("foreign","SESSION_CHANGED")):
            with self.subTest(kind=kind):
                f=Fake(kind)
                with self.assertRaisesRegex(ValueError,reason):f.run()
                self.assertEqual(f.keys,["QUEUE_NEXT"])
                self.assertEqual(f.steps,list(F["STEPS"][:2]))
if __name__=="__main__":unittest.main(verbosity=2)
