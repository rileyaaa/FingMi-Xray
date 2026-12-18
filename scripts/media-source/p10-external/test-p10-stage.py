"""Structural P10 companion/stock handoff negatives. No Android SDK, signature or device."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

HERE=Path(__file__).resolve().parent
stage=runpy.run_path(str(HERE/"staging.py"))
ci=runpy.run_path(str(Path(sys.argv.pop(1))/"tv-ci-receipt.py"))
who={"run":"77123","attempt":"1","source":"a"*40,"job":"android-test"}
movie=stage["movie_parts"]()
sha=lambda x:hashlib.sha256(x).hexdigest()

def toy(parts=None):
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w") as z:
        members={"AndroidManifest.xml":b"\x03\x00\x08\x00 manifest placeholder",
                 "resources.arsc":b"table","classes.dex":b"dex\nfixture marker",
                 "res/raw/p10_control.mp4":movie}
        members.update(parts or {})
        for p,d in members.items():z.writestr(p,d)
    return f.getvalue()

def private(p,raw):
    p.write_bytes(raw);p.chmod(0o600)

class FakeGate:
    java=Path("/mock-java/bin/java");tools=Path("/mock-sdk/build-tools/37.0.0")
    def __init__(self,body=None,signature=True,alignment=True,stock_signature=True):
        self.calls=[];self.body=body;self.sig=signature;self.alignment=alignment;self.stock_sig=stock_signature
    def call(self,description,*args):
        self.calls.append("sign")
        flags=tuple(map(str,args))
        assert "--v2-signing-enabled" in flags and flags[flags.index("--v2-signing-enabled")+1]=="true"
        for x in ("--v1-signing-enabled","--v3-signing-enabled","--v4-signing-enabled"):
            assert flags[flags.index(x)+1]=="false"
        target=args[flags.index("--out")+1]
        target.write_bytes(self.body if self.body is not None else args[-1].read_bytes())
    def verify_signature(self,target,cert):
        product=target.name=="arm64-v8a.apk"
        self.calls.append("stock-signature" if product else "helper-signature")
        if not (self.stock_sig if product else self.sig) or cert!=sha(b"stub disposable certificate"):
            raise ValueError("MOCK_SIGNATURE_REFUSED")
    def verify_alignment(self,target):
        self.calls.append("alignment")
        if not self.alignment:raise ValueError("MOCK_ALIGNMENT_REFUSED")

class Stage(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="p10-stage-fixture-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.pair=self.root/"media-pair";self.pair.mkdir(mode=0o700)
        self.bundle=self.root/"p10-companion";self.original=self.root/"unsigned.apk"
        self.cert=self.root/"cert.der";self.key=self.root/"key.pk8";self.stock=b"PK\x03\x04 stock test bytes"
        private(self.original,toy());private(self.cert,b"stub disposable certificate")
        private(self.pair/"arm64-v8a.apk",self.stock)
        self.stock_note(who,sha(self.stock))
    def stock_note(self,rng,pin):
        private(self.pair/"signed-pair.json",ci["canonical"]({"identity":rng,"sha256":{"arm64-v8a":pin}}))
    def do_sign(self,gate=None,ident=who):
        return stage["_sign"](ci,gate or FakeGate(),bundle=self.bundle,pair=self.pair,who=ident,
              unsigned=self.original,key=self.key,cert=self.cert)
    def read(self,ident=who):
        return stage["verify"](ci,self.bundle,self.pair,ident)
    def test_exact_same_run_with_existing_stock(self):
        g=FakeGate();p,s,h=self.do_sign(g)
        self.assertEqual((p,s,h),self.read())
        self.assertEqual(s,sha(self.stock))
        self.assertEqual(g.calls,["stock-signature","sign","helper-signature","alignment"])
        self.assertEqual(set(x.name for x in self.bundle.iterdir()),{"p10-fixture.apk","p10-fixture.json"})
        body=json.loads((self.bundle/"p10-fixture.json").read_bytes())
        self.assertEqual(body["identity"],who);self.assertEqual(body["min_sdk"],30)
    def test_prior_attempt_and_stale_job_refused(self):
        self.do_sign()
        for change in ({"run":"8910"},{"attempt":"2"},{"source":"b"*40},{"job":"other-test"}):
            with self.assertRaises(ValueError):self.read({**who,**change})
    def test_companion_pin_does_not_float_after_valid_sign(self):
        p,*_=self.do_sign();private(p,toy({"classes.dex":b"dex\n other"}))
        with self.assertRaisesRegex(ValueError,"COMPANION_RECEIPT"):self.read()
    def test_stock_pin_does_not_float_if_entire_stock_publisher_changed(self):
        self.do_sign()
        body=self.stock+b"altered"
        private(self.pair/"arm64-v8a.apk",body)
        self.stock_note(who,sha(body))
        with self.assertRaisesRegex(ValueError,"COMPANION_RECEIPT"):self.read()
    def test_partial_output_and_extra_file_not_admitted(self):
        self.bundle.mkdir(mode=0o700)
        private(self.bundle/"p10-fixture.apk",toy())
        with self.assertRaises(ValueError):self.read()
        (self.bundle/"p10-fixture.apk").unlink()
        self.bundle.rmdir();self.do_sign();private(self.bundle/"extra",b"not allowed")
        with self.assertRaises(ValueError):self.read()
    def test_fails_closed_on_mock_signature_alignment_and_payload_drift(self):
        for g in (FakeGate(signature=False),FakeGate(alignment=False),
                  FakeGate(toy({"classes.dex":b"dex\n changed after signing"}))):
            with self.assertRaises(ValueError):self.do_sign(g)
            self.assertFalse(self.bundle.exists())
        self.assertFalse(list(self.root.glob(".p10-stage-*")))
    def test_bad_archive_no_sign_attempt(self):
        g=FakeGate()
        for bad in (b"not even zip",toy({"extra":b"a"}),toy({"res/raw/p10_control.mp4":b"other"}),
                    toy({"AndroidManifest.xml":b"manifest is not AXML"})):
            private(self.original,bad)
            with self.assertRaises(ValueError):self.do_sign(g)
        self.assertEqual(g.calls,["stock-signature"]*4)
    def test_symlink_and_bad_mode_refused(self):
        p,*_=self.do_sign()
        p.chmod(0o644)
        with self.assertRaises(ValueError):self.read()
        p.unlink();p.symlink_to(self.original)
        with self.assertRaises(OSError):self.read()
    def test_prepare_direct_only_from_pinned_builder(self):
        g=FakeGate()
        seen=[]
        def build(cmd,**kwargs):
            self.assertEqual(cmd[:4],[sys.executable,"-I","-B",str(HERE/"build.py")])
            self.assertEqual(cmd[4:-2],["--java","/mock-java/bin/java","--android-jar",
                "/mock-sdk/platforms/android-37.0/android.jar","--build-tools","/mock-sdk/build-tools/37.0.0"])
            self.assertEqual(kwargs["timeout"],180)
            self.assertEqual(set(kwargs["env"]),{"PATH"})
            self.assertEqual(cmd[-2],"--output")
            Path(cmd[-1]).write_bytes(toy())
            seen.append(Path(cmd[-1]).parent)
            return SimpleNamespace(returncode=0,stdout=b"P10_UNSIGNED_READY; NO SIGNING OR INSTALL\n")
        with patch("subprocess.run",side_effect=build):
            _,s,h=stage["prepare"](ci,g,bundle=self.bundle,pair=self.pair,who=who,key=self.key,cert=self.cert)
        self.assertEqual((s,h),self.read()[1:])
        self.assertEqual(len(seen),1);self.assertFalse(seen[0].exists())
        self.assertEqual(g.calls,["stock-signature","sign","helper-signature","alignment"])
    def test_failed_builder_never_reaches_sign_or_joint_state(self):
        g=FakeGate()
        with patch("subprocess.run",return_value=SimpleNamespace(returncode=1,stdout=b"failure")):
            with self.assertRaisesRegex(ValueError,"BUILD_UNAVAILABLE"):
                stage["prepare"](ci,g,bundle=self.bundle,pair=self.pair,who=who,key=self.key,cert=self.cert)
        self.assertEqual(g.calls,[])
        self.assertFalse(self.bundle.exists());self.assertFalse(list(self.root.glob(".p10-build-*")))
    def full_pair(self,name="pair"):
        self.pair.rename(self.root/name)
        self.pair=self.root/name
        self.bundle=self.pair/"p10-companion"
        private(self.pair/"armeabi-v7a.apk",b"PK\x03\x04 fake separate ABI")
        for leaf in ("media-helper.apk","media-helper.json"):
            private(self.pair/leaf,b"owned helper placeholder")
        private(self.pair/"signed-pair.json",ci["canonical"]({"identity":who,"sha256":{
            "arm64-v8a":sha(self.stock),"armeabi-v7a":"b"*64}}))
    def test_full_pair_moves_atomically_to_existing_run_path(self):
        self.full_pair()
        path,stock,h=self.do_sign()
        self.assertEqual(path.parent.parent,self.pair)
        self.pair.rename(self.root/"test-pair")
        self.pair=self.root/"test-pair";self.bundle=self.pair/"p10-companion"
        self.assertEqual(self.read(),(self.bundle/"p10-fixture.apk",stock,h))
    def test_full_pair_rejects_recognizably_wrong_arm64_even_with_json(self):
        self.full_pair("test-pair")
        private(self.pair/"arm64-v8a.apk",b"PK\x03\x04 fake different ARM64 build")
        g=FakeGate()
        with self.assertRaisesRegex(ValueError,"P10_STOCK_ARM64_EXPECTED"):self.do_sign(g)
        self.assertFalse(g.calls)
        self.assertFalse(self.bundle.exists())
    def test_exact_early_cleanup_owns_its_keys_and_published_pair(self):
        self.full_pair("test-pair")
        self.do_sign()
        keys=stage["scratch"](ci,self.root,who)
        hidden=keys/"stopped-signer"/"key.pk8";hidden.parent.mkdir();private(hidden,b"synthetic key")
        unrelated=self.root/"other-test-file";private(unrelated,b"leave alone")
        stage["cleanup"](ci,self.root,who)
        self.assertFalse(self.pair.exists() or keys.exists())
        self.assertEqual(unrelated.read_bytes(),b"leave alone")
        stage["cleanup"](ci,self.root,who)
    def test_cleanup_never_deletes_prior_job_or_symlink(self):
        keys=stage["scratch"](ci,self.root,{**who,"run":"8910"})
        with self.assertRaisesRegex(ValueError,"P10_PRIVATE_CLEANUP_OWNER"):
            stage["cleanup"](ci,self.root,who)
        self.assertTrue(keys.is_dir())
        private(keys/".owner.json",ci["canonical"](who))
        stage["cleanup"](ci,self.root,who)
        holder=self.root/"do-not-follow";holder.mkdir(mode=0o700)
        keys.symlink_to(holder,target_is_directory=True)
        with self.assertRaises(ValueError):stage["cleanup"](ci,self.root,who)
        self.assertTrue(holder.is_dir())
    def test_wrong_stock_certificate_never_signs_helper(self):
        g=FakeGate(stock_signature=False)
        with self.assertRaisesRegex(ValueError,"MOCK_SIGNATURE_REFUSED"):self.do_sign(g)
        self.assertEqual(g.calls,["stock-signature"])
        self.assertFalse(self.bundle.exists())
    def test_refuses_duplicate_before_another_sign(self):
        self.do_sign();g=FakeGate()
        with self.assertRaises(ValueError):self.do_sign(g)
        self.assertEqual(g.calls,[])

if __name__=="__main__":unittest.main(verbosity=2)
