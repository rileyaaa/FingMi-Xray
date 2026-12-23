"""Run the actual scoped runner, real HTTP/receipt, and controlled Android doubles."""
import ast
import io
from contextlib import contextmanager,redirect_stdout
from pathlib import Path
import runpy
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/"tv-ci-import-batch.py"))
M=runpy.run_path(str(HERE/"tv-ci-live-import.py"))
C=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
L=runpy.run_path(str(HERE/"tv-ci-lane.py"))
ST=runpy.run_path(str(HERE/"tv-ci-local-sources-stage.py"))
F=runpy.run_path(str(HERE/"test-tv-ci-live-import.py"))
E=runpy.run_path(str(HERE/"test-tv-ci-live-existing-edit.py"))
ABI=B["ABI"]
PKG=B["PKG"]
WHO={"run":"7","attempt":"1","source":"8"*40,"job":"android-test"}
PIN="c"*64
MARK=b"mode=full\nscope=tv-live-import\nrun=20261219t030000z-01\n"


class Stop(Exception):
    pass


class Timed(F["FakeUI"]):
    def __init__(self, fixture, state, fault):
        self.state=state
        super().__init__(fixture,fault)
        self.serial=0
        self.pid=None
    def tick(self):
        self.state.value+=.35
    def enter(self,value,old,arm):
        assert self.surface=="Settings" and self.field in old and self.pid=="21"
        key=next(k for k in (M["TXT"],M["M3U"],M["BAD"],M["BLANK"]) if self.f.url(k)==value)
        if self.fault in ("host_timeout","unknown_text"):
            raise Stop("ADB_SHELL_TIMEOUT" if self.fault=="host_timeout" else "synthetic untrusted output marker")
        self.field=value
        arm()
        self.tick()
        self.state.ui.append(("enter",key))
        status,body=F["fetch"](self.f,key)
        assert status==200 and body==self.f.data[key]
        self.error=key if key in (M["BAD"],M["BLANK"]) else None
        if self.error is None:
            self.visible=value
        if self.fault=="blank_accepted" and key==M["BLANK"]:
            self.error=None
            self.visible=value
    def rejected(self,*,empty=False):
        self.tick()
        return self.error==(M["BLANK"] if empty else M["BAD"])
    def choose_history(self,value,arm):
        self.state.ui.append(("history",self.error))
        def stamp():
            arm()
            self.tick()
        super().choose_history(value,stamp)
    def play(self,caption,received,arm):
        assert self.surface=="Home" and self.pid=="21"
        key=M["TPLAY"] if caption==M["LABELS"][M["TPLAY"]] else M["MPLAY"]
        self.state.ui.append(("play",key))
        def pull(part=False):
            hdr={M["HEADER"]:M["VALUE"]} if key==M["MPLAY"] else {}
            if part:
                hdr["Range"]="bytes=0-6"
            return F["fetch"](self.f,key,headers=hdr)
        last=len(self.state.ui)>=2 and ("enter",M["BLANK"]) in self.state.ui
        if last and self.fault=="early":
            pull()
        arm()
        self.tick()
        if not last or self.fault!="early":
            status,raw=pull(last and self.fault=="partial")
            assert status in (200,206) and raw
        self.wait(lambda:received(self.state.value),"L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",1)
        self.plays.append(caption)
        self.surface="Live"
        if last and self.fault=="wrong_owner":
            raise ValueError("L04_IMPORT_SESSION_CHANGED")
        return caption
    def exit_live(self,owner):
        if self.fault=="exit_without_release" and ("enter",M["BLANK"]) in self.state.ui:
            raise ValueError("L04_IMPORT_NORMAL_RELEASE_UNWITNESSED")
        super().exit_live(owner)
        self.state.ui.append(("exit",owner))


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mp4=M["clip"]()

    def drive(self, budget, fault="",who=WHO,pin=PIN,*,m3u_only=False,recovery_only=False,existing_edit=False):
        P=M.copy()
        state=SimpleNamespace(value=100.,ui=[],commands=[],drivers=[],within=False)
        bridge=F["Bridge"]()
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        r=C["Receipt"](Path(temp.name)/"r",who)
        r.start(regression=True,live_import=not (m3u_only or recovery_only or existing_edit),live_m3u=m3u_only,
                live_source_recovery=recovery_only,live_existing_edit=existing_edit)
        for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            r.advance(step)
        r.install(ABI,"STARTED")
        r.install(ABI,"VERIFIED",apk_sha256=PIN)
        def sh(*args,timeout):
            assert timeout<=4
            state.commands.append(args)
            if args==("pidof",PKG):
                second=len([p for p in state.commands if p==args])>1
                return "31" if second and fault=="new_pid" else "21"
            assert args[0]=="getprop"
            return {"ro.build.version.sdk":"30","ro.kernel.qemu":"1","sys.boot_completed":"1"}[args[1]]
        @contextmanager
        def server(*args):
            with M["server"](*args) as f:
                state.within=f
                yield f
                state.within=False
            if fault=="cleanup":
                raise ValueError("L04_IMPORT_REVERSE_CLEANUP")
        def driver(*args,existing_edit=False):
            self.assertEqual(existing_edit,expected_existing_edit)
            # Two driver objects use the same owned Settings window state, but
            # the driver phase and actual deadlines supplied by runner differ.
            if not state.drivers:
                state.drivers.append(E["EditUI"](state.within,fault) if existing_edit else Timed(state.within,state,fault))
            return state.drivers[0]
        expected_existing_edit=existing_edit
        P.update(clip=lambda:self.mp4,server=server,driver=driver)
        def load(p):
            return {"tv-ci-live-import.py":P,"tv-ci-media-proof.py":{},"tv-ci-source-storage.py":{}}[p]
        def tick(secs):
            state.value+=secs
        def now():
            return time.monotonic() if existing_edit else state.value
        with patch.dict(B["drive"].__globals__,{"load":load}),patch.object(B["socket"],"if_nameindex",return_value=[(1,"lo")]):
            fail=B["drive"](C,{"shell":sh,"adb":bridge.adb,"Stop":Stop},r,pin,now()+budget,clock=now,sleep=tick)
        self.assertFalse(bridge.owned)
        row=r.load()["tests"][ABI]
        envelope=(r.folder/"receipt.json").read_bytes()
        self.assertLessEqual(len(envelope),8192)
        self.assertEqual(C["decode"](envelope,who),r.load())
        state.receipt=r
        return state,bridge,row,fail

    def test_825_full_real_http_two_fixed_cases(self):
        s,k,row,fail=self.drive(825.)
        self.assertEqual(fail,[])
        self.assertEqual(tuple(row["cases"]),("L04_BLANK_UPDATE","L04_IMPORT"))
        self.assertTrue(C["complete"](s.receipt.load()))
        self.assertEqual(row["proof"]["L04_IMPORT"],list(M["RECORDS"]))
        self.assertEqual(row["proof"]["L04_BLANK_UPDATE"],list(M["BLANK_RECORDS"]))
        self.assertEqual(s.ui,[("enter",M["TXT"]),("play",M["TPLAY"]),("exit","Atlas593"),
                               ("enter",M["M3U"]),("play",M["MPLAY"]),("exit","AtlasStandby"),
                               ("enter",M["BAD"]),("history",M["BAD"]),("play",M["MPLAY"]),("exit","AtlasStandby"),
                               ("enter",M["BLANK"]),("history",M["BLANK"]),("play",M["MPLAY"]),("exit","AtlasStandby")])
        self.assertEqual(k.calls.count(("reverse","--no-rebind")),1)
        self.assertEqual(k.calls.count(("reverse","--remove")),1)
        s.receipt.finish()
        self.assertEqual(s.receipt.load()["final"],"VERIFIED_TV_ARM64_LIVE_IMPORT")
        print("FAKE_ANDROID_VERIFIED_RECEIPT_BYTES",len((s.receipt.folder/"receipt.json").read_bytes()))

    def test_m3u_followup_does_not_rerun_verified_txt_and_blank_only_with_time(self):
        for time_left,want_blank in ((825.,True),(824.5,False)):
            with self.subTest(time_left=time_left):
                s,k,row,fail=self.drive(time_left,m3u_only=True)
                self.assertEqual(tuple(row["cases"]),("L04_BLANK_UPDATE","L04_M3U_IMPORT"))
                self.assertEqual(row["proof"]["L04_M3U_IMPORT"],list(M["RECORDS"][1:]))
                self.assertEqual(row["cases"]["L04_BLANK_UPDATE"],"VERIFIED" if want_blank else "NOT_RUN")
                self.assertEqual(fail,[] if want_blank else ["L04_BLANK_UPDATE"])
                self.assertNotIn(("enter",M["TXT"]),s.ui)
                self.assertNotIn(("play",M["TPLAY"]),s.ui)
                self.assertEqual(s.ui[:3],[("enter",M["M3U"]),("play",M["MPLAY"]),("exit","AtlasStandby")])
                s.receipt.finish(None if want_blank else "INCOMPLETE_BATCH")
                self.assertEqual(s.receipt.load()["v"],52)
                self.assertEqual(s.receipt.load()["final"],"VERIFIED_TV_ARM64_LIVE_M3U_FOLLOWUP" if want_blank else "INCOMPLETE")
                self.assertEqual(k.calls.count(("reverse","--remove")),1)

    def test_source_recovery_does_not_rerun_either_verified_playback(self):
        for budget,check_blank in ((825.,True),(824.5,False)):
            with self.subTest(budget=budget):
                s,k,row,fail=self.drive(budget,recovery_only=True)
                self.assertEqual(s.receipt.load()["v"],53)
                self.assertEqual(row["cases"]["L04_SOURCE_RECOVERY"],"VERIFIED")
                self.assertEqual(row["proof"]["L04_SOURCE_RECOVERY"],list(M["RECORDS"][2:]))
                self.assertNotIn(M["RECORDS"][1],row["proof"]["L04_SOURCE_RECOVERY"])
                self.assertEqual(s.ui[:5],[("enter",M["M3U"]),("enter",M["BAD"]),
                    ("history",M["BAD"]),("play",M["MPLAY"]),("exit","AtlasStandby")])
                self.assertNotIn(("enter",M["TXT"]),s.ui)
                self.assertEqual(row["cases"]["L04_BLANK_UPDATE"],"VERIFIED" if check_blank else "NOT_RUN")
                self.assertEqual(fail,[] if check_blank else ["L04_BLANK_UPDATE"])
                self.assertEqual(k.calls.count(("reverse","--remove")),1)
                s.receipt.finish(None if check_blank else "INCOMPLETE_BATCH")
                self.assertEqual(s.receipt.load()["final"],"VERIFIED_TV_ARM64_LIVE_SOURCE_RECOVERY" if check_blank else "INCOMPLETE")

    def test_v53_rejects_the_old_proof_and_disallows_optional_before_recovery(self):
        with tempfile.TemporaryDirectory() as scratch:
            r=C["Receipt"](Path(scratch)/"r",WHO)
            r.start(regression=True,live_source_recovery=True)
            for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(state)
            r.install(ABI,"STARTED")
            r.install(ABI,"VERIFIED",apk_sha256=PIN)
            r.case(ABI,"L04_SOURCE_RECOVERY","STARTED")
            with self.assertRaises(ValueError):r.local_phase(ABI,"L04_SOURCE_RECOVERY",M["RECORDS"][1])
            with self.assertRaises(ValueError):r.case(ABI,"L04_BLANK_UPDATE","STARTED")
            r.local_phase(ABI,"L04_SOURCE_RECOVERY",M["RECORDS"][2])
            with self.assertRaises(ValueError):r.case(ABI,"L04_BLANK_UPDATE","STARTED")

    def test_v54_runs_only_existing_edit_and_fresh_restart(self):
        state,k,row,fail=self.drive(676.,existing_edit=True)
        self.assertEqual(fail,[])
        self.assertEqual(row["cases"],{"L04_EXISTING_EDIT":"VERIFIED"})
        self.assertEqual(row["proof"],{"L04_EXISTING_EDIT":list(M["EDIT_RECORDS"])})
        self.assertEqual([x[0] for x in state.drivers[0].trace],
            ["long_ok","cancel","long_ok","confirm","cold","play","release"])
        self.assertEqual(k.calls.count(("reverse","--remove")),1)
        state.receipt.finish()
        self.assertEqual(state.receipt.load()["v"],54)
        self.assertEqual(state.receipt.load()["final"],"VERIFIED_TV_ARM64_EXISTING_LIVE_SOURCE_EDIT")

    def test_v54_insufficient_budget_and_cancel_request_are_never_completed(self):
        s,k,row,fail=self.drive(650.,existing_edit=True)
        self.assertEqual(row["cases"],{"L04_EXISTING_EDIT":"NOT_RUN"})
        self.assertEqual((s.commands,k.calls,row["proof"]),([],[],{}))
        self.assertEqual(fail,["L04_EXISTING_EDIT"])
        state,k,row,fail=self.drive(676.,fault="cancel_get",existing_edit=True)
        self.assertEqual(row["cases"],{"L04_EXISTING_EDIT":"ASSERTION_NOT_MET"})
        self.assertEqual(row["proof"],{})
        self.assertEqual(k.calls.count(("reverse","--remove")),1)
        self.assertEqual(fail,["L04_EXISTING_EDIT"])

    def test_m3u_blank_never_starts_during_unfinished_m3u_proof(self):
        with tempfile.TemporaryDirectory() as scratch:
            r=C["Receipt"](Path(scratch)/"r",WHO)
            r.start(regression=True,live_m3u=True)
            for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(state)
            r.install(ABI,"STARTED")
            r.install(ABI,"VERIFIED",apk_sha256=PIN)
            r.case(ABI,"L04_M3U_IMPORT","STARTED")
            r.local_phase(ABI,"L04_M3U_IMPORT",M["RECORDS"][1])
            with self.assertRaises(ValueError):r.case(ABI,"L04_BLANK_UPDATE","STARTED")
            self.assertEqual(r.load()["tests"][ABI]["cases"],{"L04_M3U_IMPORT":"STARTED"})

    def test_runner_stop_retains_only_whitelisted_reason_no_optional_or_pass(self):
        for fault,reason in (("host_timeout","L04_IMPORT_ADB_SHELL_TIMEOUT"),
                             ("unknown_text","L04_IMPORT_PROOF_REFUSED")):
            with self.subTest(fault=fault):
                out=io.StringIO()
                with redirect_stdout(out):
                    s,bridge,row,fail=self.drive(825.,fault)
                self.assertIn("L04_IMPORT ASSERTION_NOT_MET "+reason,out.getvalue())
                self.assertNotIn("synthetic untrusted output marker",out.getvalue())
                self.assertEqual((s.ui,row["proof"],fail),([],{},list(B["CASES"])))
                self.assertEqual(row["cases"]["L04_BLANK_UPDATE"],"NOT_RUN")
                self.assertEqual(bridge.calls.count(("reverse","--remove")),1)

    def test_short_budget_only_basic_not_final_pass(self):
        for budget in (675.,824.999):
            with self.subTest(budget=budget):
                s,k,row,fail=self.drive(budget)
                self.assertEqual(fail,["L04_BLANK_UPDATE"])
                self.assertNotIn(("enter",M["BLANK"]),s.ui)
                self.assertEqual(row["cases"],{"L04_IMPORT":"VERIFIED","L04_BLANK_UPDATE":"NOT_RUN"})
                self.assertFalse(C["complete"](s.receipt.load()))
                s.receipt.finish()
                self.assertEqual(s.receipt.load()["final"],"INCOMPLETE")

    def test_too_short_no_commands(self):
        s,k,row,fail=self.drive(674.999)
        self.assertEqual(fail,list(B["CASES"]))
        self.assertFalse(k.calls or s.ui or s.commands or row["proof"])

    def test_headers_body_owner_and_exit_do_not_mint_recovery(self):
        for fault in ("early","partial","wrong_owner","exit_without_release","blank_accepted"):
            with self.subTest(fault=fault):
                s,k,row,fail=self.drive(825.,fault)
                self.assertEqual(fail,["L04_BLANK_UPDATE"])
                self.assertEqual(row["cases"]["L04_IMPORT"],"VERIFIED")
                self.assertEqual(row["cases"]["L04_BLANK_UPDATE"],"ASSERTION_NOT_MET")
                self.assertNotIn(M["BLANK_RECORDS"][-1],row["proof"].get("L04_BLANK_UPDATE",[]))

    def test_cleanup_failure_disallows_both_passes_even_with_steps(self):
        s,k,row,fail=self.drive(825.,"cleanup")
        self.assertEqual(fail,list(B["CASES"]))
        self.assertTrue(all(x=="ASSERTION_NOT_MET" for x in row["cases"].values()))
        self.assertEqual(len(row["proof"]["L04_BLANK_UPDATE"]),2)

    def test_pid_change_between_branches_refuses_tail(self):
        s,k,row,fail=self.drive(825.,"new_pid")
        self.assertEqual(fail,list(B["CASES"]))
        self.assertNotIn(("enter",M["BLANK"]),s.ui)
        self.assertEqual(row["cases"]["L04_BLANK_UPDATE"],"NOT_RUN")

    def test_actual_editor_hint_is_only_accepted_after_owned_exact_http_expansion(self):
        source="http://127.0.0.1:18449/atlas-import-e135abcd01234567/blank.txt"
        owner=("aa",PKG,"SettingActivity")
        for typed in (False,True):
            with self.subTest(typed_hint=typed):
                trace=[]
                class Base:
                    def __init__(self,tv,until):
                        self.text=next(t for t in M["EDITOR_HINTS"] if t.startswith("Please"))
                        self.sh=tv["shell"]
                        self.wait=lambda fn,*a:fn()
                    def owns(self,*a):return owner
                    def click(self,rule,cls):
                        if rule({"resource-id":M["RID"]+"positive"}):
                            self.key(owner,"DPAD_CENTER")
                def sh(*a,timeout,check=True):
                    trace.append(a)
                    d.text=(d.text+"h" if typed else "http://") if a==("input","text","h") else (
                        source if a==("input","text",source[7:]) else d.text)
                    return SimpleNamespace(returncode=0,stdout="")
                a=M["Bound"]({"shell":sh},500.,lambda:200.,lambda d:None)
                d=M["driver"]({"Driver":Base},{},a,a,F["NONCE"])
                d.editor=lambda:None
                d.editor_view=lambda:(owner,{"focused":"true","text":d.text})
                if typed:
                    with self.assertRaisesRegex(ValueError,"EDITOR_SCHEME_NOT_WITNESSED"):
                        d.enter(source,{""},lambda:trace.append("submit"))
                    self.assertEqual(trace,[("input","text","h")])
                else:
                    d.enter(source,{""},lambda:trace.append("submit"))
                    self.assertEqual(trace,[("input","text","h"),("input","text",source[7:]),
                                            "submit",("input","dpad","keyevent","KEYCODE_DPAD_CENTER")])

    def test_actual_install_fresh_owner_uninstall_matches_exact_bytes(self):
        old=runpy.run_path(str(HERE/"test-tv-ci-local-sources.py"))
        Device=old["Device"]
        for fault in ("","different_apk"):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as tmp:
                d=Device(fault)
                r=C["Receipt"](Path(tmp)/"r",WHO)
                r.start(regression=True,live_import=True)
                for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
                    r.advance(state)
                wanted=lambda *a,**kw: ["L04_BLANK_UPDATE"]
                with patch.dict(B["batch"].__globals__,{"drive":wanted}),patch.object(B["socket"],"if_nameindex",return_value=[(1,"lo")]):
                    if fault:
                        with self.assertRaisesRegex(ValueError,"L04_IMPORT_STOCK_CLEANUP_IDENTITY"):
                            B["batch"](C,d.runner(),r,Path(ABI+".apk"),ABI,PIN,Path(tmp),d.clock()+940.,clock=d.clock,sleep=d.sleep)
                        self.assertNotIn(("uninstall",PKG),d.trace)
                    else:
                        self.assertEqual(B["batch"](C,d.runner(),r,Path(ABI+".apk"),ABI,PIN,Path(tmp),d.clock()+940.,clock=d.clock,sleep=d.sleep),
                                         ["L04_BLANK_UPDATE"])
                        self.assertFalse(d.has_app)
                        self.assertEqual(d.trace.count(("install",ABI)),1)
                        self.assertEqual(d.trace.count(("uninstall",PKG)),1)


    def test_identity_negative_no_touch(self):
        for who,pin in ((WHO,"f"*64),({**WHO,"attempt":"2"},PIN)):
            with self.subTest(who=who,pin=pin),self.assertRaisesRegex(ValueError,"L04_IMPORT_STOCK_ATTESTATION"):
                self.drive(825.,who=who,pin=pin)

    def test_same_root_nonoverlapping_and_preserve_old_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with B["exclusive"](C,root):
                self.assertTrue((root/".live-import.lock").is_file())
                with self.assertRaises(FileExistsError):
                    with B["exclusive"](C,root):
                        self.fail("accepted another owner")
                self.assertTrue((root/".live-import.lock").is_file())
            self.assertFalse((root/".live-import.lock").exists())

    def test_partial_basic_cannot_start_tail_in_shared_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=C["Receipt"](Path(tmp)/"r",WHO)
            r.start(regression=True,live_import=True)
            for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
                r.advance(step)
            r.install(ABI,"STARTED")
            r.install(ABI,"VERIFIED",apk_sha256=PIN)
            r.case(ABI,"L04_IMPORT","STARTED")
            r.local_phase(ABI,"L04_IMPORT",M["RECORDS"][0])
            with self.assertRaisesRegex(ValueError,"CASE_ORDER"):
                r.case(ABI,"L04_BLANK_UPDATE","STARTED")
            self.assertEqual(r.load()["tests"][ABI]["cases"],{"L04_IMPORT":"STARTED"})

    def test_version_and_existing_marker_exactly_disjoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/".ac").mkdir()
            mark=root/".ac/fingmi593-tv-test"
            mark.write_bytes(MARK)
            self.assertEqual(L["select_mode"](root),"full")
            self.assertTrue(L["tv_live_import"](root))
            self.assertFalse(L["tv_local_sources"](root))
            for raw in (MARK+b"\n",MARK.replace(b"live-import",b"live-imports"),
                        MARK.replace(b"030000",b"250000"),MARK.replace(b"\n",b"\r\n")):
                mark.write_bytes(raw)
                with self.assertRaises(ValueError):L["select_mode"](root)
            mark.write_bytes(MARK.replace(b"live-import",b"local-sources"))
            self.assertTrue(L["tv_local_sources"](root))
            self.assertFalse(L["tv_live_import"](root))
            self.assertEqual(C["case_order"](38),("L04_LINES","L04_LOCAL_STRM"))
            self.assertEqual(C["case_order"](39),B["CASES"])
            self.assertEqual(C["expected_abis"](39),(ABI,))

    def test_owned_stage_requires_stock_and_scrubs_only_its_work(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            outside=root/"unrelated";outside.write_bytes(b"keep")
            work=ST["scratch"](C,root,WHO)
            pair=work/"pair";pair.mkdir(mode=0o700)
            apk=pair/(ABI+".apk");raw=b"PK\x03\x04synthetic";pin=sha256(raw).hexdigest()
            apk.write_bytes(raw);apk.chmod(0o600)
            pinfile=pair/"signed-pair.json";pinfile.write_bytes(C["canonical"]({"identity":WHO,"sha256":{ABI:pin}}))
            pinfile.chmod(0o600)
            self.assertEqual(ST["verify"](C,pair,WHO,stock_only=True),(apk,pin))
            with self.assertRaises(ValueError):ST["verify"](C,pair,WHO)
            apk.write_bytes(raw+b"different")
            with self.assertRaises(ValueError):ST["verify"](C,pair,WHO,stock_only=True)
            ST["cleanup"](C,root,WHO)
            self.assertFalse(work.exists());self.assertEqual(outside.read_bytes(),b"keep")

    def test_isolated_actual_dispatch_not_generic_native_or_v38(self):
        old=(HERE/"test-tv-ci-local-sources.py").read_text()
        tree=ast.parse(old)
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and any(
            isinstance(k,ast.FunctionDef) and k.name=="isolate_trace" for k in n.body))
        original=ast.get_source_segment(old,next(k for k in cls.body if isinstance(k,ast.FunctionDef) and k.name=="isolate_trace"))
        import textwrap
        fn=original.split("\n",1)[0]+"\n"+textwrap.indent(textwrap.dedent(original.split("\n",1)[1]),"    ")
        fn=fn.replace('def stage(ci,pair,who):','def stage(ci,pair,who,*,stock_only):\n        assert stock_only is True')
        fn=fn.replace('def run_local(ci,media,runner,report,apk,abi,pin,root,cut):','def run_local(ci,runner,report,apk,abi,pin,root,cut):')
        fn=fn.replace('"tv-ci-local-sources.py":{"batch":run_local}', '"tv-ci-import-batch.py":{"batch":run_local}')
        fn=fn.replace('"ARM64 two L04 cases"','"ARM64 only import and blank"')
        env=dict(globals())
        exec(compile(fn,"<independent-isolated-dispatch>","exec"),env)
        run=env["isolate_trace"]
        for version in (C["LIVE_IMPORT_VERSION"],C["LIVE_M3U_VERSION"],C["LIVE_SOURCE_RECOVERY_VERSION"],C["LIVE_EXISTING_EDIT_VERSION"]):
            with self.subTest(version=version):
                self.assertEqual(run(None,version=version),["private-probe","signed-staging","KVM gate","new private ADB",
                               "emulator placeholder","ANDROID_READY","ARM64 only import and blank","isolated cleanup"])
                self.assertEqual(run(None,"pair",version=version),["private-probe","signed-staging","APK_INPUT_REFUSED"])


    def test_actual_typed_depot_isolated_dispatch_stock_only(self):
        import textwrap
        original=(HERE/"test-tv-ci-local-sources.py").read_text()
        cls=next(n for n in ast.parse(original).body if isinstance(n,ast.ClassDef) and any(
            isinstance(k,ast.FunctionDef) and k.name=="isolate_trace" for k in n.body))
        src=ast.get_source_segment(original,next(k for k in cls.body if isinstance(k,ast.FunctionDef) and k.name=="isolate_trace"))
        first,body=src.split("\n",1)
        fn=first+"\n"+textwrap.indent(textwrap.dedent(body),"    ")
        old='def stage(ci,pair,who):'
        new='def stage(ci,pair,who,*,stock_only):\n        assert stock_only is True'
        assert fn.count(old)==1
        fn=fn.replace(old,new)
        old='def run_local(ci,media,runner,report,apk,abi,pin,root,cut):'
        new='def run_local(ci,runner,report,apk,abi,pin,source,root,cut):\n        assert source==HERE'
        assert fn.count(old)==1
        fn=fn.replace(old,new)
        old='"tv-ci-local-sources.py":{"batch":run_local}'
        assert fn.count(old)==1
        fn=fn.replace(old,'"hosted.py":{"batch":run_local}')
        fn=fn.replace('"ARM64 two L04 cases"','"typed Depot only"')
        env=dict(globals());exec(compile(fn,"<typed-depot-dispatch>","exec"),env)
        run=env["isolate_trace"]
        for v in (C["LIVE_TYPED_DEPOT_VERSION"],C["LIVE_DEPOT_COLD_VERSION"]):
            with self.subTest(version=v):
                self.assertEqual(run(None,version=v),["private-probe","signed-staging","KVM gate","new private ADB",
                               "emulator placeholder","ANDROID_READY","typed Depot only","isolated cleanup"])
                self.assertEqual(run(None,"pair",version=v),["private-probe","signed-staging","APK_INPUT_REFUSED"])
                self.assertEqual(run(None,"abi",version=v)[-3:],[(ABI,"UNADVERTISED"),"isolated cleanup","INCOMPLETE_BATCH"])

    def test_marker_selects_cold_tail_without_new_scope(self):
        r=runpy.run_path(str(HERE/"tv-emulator-test.py"))
        mode=r["regression_version"]
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);(p/".ac").mkdir();(p/".ac/fingmi593-tv-test").write_bytes(MARK)
            with patch.dict(mode.__globals__,__file__=str(p/"scripts/media-source/tv-emulator-test.py")):
                self.assertEqual(mode("full"),C["LIVE_DEPOT_COLD_VERSION"])

    def test_typed_depot_pinned_offline_inputs(self):
        import subprocess,sys
        for name,proof in (("test-stock-source.py","TV_DEPOT_NORMAL_SOURCE_ENTRY_HOST 8/8"),
                           ("test-cold-card.py","L04_NORMAL_VOD_QUERY_SCOPE 4/4"),
                           ("test-cold-only.py","L04_COLD_V105_RECEIPT_HOST 7/7")):
            with self.subTest(name=name):
                out=subprocess.run((sys.executable,"-I","-B",str(HERE/"l04-depot-typed"/name)),
                    check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=70)
                self.assertEqual(out.returncode,0,out.stdout.decode(errors="replace")[-1200:])
                self.assertTrue(out.stdout.decode().splitlines()[-1].startswith(proof))
                print(proof,flush=True)


def load_tests(loader, suite, _):
    suite.addTests(loader.loadTestsFromTestCase(E["ExistingImport"]))
    return suite


if __name__=="__main__": unittest.main(verbosity=2)
