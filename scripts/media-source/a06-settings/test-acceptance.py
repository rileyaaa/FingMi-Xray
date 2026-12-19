"""Approval scope, installation and partial-evidence negatives; no device."""
from pathlib import Path
import runpy,time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

P=runpy.run_path(str(Path(__file__).resolve().with_name("acceptance.py")))
WHO={"run":"120","attempt":"1","job":"android-test","source":"b"*40}
PIN="a"*64
ABI="arm64-v8a"
CASE=P["CASE"]
CURRENT="/data/app/~~fixture/593TV-Pinned/base.apk"

class Receipt:
    def __init__(self):
        self.who=dict(WHO); self.save=[]
        self.payload={"identity":dict(WHO),"v":43,"phase":"ANDROID_READY","tests":{ABI:{
            "install":"VERIFIED","apk_sha256":PIN,"cases":{CASE:"STARTED"},"proof":{}}}}
    def load(self):return self.payload
    def local_phase(self,abi,c,p):self.save.append((abi,c,p))

class Checks(unittest.TestCase):
    def setUp(self):
        self.receipt=Receipt()
        self.entries=[]
        self.path="package:"+CURRENT
        self.hash=PIN+"  "+CURRENT
        self.called=0
        self.deadline=time.monotonic()+520.
    def sh(self,*args,timeout):
        self.entries.append(args)
        return self.path if args[:2]==("pm","path") else self.hash
    def simulate_case(self,*args,deadline):
        _,_,c,put=args
        self.assertEqual(c,(CASE,ABI,30,"1",True,True))
        self.assertEqual(deadline,self.deadline)
        self.called+=1
        for phase in P["P"]["PHASES"]:put(phase)
        return True
    def go(self,behavior=None,abi=ABI):
        with patch.dict(P["P"],run=self.simulate_case if behavior is None else behavior):
            return P["plan"]({"A06_SETTINGS_VERSION":43},{"shell":self.sh},{},self.receipt,
                             abi=abi,expected=PIN,deadline=self.deadline)
    def test_exact_staged_current_build_plus_all_four_distinct_phases(self):
        self.assertIs(self.go(),True)
        self.assertEqual(self.entries,[("pm","path",P["PKG"]),("sha256sum",CURRENT)])
        self.assertEqual(len(self.receipt.save),4)
        self.assertEqual(self.called,1)
    def test_other_api_profile_or_already_partially_proven_refused_without_shell(self):
        for name,wrong in (("v",41),("phase","RUNNER_READY"),("identity",{**WHO,"source":"c"*40})):
            old=self.receipt.payload[name]
            self.receipt.payload[name]=wrong
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,"A06_STOCK_INSTALL_IDENTITY"):self.go()
            self.receipt.payload[name]=old
        with self.assertRaisesRegex(ValueError,"A06_STOCK_INSTALL_IDENTITY"):self.go(abi="armeabi-v7a")
        self.receipt.payload["tests"][ABI]["proof"][CASE]=[]
        with self.assertRaisesRegex(ValueError,"A06_STOCK_INSTALL_IDENTITY"):self.go()
        self.assertEqual(self.entries,[])
    def test_another_installed_app_or_duplicate_base_rejected(self):
        self.path="package:/outside/fixture.apk"
        with self.assertRaisesRegex(ValueError,"A06_STOCK_INSTALL_PATH"):self.go()
        self.path="package:"+CURRENT+"\npackage:"+CURRENT
        with self.assertRaisesRegex(ValueError,"A06_STOCK_INSTALL_PATH"):self.go()
        self.assertEqual(self.entries,[("pm","path",P["PKG"])]*2)
    def test_readback_digest_must_be_for_exact_current_path(self):
        self.hash=PIN+"  /data/app/other/base.apk"
        with self.assertRaisesRegex(ValueError,"A06_CURRENT_APK_DIGEST"):self.go()
        self.assertEqual(self.called,0)
    def test_exact_deadline_preflight_before_guest(self):
        self.deadline=time.monotonic()+420.
        self.assertIs(self.go(),False)
        self.assertEqual(self.entries,[])
    def test_partial_false_success_disallowed_but_owned_prefix_retained(self):
        def partial(*args,deadline):
            args[-1](P["P"]["PHASES"][0]);return True
        with self.assertRaisesRegex(ValueError,"A06_COLD_EVIDENCE_INCOMPLETE"):self.go(partial)
        self.assertEqual(self.receipt.save,[(ABI,CASE,P["P"]["PHASES"][0])])
    def test_wrong_phase_never_reaches_record(self):
        def wrong(*args,deadline):
            args[-1](P["P"]["PHASES"][-1]);return True
        with self.assertRaisesRegex(ValueError,"A06_PHASE_ORDER"):self.go(wrong)
        self.assertFalse(self.receipt.save)

if __name__=="__main__":unittest.main(verbosity=2)
