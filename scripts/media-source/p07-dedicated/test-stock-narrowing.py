"""Project the unchanged present signer CLI with an inert assemble callback."""
import argparse,ast,hashlib,os,pathlib,runpy,subprocess,tempfile,textwrap,unittest
from unittest.mock import patch
D=pathlib.Path(__file__).resolve().parent.parent
W=D.parents[1]/".github/workflows/fingmi593-tv-test.yml"
S=D/"tv-test-apk.py"
SIGNER="13561e1070e8e03ef92d1349fddec6b1ff7b69d3"

def mark(root,scope):
    (root/".ac").mkdir(exist_ok=True)
    (root/".ac/fingmi593-tv-test").write_text("mode=full\nscope="+scope+"\nrun=20261222t054300z-01\n")
def lane_dispatch(yml):
    body=yml.split("      - name: Assemble both TV test ABIs offline",1)[1].split("        run: |\n",1)[1]
    normalized=textwrap.dedent(body.split("          python3 -I -B - <<",1)[0])
    assert "--runner" not in normalized
    return 'python3(){ test "$4" = scripts/media-source/tv-test-apk.py; printf "%s\\n" "$5"; }\n'+normalized
class Narrow(unittest.TestCase):
    def cli(self,project,stage,work,sdk,lanes):
        b=S.read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(b)}\x00".encode()+b).hexdigest(),SIGNER)
        tree=ast.parse(b)
        main=next(s for s in tree.body if isinstance(s,ast.If) and "__main__" in ast.unparse(s.test))
        execute=compile(ast.Module(body=main.body,type_ignores=[]),str(S),"exec")
        selected=[]
        def need(ok,reason):
            if not ok:raise ValueError(reason)
        api={"argparse":argparse,"Path":pathlib.Path,"os":os,"A":{"ROOT":project},"require":need,
             "module":lambda n:lanes if n=="ci-lane" else self.fail(n),
             "assemble":lambda *a,**k:selected.append((a,k))}
        with patch("sys.argv",[S.name,stage]),patch.dict(os.environ,RUNNER_TEMP=str(work),ANDROID_HOME=str(sdk)):
            exec(execute,api)
        return selected
    def test_existing_marker_routes_only_unchanged_stock_pack(self):
        lanes=runpy.run_path(str(D/"tv-ci-lane.py"))
        with tempfile.TemporaryDirectory() as directory:
            p=pathlib.Path(directory);repo=p/"project";work=p/"runner";sdk=p/"sdk"
            for n in (repo,work,sdk):n.mkdir()
            yml=W.read_text();body=lane_dispatch(yml)
            for scope,stage,flags in (("tv-focused-timebar","assemble-import",{"media":True,"hls_only":False,"live_import":True}),
              ("tv-settings-prefs","assemble-import",{"media":True,"hls_only":False,"live_import":True}),
              ("tv-dual-subtitles","assemble-l04",{"media":True,"hls_only":False,"local_sources":True})):
                with self.subTest(scope=scope):
                    mark(repo,scope)
                    got=subprocess.run(["/usr/bin/bash","-c",body],cwd=repo,check=True,capture_output=True,text=True)
                    self.assertEqual(got.stdout.strip(),stage)
                    self.assertEqual(self.cli(repo,stage,work,sdk,lanes),[((work/"test-inputs",sdk),flags)])
            mark(repo,"tv-focused-timebar")
            with self.assertRaisesRegex(ValueError,"L04_SIGN_SCOPE"):self.cli(repo,"assemble-l04",work,sdk,lanes)
            with self.assertRaisesRegex(ValueError,"L04_SIGN_SCOPE"):self.cli(repo,"assemble",work,sdk,lanes)
            runner=ast.parse((D/"tv-emulator-test.py").read_text())
            fn=next(t for t in runner.body if isinstance(t,ast.FunctionDef) and t.name=="isolated")
            stock=[n for n in ast.walk(fn) if isinstance(n,ast.If) and "p07_dedicated" in ast.unparse(n.test)
                and any("stock_only=True" in ast.unparse(x) for x in n.body)]
            self.assertEqual(len(stock),1)
            self.assertTrue(any(isinstance(n,ast.If) and ast.unparse(n.test)=="p07_dedicated"
                and "failures.extend(batch(" in ast.unparse(n.body[0]) for n in ast.walk(fn)))
if __name__=="__main__":unittest.main(verbosity=2)
