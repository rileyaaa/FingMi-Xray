"""Exact normal VOD Home reader on synthetic Android accessibility XML; no Android."""
import runpy
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parent
VOD=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
Q=runpy.run_path(str(ROOT/"home-history-keys.py"))
PKG=VOD["PKG"]
T=Q["TITLE"]; SITE=Q["SITE"]; N=Q["NAMES"]; PH=Q["PHASES"]; RUN=Q["run"]

def node(parent,id=None,text="",box="[0,0][1000,600]",**kw):
    values={"package":PKG,"text":text,"bounds":box,"class":"android.view.View","enabled":"true",
            "visible-to-user":"true","focusable":"false","clickable":"false","focused":"false",**kw}
    if id:values["resource-id"]=PKG+":id/"+id
    return ET.SubElement(parent,"node",values)

def screen(mode,*,unrelated=False,third=False,duplicate=False,misowned=False,wrong_site=False,
           one_delete=False,extra_delete=False,two_focus=False,moved_top=False,side=0,zoom=1.,move_focus=False,foreign_focused=False):
    hidden=mode in ("card","delete")
    outer=ET.Element("hierarchy")
    if not hidden:
        bar=node(outer,"toolbar",box="[0,0][1000,60]")
        node(bar,"title",T,"[30,10][500,50]")
    grid=node(outer,"recycler",box="[0,0][1000,600]" if hidden else "[0,60][1000,600]",
              **{"class":"androidx.leanback.widget.VerticalGridView"})
    if not hidden:
        funcs=node(grid,"row_content",box="[30,80][970,150]",**{"class":VOD["MENU_ROW"]})
        for i,label in enumerate(("Vod","Live","Search","Keep","Connect","Setting")):
            x=40+i*130
            f=node(funcs,box=f"[{x},90][{x+110},144]",clickable="true",focusable="true",
                   focused="true" if i==0 else "false")
            node(f,"text",label,f"[{x+5},100][{x+100},136]")
    if not moved_top:
        y=70 if hidden else 242
        hist=node(grid,"row_content",box=f"[30,{y}][970,{y+120}]",**{"class":VOD["MENU_ROW"]})
        for i,label in enumerate(N+(("Atlas Unexpected Third",) if third else ())):
            x=45+i*215
            h=node(hist,box=f"[{x},{y+4}][{x+180},{y+116}]",focusable="true",clickable="true",
                   **{"long-clickable":"true"},
                   focused="true" if hidden and (i==side or two_focus) else "false")
            node(h,"name",label,f"[{x+10},{y+75}][{x+170},{y+92}]")
            node(h,"site",("Other source" if wrong_site and i==1 else SITE),
                 f"[{x+10},{y+95}][{x+170},{y+110}]")
            if mode=="delete" and (not one_delete or i==0):
                node(h,"delete",box=f"[{x+140},{y+14}][{x+162},{y+50}]")
            if duplicate and i==1:node(h,"name",label,f"[{x+8},{y+8}][{x+50},{y+35}]")
            if hidden and i==side:
                if foreign_focused:h.set("package","org.example.fixture")
                # Accessibility screen boxes after Leanback's ordinary
                # centered view scale, including each label's parent matrix.
                cx,cy=x+90,y+60
                for desc in h.iter("node"):
                    left,top,right,bottom=VOD["bounds"](desc)
                    off=12 if move_focus else 0
                    desc.set("bounds",f"[{round(cx+(left-cx)*zoom)+off},{round(cy+(top-cy)*zoom)}]"
                        f"[{round(cx+(right-cx)*zoom)+off},{round(cy+(bottom-cy)*zoom)}]")
        if misowned:
            a=list(hist);hist.remove(a[1]);a[0].append(a[1])
        if extra_delete:node(grid,"delete",box="[50,395][80,420]")
    if unrelated:
        rr=node(grid,"row_content",box="[30,410][970,530]",**{"class":VOD["MENU_ROW"]})
        c=node(rr,box="[45,415][225,523]",clickable="true",focusable="true")
        node(c,"name","Atlas Unwatched Recommendation","[50,490][210,511]")
    return tuple(outer.iter("node"))

class Rejected(Exception): pass

class Device:
    def __init__(self,fault=None):
        self.mode="top"; self.owner=(410,0xabc,"HomeActivity"); self.keys=[]; self.phases=[]
        self.fault=fault; self.after=0.; self.snaps=0
    def snap(self):
        self.snaps+=1
        if self.fault=="deadline" and self.mode=="delete":self.after=60
        if self.fault=="window" and self.mode=="delete":
            return (999,0xdef,"HomeActivity"),screen(self.mode)
        if self.fault=="unexpected_owner" and self.mode=="top" and not self.keys:
            return None
        return self.owner,screen(self.mode,unrelated=True,
            third=self.fault=="third" and self.mode=="top",
            one_delete=self.fault=="asymmetric",
            extra_delete=self.fault=="unowned_delete" and self.mode=="delete",
            wrong_site=self.fault=="wrong_source",
            moved_top=self.fault=="offscreen_on_top" and len(self.keys)==4,
            side=(1 if self.fault=="south" or (self.fault=="changed_card" and self.mode=="delete") else 0),
            zoom={"zoom":1.10,"overscale":1.25,"moved_zoom":1.10,"foreign_zoom":1.10}.get(self.fault,1.),
            move_focus=self.fault=="moved_zoom",foreign_focused=self.fault=="foreign_zoom")
    def press(self,a):
        self.keys.append(a)
        if a=="DPAD_DOWN" and self.mode=="top":
            if self.fault!="stuck_down":self.mode="card"
        elif a=="BACK" and self.mode=="delete":
            if self.fault!="back_stuck":self.mode="card"
        elif a=="BACK" and self.mode=="card":self.mode="top"
        else: raise AssertionError((a,self.mode))
    def hold(self):
        self.keys.append("HELD_OK")
        if self.fault=="unacked":return False
        self.mode="delete"
        return True
    def prop(self,key):self.phases.append(key)
    def wait(self,predicate,key,_):
        for _ in range(4):
            v=predicate()
            if v is not None:return v
        raise Rejected(key)
    @staticmethod
    def need(ok,reason):
        if not ok:raise Rejected(reason)
    def run(self,deadline=50.):
        return RUN(VOD,self.snap,self.press,self.hold,self.prop,deadline=deadline,
                   wait=self.wait,need=self.need,clock=lambda:self.after)

