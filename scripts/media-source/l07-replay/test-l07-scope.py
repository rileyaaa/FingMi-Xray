"""Only the new ordinary stock Android reception scope; no device starts."""
import ast
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE=Path(__file__).resolve().parent; MS=HERE.parent; ROOT=MS.parents[1]
CI=runpy.run_path(str(MS/"tv-ci-receipt.py")); L=runpy.run_path(str(MS/"tv-ci-lane.py"))
J=runpy.run_path(str(HERE/"l07-edge-journey.py")); A=runpy.run_path(str(HERE/"l07-edge-acceptance.py"))
WHO={"attempt":"1","job":"android-test","run":"12345","source":"e"*40}
PIN="a"*64
ABI="arm64-v8a"
FLOW=ROOT/".github/workflows/fingmi593-tv-test.yml"
def mark(p,scope):
    where=p/".ac";where.mkdir(exist_ok=True)
    where.joinpath("fingmi593-tv-test").write_text("mode=full\nscope="+scope+"\nrun=20261219t225000z-01\n")
def blocks(flow):
    lines=flow.splitlines()
    for i,line in enumerate(lines):
        if line!="        run: |":continue
        result=[]
        for row in lines[i+1:]:
            if row and not row.startswith("          "):break
            result.append(row[10:])
        yield "\n".join(result)+"\n"

class Scope(unittest.TestCase):
    def test_only_exact_marker_accepted_and_package_kind_is_bound(self):
        with TemporaryDirectory(prefix="tv-l07-scope-") as d:
            p=Path(d)
            for scope,good in (("tv-live-replay-edges",True),("tv-live-replay-edges-tail",False),
                               ("tv-live-guide-lifetime",False),("tv-external-player",False)):
                mark(p,scope);self.assertIs(L["tv_live_replay_edges"](p),good)
            mark(p,"tv-live-replay-edges")
            self.assertTrue(L["tv_stock_with_helper_pack"](p))
            self.assertFalse(L["tv_stock_only_pack"](p))
            self.assertFalse(L["xray_probe"](p))
            self.assertFalse(L["tv_live_guide_lifetime"](p))
            self.assertFalse(L["tv_external_player"](p))

    def test_exact_ordinary_workflow_selector_and_package_stages(self):
        truth=FLOW.read_text(); stages=list(blocks(truth))
        self.assertEqual(truth.count("    paths: ['.ac/fingmi593-tv-test']"),1)
        self.assertEqual(truth.count("actions/upload-artifact"),1)
        self.assertIn("tv-synth-export/receipt.json",truth)
        self.assertNotIn("workflow_dispatch:",truth)
        for body in stages:subprocess.run(["bash","-n"],input=body,text=True,check=True,timeout=3)
        selector=next(b for b in stages if 'printf \x27mode=%s\\n\x27' in b)
        with TemporaryDirectory(prefix="tv-l07-workflow-") as d:
            p=Path(d); target=p/"scripts/media-source";target.mkdir(parents=True)
            shutil.copyfile(MS/"tv-ci-lane.py",target/"tv-ci-lane.py")
            out=p/"output"
            def select(scope,attempt):
                mark(p,scope);out.write_text("")
                env={**os.environ,"GITHUB_RUN_ATTEMPT":attempt,"GITHUB_OUTPUT":str(out)}
                state=subprocess.run(["bash","-c",selector],cwd=p,env=env,text=True,capture_output=True,timeout=4)
                return state.returncode,out.read_text().splitlines()
            self.assertEqual(select("tv-live-replay-edges","1"),(0,["local_sources=true","mode=full"]))
            self.assertNotEqual(select("tv-live-replay-edges","2")[0],0)
            self.assertEqual(select("tv-live-guide-lifetime","1"),(0,["local_sources=true","mode=full"]))
        for s in ("--package-only --package-guava","--stage-package","tv-test-apk.py assemble-l04","pair=tv-local-sources-work/pair"):
            step=next(b for b in stages if s in b)
            self.assertIn("live-replay-edges",step)
        reason=next(b for b in stages if "test-l07-edge-journey.py" in b)
        r=reason.split("if grep -Fxq 'scope=tv-live-replay-edges'",1)[1].split("\n  exit 0\n",1)[0]
        self.assertEqual(r.count("python3"),3)
        self.assertNotIn("native",r.lower())

    def test_exact_runner_dispatch_does_not_run_older_actions(self):
        tree=ast.parse((MS/"tv-emulator-test.py").read_text())
        function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="isolated")
        selected=[getattr(node.test,"id",None) for node in ast.walk(function) if isinstance(node,ast.If)]
        self.assertEqual(selected.count("replay_edges"),1)
        tests=next(x for x in ast.walk(function) if isinstance(x,ast.If) and getattr(x.test,"id",None)=="replay_edges")
        code=ast.unparse(ast.Module(body=tests.body,type_ignores=[]))
        self.assertIn("l07-edge-acceptance.py",code)
        self.assertIn("local_apk, abi, local_pin",code)
        self.assertNotIn("xray",code)
        self.assertNotIn("guide_batch",code)
        self.assertEqual(CI["expected_abis"](56),(ABI,))

    def test_new_receipt_keeps_partial_cases_separate_and_exports_only_json(self):
        for completed,job in ((True,"success"),(True,"failure"),(False,"success")):
            with self.subTest(completed=completed,job=job),TemporaryDirectory(prefix="tv-l07-receipt-") as d:
                result=Path(d); path=result/"work"
                r=CI["Receipt"](path,WHO)
                r.start(regression=True,replay_edges=True)
                self.assertEqual(r.load()["v"],56)
                self.assertEqual(CI["REPLAY_EDGES_STEPS"],dict(zip(A["CASES"],(J["EMPTY"],J["ARCHIVE"]),strict=True)))
                with self.assertRaises(ValueError):CI["Receipt"](result/"wrong",WHO).start(regression=True,guide_lifetime=True,replay_edges=True)
                with self.assertRaises(ValueError):r.install(ABI,"VERIFIED",apk_sha256=PIN)
                for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
                r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=PIN)
                for case,phases in CI["REPLAY_EDGES_STEPS"].items():
                    r.case(ABI,case,"STARTED")
                    with self.assertRaises(ValueError):r.case(ABI,case,"VERIFIED")
                    with self.assertRaises(ValueError):r.local_phase(ABI,case,phases[-1])
                    work=phases if (completed or case==A["CASES"][0]) else phases[:-1]
                    for x in work:r.local_phase(ABI,case,x)
                    r.case(ABI,case,"VERIFIED" if work==phases else "ASSERTION_NOT_MET")
                r.finish()
                receipt=r.export(result/"export",job)
                expected="VERIFIED_TV_ARM64_REPLAY_EDGES" if completed and job=="success" else "INCOMPLETE"
                self.assertEqual(receipt["final"],expected)
                self.assertEqual(tuple(x.name for x in (result/"export").iterdir()),("receipt.json",))
                b=(result/"export"/"receipt.json").read_bytes()
                self.assertLess(len(b),8192);self.assertEqual(CI["decode"](b,WHO),receipt)

if __name__=="__main__":unittest.main(verbosity=2)
