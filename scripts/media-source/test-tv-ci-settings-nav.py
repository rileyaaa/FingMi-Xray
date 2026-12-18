"""Normal D-pad navigation, exact settings geometry and fail-closed focus."""
from pathlib import Path
import runpy
import sys
import xml.etree.ElementTree as ET
import unittest

HERE=Path(__file__).resolve().parent
# For the legacy negative control, read the exact previous v34 blob from a
# separate local file, never regenerate or loosen its method.
BASE=sys.argv.pop() if len(sys.argv)>1 and sys.argv[-1].endswith(".py") else None
MODULE=runpy.run_path(str(HERE/"tv-ci-source-storage.py"))
PKG=MODULE["PKG"]
SYS=MODULE["SYS"]


def req(b,label):
    if not b:raise ValueError(label)


def wait(query,label,seconds):
    assert 0<seconds<=10
    for _ in range(8):
        hit=query()
        if hit:return hit
    raise ValueError(label)


class Device:
    """Layout projection; true host parser, realistic typed focus outcomes."""
    boxes={"vod":"[16,80][440,130]","vodHome":"[700,80][910,130]","player":"[16,252][1000,303]"}
    scene=("a1",PKG,".ui.activity.SettingActivity")
    steps={
       ("vod","DPAD_RIGHT"):"vodHome",
       ("vodHome","DPAD_LEFT"):"vod",
       ("vod","DPAD_DOWN"):"player",
       ("player","DPAD_UP"):"vod",
    }
    def __init__(self,module=MODULE,mode="normal"):
        self.mode=mode;self.module=module;self.focus="vod";self.pending=None
        self.keys=[];self.reads=0;self.dispatched=False;self.owned=self.scene
        self.driver=module["Driver"]({"shell":None,"wait":wait,"require":req},999999999)
        self.driver.snapshot=self.snapshot
        self.driver.key=self.key

    def snapshot(self,pkg,cls):
        self.reads+=1
        if self.pending is not None:
            focus,left=self.pending
            if left:
                self.pending=(focus,left-1)
            else:
                self.pending=None
                self.focus=focus
        if self.mode=="owner-swap" and self.keys:
            self.owned=("different",*self.scene[1:])
        root=ET.Element("hierarchy")
        for name,box in self.boxes.items():
            ET.SubElement(root,"node",{"package":pkg,"resource-id":pkg+":id/"+name,"bounds":box,
                          "focused":"true" if self.focus==name else "false","focusable":"true",
                          "clickable":"true","enabled":"true","class":"android.view.View"})
        if self.mode in ("duplicate","second-focus"):
            field=dict(root[2 if self.mode=="duplicate" else 0].attrib)
            ET.SubElement(root,"node",field)
        wire=ET.tostring(root,encoding="unicode")
        arr=self.module["clean_nodes"](wire,pkg)
        return self.module["Surface"](self.owned,arr)

    def key(self,owner,key):
        req(owner==self.owned,"UNOWNED_KEY")
        self.keys.append(key)
        if key=="DPAD_CENTER":
            req(self.focus=="player","WRONG_ROW_ACTIVATION")
            self.dispatched=True
            return
        node=self.steps.get((self.focus,key),self.focus)
        if self.mode=="stuck":return
        if self.mode=="lag":
            self.pending=(node,2)
        else:self.focus=node

    def run(self,*,legacy=False):
        argv={} if legacy else {"step":"PLAYER"}
        self.driver.click(lambda n:n.get("resource-id")==PKG+":id/player",
                          pkg=PKG,cls="SettingActivity",**argv)
        return self.dispatched


class Proof(unittest.TestCase):
    def test_settings_beam_axis_and_unknown_overlap(self):
        tests=(((16,80,440,130),(16,252,1000,303),"DPAD_DOWN"),
               ((16,252,1000,303),(16,80,440,130),"DPAD_UP"),
               ((16,80,440,130),(700,80,910,130),"DPAD_RIGHT"),
               ((700,80,910,130),(16,80,440,130),"DPAD_LEFT"),
               ((4,4,40,40),(5,5,47,45),None),
               ((4,4,40,40),(15,45,28,65),"DPAD_DOWN"))
        for src,dst,want in tests:
            with self.subTest(expected=want):
                self.assertEqual(MODULE["axis"](src,dst),want)

    def test_exact_legacy_wrong_sibling_and_pre_read_delay(self):
        if BASE is None:self.skipTest("separate local legacy before-control not provided")
        old=runpy.run_path(BASE)
        d=Device(old)
        with self.assertRaisesRegex(ValueError,"^STORAGE_FOCUS_CYCLE$"):
            d.run(legacy=True)
        self.assertEqual(d.keys,["DPAD_RIGHT","DPAD_LEFT"])
        self.assertFalse(d.dispatched)
        # Same v34 method with only the projected layout orientation repaired.
        old["Driver"].click.__globals__["axis"]=MODULE["axis"]
        d=Device(old,"lag")
        with self.assertRaisesRegex(ValueError,"^STORAGE_FOCUS_CYCLE$"):
            d.run(legacy=True)
        self.assertEqual(d.keys,["DPAD_DOWN"])
        self.assertFalse(d.dispatched)

    def test_candidate_one_direction_and_one_center_even_when_focus_is_late(self):
        for state in ("normal","lag"):
            d=Device(mode=state)
            self.assertTrue(d.run())
            self.assertEqual(d.keys,["DPAD_DOWN","DPAD_CENTER"])
            self.assertTrue(d.dispatched)

    def test_stuck_focus_refuses_second_key(self):
        d=Device(mode="stuck")
        with self.assertRaisesRegex(ValueError,"^STORAGE_PLAYER_FOCUS_NO_PROGRESSION$"):d.run()
        self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertFalse(d.dispatched)

    def test_owner_change_refuses_after_normal_direction_key(self):
        d=Device(mode="owner-swap")
        with self.assertRaisesRegex(ValueError,"^STORAGE_PLAYER_FOCUS_OWNER_CHANGED$"):d.run()
        self.assertEqual(d.keys,["DPAD_DOWN"]);self.assertFalse(d.dispatched)

    def test_ambiguous_rows_unowned_focus_and_nonfinite_selector_refuse(self):
        for state in ("duplicate","second-focus"):
            d=Device(mode=state)
            with self.assertRaisesRegex(ValueError,"^STORAGE_PLAYER_FOCUS_UNWITNESSED$"):d.run()
            self.assertEqual(d.keys,[])
        d=Device()
        with self.assertRaisesRegex(ValueError,"^STORAGE_FOCUS_STAGE_SCOPE$"):
            d.driver.click(lambda _:True,step="UNREVIEWED")
        self.assertEqual(d.keys,[])


if __name__=="__main__":unittest.main(verbosity=2)
