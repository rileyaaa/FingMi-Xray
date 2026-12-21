#!/usr/bin/env python3
"""True socket/HTTP transfer using the previously validated normal VOD test server."""
import hashlib,http.client,pathlib,runpy,sys,unittest
from types import SimpleNamespace
D=pathlib.Path(__file__).resolve().parent
ROOT=pathlib.Path(sys.argv[1]).resolve()
asset,mp4=map(pathlib.Path,sys.argv[2:]);sys.argv=[sys.argv[0]]
def verified(filename,pin):
    f=ROOT/filename;b=f.read_bytes()
    assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==pin
    return runpy.run_path(str(f))
V=verified("tv-ci-vod.py","b19c2649afbb11804241f8d5191d5e21d24626e8")
F=verified("tv-ci-format-pair.py","e514a909841cfcfc7b83abc927316fcb6bad22c7")
A=runpy.run_path(str(D/"asset.py"))
input=asset.read_bytes()
pin=hashlib.sha256(input).hexdigest()
assert A["validate"](input,len(input),pin)
assert A["ASSET"]==V["MEDIA"][1]
companion=mp4.read_bytes()
assert companion[4:8]==b"ftyp" and 128<=len(companion)<=65536 # finite, known synthetic control
# obsolete fixed-host mp4: hashlib.sha256(companion).hexdigest()=="179284203444698ae7ccddd7a4403f53d923e07dd6cab27e67d67b0488f7c8f8"
class Adb:
    def __init__(self):self.owned=None
    def call(self,*cmd,timeout,check=True):
        if cmd==("reverse","--list"):return "(reverse) "+self.owned+" "+self.owned if self.owned else ""
        if len(cmd)==4 and cmd[:2]==("reverse","--no-rebind") and cmd[2]==cmd[3] and self.owned is None:
            self.owned=cmd[2];return ""
        if cmd==("reverse","--remove",self.owned):
            self.owned=None;return ""
        raise AssertionError(cmd)
class Test(unittest.TestCase):
    def cat(self,sample):
        adb=Adb()
        def require(ok,label):
            if not ok:raise AssertionError(label)
        with F["catalog"]({"require":require,"adb":adb.call},V,companion,input,A["InitialCoverage"]) as (host,guard):
            port=int(host.rsplit(":",1)[1])
            sample(port,guard)
        self.assertIsNone(adb.owned)
    def http(self,port,verb="GET",span=None,path=None):
        con=http.client.HTTPConnection("127.0.0.1",port=port,timeout=3)
        con.request(verb,path or A["ASSET"],headers={} if span is None else {"Range":span})
        r=con.getresponse(); data=r.read(); kind=r.getheader("Content-Type");con.close()
        return r.status,data,kind
    def test_two_fresh_spans_and_wrong_route(self):
        def verify(p,g):
            g.arm()
            self.assertEqual(self.http(p,path="/not-the-fixture.mkv")[0],404)
            self.assertFalse(g.proved_initial_body())
            stop=A["INITIAL_BYTES"]
            zip2=self.http(p,span=f"bytes={stop//2}-{stop-1}")
            self.assertFalse(g.proved_initial_body())
            zip1=self.http(p,span=f"bytes=0-{stop//2-1}")
            self.assertEqual((zip1[0],zip1[2],zip2[0]),(206,"video/x-matroska",206))
            self.assertEqual(zip1[1]+zip2[1],input[:stop])
            self.assertTrue(g.proved_initial_body())
        self.cat(verify)
    def test_head_and_far_range_not_initial(self):
        def verify(p,g):
            g.arm()
            self.assertEqual(self.http(p,verb="HEAD")[0],200)
            self.assertFalse(g.proved_initial_body())
            self.assertEqual(self.http(p,span="bytes=29999999-30000000")[0],416)
            self.assertEqual(self.http(p,span="bytes=1000000-1400000")[0],206)
            self.assertFalse(g.proved_initial_body())
        self.cat(verify)
    def test_stale_real_fetch_before_action(self):
        def verify(p,g):
            self.assertEqual(self.http(p,span="bytes=0-8191")[0],206)
            with self.assertRaisesRegex(ValueError,"EARLY"):g.arm()
            self.assertFalse(g.proved_initial_body())
        self.cat(verify)
    def test_wrong_bytes_never_attested(self):
        self.assertFalse(A["validate"](input,len(input),"0"*64))
        self.assertFalse(A["validate"](input,len(input)-1,pin))
unittest.main(verbosity=2)
