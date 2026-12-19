"""True loopback transport + scoped fake TV controls; no Android runtime."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy
import unittest
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/"recent-tail.py"))
L=runpy.run_path(str(HERE/"test-loopback.py"))
N,F=L["N"],L["F"]
PKG=N["PKG"]

def surface(focus,*,owner="aa",bad="",text="B"):
    board=ET.Element("hierarchy")
    def add(root,id,box,name="",focus=False,interactive=True,pkg=PKG):
        return ET.SubElement(root,"node",{"package":pkg,"resource-id":pkg+":id/"+id,
            "bounds":box,"text":name,"focusable":str(interactive).lower(),
            "enabled":"true","clickable":str(interactive).lower(),"focused":str(focus).lower()})
    edit=add(board,"keyword","[20,10][300,45]",text,focus=="EDIT" or bad=="editor_alias")
    kbd=add(board,"keyboard","[10,50][455,230]",interactive=False)
    for i in range(7):add(kbd,"icon",f"[{10+60*i},55][{55+60*i},92]",focus=focus=="ICON"+str(i))
    for i,name in enumerate("ABC"):add(kbd,"text",f"[{20+55*i},100][{63+55*i},140]",name)
    panel=add(board,"recordLayout","[450,10][1000,220]",interactive=False)
    rec=add(panel,"recordRecycler","[470,50][980,170]",interactive=False)
    a=add(rec,"text","[485,66][615,103]","B",focus=="B")
    c=add(rec,"text","[650,66][780,103]","C",focus=="C")
    if bad=="duplicate":add(rec,"text","[800,66][960,103]","C")
    if bad=="overlap":c.set("bounds","[595,61][760,110]")
    if bad=="other_focus":add(board,"word","[800,230][900,260]","X",True)
    if bad=="foreign":c.set("package","foreign.test")
    if bad=="nested":panel.remove(rec);board.append(rec)
    return owner,tuple(board.iter("node"))

class Keyboard:
    def __init__(self,focus="ICON4",problem=""):
        self.focus,self.problem=focus,problem
        self.read_count=0;self.keys=[];self.in_collect=False;self.checks=0
    def require_held(self,name):
        assert name=="query_old"
        self.checks+=1
        if self.problem=="expired_before_key":raise ValueError("V09_OLD_BODY_FIXTURE_EXPIRED")
    def snap(self,activity):
        assert activity=="SearchActivity" and not self.in_collect
        self.read_count+=1
        return surface(self.focus,owner="ef" if self.problem=="dest_changed" and self.keys else "aa",
                       bad="duplicate" if self.problem=="duplicate" else "",
                       text="C" if self.problem=="text_change" and self.read_count>1 else "B")
    def until(self,pred,reason,_seconds):
        for _ in range(3):
            x=pred()
            if x:return x
        raise ValueError(reason)
    def key(self,activity,win,key):
        assert activity=="SearchActivity" and win=="aa"
        old=self.focus
        self.keys.append(key)
        if key=="DPAD_UP" and old.startswith("ICON"):self.focus="EDIT"
        elif key=="DPAD_RIGHT" and old=="EDIT":self.focus="B"
        elif key=="DPAD_RIGHT" and old=="B":self.focus="C"
        elif key=="DPAD_CENTER" and old=="C":self.in_collect=True
        else:raise AssertionError((old,key))
    def token(self):return ("CollectActivity","bc") if self.in_collect else ("SearchActivity","aa")

class SeededEvidence(unittest.TestCase):
    def test_same_normal_history_entry_from_four_initial_focuses(self):
        for focus,keys in (("ICON4",("DPAD_UP","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER")),
                           ("EDIT",("DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER")),
                           ("B",("DPAD_RIGHT","DPAD_CENTER")),("C",("DPAD_CENTER",))):
            with self.subTest(focus=focus):
                d=Keyboard(focus)
                self.assertEqual(R["select"](d,d),"bc")
                self.assertEqual(tuple(d.keys),keys)
                self.assertLessEqual(d.read_count,8)
    def test_forged_foreign_duplicate_or_clipped_record_never_characterizes_recent(self):
        for bad in ("duplicate","overlap","other_focus","foreign","nested"):
            with self.subTest(bad=bad):self.assertIsNone(R["frame"](surface("C",bad=bad)))
        self.assertIsNone(R["frame"](surface("C",text="C")))
        self.assertEqual(R["frame"](surface("C",bad="editor_alias")).focus,"C")
    def test_owner_side_change_missing_label_or_expiry_do_not_dispatch(self):
        for issue,reason,max_keys in (("duplicate","V09_RECENT_RECORDS_UNWITNESSED",0),
                ("expired_before_key","V09_OLD_BODY_FIXTURE_EXPIRED",0),
                ("text_change","V09_RECENT_FOCUS_CHANGED",0),
                ("dest_changed","V09_RECENT_EDITOR_UNWITNESSED",1)):
            with self.subTest(issue=issue):
                d=Keyboard(problem=issue)
                with self.assertRaisesRegex(ValueError,"^"+reason+"$"):R["select"](d,d)
                self.assertEqual(len(d.keys),max_keys)
                self.assertNotIn("DPAD_CENTER",d.keys)
    def test_actual_loopback_seed_and_fresh_c_remain_distinct_through_normal_return(self):
        class Ui(L["DriverDouble"]):
            def query(self,old,new):
                ret=super().query(old,new)
                if new=="C" and old=="":self.win="seed";return self.win
                return ret
        with F["catalog"](L["POSTER"],hold=5.,seed_search=True) as (origin,j),ThreadPoolExecutor(6) as pool:
            d=Ui(origin,pool);d.home_search(j);replies=[]
            def recent(d,j):
                self.assertTrue(j.sent("north_seed") and j.sent("south_seed"))
                self.assertFalse(j.sent("north_new") or j.sent("south_new"))
                self.assertTrue(j.started("query_old"))
                d.traces.append("RECENT_C")
                return d.query("B","C")
            R["trial"](d,j,replies.append,choose_recent=recent)
            self.assertEqual(replies,[N["FROZEN"][3]])
            self.assertEqual(d.traces.count("RECENT_C"),1)
            self.assertEqual(d.token(),("HomeActivity","ee"))
            self.assertEqual(j.ended("query_old")[0],"BODY_AFTER_GATE")
            self.assertTrue(j.sent("north_new") and j.sent("south_new"))
            self.assertFalse(j.started("detail_north") or j.started("north_card"))
            self.assertLess(max(j.complete[x] for x in F["FRESH"]["query_old"]),j.gate["query_old"])
            self.assertLess(j.gate["query_old"],j.complete["query_old"])
    def test_c_duplicate_without_new_b_never_masquerades_as_fresh(self):
        with F["catalog"](L["POSTER"],hold=.5,seed_search=True) as (origin,j):
            for i in (0,1):
                path=L["req"](i,"C")
                value=L["recv"](origin,path)["list"][0]["vod_name"]
                self.assertEqual(value,F["SEED_CARD"])
                with self.assertRaises(HTTPError) as err:L["recv"](origin,path)
                self.assertEqual(err.exception.code,409)
                err.exception.close()
            self.assertTrue(j.sent("north_seed") and j.sent("south_seed"))
            self.assertFalse(j.sent("north_new") or j.sent("south_new"))

if __name__=="__main__":unittest.main(verbosity=2)
