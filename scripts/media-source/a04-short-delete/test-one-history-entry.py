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
class FocusAfterRemoval(Fake):
    def __init__(self,mode):
        self.variant=mode
        self.noted=[]
        super().__init__(None)
    def snap(self):
        owner,nodes=super().snap()
        if self.mode=="cold" and self.variant=="owned toolbar":
            for n in nodes:n.set("focused","false")
            title=V["resource"](nodes,"title")
            title.set("focusable","true");title.set("focused","true")
            return owner,nodes
        if self.mode not in ("after","quiet"):
            return owner,nodes
        if self.variant=="timeout":
            raise RuntimeError("ADB_SHELL_TIMEOUT")
        for n in nodes:n.set("focused","false")
        grid=V["resource"](nodes,"recycler")
        if self.variant=="history descendant":
            found=next(n for n in nodes if V["belongs"](n,"name") and n.get("text")==N[1])
            found.set("focused","true");found.set("focusable","true")
            return owner,nodes
        if self.variant=="outside":
            n=F["node"](F["ET"].Element("overlay"),box="[5,400][50,430]",focused="true",focusable="true")
            return owner,(*nodes,n)
        r=F["node"](grid,"row_content",box="[30,410][970,530]",**{"class":V["MENU_ROW"]})
        card=F["node"](r,box="[45,415][225,523]",clickable="true",focusable="true",focused="true")
        F["node"](card,"name","Atlas Unwatched Recommendation","[50,490][210,511]")
        if self.variant=="foreign":card.set("package","org.example.fixture")
        if self.variant=="invisible":card.set("visible-to-user","false")
        return owner,(*nodes,*r.iter("node"))
    def execute(self,entry=O,proof=Q,observer=True):
        supplies={"observe":self.noted.append} if observer else {}
        prior=self.initial
        return entry["execute"](proof,V,(prior[0],proof["read"](V,prior[1])),self.snap,self.key,self.cold,
            self.notes.append,deadline=120.,wait=self.wait,clock=lambda:self.t,
            scratch_only=True,fresh_media_released=True,**supplies)

class PassiveWitness(unittest.TestCase):
    def test_recycler_selects_another_owned_row_after_only_one_synthetic_deletion(self):
        t=FocusAfterRemoval("valid")
        self.assertTrue(t.execute())
        self.assertEqual((t.keys,t.reopened,t.notes),(["DPAD_CENTER","BACK"],1,list(P)))
        self.assertEqual(t.noted,["CENTER_ACK","EXACT_WARM_SURVIVOR_IN_EDITOR",
            "BACK_ACK","EXACT_WARM_SURVIVOR_AFTER_BACK","NEW_OWNED_HOME","EXACT_COLD_SURVIVOR"])
    def test_unowned_or_invalid_focus_is_not_used_for_back(self):
        for case in ("foreign","invisible","outside","history descendant"):
            with self.subTest(case=case):
                t=FocusAfterRemoval(case)
                with self.assertRaisesRegex(ValueError,"A04_ONE_ENTRY_NOT_WITNESSED"):t.execute()
                self.assertEqual((t.keys,t.reopened,t.notes,t.noted),(["DPAD_CENTER"],0,[],["CENTER_ACK"]))
    def test_normal_cold_home_can_focus_verified_toolbar(self):
        t=FocusAfterRemoval("owned toolbar")
        self.assertTrue(t.execute())
        self.assertEqual((t.keys,t.reopened,t.notes),(["DPAD_CENTER","BACK"],1,list(P)))
    def test_earlier_short_confirmation_never_repeated_after_capture_timeout(self):
        t=FocusAfterRemoval("timeout")
        with self.assertRaisesRegex(ValueError,"A04_SHORT_IN_EDITOR_UI_TIMEOUT"):t.execute()
        self.assertEqual((t.keys,t.reopened,t.notes,t.noted),(["DPAD_CENTER"],0,[],["CENTER_ACK"]))
if __name__=="__main__":unittest.main(verbosity=2)
