"""Offline single-lane A04 admission, case ordering, package cleanup and small output."""
from contextlib import contextmanager,redirect_stdout
from io import StringIO
import ast
from pathlib import Path
import re
import runpy
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
SRC=HERE.parent
CI=runpy.run_path(str(SRC/"tv-ci-receipt.py"))
LANES=runpy.run_path(str(SRC/"tv-ci-lane.py"))
B=runpy.run_path(str(HERE/"home-history-acceptance.py"))
APP=B["PKG"];ABI=B["ABI"];CASE=B["CASE"];STEPS=B["PHASES"]
SHA="f"*64
ID=dict(run="123456789",attempt="1",job="android-test",source="a"*40)
ISO="20261220t071523z-01"
LANE="tv-home-history-view"

def local_function(name,space):
    program=ast.parse((SRC/"tv-emulator-test.py").read_text())
    node=next(x for x in program.body if isinstance(x,ast.FunctionDef) and x.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),"<exact-function>","exec"),space)
    return space[name]

def ready(parent,**mode):
    r=CI["Receipt"](parent,ID)
    r.start(regression=True,**(mode or {"home_history_view":True}))
    for phase in CI["PHASES"][1:]:r.advance(phase)
    return r

class Fixtures:
    def __init__(self,r,*,fault=None):
        self.r=r;self.actions=[];self.fault=fault
        self.app=False
        self.source=SRC
        self.apk=SRC/"arm64-v8a.apk"
        self.runtime={"Stop":RuntimeError,"shell":self.shell,"adb":self.adb,"package_info":self.install}
        self.media={"PACKAGE":"org.fingmi593.wholeproof","helper":self.helper}
        self.local={"fresh":self.fresh,"same_install":self.same,"clean_handoff":self.clean,"line_gateway":self.gateway}
    def shell(self,*args,timeout):
        self.actions.append(("shell",*args))
        assert args==("pm","list","packages",APP)
        return "package:"+APP if self.app else ""
    def adb(self,*args,timeout):
        self.actions.append(("adb",*args))
        assert args==("uninstall",APP)
        if self.fault=="uninstall":return "Failure"
        self.app=False
        return "Success"
    def install(self,abi,apk,sha):
        self.actions.append(("INSTALL",abi,sha))
        assert self.app is False and (abi,apk,sha)==(ABI,self.apk,SHA)
        self.app=True
    def same(self,sh,sha):
        self.actions.append(("SAME",sha))
        return self.app and self.fault!="other-app" and sha==SHA and sh is self.runtime["shell"]
    def fresh(self,run,sha,at,store,clock,sleep):
        self.actions.append(("FRESH",sha))
        return self.app and sha==SHA and self.fault!="cold"
    def clean(self,run,pkg,at,clock):
        self.actions.append(("CLEAN",pkg))
        return self.fault!="dirty"
    @contextmanager
    def helper(self,run,path,who):
        assert who==self.r.who and self.app
        self.actions.append(("HELPER",))
        try:yield lambda *a,**kw:None
        finally:self.actions.append(("DROP_HELPER",))
    @contextmanager
    def gateway(self,run,pkg,path,cut,end,clock):
        assert cut()<end and str(path).endswith("media-helper.apk")
        self.actions.append(("GATEWAY",))
        yield run
    def scoped(self,run,mods,controls,emit,*,scope,deadline,nonce,fixture_root,clock):
        assert self.r.load()["tests"][ABI]["install"]=="VERIFIED"
        assert scope==(CASE,ABI,30,"1",SHA) and nonce.isascii() and len(nonce)==16 and fixture_root==SRC/"fixtures"
        self.actions.append(("ORDINARY",))
        steps=STEPS if self.fault!="partial" else STEPS[:2]
        if self.fault=="unordered":steps=(STEPS[1],)
        for phase in steps:emit(phase)
        return self.fault not in ("partial","unordered")
    def load(self,source,name):
        assert source==SRC
        if name=="tv-ci-local-sources.py":return self.local
        if name=="a04-home/home-history-scope.py":return {"run":self.scoped}
        return {}
    def go(self,deadline=910.):
        with redirect_stdout(StringIO()), patch.object(B["socket"],"if_nameindex",return_value=[(1,"lo")]), \
             patch.dict(B["batch"].__globals__,{"read":self.load}):
            return B["batch"](CI,self.media,self.runtime,self.r,self.apk,ABI,SHA,SRC,deadline,clock=lambda:10.)

