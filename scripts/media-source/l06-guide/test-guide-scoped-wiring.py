"""Read-only lane/receipt/isolated-dispatch checks; all markers are disposable."""
import ast
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE=Path(__file__).resolve().parent
MS=HERE.parent
ROOT=MS.parents[1]
CI=runpy.run_path(str(MS/"tv-ci-receipt.py"))
LANES=runpy.run_path(str(MS/"tv-ci-lane.py"))
D=runpy.run_path(str(HERE/"guide-acceptance.py"))
WHO={"run":"90000","attempt":"1","job":"android-test","source":"5"*40}
ABI="arm64-v8a";SHA="1"*64
WORKFLOW=ROOT/".github/workflows/fingmi593-tv-test.yml"

def static_functions(names):
    source=MS/"tv-emulator-test.py";defs=ast.parse(source.read_text())
    picked=[n for n in defs.body if isinstance(n,ast.FunctionDef) and n.name in names]
    scope={"__file__":str(source),"CI":CI,"LANES":LANES,"Path":Path}
    exec(compile(ast.Module(body=picked,type_ignores=[]),str(source),"exec"),scope)
    return scope

def blocks():
    text=WORKFLOW.read_text().splitlines()
    output=[]
    for i,l in enumerate(text):
        if l=="        run: |":
            g=[]
            for line in text[i+1:]:
                if line and not line.startswith("          "):break
                g.append(line[10:])
            output.append("\n".join(g)+"\n")
    return output

