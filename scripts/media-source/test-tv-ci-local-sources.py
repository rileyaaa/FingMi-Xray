"""L04 scoped wiring: true receipt/files/identity, no real ADB or signing."""
import ast
from hashlib import sha256
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
C=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
L=runpy.run_path(str(HERE/"tv-ci-local-sources.py"))
S=runpy.run_path(str(HERE/"tv-ci-local-sources-stage.py"))
M=runpy.run_path(str(HERE/"tv-ci-lane.py"))
ABI,PKG=L["ABI"],L["PKG"]
WHO={"run":"7","attempt":"1","source":"8"*40,"job":"android-test"}
PIN="c"*64
HELPER="org.fingmi593.wholeproof"
HOME=PKG+"/.ui.activity.HomeActivity"
STOCK="/data/app/~~qa/app-123/base.apk"
STAMP=b"20261218t210000z-01"
MARK=b"mode=full\nscope=tv-local-sources\nrun="+STAMP+b"\n"


class Stop(Exception):
    pass


class Device:
    def __init__(self, fault=""):
        self.fault=fault
        self.at=10.
        self.trace=[]
        self.pid=None
        self.in_app=False
        self.has_app=False
        self.mapping=False
        self.helper=False

    def clock(self): return self.at
    def sleep(self,secs): self.at+=secs

    def package_info(self,abi,apk,pin):
        self.trace.append(("install",abi))
        assert abi==ABI and apk.name=="arm64-v8a.apk" and pin==PIN
        self.has_app=True

    def shell(self,*a,timeout,check=True):
        self.trace.append(a)
        self.at+=.025
        out=None
        if a[:3]==("pm","list","packages"):
            assert a[3] in (PKG,HELPER)
            out="package:"+a[3] if (self.helper if a[3]==HELPER else self.has_app) else ""
        elif a==("pm","path",PKG):
            out="package:"+STOCK
        elif a==("sha256sum",STOCK):
            out=("f"*64 if self.fault=="different_apk" else PIN)+"  "+STOCK
        elif a==("pidof",PKG):
            out=self.pid or ""
        elif a==("pm","clear",PKG):
            assert self.has_app
            self.pid=None if self.fault=="stale_pid" else self.pid
            self.in_app=False
            out="Success"
        elif a[:2]==("am","start"):
            assert a[-1]==HOME and self.has_app and not self.in_app
            if self.fault!="stale_pid" or self.pid is None:
                self.pid=str(100+self.trace.count(a))
            self.in_app=True
            out="Status: ok"
        elif a==("dumpsys","window"):
            out=f" mCurrentFocus=Window{{abc u0 {HOME}}}" if self.in_app else ""
        if out is None: raise AssertionError(a)
        return out if check else SimpleNamespace(returncode=0,stdout=out)

    def adb(self,*a,timeout,check=True):
        self.trace.append(a)
        self.at+=.025
        if a==("reverse","--list"):
            return "emulator tcp:12345 tcp:12345" if self.mapping else ""
        if a==("uninstall",PKG):
            self.has_app=False
            return "Success"
        raise AssertionError(a)

    def line(self, runner,media,report,apk,record,stop,clock,*,isolated_lines=False):
        assert report.load()["v"]==(40 if isolated_lines else 38)
        self.trace.append(("remote-line" if isolated_lines else "line",self.pid))
        self.at+=.025
        if self.fault=="line_leak":
            self.mapping=True
            raise ValueError("LINE_REVERSE_NOT_REMOVED")
        if self.fault=="helper_leak":
            self.helper=True
            raise Stop("MEDIA_HELPER_UNINSTALL")
        if self.fault=="line_fail":
            record(C["LOCAL_SOURCES_STEPS"][L["CASES"][0]][0])
            raise Stop("LINE_CONTROL_NOT_ACTIVATED")
        if self.fault=="bad_order":
            record(C["LOCAL_SOURCES_STEPS"][L["CASES"][0]][1])
        if self.fault!="phase_free":
            for item in C["LOCAL_SOURCES_STEPS"][L["CASES"][0]]:
                record(item)
        return True

    def strm(self,runner,scratch,record,*,version,deadline,clock,sleep):
        self.trace.append(("strm",self.pid))
        self.at+=.025
        assert runner["REPORT"].load()["v"]==version==38
        if self.fault=="strm_late":
            self.at=deadline+.01
            return True
        for item in C["LOCAL_SOURCES_STEPS"][L["CASES"][1]]:
            record(item)
        return True

    def runner(self):
        return {"adb":self.adb,"shell":self.shell,"package_info":self.package_info,
                "Stop":Stop,"HOME":HOME}