class Checks(unittest.TestCase):
    def test_normal_and_offscreen(self):
        for reason in (None,"offscreen_on_top"):
            with self.subTest(reason=reason):
                d=Device(reason);self.assertTrue(d.run());self.assertEqual(d.phases,list(PH))
                self.assertEqual(d.keys,["DPAD_DOWN","HELD_OK","BACK","BACK"])
    def test_real_normal_menu_and_owned_history(self):
        s=screen("top",unrelated=True)
        self.assertEqual(VOD["home_state"](s,source=T).focus,"vod")
        self.assertIsNotNone(Q["read"](VOD,s))
        self.assertTrue(Q["read"](VOD,screen("delete")).remove)
    def test_shape_rejects_ambiguity_ownership(self):
        for k in ("third","duplicate","misowned","wrong_site","extra_delete","one_delete","two_focus"):
            with self.subTest(k=k):self.assertIsNone(Q["read"](VOD,screen("delete",**{k:True})))
    def test_each_false_stage_cannot_emit_or_press_later(self):
        cases=(
          ("third","A04_HOME_HISTORY_SEEDED",0,0),
          ("unexpected_owner","A04_HOME_HISTORY_SEEDED",0,0),
          ("wrong_source","A04_HOME_HISTORY_SEEDED",0,0),
          ("stuck_down","A04_HOME_HIST_FUNCTION_RAIL_RETAINED",1,0),
          ("unacked","A04_HOME_LONG_OK_NOT_ACKNOWLEDGED",2,1),
          ("asymmetric","A04_HOME_DELETE_MODE_NOT_OWNED",2,1),
          ("unowned_delete","A04_HOME_DELETE_MODE_NOT_OWNED",2,1),
          ("window","A04_HOME_WINDOW_CHANGED",2,1),
          ("deadline","A04_HOME_SCROLL_DEADLINE",2,1),
          ("back_stuck","A04_HOME_BACK_DID_NOT_CANCEL_ON_SAME_CARD",3,2),
        )
        for k,error,keys,phases in cases:
            with self.subTest(k=k):
                d=Device(k)
                with self.assertRaisesRegex(Rejected,error):d.run()
                self.assertEqual(len(d.keys),keys)
                self.assertEqual(d.phases,list(PH[:phases]))
    def test_naturally_focused_owned_card_and_small_zoom(self):
        for mode in ("south","zoom"):
            with self.subTest(mode=mode):
                d=Device(mode);self.assertTrue(d.run());self.assertEqual(d.phases,list(PH))
                self.assertEqual(d.keys,["DPAD_DOWN","HELD_OK","BACK","BACK"])
    def test_focused_visible_but_foreign_or_unbounded_shapes_are_not_keys(self):
        for mode,reason in (("overscale","A04_HOME_HIST_CARD_STRUCTURE"),
                            ("moved_zoom","A04_HOME_HIST_LAYOUT_CARD_TRANSFORM"),
                            ("foreign_zoom","A04_HOME_HIST_CARD_STRUCTURE")):
            with self.subTest(mode=mode):
                d=Device(mode)
                with self.assertRaisesRegex(Rejected,"^"+reason+"$"):d.run()
                self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertEqual(d.phases,[])
    def test_second_focus_during_delete_is_not_the_selected_card(self):
        d=Device("changed_card")
        with self.assertRaisesRegex(Rejected,"^A04_HOME_DELETE_MODE_NOT_OWNED$"):d.run()
        self.assertEqual(d.keys,["DPAD_DOWN","HELD_OK"]);self.assertEqual(d.phases,list(PH[:1]))
    def test_aosp_aligned_history_reveal_runs_home_journey(self):
        # Workflow always runs this file. The checked-in coordinates are from
        # the exact-source offline Java projection, not a stored emulator dump.
        candidate=runpy.run_path(str(ROOT/"test-a04-layout-projection.py"))["Projected"]()
        self.assertTrue(candidate.run())
        self.assertEqual(candidate.phases,list(PH))
        self.assertEqual(candidate.keys,["DPAD_DOWN","HELD_OK","BACK","BACK"])

    def test_low_budget_never_touches_device(self):
        for t in (42.,float("inf"),True):
            d=Device();self.assertFalse(d.run(t));self.assertEqual(d.snaps,0);self.assertEqual(d.keys,[])

if __name__=="__main__":unittest.main(verbosity=2)
