"""Exact P09-only manifest/archive guards and ordinary installation double."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import runpy
import tempfile
import unittest
import zipfile
H=runpy.run_path(str(Path(__file__).with_name("companion.py")))
PKG,CL,CO=(H[n] for n in ("PKG","CLS","COMPONENT"))
MANIFEST=f'''N: android=http://schemas.android.com/apk/res/android (line=1)
  E: manifest (line=1)
    A: package="{PKG}" (Raw: "{PKG}")
    A: android:compileSdkVersion(0x01010572)=0x25
    A: platformBuildVersionCode=37
    E: uses-sdk (line=2)
      A: android:minSdkVersion(0x0101020c)=0x1e
      A: android:targetSdkVersion(0x01010270)=0x25
    E: application (line=3)
      A: android:testOnly(0x01010272)=true
      A: android:allowBackup(0x01010280)=false
    E: instrumentation (line=4)
      A: android:name(0x01010003)="{CL}" (Raw: "{CL}")
      A: android:targetPackage(0x01010021)="{PKG}" (Raw: "{PKG}")
'''
NS="http://schemas.android.com/apk/res/android:"
RAW_ALIAS=MANIFEST
MANIFEST=MANIFEST.replace("A: android:", "A: "+NS).replace("=0x25","=37").replace("=0x1e","=30")
PAY=b"dex\n039\0"+CL.replace(".","/").encode()+b"\0P09_MGMT_PIXEL_PAIR\0P09_MGMT_PAIR;\0P09_MGMT_PIXEL\0P09_MGMT_UI"
XML=b"synthetic binary stand-in"
def archive(path,xml=XML,dex=PAY,foreign=None,resources=None):
    with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("AndroidManifest.xml",xml);z.writestr("classes.dex",dex)
        if resources is not None:z.writestr("resources.arsc",resources)
        if foreign:z.writestr(foreign,b"synthetic")
    return hashlib.sha256(path.read_bytes()).hexdigest()

class Fake:
    def __init__(self,sha,fault=""):
        self.sha,self.fault=sha,fault;self.active=fault=="preexisting";self.trace=[]
    def shell(self,*args,timeout,check=True):
        self.trace.append(args)
        if args[:3]==("pm","list","packages"):
            if not self.active:return ""
            return "package:"+PKG+(" uid:10019" if "-U" in args else "")
        if args==("pm","path",PKG):return "package:/data/app/org.fingmi593.p09management-NAME/base.apk"
        if args[0]=="sha256sum":return (self.sha if self.fault!="wrong_bytes" else "f"*64)+"  "+args[1]
        if args[:3]==("pm","list","instrumentation"):
            return f"instrumentation:{CO} (target={PKG if self.fault!='wrong_target' else 'com.other.demo'})"
        if args[:4]==("am","instrument","-w","-r"):
            assert args[-1]==CO and args[4:6]==("-e","mode") and args[6] in H["MODES"]
            if len(args)>8:assert args[6:-1]==("P09_MGMT_PIXEL_PAIR","-e","cueFrom","42050","-e","cueUntil","42650")
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(args)
    def adb(self,*args,timeout,check=True):
        self.trace.append(args)
        if args[0]=="install":
            self.active=True
            if self.fault=="timed_ack":raise TimeoutError("test install acknowledged too late")
            return SimpleNamespace(returncode=0,stdout="Performing Streamed Install\nSuccess\n")
        if args==("uninstall",PKG):
            self.active=False
            return SimpleNamespace(returncode=0,stdout="Success\n")
        raise AssertionError(args)
    def install(self,path):
        return H["with_helper"]({"adb":self.adb,"shell":self.shell},path,self.sha,
            deadline=350.,cleanup_deadline=400.,clock=lambda:10.)

class Cases(unittest.TestCase):
    def test_bound_manifest_no_permission_extra_component_or_instrumenting_stock(self):
        H["manifest"](MANIFEST)
        for bad in (RAW_ALIAS, MANIFEST.replace(NS,"http://other.invalid:"), MANIFEST.replace("=30","=28"),
             MANIFEST.replace(NS+"allowBackup",NS+"testOnly"),
             MANIFEST+"    E: activity (line=6)\n",MANIFEST+"    E: uses-permission (line=6)\n",
             MANIFEST.replace(f'targetPackage(0x01010021)="{PKG}"','targetPackage(0x01010021)="com.fongmi.android.tv"'),
             MANIFEST.replace("allowBackup(0x01010280)=false","allowBackup(0x01010280)=true"),
             MANIFEST.replace("    E: application","      A: android:useEmbeddedDex=true\n    E: application")):
            with self.subTest(bad=bad.split("E:")[-1][:30]),self.assertRaises(ValueError):
                H["manifest"](bad)
    def test_exact_payload_after_the_existing_disposable_signature(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"signed.apk";pin=archive(p);_pin,proof=H["apk"](p,pin)
            cert="e"*64
            def ok(got,v):assert (got,v)==(p,cert)
            gate=SimpleNamespace(verify_signature=ok,verify_alignment=lambda _:None)
            self.assertEqual(H["sealed"](gate,p,cert,proof),pin)
            archive(p,xml=XML+b"bad")
            with self.assertRaisesRegex(ValueError,"SIGNED_CONTENT"):H["sealed"](gate,p,cert,proof)
            archive(p,foreign="assets/private")
            with self.assertRaisesRegex(ValueError,"MEMBERS"):H["apk"](p)
            archive(p,dex=PAY+b"android.permission.TEST")
            with self.assertRaisesRegex(ValueError,"DEX"):H["apk"](p)
    def test_attest_actual_generated_resources_and_refuse_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"signed.apk";pin=archive(p,resources=b"compiled resource table")
            _pin,proof=H["apk"](p,pin)
            self.assertIn("resources.arsc",dict(proof))
            gate=SimpleNamespace(verify_signature=lambda *args:None,verify_alignment=lambda _:None)
            self.assertEqual(H["sealed"](gate,p,"a"*64,proof),pin)
            archive(p,resources=b"modified table")
            with self.assertRaisesRegex(ValueError,"SIGNED_CONTENT"):H["sealed"](gate,p,"a"*64,proof)
    def test_expired_action_uses_only_owned_independent_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"helper.apk";k=Fake(archive(p)); now=[10.]
            def active(*a,**kw):
                if now[0]>=350:raise AssertionError("used expired action budget")
                return k.shell(*a,**kw)
            cleanup=dict(adb=k.adb,shell=k.shell)
            with H["with_helper"]({"adb":k.adb,"shell":active},p,k.sha,
                    deadline=350.,cleanup_deadline=400.,cleanup_tv=cleanup,clock=lambda:now[0]) as signal:
                now[0]=350.
                with self.assertRaisesRegex(ValueError,"PROBE_SCOPED"):signal("P09_MGMT_UI")
            self.assertFalse(k.active)
    def test_exact_official_stream_ack_verified_selftarget_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"helper.apk";k=Fake(archive(p))
            with k.install(p) as signal:
                self.assertEqual(signal("P09_MGMT_UI").returncode,0)
                self.assertEqual(signal("P09_MGMT_PIXEL").returncode,0)
                self.assertEqual(signal("P09_MGMT_PIXEL_PAIR").returncode,0)
                self.assertEqual(signal("P09_MGMT_PIXEL_PAIR",slot=(42050,42650)).returncode,0)
                attempts=len(k.trace)
                for mode,slot in (
                    ("P09_MGMT_UI",(42050,42650)),("P09_MGMT_PIXEL",(42050,42650)),
                    ("P09_MGMT_PIXEL_PAIR",(42050,42300-1)),("P09_MGMT_PIXEL_PAIR",(42050,42651)),
                    ("P09_MGMT_PIXEL_PAIR",(0,500)),("P09_MGMT_PIXEL_PAIR",(True,450)),
                    ("P09_MGMT_PIXEL_PAIR",("42050;id",42650)),("P09_MGMT_PIXEL_PAIR",(999999999999,10**12)),
                    ("P09_MGMT_PIXEL_PAIR",[42050,42650])):
                    with self.assertRaisesRegex(ValueError,"PROBE_SLOT"):signal(mode,slot=slot)
                self.assertEqual(len(k.trace),attempts)
                with self.assertRaisesRegex(ValueError,"PROBE_SCOPED"):signal("OTHER_PROBE")
            self.assertFalse(k.active);self.assertIn(("uninstall",PKG),k.trace)
    def test_foreign_bytes_never_uninstalled(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"helper.apk";k=Fake(archive(p),"wrong_bytes")
            with self.assertRaisesRegex(ValueError,"CLEAN_OWNER"),k.install(p):self.fail("unknown bytes")
            self.assertNotIn(("uninstall",PKG),k.trace)
    def test_late_own_install_removed_no_probe(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"helper.apk";k=Fake(archive(p),"timed_ack")
            with self.assertRaises(TimeoutError),k.install(p):self.fail("unknown ack")
            self.assertIn(("uninstall",PKG),k.trace)
            self.assertFalse(any(x[:2]==("am","instrument") for x in k.trace))
    def test_wrong_target_no_probe_and_preexisting_not_touched(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"helper.apk";sha=archive(p)
            for fail,case in (("wrong_target","SELF_TARGET"),("preexisting","INSTALL_SCOPE")):
                k=Fake(sha,fail)
                with self.assertRaisesRegex(ValueError,case),k.install(p):self.fail("unapproved actor")
                self.assertFalse(any(x[:2]==("am","instrument") for x in k.trace))
                if fail=="preexisting":self.assertFalse(any(x[0] in ("install","uninstall") for x in k.trace))
if __name__=="__main__":unittest.main(verbosity=2)