def receipt(root, name="receipt", **kwargs):
    r=C["Receipt"](root/name, dict(WHO))
    r.start(regression=True,**(kwargs or {"local_sources":True}))
    for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
        r.advance(phase)
    return r


class Lane(unittest.TestCase):
    def exercise(self, fault="", budget=1010, *, single=False):
        d=Device(fault)
        with tempfile.TemporaryDirectory() as p:
            root=Path(p); r=receipt(root,**({"local_lines":True} if single else {}))
            candidate=L["drive"].__globals__
            get=candidate["load"]
            drive=L["drive"]
            def linked(*a,**k):
                return drive(*a,**k,clock=d.clock,sleep=d.sleep)
            with patch.object(L["socket"],"if_nameindex",return_value=[(1,"lo")]), patch.dict(
                    L["batch"].__globals__,{"drive":linked,"lines":d.line,
                    "load":lambda n:{"run":d.strm} if n=="tv-ci-local-strm.py" else get(n)}):
                try:
                    result=L["batch"](C,{"PACKAGE":HELPER},d.runner(),r,root/"arm64-v8a.apk",ABI,PIN,root,d.at+budget)
                except ValueError as e:
                    if fault!="different_apk":raise
                    result=str(e)
            r.finish()
            data=r.load()
            blob=r.export(root/"export","success" if C["complete"](data) else "failure")
            self.assertLess((root/"export"/"receipt.json").stat().st_size, 8192)
        return result,data,d,blob

    def test_same_install_fresh_pid_each_only_two_cases(self):
        result,data,d,_=self.exercise()
        self.assertEqual(result,[])
        self.assertEqual(data["final"],"VERIFIED_TV_ARM64_LOCAL_SOURCES")
        self.assertEqual(list(data["tests"]),[ABI])
        self.assertEqual(tuple(data["tests"][ABI]["cases"]), tuple(sorted(L["CASES"])))
        self.assertEqual(d.trace.count(("install",ABI)),1)
        self.assertEqual(d.trace.count(("pm","clear",PKG)),2)
        self.assertEqual(d.trace.count(("uninstall",PKG)),1)
        self.assertEqual([x for x in d.trace if x[0] in ("line","strm")],[("line","101"),("strm","102")])
        self.assertFalse(any("N04" in " ".join(t) or "P08" in " ".join(t) or "D09" in " ".join(t)
                             or "xray" in " ".join(t).lower() and not PKG in t for t in d.trace))

    def test_lines_assertion_clean_still_strm(self):
        fail, data,d,_=self.exercise("line_fail")
        self.assertEqual(fail,[L["CASES"][0]])
        row=data["tests"][ABI]
        self.assertEqual(row["cases"][L["CASES"][1]],"VERIFIED")
        self.assertEqual(len(row["proof"][L["CASES"][0]]),1)
        self.assertEqual(data["final"],"INCOMPLETE")

    def test_lines_foreign_or_leaked_resources_block_next_case(self):
        for fault in ("line_leak","helper_leak"):
            with self.subTest(fault=fault):
                fail,data,d,_=self.exercise(fault)
                self.assertEqual(tuple(fail),L["CASES"])
                self.assertEqual(data["tests"][ABI]["cases"][L["CASES"][1]],"NOT_RUN")
                self.assertFalse(any(a[0]=="strm" for a in d.trace))
                self.assertEqual(d.trace.count(("pm","clear",PKG)),1)
                self.assertTrue(d.helper or d.mapping)  # do not undo ambiguous ownership here

    def test_short_budget_reserves_strm_before_fresh_reset(self):
        result,data,d,_=self.exercise(budget=550)
        self.assertEqual(result,[L["CASES"][0]])
        self.assertEqual([x[0] for x in d.trace if x[0] in ("line","strm")],["strm"])
        self.assertEqual(d.trace.count(("pm","clear",PKG)),1)
        self.assertEqual(data["tests"][ABI]["cases"][L["CASES"][0]],"NOT_RUN")

    def test_no_phases_or_wrong_chronology_never_passes(self):
        for fault in ("phase_free","bad_order"):
            with self.subTest(fault=fault):
                result,data,_,_=self.exercise(fault)
                self.assertEqual(result,[L["CASES"][0]])
                self.assertEqual(data["final"],"INCOMPLETE")

    def test_late_success_is_not_verified(self):
        result,data,d,_=self.exercise("strm_late")
        self.assertEqual(result,[L["CASES"][1]])
        self.assertEqual(data["tests"][ABI]["cases"][L["CASES"][1]],"ASSERTION_NOT_MET")
        self.assertEqual(d.trace.count(("uninstall",PKG)),1)

    def test_different_installed_bytes_no_reset_or_uninstall(self):
        result,data,d,_=self.exercise("different_apk")
        self.assertEqual(result,"L04_STOCK_CLEANUP_IDENTITY")
        self.assertFalse(any(a[:2]==("pm","clear") or a[0] in ("line","strm","uninstall") for a in d.trace))
        self.assertTrue(d.has_app)
        self.assertEqual(data["final"],"INCOMPLETE")

    def test_gate_refuses_same_receipt_wrong_abi_or_attempt(self):
        d=Device()
        with tempfile.TemporaryDirectory() as p:
            r=receipt(Path(p))
            with patch.object(L["socket"],"if_nameindex",return_value=[(1,"lo")]):
                with self.assertRaisesRegex(ValueError,"L04_STOCK_SCOPE"):
                    L["batch"](C,{},d.runner(),r,Path(p)/"arm64-v8a.apk","armeabi-v7a",PIN,Path(p),100.0)
                saved=r.who.copy()
                r.who["attempt"]="2"
                with self.assertRaisesRegex(ValueError,"WRONG_RUN_OR_CHECKSUM"):
                    L["batch"](C,{},d.runner(),r,Path(p)/"arm64-v8a.apk",ABI,PIN,Path(p),100.0)
                r.who=saved
        self.assertEqual(d.trace,[])

    def test_marker_and_historical_schemas_are_disjoint(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p);(root/".ac").mkdir()
            marker=root/".ac/fingmi593-tv-test"
            for payload,cases in ((MARK,True),(MARK.replace(b"tv-local-sources",b"tv-external-search"),False),
                                  (MARK.replace(b"tv-local-sources",b"tv-subtitle-offset"),False)):
                marker.write_bytes(payload)
                self.assertEqual(M["select_mode"](root),"full")
                self.assertEqual(M["tv_local_sources"](root),cases)
            for invalid in (MARK+b"\n", MARK.replace(b"-01",b"-00"),
                            MARK.replace(b"local-sources",b"local-sources-v2"),
                            MARK.replace(b"20261218",b"20260231")):
                marker.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError,"TV_TEST_MODE_REQUIRED"): M["select_mode"](root)
            for flag,version,cases in (("external_search",37,("P10_EXTERNAL","V09_SEARCH_DETAIL")),
                                       ("subtitle_offset",36,("P08_OFFSET",))):
                r=receipt(root,name=flag,**{flag:True})
                self.assertEqual(r.load()["v"],version)
                self.assertEqual(C["case_order"](version),cases)

    def test_line_successful_reverse_ack_cross_cutoff_owned_teardown_only(self):
        ns={}
        exec("def adb(*parts,timeout,check=True): return send(parts)",ns)
        out=[]; now=[9.]
        ns["send"]=lambda a: (out.append(a), now.__setitem__(0,10.5),"")[-1]
        with L["line_gateway"](ns,HELPER,Path("/tmp/qa-test-helper.apk"),lambda:10.,15.,lambda:now[0]) as g:
            with self.assertRaisesRegex(ValueError,"L04_LINE_DEADLINE"):
                g["adb"]("reverse","--no-rebind","tcp:12345","tcp:12345")
            with self.assertRaisesRegex(ValueError,"L04_LINE_REVERSE_OWNER"):
                g["adb"]("reverse","--remove","tcp:12346")
            g["adb"]("reverse","--remove","tcp:12345")
        self.assertEqual(out,[("reverse","--no-rebind","tcp:12345","tcp:12345"),
                              ("reverse","--remove","tcp:12345")])

    def test_stage_requires_current_arm64_and_helper_and_only_cleans_its_root(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p)
            neighbor=root/"tv-external-search-work";neighbor.mkdir()
            work=S["scratch"](C,root,dict(WHO));pair=work/"pair";pair.mkdir(mode=0o700)
            def tiny(name):
                dst=pair/name
                with ZipFile(dst,"w") as z: z.writestr("test-fixture","synthetic")
                dst.chmod(0o600)
                raw=dst.read_bytes()
                return len(raw),sha256(raw).hexdigest()
            _,sig=tiny(ABI+".apk")
            n,helper=tiny("media-helper.apk")
            def write(name,data):
                target=pair/name;target.write_bytes(C["canonical"](data));target.chmod(0o600)
            write("signed-pair.json",{"identity":WHO,"sha256":{ABI:sig}})
            write("media-helper.json",{"identity":WHO,"sha256":helper,"size":n})
            self.assertEqual(S["verify"](C,pair,WHO),(pair/(ABI+".apk"),sig))
            # Refuse an additional ABI even if it was created by the test.
            extra=pair/"armeabi-v7a.apk";extra.touch(mode=0o600)
            with self.assertRaisesRegex(ValueError,"APK_INPUT_REFUSED"): S["verify"](C,pair,WHO)
            extra.unlink()
            (pair/"media-helper.json").unlink();(pair/"media-helper.apk").unlink()
            with self.assertRaisesRegex(ValueError,"L04_STAGE_HELPER"): S["verify"](C,pair,WHO)
            with self.assertRaisesRegex(ValueError,"L04_STAGE_OWNER"):
                S["cleanup"](C,root,{**WHO,"run":"8"})
            self.assertTrue(work.exists())
            S["cleanup"](C,root,WHO)
            self.assertFalse(work.exists())
            self.assertTrue(neighbor.is_dir())

    def test_mounted_workspace_is_not_deleted(self):
        work=Path("/safe/work")
        S["no_mounts"](work,["1 2 8:1 / /safe/work-neighbor rw - ext4 /dev/test rw"])
        with self.assertRaisesRegex(ValueError,"L04_STAGE_CLEANUP_MOUNT"):
            S["no_mounts"](work,[r"1 2 8:1 / /safe/work/mount\040point rw - ext4 /dev/test rw"])

    def isolate_trace(self, fault="", *, version=38):
        runner_path=HERE/"tv-emulator-test.py"
        tree=ast.parse(runner_path.read_bytes())
        only=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="isolated")
        state=[]
        def assert_gate(ok,msg):
            if not ok:raise Stop(msg)
        def forbidden(*args,**kwargs):
            raise AssertionError("unexpected legacy lane")
        def sdk_probe(*args):state.append("private-probe")
        def stage(ci,pair,who):
            state.append("signed-staging")
            if fault=="pair":raise ValueError("fixture mismatch")
            return pair/(ABI+".apk"),PIN
        def run_local(ci,media,runner,report,apk,abi,pin,root,cut):
            assert apk.name==ABI+".apk" and pin==PIN and abi==ABI and cut==1130.
            state.append("ARM64 remote lines only" if report.load()["v"]==40 else "ARM64 two L04 cases")
            return []
        def select(fn):
            path=Path(fn)
            return {
                "tv-ci-local-sources-stage.py":{"verify":stage},
                "tv-ci-local-sources.py":{"batch":run_local},
            }[path.name]
        def shell(*a):
            if a[:1]==("getprop",):
                return {"ro.build.version.sdk":"30","ro.product.cpu.abilist":
                        "x86_64" if fault=="abi" else "x86_64,arm64-v8a",
                        "ro.dalvik.vm.native.bridge":"libndk_translation.so"}[a[1]]
            if a==("settings","get","secure","show_ime_with_hard_keyboard"):
                return "0"
            return ""
        def adb(*a):
            if a==("get-state",):return "device"
            assert a==("start-server",);state.append("new private ADB")
        def popen(*a,**kw):
            state.append("emulator placeholder")
            return SimpleNamespace()
        report=SimpleNamespace(who=WHO,load=lambda:{"v":version},
                               advance=lambda x:state.append(x),
                               install=lambda abi,why:state.append((abi,why)))
        with tempfile.TemporaryDirectory() as t:
            ns=dict(__file__=str(runner_path),MODES=("full",),MEDIA_MODES=(),Path=Path,REPORT=report,
                    CI=C,MEDIA={},native_probe_mode=lambda *a:False,tv_regression_mode=lambda *a:True,
                    check_mode=lambda *a:{"phase":"AVD_READY"},require=assert_gate, hosted_limits=lambda *a:(1500,1120),
                    time=SimpleNamespace(monotonic=lambda:10.),probe=sdk_probe,sdk_tools=lambda *a:None,
                    adb=adb,call=lambda *a:state.append("KVM gate"),shell=shell,
                    sp=SimpleNamespace(Popen=popen,DEVNULL=-1),wait=lambda predicate,*a:predicate(),
                    booted=lambda proc:True, AVD="qa",runpy=SimpleNamespace(run_path=select),sys=__import__("sys"),
                    stop_media_runner=lambda proc:(state.append("isolated cleanup") or True),
                    batch=forbidden,regression_assets=forbidden,make_clip=forbidden,media_batch=forbidden,
                    Stop=Stop)
            exec(compile(ast.Module(body=[only],type_ignores=[]),str(runner_path),"exec"),ns)
            try:ns["isolated"](Path(t),Path(t),Path(t)/"pair")
            except Stop as error:state.append(str(error))
        return state

    def test_actual_isolated_function_selects_no_legacy_asset_or_case(self):
        self.assertEqual(self.isolate_trace(),["private-probe","signed-staging","KVM gate",
                         "new private ADB","emulator placeholder","ANDROID_READY",
                         "ARM64 two L04 cases","isolated cleanup"])

    def test_actual_isolated_bad_pair_never_launches_and_absent_abi_never_runs(self):
        self.assertEqual(self.isolate_trace("pair"),["private-probe","signed-staging","APK_INPUT_REFUSED"])
        observed=self.isolate_trace("abi")
        self.assertNotIn("ARM64 two L04 cases",observed)
        self.assertEqual(observed[-3:],[(ABI,"UNADVERTISED"),"isolated cleanup","INCOMPLETE_BATCH"])

    def test_isolated_routes_before_any_legacy_batch_and_fractional_budget(self):
        source=(HERE/"tv-emulator-test.py").read_text()
        mod=ast.parse(source)
        isolated=next(n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name=="isolated")
        body=ast.get_source_segment(source,isolated)
        self.assertLess(body.index('elif local_sources:\n                local_batch'),body.index('failures.extend(batch('))
        self.assertIn('local_apk,local_pin=local_stage["verify"](CI,pair,REPORT.who)',body)
        self.assertIn('if not media and not native and not local_sources:',body)
        self.assertLess(L["MIN_REMAINING"],1120)


