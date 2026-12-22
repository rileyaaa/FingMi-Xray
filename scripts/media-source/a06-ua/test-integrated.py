"""Exact batch and tiny receipt on synthetic UI/device only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest import TestCase,main
from contextlib import redirect_stdout
from runpy import run_path
from io import StringIO
import time

D=Path(__file__).resolve().parent;B=D.parent
TV=run_path(str(B/"tv-emulator-test.py"))
C=TV["CI"];UA=run_path(str(D/"acceptance.py"))
FAKE=run_path(str(D/"test-ua-stock-android-adapter.py"))
WHO={"run":"1373345","attempt":"1","source":"f"*40,"job":"android-test"}
ABI="arm64-v8a";PIN=FAKE["PIN"];PKG=TV["PKG"];CASE=UA["CASE"]
class Tests(TestCase):
    def variant(self,flavor,budget):
        with TemporaryDirectory(prefix="a06-v94-stock-proof-") as temp:
            root=Path(temp); record=C["Receipt"](root/"owned",WHO)
            record.start(regression=True,a06_ua=True)
            for step in C["PHASES"][1:]:record.advance(step)
            calls=[]; invoked=[]
            device=FAKE["Device"](root, "wrong-apk" if flavor=="wrong" else "good")
            if flavor=="cold":device.fake.mode="cold-lost"
            def wrapper(*args,**kwargs):
                invoked.append(True)
                device.serial=kwargs["shell_id"]
                A=UA["A"]; previous=A["Adapter"].wait
                def short(s,f,code,duration):
                    for _ in range(3):
                        if (v:=f()):return v
                    raise ValueError(code)
                A["Adapter"].wait=short
                try:
                    return A["attach"](device.sh,{},{ "rid":lambda n,k:n==k},
                                       {"settings_reader":device.settings_factory},args[4],args[5],
                                       **kwargs,interfaces=lambda:[(1,"lo")])
                finally:A["Adapter"].wait=previous
            def locator(path):
                p=Path(path)
                if p==D/"acceptance.py":return {"plan":lambda *a,**kw:UA["plan"](*a,**kw,attach=wrapper)}
                if p==B/"a06-settings/settings-persistence.py" or p==B/"tv-ci-source-storage.py":return {}
                raise AssertionError("unrelated legacy or network test")
            def fake_adb(*p,**_):
                calls.append(p)
                if p==("uninstall",PKG):return "Success"
                if p[:2] in (("logcat","-b"),("logcat","-d")):return ""
                raise AssertionError(p)
            def fake_sh(*p,**_):
                calls.append(p)
                if p==("dumpsys","activity","lastanr"):return "synthetic no ANR"
                if p==("pm","clear",PKG):return "Success"
                raise AssertionError(p)
            def launch():calls.append(("HOME",));return "5714"
            def install(which,apk,pin):
                assert (which,apk.name,pin)==(ABI,"signed.apk",PIN)
                calls.append(("TEST_PACKAGE_VERIFIED",))
            with patch.dict(TV["batch"].__globals__,REPORT=record,adb=fake_adb,shell=fake_sh,start=launch,package_info=install),                  patch.object(TV["runpy"],"run_path",locator),redirect_stdout(StringIO()):
                failures=TV["batch"](ABI,root/"signed.apk",root,PIN,regression=(None,time.monotonic()+budget))
            self.assertEqual(calls[-1],("uninstall",PKG))
            final="success" if flavor=="ready" else "failure"
            record.finish()
            p=root/"exported"; receipt=record.export(p,final)
            self.assertEqual([i.name for i in p.iterdir()],["receipt.json"])
            self.assertLessEqual((p/"receipt.json").stat().st_size,8192)
            self.assertEqual(receipt["v"],94)
            self.assertEqual(C["case_order"](43),("A06_PREFS",))
            row=receipt["tests"][ABI]
            if flavor=="ready":
                self.assertEqual(failures,[]); self.assertEqual(row["cases"],{CASE:"VERIFIED"})
                self.assertEqual(row["proof"][CASE],list(C["A06_UA_STEPS"][CASE]));self.assertTrue(C["complete"](receipt))
                self.assertEqual(len(invoked),1);self.assertTrue(device.ended);self.assertFalse(device.xml)
            else:
                self.assertEqual(failures,[CASE]);self.assertFalse(C["complete"](receipt))
                if flavor=="short":
                    self.assertEqual(row["cases"],{CASE:"NOT_RUN"})
                    self.assertEqual((row["proof"],invoked,device.user_input),({},[],0))
                    self.assertNotIn(("pm","clear",PKG),calls)
                elif flavor=="wrong":
                    self.assertEqual(row["cases"],{CASE:"ASSERTION_NOT_MET"})
                    self.assertEqual((row["proof"],device.user_input),({},0))
                else:
                    self.assertEqual(row["cases"],{CASE:"ASSERTION_NOT_MET"})
                    self.assertEqual(row["proof"][CASE],list(C["A06_UA_STEPS"][CASE][:2]))
    def test_exact_stock_ready_wrong_digest_short_and_partial(self):
        for mode,b in (("ready",725.),("wrong",725.),("short",680.),("cold",725.)):
            with self.subTest(mode):self.variant(mode,b)

    def test_current_scope_resolves_to_new_case_not_legacy(self):
        with TemporaryDirectory(prefix="a06-v94-marker-") as tmp:
            p=Path(tmp);(p/".ac").mkdir()
            (p/".ac/fingmi593-tv-test").write_bytes(b"mode=full\nscope=tv-settings-prefs\nrun=20261222t030000z-01\n")
            with patch.dict(TV["regression_version"].__globals__,__file__=str(p/"scripts/media-source/tv-emulator-test.py")):
                self.assertEqual(TV["regression_version"]("full"),C["A06_INCOGNITO_VERSION"])
                self.assertTrue(TV["LANES"]["tv_stock_only_pack"](p))
                self.assertFalse(TV["LANES"]["tv_stock_with_helper_pack"](p))
            self.assertEqual(C["case_order"](94),(CASE,))
            self.assertEqual(C["case_order"](95),("A06_UA_OUTBOUND_VIEW",))
            self.assertEqual(C["case_order"](96),("A06_INCOGNITO_HISTORY",))

    def test_v95_exact_outbound_dispatch_cannot_earn_v94_or_partial_success(self):
        new="A06_UA_OUTBOUND_VIEW"
        phases=C["A06_UA_OUTBOUND_STEPS"][new]
        for mode in ("good","short","partial","wrong-proof"):
            with self.subTest(mode),TemporaryDirectory(prefix="a06-current-outbound-") as d:
                root=Path(d);record=C["Receipt"](root/"owned",WHO)
                record.start(regression=True,a06_ua_outbound=True)
                for key in C["PHASES"][1:]:record.advance(key)
                keys=[]; invoked=[]
                def shell(*args,**_):
                    keys.append(args)
                    if args==("dumpsys","activity","lastanr"):return "synthetic no ANR"
                    if args==("pm","clear",PKG):return "Success"
                    raise AssertionError(args)
                def adb(*args,**_):
                    keys.append(args)
                    if args==("uninstall",PKG):return "Success"
                    if args[:2] in (("logcat","-b"),("logcat","-d")):return ""
                    raise AssertionError(args)
                def install(which,apk,pin):
                    self.assertEqual((which,apk.name,pin),(ABI,"signed.apk",PIN))
                def stock(ci,runner,settings_reader,storage,current,**kw):
                    self.assertIs(ci,C);self.assertIs(current,record)
                    self.assertEqual((kw["abi"],kw["apk_sha"],kw["version"],kw["media"]),
                                     (ABI,PIN,95,b"sealed fixture test-only sentinel"))
                    self.assertGreater(kw["deadline"]-time.monotonic(),700.)
                    invoked.append("normal")
                    for label in (phases if mode=="good" else phases[:2]):
                        current.local_phase(ABI,new,label)
                        kw["observer"](label)
                    if mode=="partial":raise ValueError("A06_UA_WIRE_PAIR_OR_HEADER")
                    if mode=="wrong-proof":return False
                    return True
                def source(path):
                    f=Path(path)
                    if f==B/"a06-ua-outbound/bridge-stock-only.py":return {"registered":stock}
                    if f==B/"n04-sustained/long-play.py":return {"sealed":lambda:b"sealed fixture test-only sentinel"}
                    if f in (B/"tv-ci-source-storage.py",B/"a06-settings/settings-persistence.py"):return {}
                    raise AssertionError("unrelated old or external tester: "+f.name)
                budget=714. if mode=="short" else 780.
                with patch.dict(TV["batch"].__globals__,REPORT=record,adb=adb,shell=shell,start=lambda:"5714",package_info=install), \
                     patch.object(TV["runpy"],"run_path",source),redirect_stdout(StringIO()):
                    out=TV["batch"](ABI,root/"signed.apk",root,PIN,regression=(None,time.monotonic()+budget))
                self.assertEqual(keys[-1],("uninstall",PKG))
                record.finish(); folder=root/"export"
                r=record.export(folder,"success" if mode=="good" else "failure")
                self.assertEqual([f.name for f in folder.iterdir()],["receipt.json"])
                self.assertLessEqual((folder/"receipt.json").stat().st_size,8192)
                self.assertEqual(C["case_order"](r["v"]),(new,))
                self.assertEqual(C["case_order"](94),("A06_USER_AGENT",))
                v=r["tests"][ABI]
                if mode=="good":
                    self.assertTrue(C["complete"](r));self.assertEqual((out,v["proof"]),([],{new:list(phases)}))
                elif mode=="short":
                    self.assertEqual((v["cases"],v["proof"],invoked),({new:"NOT_RUN"},{},[]))
                else:
                    self.assertEqual((out,v["proof"]),([new],{new:list(phases[:2])}))
                    self.assertFalse(C["complete"](r))

if __name__=="__main__":
    outcome=main(verbosity=2,exit=False).result
    if not outcome.wasSuccessful():raise SystemExit(1)
    print("A06_UA_V94_EXACT_STOCK_DISPATCH 4/4 ; unmodified legacy v43 schema and distinct active v95 selection")
