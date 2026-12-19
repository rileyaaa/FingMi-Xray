"""Loopback wrapper guards, actual normal controller remains fake-tested separately."""
from pathlib import Path
import runpy
import time
import unittest
from unittest.mock import patch
C=runpy.run_path(str(Path(__file__).with_name("v02-filter-guest.py")))

class Bounds(unittest.TestCase):
    def test_not_attested_or_other_env_no_device_call(self):
        blocked=lambda *_:self.fail("unexpected device or report")
        cases=[(("V02_FILTER","armeabi-v7a",30,"1",True,True),900,[("lo")]),
               (("V02_FILTER","arm64-v8a",29,"1",True,True),900,["lo"]),
               (("V02_FILTER","arm64-v8a",30,"1",True,True),900,["lo","wlan0"]),
               (("V02_FILTER","arm64-v8a",30,"1",True,True),740,["lo"]),
               (("V02_FILTER","arm64-v8a",30,"1",False,True),900,["lo"])]
        for case,window,ifs in cases:
            with patch.object(C["socket"],"if_nameindex",return_value=list(enumerate(ifs))),self.assertRaisesRegex(ValueError,"NOT_RUN"):
                C["run"]({"shell":blocked},{},{},case,blocked,deadline=time.monotonic()+window)
    def test_restore_exact_owned_reverse_on_both_exit_and_failure(self):
        class Adb:
            def __init__(self):self.route=None
            def __call__(self,*a,**_):
                if a==("reverse","--list"):return "UsbFfs "+self.route+" "+self.route+"\n" if self.route else ""
                if a[:2]==("reverse","--no-rebind"):
                    assert not self.route and a[2]==a[3];self.route=a[2];return ""
                assert a==("reverse","--remove",self.route);self.route=None
        for failed in (True,False):
            a=Adb()
            def run():
                self.assertEqual(a.route,"tcp:25867")
                if failed:raise ValueError("V02_LOCAL_NORMAL_REFUSED")
                return True
            if failed:
                with self.assertRaisesRegex(ValueError,"NORMAL_REFUSED"):C["use_reverse"]({"adb":a},25867,run)
            else:self.assertTrue(C["use_reverse"]({"adb":a},25867,run))
            self.assertIsNone(a.route)
    def test_lost_bind_ack_removes_only_the_owned_matching_pair(self):
        route=[None]
        operations=[]
        def adb(*a,**_):
            operations.append(a)
            if a==("reverse","--list"):
                return "UsbFfs "+route[0]+" "+route[0]+"\n" if route[0] else ""
            if a[:2]==("reverse","--no-rebind"):
                route[0]="tcp:25867"
                raise TimeoutError("planned lost acknowledgement")
            self.assertEqual(a,("reverse","--remove","tcp:25867"))
            route[0]=None
        with self.assertRaisesRegex(TimeoutError,"acknowledgement"):
            C["use_reverse"]({"adb":adb},25867,lambda:self.fail("ambiguous lane"))
        self.assertIsNone(route[0])
        self.assertEqual(operations.count(("reverse","--remove","tcp:25867")),1)
    def test_preexisting_mapping_never_changes(self):
        calls=[]
        def adb(*a,**_):
            calls.append(a)
            return "UsbFfs tcp:39001 tcp:39001\n"
        with self.assertRaisesRegex(ValueError,"PREEXISTING"):
            C["use_reverse"]({"adb":adb},25867,lambda:self.fail("in private route"))
        self.assertEqual(calls,[("reverse","--list")])


class ExactConfigContract(unittest.TestCase):
    def scenario(self,bad):
        from types import SimpleNamespace as N
        from xml.etree import ElementTree as E
        pkg=C["PKG"];home=("a123426",pkg,pkg+".HomeActivity")
        sett=("b52718",pkg,pkg+".SettingActivity"); dialog=("a487120",pkg,pkg+".SettingActivity")
        target="http://127.0.0.1:25867/tv593-category.json";events=[]
        class Editor:
            where=home
            entry=""
            append=True
            def key(self,owner,key):
                assert owner==home and key=="DPAD_CENTER";self.where=sett
            def screen(self,cls):
                assert self.where[2].split(".")[-1]==cls;return self.where
            def node(self,key):
                d={"package":pkg,"enabled":"true","resource-id":pkg+":id/"+key,
                   "bounds":"[33,40][460,100]","clickable":"true","focused":"true","text":self.entry}
                if key=="text":d["class"]="android.widget.EditText"
                return E.Element("node",d)
            def click(self,f,cls=None,anchor=None):
                if self.where==sett:assert f(self.node("vod"));self.where=dialog;return
                assert self.where==dialog and self.entry==target and f(self.node("positive"))
                self.where=sett;events.append("submit")
            def back(self,owner):
                assert self.where==owner==sett;self.where=home
            def snapshot(self,*_):
                return N(owner=self.where,nodes=[self.node("text"),self.node("positive")])
            def wait(self,predicate,reason,seconds):
                for _ in range(2):
                    r=predicate()
                    if r:return r
                raise ValueError(reason)
            def sh(self,*p,**_):
                assert self.where==dialog and p[:2]==("input","text");events.append(p[-1])
                for letter in p[-1]:
                    self.entry+=letter
                    if self.append and self.entry.lower()=="h" and not bad:
                        self.append=False;self.entry+="ttp://"
                    elif len(self.entry)>1:self.append=False
        e=Editor();w=N(bootstrap_seen=lambda k:k=="config" and "submit" in events)
        with patch.dict(C["C"],focus_home_setting=lambda *_:home):
            if bad:
                with self.assertRaisesRegex(ValueError,"V02_LOCAL_CONFIG_PREFIX"):
                    C["config"](e,w,target,{})
                self.assertEqual(events,["h"])
            else:
                C["config"](e,w,target,{})
                self.assertEqual(events,["h","127.0.0.1:25867/tv593-category.json","submit"])
                self.assertEqual(e.where,home)
    def test_stock_config_autocompletes_h_and_validates_prefix_before_suffix(self):
        for bad in (False,True):
            with self.subTest(disable_stock_prefix=bad):self.scenario(bad)

if __name__=="__main__":unittest.main(verbosity=2)