class Hosted(unittest.TestCase):
    def test_exact_marker_one_version_and_other_mode_isolation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);file=p/".ac"/"fingmi593-tv-test";file.parent.mkdir()
            ns={"Path":Path,"__file__":str(p/"scripts/media-source/tv-emulator-test.py"),"CI":CI,"LANES":LANES}
            local_function("tv_regression_mode",ns)
            select=local_function("regression_version",ns)
            def mark(scope,mode="full"):file.write_text(f"mode={mode}\nscope={scope}\nrun={ISO}\n")
            mark(LANE)
            self.assertEqual(select("full"),58);self.assertTrue(LANES["tv_stock_with_helper_pack"](p))
            self.assertFalse(LANES["tv_stock_only_pack"](p))
            self.assertFalse(LANES["tv_live_replay_edges"](p))
            self.assertFalse(LANES["tv_live_guide_lifetime"](p))
            for scope,v in (("tv-live-replay-edges",56),("tv-live-guide-lifetime",55),
                            ("tv-external-returns",CI["P10_RETURNS_VERSION"])):
                mark(scope)
                self.assertFalse(LANES["tv_home_history_view"](p))
                self.assertEqual(select("full"),v)
            mark(LANE,"synthetic-media")
            self.assertFalse(LANES["tv_home_history_view"](p))
    def test_only_same_sha_install_and_complete_typed_receipt(self):
        with tempfile.TemporaryDirectory() as t:
            f=Fixtures(ready(Path(t)/"r"))
            self.assertEqual(f.go(),[])
            self.assertFalse(f.app)
            self.assertEqual([x[0] for x in f.actions].count("ORDINARY"),1)
            self.assertIn(("DROP_HELPER",),f.actions)
            f.r.finish();body=f.r.load()
            self.assertEqual(body["tests"],{ABI:{"install":"VERIFIED","apk_sha256":SHA,
                    "cases":{CASE:"VERIFIED"},"proof":{CASE:list(STEPS)}}})
            self.assertEqual(body["final"],"VERIFIED_TV_ARM64_HOME_HISTORY_VIEW")
            self.assertLess((f.r.folder/"receipt.json").stat().st_size,8192)
    def test_first_fail_never_mints_pass_or_extra_input(self):
        for fault,proof in (("cold",None),("dirty",None),("partial",list(STEPS[:2])),("unordered",None)):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as t:
                f=Fixtures(ready(Path(t)/"r"),fault=fault)
                self.assertEqual(f.go(),[CASE])
                self.assertFalse(f.app)
                if fault in ("cold","dirty"):self.assertNotIn(("ORDINARY",),f.actions)
                f.r.finish("INCOMPLETE_BATCH");body=f.r.load()
                self.assertEqual(body["final"],"INCOMPLETE")
                self.assertEqual(body["tests"][ABI]["proof"].get(CASE),proof)
    def test_pending_budget_has_no_case_or_any_package_install(self):
        with tempfile.TemporaryDirectory() as t:
            f=Fixtures(ready(Path(t)/"r"))
            self.assertEqual(f.go(550.),[CASE])
            self.assertNotIn(("INSTALL",ABI,SHA),f.actions)
            self.assertEqual(f.r.load()["tests"][ABI]["install"],"NOT_RUN")
            f.r.finish("INCOMPLETE_BATCH")
            self.assertEqual(f.r.load()["tests"][ABI]["cases"],{})
    def test_unowned_or_failed_cleanups_refuse_and_export_cannot_look_successful(self):
        for fault,why in (("uninstall","A04_BATCH_UNINSTALL_REFUSED"),("other-app","A04_BATCH_UNINSTALL_OWNER")):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as t:
                p=Path(t)
                f=Fixtures(ready(p/"r"),fault=fault)
                with self.assertRaisesRegex(ValueError,"^"+why+"$"):f.go()
                if fault=="other-app":self.assertNotIn(("adb","uninstall",APP),f.actions)
                f.r.finish()
                result=f.r.export(p/"export","failure")
                self.assertIsNotNone(result)
                self.assertEqual(CI["decode"]((p/"export"/"receipt.json").read_bytes(),ID)["final"],"INCOMPLETE")
if __name__=="__main__":unittest.main(verbosity=2)
