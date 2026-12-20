"""Commons IO exact coordinate and original notice closure. No network or JAR execution."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from io import BytesIO
from tempfile import TemporaryDirectory
import ast,os,runpy,tempfile,unittest,warnings,zipfile

BASE=Path(__file__).resolve().parent
C=runpy.run_path(str(BASE/"tv-jupnp-checkout.py"))
R=runpy.run_path(str(BASE/"tv-preflight.py"))
# Import only the exact ordinary dependency layout and manifest functions.
# The standalone replay deliberately never loads compiler/native/test entry points.
tree=ast.parse((BASE/"tv-maven.py").read_text())
parts=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ("layout","manifest")]
assert [n.name for n in parts]==["manifest","layout"]
def no_other_input(*args,**kwargs):
    raise AssertionError("unapproved fallback or artifact")
M={"os":os,"Path":Path,"TemporaryDirectory":TemporaryDirectory,"ROOT":BASE.parents[1],"sha":R["TV"]["digest"],
   "require":R["require"],"JUPNP":runpy.run_path(str(BASE/"tv-jupnp-checkout.py")),
   "A":{"TV":{"NoRedirect":R["TV"]["NoRedirect"]}},"ORIGINS":{"central":C["CENTRAL"]},
   "read":no_other_input,"O":{"checked":no_other_input}}
exec(compile(ast.Module(body=parts,type_ignores=[]),str(BASE/"tv-maven.py"),"exec"),M)
CO=C["COMMONS_IO_COORD"]
NAME=CO.rsplit("/",1)[1]
URL=C["CENTRAL"]+CO
PIN="f41f7baacd716896447ace9758621f62c1c6b0a91d89acee488da26fc477c84f"
S=508826
LEGAL={"LICENSE.txt":b"Synthetic Apache license Version 2.0 only for host fixture",
       "NOTICE.txt":b"Synthetic Apache notice only for host fixture"}

def archive(mutation):
    out=BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("safe-fixture.txt","Synthetic test-file data, no Java class or code")
        for name,body in LEGAL.items():
            if mutation=="missing-member" and name=="NOTICE.txt":continue
            if mutation=="oversize" and name=="NOTICE.txt":body=b"Apache"+b"x"*32768
            if mutation=="wrong-license" and name=="LICENSE.txt":body=b"Other test text"
            z.writestr("META-INF/"+name,body)
            if mutation=="duplicate" and name=="NOTICE.txt":
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore",UserWarning)
                    z.writestr("META-INF/"+name,body)
    return out.getvalue()

def fail(*_a,**_kw):
    raise AssertionError("NO NETWORK FOR CHECKED-IN JAR")

class Scope(unittest.TestCase):
    def test_exact_current_lock_mapped_but_still_not_supplied(self):
        self.assertEqual(C["CHECKOUT"][CO],(NAME,S,PIN))
        self.assertEqual(C["compiler_coordinate"](NAME,URL),CO)
        self.assertEqual(C["maven_coordinate"](CO,"central"),CO)
        compiler=R["plan"]()
        maven=(BASE/"assemble-maven.lock").read_text().splitlines()
        metadata=(BASE/"app-media-modules.lock").read_text().splitlines()
        self.assertIn((PIN,NAME,URL,8),compiler)
        self.assertEqual((len(compiler),len(maven),len(metadata)),(122,835,17))
        self.assertEqual(sum(i.split()[0] in {r[0] for r in compiler} for i in maven),114)
        self.assertEqual((BASE/"assemble-maven.lock").read_text().splitlines().count(f"{PIN} {S} central {CO}"),1)
        with tempfile.TemporaryDirectory() as f:
            with self.assertRaisesRegex(C["Refused"],"^JUPNP_CHECKOUT_REQUIRED$"):
                C["read_checkout"](Path(f),PIN,S,coordinate=CO)

    def test_other_origin_or_coordinate_fails(self):
        for test in (lambda:C["compiler_coordinate"](NAME,"https://invalid.invalid/"+CO),
                     lambda:C["compiler_coordinate"]("different.jar",URL),
                     lambda:C["maven_coordinate"](CO,"google"),
                     lambda:C["maven_coordinate"]("elsewhere/"+NAME,"central"),
                     lambda:C["check_pin"]("c"*64,S,coordinate=CO),
                     lambda:C["check_pin"](PIN,S+1,coordinate=CO)):
            with self.subTest(call=test):
                with self.assertRaises(C["Refused"]):test()

    def one(self,mutation):
        with tempfile.TemporaryDirectory() as folder:
            w=Path(folder); repo=w/"repo"; base=repo/"m2"/CO
            base.parent.mkdir(parents=True); b=archive(mutation)
            if mutation=="bad-zip":b=b"not an archive"
            sha=sha256(b).hexdigest()
            if mutation=="file-symlink":
                src=w/"own-data";src.write_bytes(b);base.symlink_to(src)
            else:
                base.write_bytes(b if mutation!="wrong-digest" else b[:-1]+b"x")
            for n,d in LEGAL.items():
                f=base.parent/n
                if n=="NOTICE.txt":
                    if mutation=="missing-sidecar":continue
                    if mutation=="wrong-sidecar":d=b"same field but not the exact fixture notice"
                    if mutation=="sidecar-symlink":
                        src=w/"own-notice";src.write_bytes(d);f.symlink_to(src);continue
                f.write_bytes(d)
            calls=[]
            for namespace in (C,R["JUPNP"],M["JUPNP"]):
                namespace["CHECKOUT"][CO]=NAME,len(b),sha
            saved_r, saved_m=R["TV"]["REPO"],M["layout"].__globals__["ROOT"]
            R["TV"]["REPO"]=repo; M["layout"].__globals__["ROOT"]=repo
            gp=R["stage"].__globals__; oldplan=gp["plan"];oldopen=gp["build_opener"]
            gp["plan"]=lambda:[(sha,NAME,URL,8)]
            gp["build_opener"]=lambda *_:SimpleNamespace(open=fail)
            try:
                layout=M["layout"]
                stage=R["stage"]
                with patch("urllib.request.build_opener",return_value=SimpleNamespace(open=fail)):
                    if not mutation:
                        stage(w/"compiler")
                        digest=layout(w/"seed",w/"maven",{CO:(sha,len(b),"central")},fetch=True)
                        self.assertEqual((w/"compiler"/NAME).read_bytes(),b)
                        self.assertEqual((w/"maven"/CO).read_bytes(),b)
                        manifest=(w/"maven"/"SHA256SUMS").read_bytes()
                        self.assertEqual(manifest.decode().strip(),f"{sha}  {CO}")
                        self.assertEqual(digest,sha256(manifest).hexdigest())
                    else:
                        for call in (lambda:stage(w/"compiler"),
                                     lambda:layout(w/"seed",w/"maven",{CO:(sha,len(b),"central")},fetch=True)):
                            with self.assertRaisesRegex(ValueError,"^(COMMONS_IO|JUPNP)_CHECKOUT_"):
                                call()
                        self.assertFalse((w/"compiler").exists())
                        self.assertFalse((w/"maven").exists())
            finally:
                for namespace in (C,R["JUPNP"],M["JUPNP"]):namespace["CHECKOUT"][CO]=NAME,S,PIN
                R["TV"]["REPO"]=saved_r;M["layout"].__globals__["ROOT"]=saved_m
                gp["plan"]=oldplan;gp["build_opener"]=oldopen

    def test_original_notice_and_both_real_staging_paths(self):
        self.one("")

    def test_verified_original_in_both_normal_no_download_paths(self):
        root=BASE.parents[1]
        body=C["read_checkout"](root,PIN,S,coordinate=CO)
        self.assertEqual((len(body),sha256(body).hexdigest()),(S,PIN))
        with tempfile.TemporaryDirectory() as folder:
            w=Path(folder)
            fields=R["stage"].__globals__
            with patch.dict(fields,plan=lambda:[(PIN,NAME,URL,8)],
                            build_opener=lambda *_:SimpleNamespace(open=fail)):
                R["stage"](w/"compiler")
            with patch("urllib.request.build_opener",return_value=SimpleNamespace(open=fail)):
                digest=M["layout"](w/"none",w/"maven",{CO:(PIN,S,"central")},fetch=True)
            self.assertEqual((w/"compiler"/NAME).read_bytes(),body)
            self.assertEqual((w/"maven"/CO).read_bytes(),body)
            listing=(w/"maven"/"SHA256SUMS").read_bytes()
            self.assertEqual(listing.decode().splitlines(),[f"{PIN}  {CO}"])
            self.assertEqual(digest,sha256(listing).hexdigest())
        print("COMMONS_IO_CHECKOUT_REAL 508826",PIN,"compiler and Gradle, no network, no execution")

    def test_no_partial_or_untrusted_notice_materialization(self):
        for mutation in ("missing-member","oversize","wrong-license","duplicate","bad-zip",
                "file-symlink","sidecar-symlink","missing-sidecar","wrong-sidecar","wrong-digest"):
            with self.subTest(mutation=mutation):self.one(mutation)
if __name__=="__main__":unittest.main(verbosity=2)
