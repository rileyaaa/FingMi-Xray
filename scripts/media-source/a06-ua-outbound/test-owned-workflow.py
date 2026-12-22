"""Exact original settings/UI and WMS parser calls, true TCP on authored fixture; guest doubles."""
from pathlib import Path
from contextlib import contextmanager
from runpy import run_path
from tempfile import TemporaryDirectory
import sys,unittest

D=Path(__file__).resolve().parent
M=run_path(str(D/"local-stock-ua-workflow.py"))
W=M["W"]
K=run_path(str(D/"test-ordinary-view-headers.py"))
F=run_path(str(D.parent/"a06-ua/test-ua-stock-android-adapter.py"))
A=M["A"];R=K["R"]

class Verify(unittest.TestCase):
    def scenario(self,fail,which,emits,media):
        with TemporaryDirectory(prefix="atlas-ua-case-") as d:
            ed=F["Device"](Path(d),"good")
            if fail=="typing":ed.fake.mode="typing-dropped"
            # The stock source has no test clock hook for wait; the original
            # wait behavior is identical when expected ownership is present.
            snap=[100.]
            def clock():return snap[0]
            storage={"rid":lambda node,name:node==name}
            reader=ed.settings_factory(storage,{},620.)
            editor=A["Adapter"](ed.sh,storage,reader,750.,ed.serial,now=clock)
            got=[];guests=[];closed=[]
            @contextmanager
            def scope():
                clip,handler=W["fixture"](R,K["MEDIA"],K["PIN"])
                with W["listener"](R,clip,handler,K["reverse"]) as url:
                    g=K["Guest"](url,clip);g.pid=editor.pid;g.home_id="e51" if fail!="different-home" else "8888"
                    guests.append(g)
                    factory=W["actor"](R,{"shell":g.shell},clip,url,310.,clock=g.now,sleep=g.sleep)
                    def select(i):
                        value=ed.fake.f.read_text("ascii")
                        assert (i==2 and not value) or (i!=2 and value==W["USER"])
                        if (fail=="on-wire" and i==1):g.fault="wrong-header"
                        if (fail=="late-home" and i==2):g.fault="changed-home";g.wrong_home_after=3
                        if fail=="never-clear" and i==1:ed.fake.mode="clear-dropped"
                        return factory
                    def next_actor(_):
                        i=len(g.labels)//2
                        return select(i)
                    yield next_actor
                closed.append(True)
                if fail=="lost-clean":raise ValueError("A06_UA_WIRE_ORIGIN_CLEANUP")
            def run():
                return M["run"](lambda choose:choose(None),editor,R,scope,got.append,deadline=750.)
            if which:
                with self.assertRaisesRegex(ValueError,"^A06_UA_(?:WIRE_)?"+which+"$"):run()
            else:self.assertTrue(run())
            self.assertEqual(got,list(W["FACTS"][:emits]))
            self.assertEqual(guests[0].labels,media)
            self.assertFalse(ed.xml, "owned temp XML leaves must be removed")
            self.assertFalse(any("phone" in x for x in ed.fake.actions))
            self.assertFalse(any(x[:2]==("am","force-stop") for x in ed.cmds))
            if not which:self.assertEqual((ed.fake.f.read_text("ascii"),closed),("",[True]))
    def test_explicit_only_two_edits_and_three_verified_media(self):
        self.scenario("",None,3,["VIEW","BACK"]*3)
    def test_bad_settings_or_header_may_not_credit_a_play(self):
        self.scenario("different-home","SHARED_HOME_RECEIPT",0,[])
        self.scenario("typing","SETTINGS_EDIT_VALUE",0,[])
        self.scenario("on-wire","PAIR_OR_HEADER",1,["VIEW","BACK","VIEW"])
        self.scenario("never-clear","SETTINGS_EDIT_VALUE",2,["VIEW","BACK"]*2)
    def test_late_wrong_home_or_cleanup_never_grants_final_receipt(self):
        self.scenario("late-home","FIRST_RELEASE",2,["VIEW","BACK"]*3)
        self.scenario("lost-clean","ORIGIN_CLEANUP",2,["VIEW","BACK"]*3)
if __name__=="__main__":unittest.main(verbosity=2)
