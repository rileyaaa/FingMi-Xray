"""Exact checked production source reader, using only real public archives and local doubles."""
import ast
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from types import SimpleNamespace as N
import os,re,runpy,shutil,stat,tempfile,unittest
D=Path(__file__).resolve().parent
NAME="libudfread-1.2.0.tar.xz"

def project(root):
    source=(D/"build-mpv.py").read_text()
    tree=ast.parse(source)
    keys={"FRIBIDI_CHECKOUT","FRIBIDI_BYTES","UDFREAD_CHECKOUT","UDFREAD_BYTES"}
    keep=[p for p in tree.body if isinstance(p,ast.Assign) and any(isinstance(k,ast.Name) and k.id in keys for k in p.targets)
          or isinstance(p,ast.FunctionDef) and p.name in {"locked_checkout","inputs"}]
    assert len(keep)==6
    calls=[]
    class End(Exception):pass
    def req(ok,msg):
        if not ok:raise ValueError(msg)
    def checked(data,pin,name):
        req(sha256(data).hexdigest()==pin,"HASH_MISMATCH")
        return data
    def call(argv):
        calls.append(argv)
        if argv[:2]==["dpkg-deb","--fsys-tarfile"]:raise End()
        if argv[0]=="curl":raise ConnectionError("fixture: official DNS unavailable")
        raise AssertionError("unexpected command")
    g=dict(HERE=root,LOCK=root/"mpv.lock",FONT="synthetic-font.deb",os=os,stat=stat,re=re,
           checked=checked,require=req,subprocess=N(check_output=call))
    exec(compile(ast.Module(keep,[]),"<exact source selection>", "exec"),g)
    return g,calls,End

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.stash=self.root/"locked-upstream";self.stash.mkdir()
        self.g,self.calls,self.End=project(self.root)
        self.row=self.g["UDFREAD_CHECKOUT"];self.take=self.g["locked_checkout"]
        self.size=self.g["UDFREAD_BYTES"]
        self.actual=(D/"locked-upstream"/NAME).read_bytes()
        self.assertEqual((sha256(self.actual).hexdigest(),len(self.actual)),(self.row[0],self.size))
        self.assertEqual((D/"disc.lock").read_text().splitlines()[0]," ".join(self.row))
        self.file=self.stash/NAME
        self.file.write_bytes(self.actual)
        (self.root/"mpv.lock").write_text("")
        (self.root/"disc.lock").write_text(" ".join(self.row)+"\n")
    def take_disc(self,*r):
        return self.take(*(r or self.row),spec=self.row,count=self.size,label="UDFREAD")
    def build_inputs(self,name,source=None):
        p=self.root/name;p.mkdir()
        with redirect_stdout(StringIO()) as buf:
            with self.assertRaises(self.End):self.g["inputs"](p,source)
        self.assertEqual((p/"inputs"/NAME).read_bytes(),self.actual)
        return buf.getvalue()
    def test_original_on_disk_matches_pins(self):
        self.assertEqual(self.take_disc(),self.actual)
        self.assertIn("MPV_SOURCE_CHECKOUT "+NAME,self.build_inputs("native"))
        self.assertEqual([x[0] for x in self.calls],["dpkg-deb"])
    def test_missing_tries_only_same_digest_url(self):
        self.file.unlink()
        self.assertIsNone(self.take_disc())
        p=self.root/"n";p.mkdir()
        with self.assertRaisesRegex(ConnectionError,"official DNS unavailable"):self.g["inputs"](p,None)
        self.assertEqual(len(self.calls),1)
        self.assertEqual((self.calls[0][0],self.calls[0][-1]),("curl",self.row[-1]))
    def test_bad_bytes_stops_without_network(self):
        self.file.write_bytes(bytes(self.size))
        with self.assertRaisesRegex(ValueError,"HASH_MISMATCH"):self.take_disc()
        p=self.root/"corrupt";p.mkdir()
        with self.assertRaisesRegex(ValueError,"HASH_MISMATCH"):self.g["inputs"](p,None)
        self.assertEqual(self.calls,[])
    def test_exact_size_and_source_scope(self):
        self.file.write_bytes(self.actual+b"\0")
        with self.assertRaisesRegex(ValueError,"UDFREAD_CHECKOUT_SIZE"):self.take_disc()
        self.assertIsNone(self.take_disc(self.row[0],self.row[1],"https://not-the-origin.invalid/file"))
        self.assertIsNone(self.take_disc("0"*64,self.row[1],self.row[2]))
        self.assertEqual(self.calls,[])
    def test_regular_nofollow_and_offline_priority(self):
        offline=self.root/"prior-files";offline.mkdir();shutil.copyfile(self.file,offline/NAME)
        self.file.unlink();self.file.symlink_to(offline/NAME)
        with self.assertRaisesRegex(ValueError,"UDFREAD_CHECKOUT_FILE"):self.take_disc()
        self.assertNotIn("MPV_SOURCE_CHECKOUT",self.build_inputs("offline",offline))
        self.assertEqual([x[0] for x in self.calls],["dpkg-deb"])
    def test_fifo_and_parent_link_refused(self):
        self.file.unlink();os.mkfifo(self.file)
        with self.assertRaisesRegex(ValueError,"UDFREAD_CHECKOUT_SIZE"):self.take_disc()
        self.file.unlink()
        self.stash.rmdir();self.stash.symlink_to(self.root,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,"UDFREAD_CHECKOUT_DIRECTORY"):self.take_disc()
        self.assertEqual(self.calls,[])
    def test_real_fribidi_is_unchanged(self):
        p=D/"locked-upstream"/self.g["FRIBIDI_CHECKOUT"][1]
        f=(self.stash/p.name);shutil.copyfile(p,f)
        self.assertEqual(self.take(*self.g["FRIBIDI_CHECKOUT"]),p.read_bytes())
        self.assertEqual(self.take_disc(),self.actual)

if __name__=="__main__":unittest.main(verbosity=2)
