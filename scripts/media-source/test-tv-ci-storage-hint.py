"""Source field evidence, tied to the same normal editor and never exposing text."""
from pathlib import Path
import runpy
from types import SimpleNamespace as N
import unittest
import xml.etree.ElementTree as ET

D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"tv-ci-source-storage.py"))
P=runpy.run_path(str(D/"tv-ci-media.py"))
PKG=S["PKG"]
ROW=("e11",PKG,".ui.activity.SettingActivity")


def req(x,why):
    if not x:raise ValueError(why)


class Editor:
    def __init__(self,snapshots,flags):
        self.snapshots=iter(snapshots);self.flags=iter(flags);self.calls=0;self.keys=[]
        tv={"shell":None,"require":req,"wait":self.wait,"storage_empty_editor":self.probe}
        self.driver=S["Driver"](tv,1000)
        self.driver.screen=lambda cls:ROW
        self.driver.click=lambda sel,**kwargs:self.keys.append(kwargs.get("step"))
        self.driver.owns=lambda *_:ROW
        self.driver.snapshot=self.snapshot
    def probe(self,mode,*,timeout):
        assert mode=="STORAGE_EMPTY_EDITOR" and timeout==5
        self.calls+=1
        return next(self.flags,False)
    def snapshot(self,*_):
        source=next(self.snapshots,None)
        if source is None:return None
        if isinstance(source,tuple):owner,source=source
        else:owner=ROW
        field=ET.Element("node",{"resource-id":PKG+":id/text","class":"android.widget.EditText","text":source})
        return N(nodes=[field],owner=owner)
    def wait(self,f,code,t):
        for _ in range(4):
            value=f()
            if value:return value
        raise ValueError(code)
    def run(self):
        return self.driver.editor_value()


class Proof(unittest.TestCase):
    def test_two_witnesses_in_helper_bracketed_by_two_same_editor_ui_reads(self):
        for label in ("","Please enter the config…","請輸入配置…","请输入配置…"):
            e=Editor([label,label],[True])
            self.assertEqual(e.run(),("",))
            self.assertEqual(e.calls,1)
            self.assertEqual(e.keys,["CFG_OPEN","CFG_CLOSE"])
    def test_early_no_match_cannot_win_wait_as_a_truthy_tuple(self):
        e=Editor(["Please enter the config…","Please enter the config…",""],[False,True])
        self.assertEqual(e.run(),("",));self.assertEqual(e.calls,2)
    def test_typed_identical_hint_or_unverifiable_empty_never_counts(self):
        for label in ("","Please enter the config…","請輸入配置…"):
            e=Editor([label]*4,[False]*4)
            with self.assertRaisesRegex(ValueError,"STORAGE_EDITOR_STATE_UNWITNESSED"):e.run()
            self.assertEqual(e.keys,["CFG_OPEN"])
    def test_actual_unknown_nonempty_not_exported_and_exact_owned_source_confirmed(self):
        for s,result in (("some unknown local source",("OTHER_SOURCE",)),(S["SOURCE_URL"],(S["SOURCE_URL"],))):
            e=Editor([s,s],[])
            self.assertEqual(e.run(),result)
            self.assertEqual(e.calls,0)
    def test_owner_or_value_changes_after_hint_dont_mint_blank_receipt(self):
        for changed in ((("new",PKG,".ui.activity.SettingActivity"),""),
                        S["SOURCE_URL"],"not the expected local file"):
            e=Editor(["",changed,None,None,None],[True])
            with self.assertRaisesRegex(ValueError,"STORAGE_EDITOR_STATE_UNWITNESSED"):e.run()
            self.assertEqual(e.keys,["CFG_OPEN"])
    def test_fixed_packet_only(self):
        packet="\n".join(("INSTRUMENTATION_STATUS: probe=STORAGE_EMPTY_CONFIG_EDITOR", "INSTRUMENTATION_STATUS_CODE: 1",
                          "INSTRUMENTATION_RESULT: signal=WITNESSED", "INSTRUMENTATION_CODE: -1"))
        decode=lambda raw:P["parse_control_output"]("STORAGE_EMPTY_EDITOR",N(stdout=raw,returncode=0))
        self.assertTrue(decode(packet))
        self.assertFalse(decode(packet.replace("WITNESSED","NO_MATCH")))
        self.assertFalse(decode(packet+packet))
        self.assertFalse(decode(packet.replace("STORAGE_EMPTY_CONFIG_EDITOR","Please enter the config…")))


if __name__=="__main__":unittest.main(verbosity=2)
