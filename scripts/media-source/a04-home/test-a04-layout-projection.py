"""A04 regression: API30 parent-clipped boxes, backed by the exact-source JVM projection.

The coordinates are offline, not any screenshot/device dump. See private handoff for upstream IDs.
"""
import argparse
import json
from pathlib import Path
import runpy
import unittest

DIR=Path(__file__).resolve().parent
K=runpy.run_path(str(DIR/"test-home-history-keys.py"))
V=K["VOD"]; Q=K["Q"]; Device=K["Device"]; Rejected=K["Rejected"]; N=K["N"]; PH=K["PH"]
PKG=V["PKG"]
# Independent Java replay: AOSP View + AOSP Dumper helper, AndroidX
# WindowAlignment.Axis.getScroll: after Toolbar GONE, keyline move is 150 px.
PROJECTION={
    "top": ((0,60,1000,600),(30,390,970,600),
             (((44,400,224,600),(54,578,214,600),(54,410,164,430)),
              ((259,400,439,600),(269,578,429,600),(269,410,379,430)))),
    "card": ((0,0,1000,600),(30,180,970,420),
              (((35,180,233,420),(46,375,222,411),(46,190,167,212)),
               ((259,190,439,410),(269,368,429,401),(269,200,379,220)))),
}
# Source projection checks each rectangle, including ordinary site text and
# a title whose bottom is clipped in the original read but not after scroll.
def check_projection(p):
    for k,v in PROJECTION.items():
        assert p[k]==json.loads(json.dumps(v)),(k,p[k],v)
    assert p["axis_scroll"]==150

def box(r):
    return f"[{r[0]},{r[1]}][{r[2]},{r[3]}]"

def tree(mode,fault=None,calls=0):
    nodes=K["screen"](mode)
    grid=V["resource"](nodes,"recycler")
    row=V["one"](r for r in grid if V["exact_text"](r.iter("node"),"name",{N[0]}) is not None)
    k="card" if mode in ("card","delete") else "top"
    g,r,cells=PROJECTION[k]
    grid.set("bounds",box(g));row.set("bounds",box(r))
    for owner,(body,name,site) in zip(row,cells,strict=True):
        owner.set("bounds",box(body))
        for c,b in zip(tuple(owner)[:2],(name,site),strict=True):c.set("bounds",box(b))
        if mode=="delete":
            mark=next(c for c in owner if V["belongs"](c,"delete"))
            mark.set("bounds",box((body[0]+3,body[1]+5,body[2]-3,body[1]+48)))
    if fault=="not_bottom" and k=="top":
        row.set("bounds",box((30,390,970,595)))
        for n in row.iter("node"):
            x,y,w,b=V["bounds"](n);n.set("bounds",box((x,y,w,min(595,b))))
    if fault=="wrong_site" and k=="card":row[0][1].set("text","Different synthetic site")
    if fault=="disabled_hold" and k=="card":row[0].set("long-clickable","false")
    if fault=="inner_shift" and k=="card":row[0][1].set("bounds",box((60,201,181,223)))
    if fault=="both_grow" and k=="card":row[1].set("bounds",box((251,185,448,417)))
    if fault=="outer_shift" and k=="card":grid.set("bounds",box((0,0,1000,601)))
    if fault=="row_x" and k=="card":row.set("bounds",box((29,180,970,420)))
    if fault=="overscale_inside" and k=="card":row[0].set("bounds",box((34,180,242,420)))
    if fault=="duplicate_toolbar" and k=="card":
        temporary=K["screen"]("top")
        return nodes+tuple(n for n in temporary if V["belongs"](n,"title") or V["belongs"](n,"toolbar"))*2
    if fault=="one_survivor" and k=="top" and calls==4:
        gone=set(row[1].iter("node"))
        row.remove(row[1]);nodes=tuple(n for n in nodes if n not in gone)
    return nodes

