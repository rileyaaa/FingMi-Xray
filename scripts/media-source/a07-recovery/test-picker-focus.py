from xml.etree import ElementTree as ET
from pathlib import Path
import runpy
import unittest
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[2]
OLD=runpy.run_path(str(BASE.parent/"tv-ci-source-storage.py"))
NEW=runpy.run_path(str(BASE/"file-row-focus.py"))
P=OLD["PKG"];V=("ab",P,".ui.activity.FileActivity");N=NEW["NAMES"];T=NEW["TARGET"]

class Guest(OLD["Driver"]):
    def __init__(self,where=0,bad=""):
        self.bad=bad;self.where=where;self.keys=[];self.samples=0
    def req(self,ok,code):
        if not ok:raise ValueError(code)
    def owns(self,*_):
        return ("alt",P,V[2]) if self.bad=="foreign" else V
    def wait(self,pred,code,_):
        for _ in range(9):
            x=pred()
            if x:return x
        raise ValueError(code)
    def snapshot(self,*_,**__):
        self.samples+=1
        owner=self.owns()
        if self.bad=="replaced" and self.samples>2:owner=("new",P,V[2])
        rows=[]
        for j,label in enumerate(N):
            if j==1 and self.bad=="duplicate":label=N[0]
            if j==1 and self.bad=="unexpected":label="another.m3u"
            top=5+j*74;bottom=top+58
            if j==1 and self.bad=="clipped":bottom=325
            rows.append(f'<node package="{P}" bounds="[10,{top}][580,{bottom}]" enabled="true" '
                f'focusable="true" clickable="true" focused="{str(j==self.where).lower()}">'
                f'<node package="{P}" resource-id="{P}:id/name" text="{label}" enabled="true" bounds="[80,{top+8}][540,{top+30}]"/></node>')
        raw=f'<hierarchy><node package="{P}" resource-id="{P}:id/recycler" enabled="true" bounds="[0,0][640,320]">'+"".join(rows)+"</node></hierarchy>"
        return OLD["Surface"](owner,OLD["clean_nodes"](raw,P))
    def key(self,owner,key):
        self.req(owner==self.owns(),"KEY_OWNER");self.keys.append(key)
        if key=="DPAD_DOWN" and self.bad!="stuck":self.where+=2 if self.bad=="skip" else 1
        if key=="DPAD_UP":self.where-=1
    def old(self):
        return self.click(lambda n:OLD["rid"](n,"name") and OLD["name"](n)==T,
                          cls="FileActivity",anchor=V,step="SOURCE_FILE")
    def new(self):
        return NEW["select"](self,OLD,V,"/storage/emulated/0/00-AtlasEmpty593-test/"+T)

class Cases(unittest.TestCase):
    def test_exact_product_shape_order_and_focus_sources(self):
        root=ET.parse(ROOT/"app/src/leanback/res/layout/adapter_file.xml").getroot(); ns="{http://schemas.android.com/apk/res/android}"
        self.assertEqual(root.tag,"FrameLayout")
        self.assertEqual(root.get(ns+"focusable"),"true")
        self.assertIsNone(root.get(ns+"text"));self.assertIsNone(root.get(ns+"id"))
        self.assertEqual(sum(x.get(ns+"id")=="@+id/name" for x in root.iter()),1)
        self.assertIn("holder.binding.name.setText(file.getName());",(ROOT/"app/src/leanback/java/com/fongmi/android/tv/ui/adapter/FileAdapter.java").read_text())
        self.assertIn("return o1.getName().compareToIgnoreCase(o2.getName());",(ROOT/"catvod/src/main/java/com/github/catvod/utils/Path.java").read_text())
    def test_exact_old_method_rejects_real_intermediate_label(self):
        f=Guest()
        with self.assertRaisesRegex(ValueError,"STORAGE_SOURCE_FILE_FOCUS_NO_PROGRESSION"):f.old()
        self.assertEqual((f.where,f.keys),(1,["DPAD_DOWN"]))
    def test_new_only_owned_adjacent_keys(self):
        f=Guest();f.new()
        self.assertEqual((f.where,f.keys),(2,["DPAD_DOWN","DPAD_DOWN","DPAD_CENTER"]))
    def test_ready_target_exactly_one_press_or_up(self):
        for at,keys in ((2,["DPAD_CENTER"]),(3,["DPAD_UP","DPAD_CENTER"])):
            f=Guest(at);f.new();self.assertEqual(f.keys,keys)
    def test_wrong_or_unchanged_adjacent_and_changed_root_not_activated(self):
        for mode in ("stuck","skip","replaced"):
            f=Guest(bad=mode)
            with self.subTest(mode=mode),self.assertRaises(ValueError):f.new()
            self.assertNotIn("DPAD_CENTER",f.keys);self.assertLessEqual(len(f.keys),1)
    def test_ambiguity_and_foreign_list_never_send_keys(self):
        for mode in ("duplicate","unexpected","foreign","clipped"):
            f=Guest(bad=mode)
            with self.subTest(mode=mode),self.assertRaises(ValueError):f.new()
            self.assertFalse(f.keys)
if __name__=="__main__":unittest.main(verbosity=2)
