"""Finite, fixture-only V09 outcome classification; no Android or external inputs."""
from argparse import ArgumentParser
from pathlib import Path
import re
import runpy
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
parser=ArgumentParser()
parser.add_argument("--baseline",type=Path)
opt=parser.parse_args()
N=runpy.run_path(str(opt.baseline or HERE/"normal.py"))
PKG=N["PKG"]
F=N["F"]
DATA=tuple((s,F["SAME_TITLE"]) for s in F["SITES"])
WINDOW="beef"

class Stop(RuntimeError):pass

def fixed(bad=""):
    frame=ET.Element("hierarchy")
    def row(parent,role,b,text="",**attrs):
        return ET.SubElement(parent,"node",{
            "package":PKG,"enabled":"true","bounds":b,"text":text,
            "resource-id":PKG+":id/"+role if role else "",
            **{k:str(v).lower() for k,v in attrs.items()}})
    root=row(frame,"root","[1,1][800,650]")
    row(root,"result","[8,18][700,60]","wrong" if bad=="title" else "Search results for A")
    header=row(root,"recycler","[8,66][780,115]")
    row(header,"text","[10,72][90,109]","All",clickable=True,focusable=True,focused=bad!="focus")
    p=row(root,"missing" if bad=="pager" else "pager","[9,138][780,620]")
    for i,site in enumerate(F["SITES"]):
        x=15+177*i
        card=row(p,"","[%d,200][%d,420]"%(x,x+150),clickable=not (i==1 and bad=="card"),focusable=True)
        if i!=1 or bad!="badge":row(card,"site","[%d,220][%d,245]"%(x+2,x+110),site)
        row(card,"name","[%d,375][%d,398]"%(x+2,x+110),"wrong" if bad=="name" and i==1 else F["SAME_TITLE"])
    if bad=="count":row(p,"site","[410,200][540,240]","Unrelated fixture")
    if bad=="tree":root.set("package","android")
    return ET.tostring(frame,encoding="unicode")

class Fake:
    def __init__(self,kind=""):
        self.kind=kind;self.windows=0;self.reads=0
    def shell(self,*parts,timeout,check=True):
        if parts==("pidof",PKG):return "321"
        if parts==("dumpsys","window"):
            self.windows+=1
            identity="face" if self.kind=="owner" and self.windows>1 else "beef"
            activity="HomeActivity" if self.kind=="activity" else "CollectActivity"
            return f"  mCurrentFocus=Window{{{identity} u0 {PKG}/.ui.activity.{activity}}}"
        assert parts[:2]==("sh","-c") and timeout==11 and check is False
        self.reads+=1
        assert re.search(r'fm593-v09-\d+[.]xml',parts[2]) and "trap 'rm -f --" in parts[2]
        if self.kind=="timeout":raise Stop("ADB_SHELL_TIMEOUT")
        if self.kind=="outside":raise Stop("V09_TIME_BUDGET")
        return SimpleNamespace(returncode=0,stdout="<unwitnessed/>" if self.kind=="xml" else fixed(self.kind))
    def driver(self):
        def wait(fn,label,seconds):
            assert .1<=seconds<=8
            return fn() or missing(label)
        d=N["Normal"]({"shell":self.shell,"wait":wait,"Stop":Stop},None,321,N["time"].monotonic()+240.)
        return d

def missing(label):raise Stop(label)

def proof(fixture,window=WINDOW,data=DATA):
    d=fixture.driver()
    return d.pair(lambda:d.collect("A",F["SAME_TITLE"]),win=window,stage="COLLECT",data=data)

if opt.baseline:
    for kind in ("title","pager","badge","card","name","count","focus","owner","activity","tree","xml"):
        try:proof(Fake(kind))
        except Stop as x:assert str(x)=="V09_FIRST_FRAME",(kind,str(x))
        else:raise AssertionError(kind)
    try:proof(Fake("timeout"))
    except Stop as x:assert str(x)=="ADB_SHELL_TIMEOUT"
    else:raise AssertionError("timeout")
    print("STOCK: 11 distinct clean fixture misses collapsed to V09_FIRST_FRAME; shell timeout unscoped; 0 keys")
    raise SystemExit(0)

class Evidence(unittest.TestCase):
    def test_same_two_sources_and_frame_owner_still_required_to_pass(self):
        f=Fake(); first,second=proof(f)
        self.assertEqual((f.reads, f.windows),(2,4))
        self.assertTrue(F["pair"](first,second,321,WINDOW,"COLLECT",DATA))

    def test_structure_misses_are_bounded_and_never_pass(self):
        for kind,reason in {
            "title":"COLLECT_TITLE","pager":"COLLECT_PAGER","badge":"COLLECT_BADGE",
            "card":"COLLECT_CARD","name":"COLLECT_CARD_TITLE","count":"COLLECT_CARD_COUNT",
            "focus":"COLLECT_FOCUS","activity":"SNAPSHOT_ACTIVITY","tree":"SNAPSHOT_TREE",
            "xml":"SNAPSHOT_XML"
        }.items():
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError,"^V09_"+reason+"_UNWITNESSED$"):proof(Fake(kind))

    def test_before_after_and_expected_window_both_must_match(self):
        with self.assertRaisesRegex(ValueError,"^V09_SNAPSHOT_OWNER_CHANGED$"):proof(Fake("owner"))
        with self.assertRaisesRegex(ValueError,"^V09_FRAME_OWNER_UNWITNESSED$"):proof(Fake(),window="face")
        with self.assertRaisesRegex(ValueError,"^V09_FRAME_CONTENT_UNWITNESSED$"):proof(Fake(),data=DATA[:1])

    def test_shell_failure_is_separate_and_no_second_read(self):
        f=Fake("timeout")
        with self.assertRaisesRegex(ValueError,"^V09_SNAPSHOT_ADB_TIMEOUT$"):proof(f)
        self.assertEqual(f.reads,1)
        with self.assertRaisesRegex(Stop,"^V09_TIME_BUDGET$"):proof(Fake("outside"))

    def test_previous_miss_cannot_label_new_unclassified_sample(self):
        d=Fake().driver()
        self.assertIsNone(d.miss("V09_COLLECT_PAGER_UNWITNESSED"))
        with self.assertRaisesRegex(Stop,"^V09_FIRST_FRAME$"):
            d.pair(lambda:None,win=WINDOW,stage="COLLECT",data=DATA)

    def test_unknown_reader_error_not_advertised_as_an_observation(self):
        d=Fake().driver()
        with self.assertRaisesRegex(Stop,"^LOCAL_BUDGET_END$"):
            d.pair(lambda:missing("LOCAL_BUDGET_END"),win=WINDOW,stage="COLLECT",data=DATA)

if __name__=="__main__":unittest.main(argv=[__file__],verbosity=2)
