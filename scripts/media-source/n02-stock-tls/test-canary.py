"""Real TLS and tiny generated H.264; no Android or trust-store changes."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import runpy
import socket
import ssl
import subprocess as sp
import tempfile
import time
import unittest
from urllib.request import HTTPSHandler,ProxyHandler,build_opener
from urllib.error import URLError,HTTPError
R=runpy.run_path(str(Path(__file__).with_name("tls_canary.py")))
def cmd(*a):
    r=sp.run(a,check=False,stdout=sp.PIPE,stderr=sp.PIPE,timeout=12)
    if r.returncode:raise ValueError("N02_LOCAL_GENERATION")
def fixture(path):
    ca=path/"ca.pem"; cap=path/"ca.key"; cert=path/"fixture.pem"; key=path/"fixture.key"
    csr=path/"fixture.csr"; cfg=path/"extensions"; exp=path/"expired.pem"; other=path/"wrong.pem"
    cmd("/usr/bin/openssl","req","-new","-newkey","rsa:2048","-x509","-nodes","-days","1",
        "-subj","/CN=Atlas synthetic TLS test root", "-addext","basicConstraints=critical,CA:TRUE",
        "-addext","keyUsage=critical,keyCertSign,cRLSign","-addext","subjectKeyIdentifier=hash",
        "-keyout",str(cap),"-out",str(ca))
    cmd("/usr/bin/openssl","req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=Atlas synthetic clip",
        "-keyout",str(key),"-out",str(csr))
    def material(o,addr,serial,days):
        cfg.write_text("basicConstraints=critical,CA:FALSE\n"
           "keyUsage=critical,digitalSignature,keyEncipherment\n"
           "extendedKeyUsage=serverAuth\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\nsubjectAltName=IP:"+addr+"\n")
        cmd("/usr/bin/openssl","x509","-req","-in",str(csr),"-CA",str(ca),"-CAkey",str(cap),
            "-set_serial",str(serial),"-days",str(days),"-extfile",str(cfg),"-out",str(o))
    material(cert,"127.0.0.1",901,1)
    material(other,"127.0.0.2",902,1)
    # The leaf is expired under a still-valid ephemeral test CA. This only
    # validates the fixture with a test-specific SSLContext, never Android trust.
    issued=path/"issued"; issued.mkdir()
    (path/"index.txt").write_text("")
    (path/"serial").write_text("0903\n")
    ca_config=path/"ca.conf"
    ca_config.write_text(f"""[ca]
default_ca=atlas
[atlas]
certificate={ca}
private_key={cap}
database={path/"index.txt"}
serial={path/"serial"}
new_certs_dir={issued}
default_md=sha256
policy=atlas_subject
[atlas_subject]
commonName=supplied
""")
    cfg.write_text("basicConstraints=critical,CA:FALSE\n"
                   "keyUsage=critical,digitalSignature,keyEncipherment\n"
                   "extendedKeyUsage=serverAuth\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\nsubjectAltName=IP:127.0.0.1\n")
    cmd("/usr/bin/openssl","ca","-config",str(ca_config),"-batch","-notext","-in",str(csr),"-out",str(exp),
        "-startdate","20200101000000Z","-enddate","20200102000000Z","-extfile",str(cfg))
    # Only this public test peer uses the ephemeral CA; system stores untouched.
    vid=path/"fixture.mp4"
    cmd("/usr/bin/ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i",
        "color=c=navy:s=160x88:r=8:d=3","-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart",str(vid))
    return ca,cert,key,other,exp,vid.read_bytes()
class Proof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="n02-tls-unit-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.ca,cls.cert,cls.key,cls.other,cls.expired,cls.data=fixture(Path(cls.tmp.name))
        cls.digest=hashlib.sha256(cls.data).hexdigest()
    def handle(self,cert=None):
        return R["serve"](cert or self.cert,self.key,self.data,size=len(self.data),digest=self.digest)
    def read(self,url,trust):
        context=ssl.create_default_context(cafile=str(self.ca) if trust else None)
        o=build_opener(ProxyHandler({}),HTTPSHandler(context=context))
        with o.open(url,timeout=4) as Q:return Q.read()
    def seal(self,a,pred):
        for _ in range(100):
            if pred():return
            time.sleep(.005)
        self.fail("N02_FINITE_OBSERVATION_NOT_WITNESSED:"+repr(a.read()))
    def test_ephemeral_test_trust_and_valid_name_success(self):
        with self.handle() as (site,a):
            a.arm()
            self.assertEqual(self.read(site,True),self.data)
            self.seal(a,a.observed_https_body)
            self.assertFalse(a.observed_cert_rejection())
    def test_default_untrusted_root_and_trusted_but_wrong_name_both_rejected(self):
        for cert,trust in ((self.cert,False),(self.other,True)):
            with self.subTest(trust=trust),self.handle(cert) as (site,a):
                a.arm()
                with self.assertRaises(URLError) as bad:self.read(site,trust)
                self.assertIsInstance(bad.exception.reason,ssl.SSLCertVerificationError)
                if trust:self.assertEqual(bad.exception.reason.verify_code,64)
                self.seal(a,a.observed_cert_rejection)
                self.assertEqual((a.read().application,a.read().completed),(0,0))
                self.assertFalse(a.observed_https_body())
    def test_trusted_ephemeral_ca_does_not_make_expired_leaf_valid(self):
        with self.handle(self.expired) as (site,a):
            a.arm()
            with self.assertRaises(URLError) as bad:self.read(site,True)
            self.assertEqual(bad.exception.reason.verify_code,10)
            self.seal(a,a.observed_cert_rejection)
    def test_tcp_eof_plain_before_tls_and_unarmed_are_not_cert_rejection(self):
        for data,early in ((b"",False),(b"GET / HTTP/1.0\r\n\r\n",False),(b"",True)):
            with self.subTest(data=len(data),early=early),self.handle() as (site,a):
                if not early:a.arm()
                port=int(site.split(":")[2].split("/")[0])
                with socket.create_connection(("127.0.0.1",port),timeout=2) as s:
                    if data:s.sendall(data)
                self.seal(a,lambda:a.read().other==1)
                self.assertFalse(a.observed_cert_rejection())
                if early:
                    with self.assertRaisesRegex(ValueError,"DIRTY_OR_REPEAT"):a.arm()
    def test_no_connection_or_second_arm_are_not_proof(self):
        with self.handle() as (_site,a):
            a.arm()
            with self.assertRaisesRegex(ValueError,"DIRTY_OR_REPEAT"):a.arm()
            self.assertFalse(a.observed_cert_rejection())
    def test_wrong_fixture_path_or_wrong_bytes_no_proof(self):
        with self.assertRaisesRegex(ValueError,"MEDIA_IDENTITY"):
            with R["serve"](self.cert,self.key,self.data,size=len(self.data),digest="0"*64):pass
        with self.handle() as (site,a):
            a.arm()
            with self.assertRaises(HTTPError):self.read(site+"/other",True)
            self.assertEqual((a.read().tls_ready,a.read().application,a.read().completed),(1,1,0))
            self.assertFalse(a.observed_https_body())
            self.assertFalse(a.observed_cert_rejection())
if __name__=="__main__":unittest.main(verbosity=2)
