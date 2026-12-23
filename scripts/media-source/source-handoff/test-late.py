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
        for mode in ("flushed","closed","old_fast","early_b","wrong_header","wrong_category","stuck","late"):
            with self.subTest(mode=mode):
                t=[100.]
                wire=P["Ledger"](lambda:t[0])
                events=[];marks=[];option=[]
                def append(kind,*,closed=False,owned=False,done=True):
                    t[0]+=.3;i=wire.begin(kind,b_header=owned)
                    if done:
                        t[0]+=.2;wire.complete(i,closed=closed)
                    return i
                def select(name,old,*,from_settings=False):
                    events.append(name)
                    if name=="north":
                        append("A_CONFIG")
                        option.append(append("A_OPTION",done=mode=="old_fast"))
                        if mode=="early_b":append("B_HOME",owned=True)
                    else:
                        append("B_CONFIG")
                        if mode=="late":t[0]+=24
                    return "owned_same_settings"
                def dismiss(w):
                    self.assertEqual(w,"owned_same_settings")
                    events.append("BACK_PROGRESS_ONCE");t[0]+=.5
                def warm(w):
                    if mode!="early_b":append("B_HOME",owned=mode!="wrong_header")
                def advance():append("B_CATEGORY",owned=mode!="wrong_category")
                def wait(f,reason,budget):
                    if reason=="A_SETTLEMENT" and mode!="stuck":
                        self.assertTrue(wire.resume.is_set())
                        t[0]+=.3;wire.complete(option[0],closed=mode=="closed")
                    out=f()
                    if out is None:raise P["Refused"](reason)
                    return out
                driver=SimpleNamespace(select=select,dismiss_progress_once=dismiss,confirm_warm_b=warm,
                    proceed_category_b=advance,exit_same_owner=lambda:events.append("NORMAL_BACK") or True)
                if mode in ("flushed","closed"):
                    self.assertTrue(P["flow"](driver,wire,wait,marks.append,200.))
                    self.assertEqual(tuple(marks),P["PARTS"])
                    self.assertEqual(events,["north","BACK_PROGRESS_ONCE","south","NORMAL_BACK"])
                else:
                    with self.assertRaises(P["Refused"]):P["flow"](driver,wire,wait,marks.append,200.)
                    self.assertNotIn(P["PARTS"][-1],marks)
                    self.assertNotIn("NORMAL_BACK",events)
                    self.assertLessEqual(events.count("BACK_PROGRESS_ONCE"),1)
                    if mode=="old_fast":self.assertEqual(events,["north"])
                self.assertTrue(wire.resume.is_set())
if __name__=="__main__":unittest.main(verbosity=2)
