"""Android 11 exposes EditText hint separately; real source is never inferred."""
from pathlib import Path
import runpy
from types import SimpleNamespace as N
import unittest
import xml.etree.ElementTree as ET

D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"tv-ci-source-storage.py"))
P=runpy.run_path(str(D/"tv-ci-media.py"))
PKG=S["PKG"];ROW=(PKG,)


def req(x,why):
    if not x:raise ValueError(why)


class Proof(unittest.TestCase):
    def test_api_r_visibility_flag_is_required_for_real_empty_meaning(self):
        for label in ("","Please enter the config…","請輸入配置…","请输入配置…"):
            for flag in (True,False):
                calls=[]
                def hint(mode,*,timeout):
                    self.assertEqual(mode,"STORAGE_EMPTY_EDITOR")
                    calls.append(flag)
                    return flag
                tv={"shell":None,"require":req,"wait":lambda f,code,t:f(),
                    "storage_empty_editor":hint}
                d=S["Driver"](tv,1000)
                d.screen=lambda cls:ROW
                d.click=lambda *args,**kwargs:None
                d.owns=lambda *_:ROW
                elem=ET.Element("node",{"resource-id":PKG+":id/text","class":"android.widget.EditText","text":label})
                d.snapshot=lambda *a:N(nodes=[elem],owner=ROW)
                self.assertEqual(d.editor_value(),("",) if flag else ("EMPTY_UNWITNESSED",))
                self.assertEqual(calls,[flag,flag])

    def test_actual_unrecognized_source_is_not_exported_and_not_empty(self):
        d=S["Driver"]({"shell":None,"require":req,"wait":lambda f,c,t:f(),
                        "storage_empty_editor":lambda *a,**k:self.fail("unexpected blank check")},1000)
        d.screen=lambda cls:ROW
        d.click=lambda *a,**k:None
        for label,result in (
            ("some unknown local source",("OTHER_SOURCE",)),
            (S["SOURCE_URL"],(S["SOURCE_URL"],))):
            field=ET.Element("node",{"resource-id":PKG+":id/text","class":"android.widget.EditText","text":label})
            d.snapshot=lambda *a:N(nodes=[field],owner=ROW)
            self.assertEqual(d.editor_value(),result)

    def test_fixed_packet_only_and_app_ownership_checked_after_hint_read(self):
        packet=("INSTRUMENTATION_STATUS: probe=STORAGE_EMPTY_CONFIG_EDITOR\n"
                "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1")
        decode=lambda raw:P["parse_control_output"]("STORAGE_EMPTY_EDITOR",N(stdout=raw,returncode=0))
        self.assertTrue(decode(packet))
        self.assertFalse(decode(packet.replace("WITNESSED","NO_MATCH")))
        self.assertFalse(decode(packet+packet))
        self.assertFalse(decode(packet.replace("STORAGE_EMPTY_CONFIG_EDITOR","Please enter the config…")))
        d=S["Driver"]({"shell":None,"require":req,"wait":lambda f,c,t:f(),
            "storage_empty_editor":lambda *a,**k:True},1000)
        d.screen=lambda cls:ROW
        d.click=lambda *a,**k:None
        d.owns=lambda *_:("another-window",)
        field=ET.Element("node",{"resource-id":PKG+":id/text","class":"android.widget.EditText","text":""})
        d.snapshot=lambda *a:N(nodes=[field],owner=ROW)
        self.assertIsNone(d.editor_value())

if __name__=="__main__":unittest.main(verbosity=2)
