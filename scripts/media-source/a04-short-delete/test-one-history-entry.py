import runpy
from pathlib import Path
import unittest
BASE=Path(__file__).resolve().parent
D=BASE.parent/"a04-home"
O=runpy.run_path(str(BASE/"one-history-entry.py"))
F=runpy.run_path(str(D/"test-home-history-keys.py"))
V=F["VOD"]
Q=O["read_one"](D/"home-history-keys.py")
N=Q["NAMES"]
P=O["STEPS"]

class Fake:
    def __init__(self,fault):
        self.fault=fault;self.pid="2294";self.window="current-window";self.mode="before";self.keys=[];self.notes=[]
        self.reopened=0;self.t=10.
        self.initial=self.snap()
        self.before=(self.initial[0],Q["read"](V,self.initial[1]))
    def snap(self):
        stage=self.mode
        owner=(self.pid,self.window,"HomeActivity")
        rest=F["screen"](
                             "top" if stage=="cold" else "delete" if stage in ("before","after") else "card",
                             wrong_site=self.fault=="wrong_site" and stage!="before",
                             third=self.fault=="third" and stage!="before",side=int(stage in ("after","quiet")))
        if stage!="before" and self.fault not in ("nothing_removed","returns_removed" if stage=="cold" else ""):
            descendants={child for outer in rest for child in outer}
            roots=tuple(elem for elem in rest if elem not in descendants)
            for outer in rest:
                for child in tuple(outer):
                    if child.get("clickable")=="true" and any(n.get("text")==N[0] and V["belongs"](n,"name")
                        for n in child.iter("node")):outer.remove(child)
            rest=tuple(elem for root in roots for elem in root.iter("node"))
        if self.fault=="foreign" and self.keys:owner=("2277","different","HomeActivity")
        if self.fault=="late" and self.keys:self.t=120.
        return owner,rest
    def key(self,k):
        self.keys.append(k)
        self.mode={"DPAD_CENTER":"after","BACK":"quiet"}[k]
    def cold(self,old):
        self.reopened+=1
        if self.fault!="samepid":self.pid="3428";self.window="new-window"
        self.mode="cold"
        return self.pid,self.window,"HomeActivity"
    @staticmethod
    def wait(f,label,seconds):
        for _ in range(7):
            x=f()
            if x is not None:return x
        raise ValueError(label)
    def run(self,owned=True):
        return O["execute"](Q,V,self.before,self.snap,self.key,self.cold,self.notes.append,deadline=120.,
            wait=self.wait,clock=lambda:self.t,scratch_only=owned,fresh_media_released=True)

class Guards(unittest.TestCase):
    def test_ordinary_one_and_cold(self):
        d=Fake(None)
        self.assertTrue(d.run())
        self.assertEqual((d.keys,d.reopened,d.notes),(["DPAD_CENTER","BACK"],1,list(P)))
    def test_non_synthetic_introduces_no_action(self):
        d=Fake(None)
        with self.assertRaisesRegex(ValueError,"A04_ONE_ENTRY_SCOPE"):d.run(False)
        self.assertEqual((d.keys,d.reopened),([],0))
    def test_late_and_different_owners(self):
        for f,r in (("late","A04_ONE_ENTRY_ACTIVE_CUT"),("foreign","A04_ONE_ENTRY_OWNER_CHANGED")):
            with self.subTest(f=f):
                d=Fake(f)
                with self.assertRaisesRegex(ValueError,r):d.run()
                self.assertEqual((d.keys,d.reopened,d.notes),(["DPAD_CENTER"],0,[]))
    def test_reorder_or_no_deletion_not_accepted(self):
        for f in ("nothing_removed","wrong_site","third"):
            with self.subTest(f=f):
                d=Fake(f)
                with self.assertRaisesRegex(ValueError,"A04_ONE_ENTRY_NOT_WITNESSED"):d.run()
                self.assertEqual((d.keys,d.reopened,d.notes),(["DPAD_CENTER"],0,[]))
    def test_same_process_or_ghost_card_after_restart_not_pass(self):
        for f,r in (("samepid","A04_ONE_ENTRY_NOT_A_COLD_PROCESS"),("returns_removed","A04_ONE_ENTRY_NOT_PERSISTED")):
            with self.subTest(f=f):
                d=Fake(f)
                with self.assertRaisesRegex(ValueError,r):d.run()
                self.assertEqual((d.keys,d.reopened,d.notes),(["DPAD_CENTER","BACK"],1,[P[0]]))
if __name__=="__main__":unittest.main(verbosity=2)