class Projected(Device):
    def __init__(self,fault=None,program=Q):
        super().__init__(fault);self.program=program
    def snap(self):
        self.snaps+=1
        owner=self.owner
        if self.mode=="card" and len(self.keys)==1 and self.fault=="foreign_window":
            owner=(410,0xdef,"HomeActivity")
        if self.mode=="card" and len(self.keys)==1 and self.fault=="foreign_pid":
            owner=(411,0xabc,"HomeActivity")
        if self.mode=="card" and len(self.keys)==1 and self.fault=="late":
            self.after=51.
        return owner,tree(self.mode,self.fault,len(self.keys))
    def run(self,deadline=50.):
        return self.program["run"](V,self.snap,self.press,self.hold,self.prop,deadline=deadline,
                                   wait=self.wait,need=self.need,clock=lambda:self.after)

class Cases(unittest.TestCase):
    def test_exact_projection_gets_all_four_once(self):
        d=Projected()
        self.assertTrue(d.run());self.assertEqual(d.phases,list(PH))
        self.assertEqual(d.keys,["DPAD_DOWN","HELD_OK","BACK","BACK"])
    def test_bad_layout_never_holds(self):
        cases={"inner_shift":"LAYOUT_BOTTOM_REVEAL","wrong_site":"CARD_STRUCTURE",
               "disabled_hold":"CARD_STRUCTURE","not_bottom":"LAYOUT_BOTTOM_REVEAL",
               "both_grow":"LAYOUT_BOTTOM_REVEAL","outer_shift":"LAYOUT_VIEWPORT_EDGE",
               "row_x":"LAYOUT_ROW_HORIZONTAL","overscale_inside":"LAYOUT_BOTTOM_REVEAL",
               "duplicate_toolbar":"CARD_STRUCTURE"}
        for mode,reason in cases.items():
            with self.subTest(mode=mode):
                d=Projected(mode)
                with self.assertRaisesRegex(Rejected,"^A04_HOME_HIST_"+reason+"$"):d.run()
                self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertEqual(d.phases,[])
    def test_window_deadline_no_second_key(self):
        for mode,reason in (("foreign_window","A04_HOME_WINDOW_CHANGED"),
                            ("foreign_pid","A04_HOME_WINDOW_CHANGED"),("late","A04_HOME_SCROLL_DEADLINE")):
            with self.subTest(mode=mode):
                d=Projected(mode)
                with self.assertRaisesRegex(Rejected,"^"+reason+"$"):d.run()
                self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertEqual(d.phases,[])
    def test_one_surviving_seed_on_revealed_top_is_not_offscreen(self):
        d=Projected("one_survivor")
        with self.assertRaisesRegex(Rejected,"^A04_HOME_TOP_FUNCTION_FOCUS_UNWITNESSED$"):d.run()
        self.assertEqual(d.phases,list(PH[:3]));self.assertEqual(d.keys,["DPAD_DOWN","HELD_OK","BACK","BACK"])
    def test_one_seed_without_furnished_resources_has_no_proof(self):
        d=Projected()
        self.assertFalse(d.run(deadline=42.))
        self.assertEqual(d.keys,[]);self.assertEqual(d.phases,[]);self.assertEqual(d.snaps,0)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--old-exact",type=Path)
    parser.add_argument("--upstream-json",type=Path)
    args=parser.parse_args()
    if args.upstream_json:
        check_projection(json.loads(args.upstream_json.read_bytes()))
        print("A04_UPSTREAM_PROJECTION 3+3_BOUNDS_PER_SCENE; EXACT_HOST_JVM")
    if args.old_exact:
        old=Projected(program=runpy.run_path(str(args.old_exact)))
        try:old.run()
        except Rejected as e:assert str(e)=="A04_HOME_HIST_LAYOUT_UNWITNESSED"
        else:raise AssertionError("old tester passed clipped viewport")
        assert old.phases==[] and old.keys==["DPAD_DOWN"]
        print("A04_EXACT_OLD_LAYOUT_UNWITNESSED 0_OF_4; ONE_DOWN_ZERO_HELD_OK")
    unittest.main(argv=[__file__],verbosity=2)
