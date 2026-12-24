"""Offline coverage: exact public source checkout and the ordinary prepare entry point."""
import ast, hashlib, importlib.util, io, os, shutil, tarfile, tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("derived", HERE / "tv-ci-derived-sources.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)


def lock_for(name, body, sized=True):
    return ("%s %s %s%s\n" % (hashlib.sha256(body).hexdigest(),
             hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest(),
             (str(len(body))+" ") if sized else "", name)).encode()


class Intake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.seed = self.root / "source"
        self.lock = self.root / "test.lock"
        self.a = self.seed / "a.txt"
        self.b = self.seed / "child/b.txt"
        self.b.parent.mkdir(parents=True)
        self.a.write_bytes(b"abc")
        self.b.write_bytes(b"xyz")
        self.lock.write_bytes(lock_for("a.txt", b"abc") + lock_for("child/b.txt", b"xyz"))
        self.pin = hashlib.sha256(self.lock.read_bytes()).hexdigest()

    def verify(self, seed=None, pin=None):
        return D.verified_seed(seed or self.seed, self.lock, pin or self.pin, 2, True)

    def test_complete(self):
        self.assertEqual(self.verify(), self.seed)

    def test_missing(self):
        self.b.unlink()
        with self.assertRaises(ValueError): self.verify()

    def test_modified_same_size(self):
        self.a.write_bytes(b"zzz")
        with self.assertRaises(ValueError): self.verify()

    def test_extra_file(self):
        (self.seed / "extra").write_text("unlocked")
        with self.assertRaises(ValueError): self.verify()

    def test_extra_directory(self):
        (self.seed / "extra").mkdir()
        with self.assertRaises(ValueError): self.verify()

    def test_link_with_correct_bytes(self):
        self.a.unlink()
        target = self.root / "displaced.txt"
        target.write_bytes(b"abc")
        self.a.symlink_to(target)
        with self.assertRaises(ValueError): self.verify()

    def test_seed_link(self):
        p = self.root / "link"
        p.symlink_to(self.seed)
        with self.assertRaises(ValueError): self.verify(p)

    def test_changed_lock(self):
        self.lock.write_bytes(self.lock.read_bytes()+b"\n")
        with self.assertRaises(ValueError): self.verify()

    def test_path_traversal_locked_row(self):
        self.lock.write_bytes(lock_for("../a.txt", b"abc") + lock_for("child/b.txt", b"xyz"))
        with self.assertRaises(ValueError): self.verify(pin=hashlib.sha256(self.lock.read_bytes()).hexdigest())

    def test_duplicate_locked_row(self):
        self.lock.write_bytes(lock_for("a.txt", b"abc")*2)
        with self.assertRaises(ValueError): self.verify(pin=hashlib.sha256(self.lock.read_bytes()).hexdigest())

    def test_legacy_no_size_rtmp_lock(self):
        self.lock.write_bytes(lock_for("a.txt", b"abc", False)+lock_for("child/b.txt",b"xyz",False))
        self.assertEqual(D.verified_seed(self.seed,self.lock,hashlib.sha256(self.lock.read_bytes()).hexdigest(),2,False),self.seed)


class Prepare(unittest.TestCase):
    def build(self, source, failed=False):
        node, = [x for x in ast.parse(source).body if isinstance(x,ast.FunctionDef) and x.name=="prepare"]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); root=p/"inputs"; (p/"tv-compiler-inputs").mkdir()
            seeds={k:p/k for k in ("rtmp","sardine","nanojson","nanojson_license")}
            events=[]
            def checkout():
                events.append("CHECKOUT")
                if failed: raise ValueError("bad source")
                return seeds
            def download(url, file, pin):
                events.append("DOWNLOAD")
                if url=="jbr":
                    with tarfile.open(file, "w:gz") as z:
                        f=tarfile.TarInfo("jdk"); f.type=tarfile.DIRTYPE; z.addfile(f)
                else: file.write_bytes(b"zip")
            def check(i,msg): 
                if not i: raise ValueError(msg)
            def rebuild_r(out, seed, **kw):
                if seed!=seeds["rtmp"]: raise ValueError("RTMP_CHECKOUT_REQUIRED")
                events.append("RTMP")
            def rebuild_s(out, seed, *args):
                if seed!=seeds["sardine"]: raise ValueError("SARDINE_CHECKOUT_REQUIRED")
                events.append("SARDINE")
            def rebuild_n(m2, seed, license, out):
                if (seed,license)!=(seeds["nanojson"],seeds["nanojson_license"]): raise ValueError("NANOJSON_CHECKOUT_REQUIRED")
                events.append("NANOJSON")
            ns=dict(HERE=p, runpy=SimpleNamespace(run_path=lambda path:{"checkout":checkout}),
                    require=check, tarfile=tarfile, JBR_URL="jbr", JBR="jbrpin", GRADLE_URL="gradle",
                    download=download, read=lambda *args:b"", sha=lambda *args:"sha", inventory=lambda:{},
                    shutil=shutil, MIRROR="mirror", A={"GRADLE":"pin","MODS":"pin"},
                    M={"toolchain":lambda *args:{"ok":True},"layout":lambda *args,**kw:"mirror",
                       "missing_metadata":lambda *args:False,"variant_names":lambda *args:None},
                    R={"rebuild":rebuild_r}, S={"rebuild":rebuild_s},
                    N={"build":rebuild_n,"DEFAULT_LICENSE":p/"old-license"},
                    receipt=lambda *args:{"sha256":"sha"})
            exec(compile(ast.Module(body=[node],type_ignores=[]),"<exact-prepare>","exec"),ns)
            try:
                ns["prepare"](root,p/"sdk")
            except ValueError:
                return events,root.exists(),False
            return events,root.exists(),True

    def test_real_prepare_projection_order_and_all_three(self):
        src=(HERE/"tv-test-apk.py").read_text()
        e,built,ok=self.build(src)
        self.assertTrue(ok and built)
        self.assertEqual(e,["CHECKOUT","DOWNLOAD","DOWNLOAD","RTMP","SARDINE","NANOJSON"])

    def test_checkout_failure_before_any_download(self):
        src=(HERE/"tv-test-apk.py").read_text()
        e,built,ok=self.build(src,True)
        self.assertFalse(ok or built)
        self.assertEqual(e,["CHECKOUT"])

    def test_old_network_route_is_not_accepted(self):
        src=(HERE/"tv-test-apk.py").read_text()
        old=src.replace('    locked_sources = runpy.run_path(str(HERE / "tv-ci-derived-sources.py"))["checkout"]()\n','')
        old=old.replace('locked_sources["rtmp"]','None').replace('locked_sources["sardine"]','None').replace('locked_sources["nanojson"]','None').replace('locked_sources["nanojson_license"]','N["DEFAULT_LICENSE"]')
        e,built,ok=self.build(old)
        self.assertTrue(built)
        self.assertFalse(ok)
        self.assertEqual(e,["DOWNLOAD","DOWNLOAD"])


if __name__=="__main__":
    unittest.main(verbosity=2)
