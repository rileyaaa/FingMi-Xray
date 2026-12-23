from pathlib import Path
import runpy,sys
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import unittest
P=runpy.run_path(str(Path(__file__).with_name("late.py")))
class Test(unittest.TestCase):
    def test_progress(self):
        def x(cls,**kw):return ET.Element("node",dict(package=P["APP"],**{"class":cls},**kw))
        root=x("android.widget.FrameLayout")
        bar=x("android.widget.ProgressBar")
        self.assertTrue(P["actionless_progress"]([root,bar]))
        for tail in [x("android.widget.ProgressBar"),x("android.widget.EditText"),
                     x("android.widget.Button",clickable="true")]:
            self.assertFalse(P["actionless_progress"]([root,bar,tail]))
        self.assertFalse(P["actionless_progress"]([root,ET.Element("node",{"package":"android","class":"android.widget.ProgressBar"})]))
    def test_scenario(self):
        for mode in ("flushed","closed","old_fast","early_b","wrong_header","wrong_category","stuck","reachable_26s","late","receipt_after_a","receipt_after_b","a_retired_during_b_receipt"):
            with self.subTest(mode=mode):
                t=[100.]
                wire=P["Ledger"](lambda:t[0])
                events=[];marks=[];option=[];a_config=[];b_home=[]
                def append(kind,*,closed=False,owned=False,done=True):
                    t[0]+=.3;i=wire.begin(kind,b_header=owned)
                    if done:
                        t[0]+=.2;wire.complete(i,closed=closed)
                    return i
                def select(name,old,*,from_settings=False):
                    events.append(name)
                    if name=="north":
                        a_config.append(append("A_CONFIG",done=mode!="receipt_after_a"))
                        option.append(append("A_OPTION",done=mode=="old_fast"))
                        if mode=="early_b":append("B_HOME",owned=True)
                    else:
                        append("B_CONFIG")
                        if mode=="reachable_26s":t[0]+=26
                        if mode=="late":t[0]+=48
                    return "owned_same_settings"
                def dismiss(w):
                    self.assertEqual(w,"owned_same_settings")
                    events.append("BACK_PROGRESS_ONCE");t[0]+=.5
                def warm(w):
                    if mode!="early_b":b_home.append(append("B_HOME",owned=mode!="wrong_header",done=mode not in ("receipt_after_b","a_retired_during_b_receipt")))
                def advance():append("B_CATEGORY",owned=mode!="wrong_category")
                def wait(f,reason,budget):
                    if reason=="TV_ORDINARY_SOURCE_UNIQUE_A_NOT_PENDING" and mode=="receipt_after_a":
                        self.assertIsNone(f());t[0]+=.1;wire.complete(a_config[0],closed=False)
                    if reason=="TV_ORDINARY_SOURCE_B_NOT_ACCEPTED" and mode in ("receipt_after_b","a_retired_during_b_receipt"):
                        self.assertIsNone(f());self.assertFalse(wire.resume.is_set());t[0]+=.1
                        if mode=="a_retired_during_b_receipt":wire.complete(option[0],closed=False)
                        wire.complete(b_home[0],closed=False)
                    if reason=="A_SETTLEMENT" and mode!="stuck":
                        self.assertTrue(wire.resume.is_set())
                        t[0]+=.3;wire.complete(option[0],closed=mode=="closed")
                    out=f()
                    if out is None:raise P["Refused"](reason)
                    return out
                driver=SimpleNamespace(select=select,dismiss_progress_once=dismiss,confirm_warm_b=warm,
                    proceed_category_b=advance,exit_same_owner=lambda:events.append("NORMAL_BACK") or True)
                if mode in ("flushed","reachable_26s","receipt_after_a","receipt_after_b"):
                    self.assertTrue(P["flow"](driver,wire,wait,marks.append,200.))
                    self.assertEqual(tuple(marks),P["PARTS"])
                    self.assertEqual(events,["north","BACK_PROGRESS_ONCE","south","NORMAL_BACK"])
                else:
                    with self.assertRaises(P["Refused"]) as refused:
                        P["flow"](driver,wire,wait,marks.append,200.)
                    if mode=="closed":
                        self.assertEqual(str(refused.exception),"TV_ORDINARY_SOURCE_A_OLD_BODY_NOT_DELIVERED")
                        self.assertEqual(tuple(marks),P["PARTS"][:2])
                    if mode in ("late","a_retired_during_b_receipt"):
                        self.assertEqual(str(refused.exception),"TV_ORDINARY_SOURCE_A_NOT_PENDING")
                    if mode=="a_retired_during_b_receipt":
                        self.assertEqual(tuple(marks),P["PARTS"][:1])
                    self.assertNotIn(P["PARTS"][-1],marks)
                    self.assertNotIn("NORMAL_BACK",events)
                    self.assertLessEqual(events.count("BACK_PROGRESS_ONCE"),1)
                    if mode=="old_fast":self.assertEqual(events,["north"])
                self.assertTrue(wire.resume.is_set())
if __name__=="__main__":unittest.main(verbosity=2)