class Wire(unittest.TestCase):
    def marker(self,root,scope):
        p=root/".ac"
        p.mkdir(exist_ok=True)
        f=p/"fingmi593-tv-test"
        f.write_text("mode=full\nscope="+scope+"\nrun=20261219t223000z-01\n")

    def test_only_explicit_temporary_marker_enables_guide(self):
        scope=static_functions({"tv_regression_mode","regression_version"})
        with TemporaryDirectory(prefix="l06-marker-") as tmp:
            p=Path(tmp);script=p/"scripts/media-source/tv-emulator-test.py"
            scope["__file__"]=str(script)
            self.marker(p,"tv-live-guide-lifetime")
            self.assertEqual(scope["regression_version"]("full"),CI["GUIDE_LOGO_RENDER_VERSION"])
            self.assertEqual(tuple(CI["expected_abis"](CI["GUIDE_LOGO_RENDER_VERSION"])),(ABI,))
            self.assertEqual(CI["GUIDE_LOGO_RENDER_STEPS"],{"L06_TWO_FOCUSED_LOGOS":
                ("L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE",)})
            self.assertTrue(LANES["tv_stock_with_helper_pack"](p))
            self.assertFalse(LANES["tv_stock_only_pack"](p))
            self.assertFalse(LANES["xray_probe"](p))
            self.assertFalse(LANES["tv_live_import"](p))
            self.assertFalse(LANES["tv_external_player"](p))
            self.marker(p,"tv-external-player")
            self.assertEqual(scope["regression_version"]("full"),CI["P10_ONLY_VERSION"])
            self.assertFalse(LANES["tv_live_guide_lifetime"](p))
            self.marker(p,"tv-live-guide-lifetime-extra")
            self.assertFalse(LANES["tv_live_guide_lifetime"](p))
            self.assertFalse(LANES["tv_regression"](p))

    def test_ordinary_existing_workflow_bash_lane_with_no_new_trigger(self):
        source=WORKFLOW.read_text()
        self.assertEqual(source.count("    paths: ['.ac/fingmi593-tv-test']"),1)
        choices=blocks()
        self.assertTrue(choices)
        for body in choices:
            subprocess.run(["bash","-n"],input=body,text=True,check=True,timeout=3)
        selector=next(b for b in choices if 'printf \x27mode=%s\\n\x27' in b)
        self.assertIn("live-guide-lifetime",selector)
        with TemporaryDirectory(prefix="l06-bash-") as temp:
            d=Path(temp)
            path=d/"scripts/media-source"
            path.mkdir(parents=True)
            shutil.copyfile(MS/"tv-ci-lane.py",path/"tv-ci-lane.py")
            out=d/"output"
            def profile(name,attempt):
                self.marker(d,name)
                out.write_text("")
                env={**os.environ,"GITHUB_RUN_ATTEMPT":attempt,"GITHUB_OUTPUT":str(out)}
                r=subprocess.run(["bash","-c",selector],cwd=d,env=env,text=True,capture_output=True,timeout=5)
                return r.returncode,out.read_text().splitlines()
            self.assertEqual(profile("tv-live-guide-lifetime","1"),(0,["local_sources=true","mode=full"]))
            self.assertNotEqual(profile("tv-live-guide-lifetime","2")[0],0)
            self.assertEqual(profile("tv-external-player","1"),(0,["external_search=true","mode=full"]))
        self.assertEqual(source.count("actions/upload-artifact"),1)
        self.assertIn("tv-synth-export/receipt.json",source)
        self.assertNotIn("workflow_dispatch:",source)

    def test_same_scope_owner_cleans_only_its_actual_private_workspace(self):
        stage=runpy.run_path(str(MS/"tv-ci-local-sources-stage.py"))
        with TemporaryDirectory(prefix="l06-stage-owner-") as temp:
            root=Path(temp).resolve();project=root/"project";tools=project/"scripts/media-source"
            tools.mkdir(parents=True);job=root/"job";job.mkdir()
            for name in ("tv-ci-local-sources-stage.py","tv-ci-lane.py","tv-ci-receipt.py"):
                shutil.copyfile(MS/name,tools/name)
            work=stage["scratch"](CI,job,WHO)
            (work/"normal-synthetic-temp").write_bytes(b"fixture")
            unrelated=job/"unrelated";unrelated.write_bytes(b"leave")
            env={**os.environ,"GITHUB_ACTIONS":"true","GITHUB_JOB":WHO["job"],
                 "GITHUB_RUN_ID":WHO["run"],"GITHUB_RUN_ATTEMPT":WHO["attempt"],
                 "GITHUB_SHA":WHO["source"],"RUNNER_TEMP":str(job)}
            def invoke(scope,**extra):
                self.marker(project,scope)
                return subprocess.run([os.sys.executable,"-I","-B",str(tools/"tv-ci-local-sources-stage.py"),"cleanup"],
                                      env={**env,**extra},capture_output=True,text=True,timeout=4)
            self.assertNotEqual(invoke("tv-external-player").returncode,0)
            self.assertNotEqual(invoke("tv-live-guide-lifetime",GITHUB_SHA="6"*40).returncode,0)
            self.assertTrue(work.is_dir())
            cleaned=invoke("tv-live-guide-lifetime")
            self.assertEqual(cleaned.returncode,0,cleaned.stderr)
            self.assertIn("L04_OWNED_SIGNATURE_AND_APK_WORKSPACE_CLEAN",cleaned.stdout)
            self.assertFalse(work.exists());self.assertEqual(unrelated.read_bytes(),b"leave")

    def test_exact_runtime_dispatch_uses_single_arm64_stock_and_no_broad_other_lanes(self):
        source=ast.parse((MS/"tv-emulator-test.py").read_text())
        main=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=="isolated")
        branch=[n for n in ast.walk(main) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=="guide_lifetime"]
        self.assertEqual(len(branch),1)
        executed=ast.unparse(ast.Module(body=branch[0].body,type_ignores=[]))
        self.assertIn("guide-acceptance.py",executed)
        self.assertIn("local_apk, abi, local_pin",executed)
        for old in ("xray[","media_batch(","import_batch[","local_batch[","pins[abi]"):
            self.assertNotIn(old,executed)
        logo=[n for n in ast.walk(main) if isinstance(n,ast.If) and isinstance(n.test,ast.Name)
              and n.test.id=="guide_logo_render"]
        self.assertEqual(len(logo),1)
        narrowed=ast.unparse(ast.Module(body=logo[0].body,type_ignores=[]))
        self.assertIn("l06-ordinary-logo-stage.py",narrowed)
        self.assertIn("local_apk, abi, local_pin",narrowed)
        for old in ("xray[","media_batch(","import_batch[","local_batch[","pins[abi]"):
            self.assertNotIn(old,narrowed)
        self.assertEqual(CI["expected_abis"](CI["GUIDE_LIFETIME_VERSION"]),(ABI,))
        build=next(n for n in blocks() if "--package-guava" in n)
        self.assertIn("live-guide-lifetime",build)
        self.assertIn("--package-only --package-guava",build)
        sign=next(n for n in blocks() if "tv-test-apk.py assemble-l04" in n)
        self.assertIn("live-guide-lifetime",sign)
        self.assertIn('pair=tv-local-sources-work/pair',WORKFLOW.read_text())

    def test_v55_has_strict_order_and_no_untested_false_success(self):
        with TemporaryDirectory(prefix="l06-receipt-") as tmp:
            p=Path(tmp)
            r=CI["Receipt"](p/"checkpoint",WHO)
            r.start(regression=True,guide_lifetime=True)
            self.assertEqual(r.load()["v"],55)
            self.assertEqual(tuple(CI["expected_abis"](55)),(ABI,))
            self.assertEqual(CI["GUIDE_LIFETIME_STEPS"],D["STEPS"])
            with self.assertRaises(ValueError):
                CI["Receipt"](p/"wrong",WHO).start(regression=True,guide_lifetime=True,p10_only=True)
            with self.assertRaises(ValueError):r.install(ABI,"VERIFIED",apk_sha256=SHA)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
            r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=SHA)
            a,b=D["CASES"]
            with self.assertRaises(ValueError):r.case(ABI,b,"STARTED")
            r.case(ABI,a,"STARTED")
            r.local_phase(ABI,a,D["STEPS"][a][0])
            with self.assertRaises(ValueError):r.case(ABI,a,"VERIFIED")
            r.local_phase(ABI,a,D["STEPS"][a][1]);r.case(ABI,a,"VERIFIED")
            r.case(ABI,b,"STARTED");r.case(ABI,b,"NOT_RUN");r.finish()
            result=r.load();self.assertEqual(result["final"],"INCOMPLETE")
            blob=CI["encode"](result);self.assertLess(len(blob),8192);self.assertEqual(CI["decode"](blob,WHO),result)

    def test_fresh_two_cases_encode_exact_identity_with_only_one_json(self):
        with TemporaryDirectory(prefix="l06-positive-") as tmp:
            p=Path(tmp)
            record=CI["Receipt"](p/"checkpoint",WHO)
            record.start(regression=True,guide_lifetime=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):record.advance(phase)
            record.install(ABI,"STARTED");record.install(ABI,"VERIFIED",apk_sha256=SHA)
            for c in D["CASES"]:
                record.case(ABI,c,"STARTED")
                for step in D["STEPS"][c]:record.local_phase(ABI,c,step)
                record.case(ABI,c,"VERIFIED")
            record.finish()
            result=record.export(p/"deliverable","success")
            self.assertEqual(result["final"],"VERIFIED_TV_ARM64_GUIDE_LIFETIME")
            self.assertEqual(tuple(v.name for v in (p/"deliverable").iterdir()),("receipt.json",))

    def test_l06_actor_uses_one_typed_authority_and_observer_contract(self):
        from types import SimpleNamespace
        target=MS/"l06-logo-visible"
        entr=runpy.run_path(str(target/"l06-ordinary-logo-stage.py"))
        contract=entr["M"]
        png,observer=entr["PNG"],entr["OBS"]
        stock=contract["O"]
        rules=contract["T"]
        self.assertIs(png["F"],stock)
        self.assertIs(png["P"],rules)
        self.assertIs(observer["T"],rules)
        vals=(ABI,Path("/unexecuted-sdk"),SHA,WHO["run"],"1",WHO["source"],WHO["job"],True)
        scope=stock["Admission"](*vals)
        camera=lambda owner:png["camera"](owner,"emulator-5554",stock["PLATFORM"],
                              clock=lambda:100.,interfaces=lambda:("lo",))
        self.assertTrue(callable(camera(scope)))  # verifies only admission, no ADB call
        other=runpy.run_path(str(target/"logo-stock-admission.py"))["Admission"](*vals)
        with self.assertRaisesRegex(ValueError,"L06_LOGO_NAMED_STOCK_ADMISSION"):
            camera(other)
        def shell(*args,**ignored):
            responses={
               ("pidof","com.fongmi.android.tv"):"401",
               ("dumpsys","window"):"WINDOW MANAGER\n mCurrentFocus=Window{11a u0 com.fongmi.android.tv/.ui.activity.LiveActivity}\n",
               ("dumpsys","activity","activities"):"ACTIVITY MANAGER\n mResumedActivity: ActivityRecord{23b u0 com.fongmi.android.tv/.ui.activity.LiveActivity t3}\n",
               ("dumpsys","media_session"):"MEDIA SESSION SERVICE (dumpsys media_session)\n synthetic playback and owner."
            }
            return responses[args]
        parser=lambda *_:SimpleNamespace(owner=(401,10100,0),status="PLAYING",title="TITLE_MATCH",
            active=True,speed=1.,position=2300,updated=2500,record_tag="fixture-session")
        test=observer["Observer"]({"shell":shell},{"parse":parser},401,10100,
              lambda _:(1280,640),lambda *_:None,150.,162.,clock=lambda:100.)
        self.assertTrue(rules["known"](test.quick()))
        shadow=runpy.run_path(str(target/"focus-bounded-logo-pair.py"))
        self.assertFalse(shadow["known"](test.quick()))

    def test_bundled_logo_reads_keep_window_brackets_and_display(self):
        from types import SimpleNamespace
        target=MS/"l06-logo-visible"
        entr=runpy.run_path(str(target/"l06-ordinary-logo-stage.py"))
        obs=entr["OBS"]
        ld=runpy.run_path(str(target/"l06-logical-display.py"))
        package="com.fongmi.android.tv/.ui.activity.LiveActivity"
        w=f"WINDOWS\n mCurrentFocus=Window{{abc u0 {package}}}\n"
        a=f"ACTIVITY MANAGER\n mResumedActivity: ActivityRecord{{cee u0 {package} t3}}\n"
        media="MEDIA SESSION SERVICE (dumpsys media_session) owned fixture"
        parts=["401",w,a,media,"401",w,a]
        parser=lambda *_:SimpleNamespace(owner=(401,10100,0),status="PLAYING",title="TITLE_MATCH",
            active=True,speed=1.,position=2300,updated=2500,record_tag="fixture-session")
        checked=[]
        def block(*args,**kw):
            checked.append(args)
            self.assertEqual(args,("sh","-c",obs["QUICK_COMMAND"]))
            self.assertLessEqual(kw["timeout"],3)
            return obs["QUICK_MARK"].join(parts)
        actor=obs["Observer"]({"shell":block},{"parse":parser},401,10100,
            lambda _:(1280,720),lambda *_:None,150.,162.,clock=lambda:100.,bundled=True)
        self.assertEqual(actor.quick().record,"cee")
        for i,stale in [(4,"402"),(5,w.replace("abc","bad")),(6,a.replace("cee","deb"))]:
            good=parts[i]
            parts[i]=stale
            self.assertIsNone(actor.quick())
            parts[i]=good
        parts.pop()
        self.assertIsNone(actor.quick())
        self.assertEqual(len(checked),5)
        size="Physical size: 1280x720"
        win=("WINDOW MANAGER DISPLAY CONTENTS\n Display: mDisplayId=0 stacks=1\n"
             "  init=1280x720 320dpi cur=1280x720 app=1280x720 rng=720x720-1280x1280\n")
        def geometry(*args,**kw):
            self.assertEqual(args,("sh","-c",ld["DISPLAY_COMMAND"]))
            self.assertLessEqual(kw["timeout"],3)
            return ld["DISPLAY_MARK"].join([size,win])
        self.assertEqual(ld["read"]({"shell":geometry},104.,clock=lambda:100.,bundled=True),(1280,720))
        wrong=lambda *_args,**_kw:win
        with self.assertRaisesRegex(ValueError,"L06_DISPLAY_TRANSPORT_FRAME"):
            ld["read"]({"shell":wrong},104.,clock=lambda:100.,bundled=True)

    def test_bounded_owned_logo_uses_true_png_and_full_normal_focus(self):
        subprocess.run([sys.executable, "-I", "-B", str(MS/"l06-logo-visible/test-owned-logo-window.py")],
                       check=True, timeout=12)

    def test_real_media_parser_admits_only_l06_fixture0_with_full_owner(self):
        target=MS/"l06-logo-visible"
        actor=runpy.run_path(str(target/"l06-ordinary-logo-stage.py"))
        obs=actor["OBS"]; rules=actor["M"]["T"]
        proof=runpy.run_path(str(MS/"tv-ci-media-proof.py"))
        pkg="com.fongmi.android.tv"
        w=f"WINDOW MANAGER WINDOWS\n mCurrentFocus=Window{{abc u0 {pkg}/.ui.activity.LiveActivity}}\n"
        a=f"ACTIVITY MANAGER ACTIVITIES\n mResumedActivity: ActivityRecord{{cee u0 {pkg}/.ui.activity.LiveActivity t9}}\n"
        media=("MEDIA SESSION SERVICE (dumpsys media_session)\n"
               f"    fixture-session {pkg}/fixture-session (userId=0)\n"
               "      ownerPid=501, ownerUid=10100, userId=0\n"
               f"      package={pkg}\n"
               "      active=true\n"
               "      state=PlaybackState {state=3, position=2701, buffered position=4110, speed=1.0, updated=2371, actions=7, custom actions=[], active item id=0, error=null}\n"
               "      metadata: size=4, description=Fixture0, null, null\n")
        parts=["501",w,a,media,"501",w,a]
        def wire(*args,**kwargs):
            self.assertEqual(args,("sh","-c",obs["QUICK_COMMAND"]))
            return obs["QUICK_MARK"].join(parts)
        def current(parse):
            return obs["Observer"]({"shell":wire},{"parse":parse},501,10100,
                lambda _:(1280,720),lambda *_:None,90.,105.,clock=lambda:20.,bundled=True).quick()
        import re
        ordinary=static_functions({"d07_session"})
        ordinary.update(re=re,PKG=pkg,shell=lambda *_:media)
        self.assertEqual(ordinary["d07_session"](),("0",3,2701))
        self.assertEqual(proof["parse"](media,"Fixture0").title,"UNSCOPED_TITLE")
        self.assertIsNone(current(proof["parse"]))
        ident=current(proof["parse_l06_live_fixture"])
        self.assertTrue(rules["known"](ident))
        self.assertEqual((ident.pid,ident.window,ident.record,ident.media,ident.playing_title),
                         (501,"abc","cee","fixture-session","Fixture0"))
        prior=media.replace("Fixture0", "AtlasAdaptiveH")
        self.assertEqual(proof["parse"](prior,"AtlasAdaptiveH").title,"TITLE_MATCH")
        for denied in ("Fixture1","AtlasAdaptiveH","fixture0",None):
            self.assertEqual(proof["parse_l06_live_fixture"](media,denied).title,"UNSCOPED_TITLE")
        for invalid in (media.replace("Fixture0","Fixture1"),media.replace("10100","10101"),
                        media.replace("ownerPid=501","ownerPid=503"),media.replace("userId=0","userId=1"),
                        media.replace("active=true","active=false"),media.replace("state=3","state=2"),
                        media.replace("updated=2371","updated=0"),media.replace("speed=1.0","speed=1.5"),
                        media+media,media.replace("fixture-session", "")):
            parts[3]=invalid
            self.assertIsNone(current(proof["parse_l06_live_fixture"]))

    def test_new_logo_receipt_can_only_pass_after_finite_fact(self):
        case="L06_TWO_FOCUSED_LOGOS"
        step="L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE"
        with TemporaryDirectory(prefix="l06-visible-receipt-") as tmp:
            p=Path(tmp)
            r=CI["Receipt"](p/"checkpoint",WHO)
            r.start(regression=True,guide_logo_render=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
                r.advance(phase)
            r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=SHA)
            r.case(ABI,case,"STARTED")
            with self.assertRaises(ValueError):
                r.local_phase(ABI,case,"MATCHING_LOGO_BODY_NOT_PIXEL_PROOF")
            with self.assertRaises(ValueError):r.case(ABI,case,"VERIFIED")
            r.local_phase(ABI,case,step);r.case(ABI,case,"VERIFIED");r.finish()
            dest=p/"verified"
            q=r.export(dest,"success")
            self.assertEqual(q["final"],"VERIFIED_TV_ARM64_DUAL_LOGOS")
            self.assertEqual(q["identity"],WHO)
            self.assertLess((dest/"receipt.json").stat().st_size,8192)
            self.assertEqual(r.export(p/"failure","failure")["final"],"INCOMPLETE")

if __name__=="__main__":unittest.main(verbosity=2)