class LinesOnly(unittest.TestCase):
    def run_one(self, fault="", budget=510):
        return Lane.exercise(self,fault,budget,single=True)

    def test_exact_marker_uses_new_line_scope_not_import_or_strm_or_probe(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p); (root/".ac").mkdir()
            file=root/".ac/fingmi593-tv-test"
            nextmark=b"mode=full\nscope=tv-local-lines\nrun="+STAMP+b"\n"
            file.write_bytes(nextmark)
            self.assertEqual(M["select_mode"](root),"full")
            self.assertTrue(M["tv_local_lines"](root))
            for other in ("tv_local_sources","tv_live_import","xray_probe"):
                self.assertFalse(M[other](root))
            for invalid in (nextmark+b"\n", nextmark.replace(b"z-01",b"z-00"),
                            nextmark.replace(b"tv-local-lines",b"tv-local-lines/")):
                file.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError,"TV_TEST_MODE_REQUIRED"):
                    M["select_mode"](root)
            file.write_bytes(MARK)
            self.assertTrue(M["tv_local_sources"](root))
            self.assertFalse(M["tv_local_lines"](root))

    def test_only_owned_remote_lines_are_written_and_released(self):
        fail,data,d,export=self.run_one()
        row=data["tests"][ABI]
        self.assertEqual((fail,data["v"],data["suite"]),([],40,"TV593_ANDROID11_STOCK_ARM64_LOCAL_LINES"))
        self.assertEqual(data["final"],"VERIFIED_TV_ARM64_LOCAL_LINES")
        self.assertEqual(row["cases"],{"L04_LINES":"VERIFIED"})
        self.assertEqual(tuple(row["proof"]["L04_LINES"]),C["LOCAL_LINES_STEPS"]["L04_LINES"])
        self.assertEqual(d.trace.count(("install",ABI)),1)
        self.assertEqual(d.trace.count(("pm","clear",PKG)),1)
        self.assertEqual(d.trace.count(("uninstall",PKG)),1)
        self.assertEqual([x[0] for x in d.trace if x[0] in ("line","remote-line","strm")],["remote-line"])
        self.assertEqual(export,data)

    def test_no_remote_key_path_when_budget_is_below_the_fixed_floor(self):
        fail,data,d,_=self.run_one(budget=L["MIN_LINES"]-.1)
        self.assertEqual(fail,["L04_LINES"])
        self.assertEqual(data["tests"][ABI]["cases"],{"L04_LINES":"NOT_RUN"})
        self.assertFalse(any(x[0] in {"remote-line","strm","line"} or x[:2]==("pm","clear") for x in d.trace))

    def test_incomplete_proof_or_fixture_leak_does_not_become_a_pass(self):
        for error,steps in (("line_fail",1),("phase_free",0),("bad_order",0),("line_leak",0)):
            with self.subTest(error=error):
                fail,data,d,_=self.run_one(error)
                row=data["tests"][ABI]
                self.assertEqual((fail, data["final"]),(["L04_LINES"],"INCOMPLETE"))
                self.assertEqual(row["cases"],{"L04_LINES":"ASSERTION_NOT_MET"})
                self.assertEqual(len(row["proof"].get("L04_LINES",())),steps)
                self.assertFalse(any(x[0]=="strm" for x in d.trace))
        self.assertEqual(Lane.isolate_trace(self,version=40),
                         ["private-probe","signed-staging","KVM gate","new private ADB","emulator placeholder",
                          "ANDROID_READY","ARM64 remote lines only","isolated cleanup"])

    def test_signed_scope_and_upload_no_legacy_path_under_exact_v40_profile(self):
        self.assertEqual(Lane.isolate_trace(self,"pair",version=40),
                         ["private-probe","signed-staging","APK_INPUT_REFUSED"])
        seen=Lane.isolate_trace(self,"abi",version=40)
        self.assertNotIn("ARM64 remote lines only",seen)
        self.assertEqual(seen[-3:],[(ABI,"UNADVERTISED"),"isolated cleanup","INCOMPLETE_BATCH"])
        bad=Lane.exercise(self,"different_apk",510,single=True)
        self.assertEqual(bad[0],"L04_STOCK_CLEANUP_IDENTITY")
        self.assertFalse(any(t[0] in {"remote-line","line","strm","uninstall"} for t in bad[2].trace))

    def test_v40_cannot_fall_back_to_v38_legacy_entrance(self):
        remote=runpy.run_path(str(HERE/"tv-ci-live-line.py"))
        seen=[]
        def fail(ok,reason):
            seen.append(reason)
            if not ok:raise ValueError(reason)
        with patch.object(remote["socket"],"if_nameindex",return_value=[(1,"lo")]):
            with self.assertRaisesRegex(ValueError,"^LINE_WRONG_SCOPE$"):
                remote["run"]({"require":fail,"REPORT":object()},None,None,None,b"",b"",
                              lambda *_:False,None,None,deadline=190.,version=40,
                              dpad=True,open_by_long_ok=True,focus_long_ok=False)
        self.assertEqual(seen,["LINE_WRONG_SCOPE","LINE_WRONG_SCOPE","LINE_WRONG_SCOPE"])

if __name__=="__main__":unittest.main(verbosity=2)
