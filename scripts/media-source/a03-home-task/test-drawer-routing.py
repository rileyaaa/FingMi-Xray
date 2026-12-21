"""Exact marker/attempt routing and real Bash dependency-skip for private A03."""
from pathlib import Path
import ast,contextlib,io,os,re,runpy,shutil,subprocess as sp,tempfile,textwrap,unittest

D=Path(__file__).resolve().parent.parent
ROOT=D.parents[1]
LANES=runpy.run_path(str(D/"tv-ci-lane.py"))
CI=runpy.run_path(str(D/"tv-ci-receipt.py"))
Y=(ROOT/".github/workflows/fingmi593-tv-test.yml").read_text()
NEW="tv-home-apps-reentry"
OLD="tv-home-task-recreate"

def commands(name):
    anchor="      - name: "+name+"\n"
    b=Y.split(anchor,1)[1].split("\n      - ",1)[0]
    a=b.split("        run: |\n",1)[1]
    return textwrap.dedent(a)

def marker(folder,scope):
    data=f"mode=full\nscope={scope}\nrun=20261221t100000z-01\n".encode("ascii")
    target=folder/".ac/fingmi593-tv-test"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    return data

def section(m,n, folder, *, attempt="1"):
    exe=shutil.which("bash")
    out=folder/"github-output"
    out.unlink(missing_ok=True)
    rc=sp.run((exe,"-c",commands(n)),cwd=folder,capture_output=True,text=True,
              env={**os.environ,"GITHUB_RUN_ATTEMPT":attempt,"GITHUB_OUTPUT":str(out)},timeout=5)
    return rc,out.read_text() if out.is_file() else ""

class Route(unittest.TestCase):
    def test_explicit_scopes_orthogonal_old_audio_and_native(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for scope,want,older in ((OLD,False,True),(NEW,True,False),("tv-p06-track-pick",False,False)):
                with self.subTest(scope=scope):
                    marker(root,scope)
                    self.assertEqual(LANES["tv_home_apps_reentry"](root),want)
                    self.assertEqual(LANES["tv_home_task_recreate"](root),older)
                    self.assertEqual(LANES["tv_stock_only_pack"](root),want or older)
                    self.assertEqual(LANES["tv_stock_with_helper_pack"](root),not(want or older))
                    self.assertFalse(LANES["xray_probe"](root))
            marker(root,NEW+"-x")
            with self.assertRaisesRegex(ValueError,"TV_TEST_MODE_REQUIRED"):
                LANES["select_mode"](root)
    def test_runner_mode_is_exact_and_one_app_fact(self):
        source=D/"tv-emulator-test.py"
        mod=ast.parse(source.read_text())
        f=next(n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name=="regression_version")
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            ns={"CI":CI,"LANES":LANES,"Path":Path,"__file__":str(root/"scripts/media-source/tv-emulator-test.py"),
                "tv_regression_mode":lambda mode: mode=="full"}
            exec(compile(ast.Module(body=[f],type_ignores=[]),str(source),"exec"),ns)
            for scope,want in ((OLD,77),(NEW,81),("tv-p06-track-pick",80)):
                marker(root,scope)
                self.assertEqual(ns["regression_version"]("full"),want)
                self.assertIsNone(ns["regression_version"]("synthetic-media"))
            self.assertEqual(CI["expected_abis"](81),("arm64-v8a",))
            self.assertEqual(CI["case_order"](81),("A03_HOME_APPS_REENTRY",))
            self.assertEqual(CI["SCOPED_STEPS"][81]["A03_HOME_APPS_REENTRY"],("A03_RECREATED_FROM_NORMAL_LAUNCHER_ICON",))
    def test_actual_bash_attempt_pin_and_no_host_package(self):
        lane="Select exactly one lane from the existing marker"
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);p=root/"scripts/media-source"
            p.mkdir(parents=True);shutil.copy(D/"tv-ci-lane.py",p)
            marker(root,NEW)
            good,out=section("launcher",lane,root)
            self.assertEqual(good.returncode,0,good.stderr)
            self.assertIn("TV_TEST_ARM64_HOME_APPS_REENTRY",good.stderr)
            self.assertEqual(set(out.splitlines()),{"mode=full","local_sources=true","v04_prepare_first=true"})
            bad,no=section("launcher",lane,root,attempt="2")
            self.assertNotEqual(bad.returncode,0)
            self.assertEqual(no,"")
            prep,_=section("launcher","Prepare generator for synthetic PCM, subtitle and video fixtures",root)
            self.assertEqual(prep.returncode,0,prep.stderr)
            self.assertIn("no external media or host package",prep.stdout)
    def test_reviewed_pack_and_cleanup_remain_same_flow(self):
        bash=shutil.which("bash")
        scripts=[]
        for step in re.split(r"(?m)^      - ",Y)[1:]:
            run=re.search(r"(?m)^        run: (.+)$",step)
            if run is None:continue
            if run[1]=="|":
                body=re.match(r"\n((?:          .*\n|\n)+)",step[run.end():])
                self.assertIsNotNone(body)
                scripts.append(body[1])
            else:scripts.append(run[1])
        self.assertEqual(len(scripts),len(re.findall(r"(?m)^        run:",Y)))
        self.assertEqual(len(scripts),21)
        for part in scripts:
            p=sp.run((bash,"-n"),input=textwrap.dedent(part),text=True,capture_output=True,timeout=4)
            self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(Y.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json"),1)
        self.assertEqual(Y.split("permissions:")[0],'''name: TV 593 isolated Android test (no release)
"on":
  push:
    branches: [FingMi-Xray_5.9.3-clean]
    paths: ['.ac/fingmi593-tv-test']
''')
        checks=[]
        for l in Y.splitlines():
            if "home-(task-recreate|apps-reentry)" in l:
                m=re.search(r"grep -Eqx 'scope=tv-[^']+' [.]ac/fingmi593-tv-test",l)
                self.assertIsNotNone(m)
                checks.append(m[0])
        self.assertEqual(len(checks),8)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for scope in (NEW,OLD):
                marker(root,scope)
                for guard in checks:
                    self.assertEqual(sp.run((bash,"-c",guard),cwd=root,timeout=4).returncode,0)
        for expected in ("build-mpv.py","--stage-package","assemble-import","tv-local-sources-work/pair"):
            self.assertTrue(any(expected in b and "home-(task-recreate|apps-reentry)" in b for b in scripts),expected)

if __name__=="__main__":unittest.main(verbosity=2)
