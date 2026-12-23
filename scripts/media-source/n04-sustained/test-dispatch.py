"""Exact existing Android-case orchestration, fake UI/clock, true owned localhost media."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
HOME=Path(__file__).resolve().parent
F=runpy.run_path(str(HOME/"test-runner.py"))
TV=runpy.run_path(str(HOME.parent/"tv-emulator-test.py"))
P,CI,ABI,CASE,PHASES,PKG=[F["P"],TV["CI"],F["ABI"],F["CASE"],F["PHASES"],F["PKG"]]
WHO={"run":"980","attempt":"1","source":"e"*40,"job":"android-test"}
APK=b"sealed fake APK test input; no external artifact"
DIGEST=sha256(APK).hexdigest()
FILE=F["FILE"]

class Emulator(F["Guest"]):
    def __init__(self,fault=""):
        super().__init__(fault);self.installed=False;self.hash_hits=0;self.cold=0
    def adb(self,*a,timeout=20,check=True):
        if a and a[0]=="reverse":return super().adb(*a,timeout=timeout,check=check)
        self.commands.append(a)
        if a==("uninstall",PKG):
            assert self.installed
            self.installed=False
            return "Success"
        if a[:3]==("install","--streaming","--no-incremental"):
            assert Path(a[3]).read_bytes()==APK and not self.installed
            self.installed=True
            return NS(returncode=0,stdout="Performing Streamed Install\nSuccess\n")
        if a in (("logcat","-b","crash","-c"),("logcat","-d","-b","crash")):return ""
        raise AssertionError(a)
    def shell(self,*a,timeout=20,check=True):
        if a==("pm","list","packages",PKG):
            self.commands.append(a);return "package:"+PKG if self.installed else ""
        if a==("dumpsys","package",PKG):
            self.commands.append(a);return "primaryCpuAbi=arm64-v8a\nversionCode=593 minSdk=24\nversionName=5.9.3"
        if a==("pm","clear",PKG):
            self.commands.append(a);assert self.installed;return "Success"
        if a==("sha256sum",FILE):
            self.commands.append(a);self.hash_hits+=1
            return ("a"*64 if self.fault=="REPLACED_AFTER_INSTALL" and self.hash_hits==2 else DIGEST)+"  "+FILE
        if a==("dumpsys","activity","lastanr"):
            self.commands.append(a);return ""
        if a==("dumpsys","activity","activities"):
            self.commands.append(a)
            return "mResumedActivity: ActivityRecord{31 u0 "+PKG+"/.ui.activity.HomeActivity t23}"
        if a[:7]==("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER"):
            self.commands.append(a);assert self.installed and not self.cold
            self.cold+=1;return "Status: ok"
        return super().shell(*a,timeout=timeout,check=check)
    def batch(self,budget=705.,job="success"):
        with TemporaryDirectory(prefix="n04-sustained-runner-boundary-") as tmp:
            root=Path(tmp);apk=root/"stock.apk";apk.write_bytes(APK)
            report=CI["Receipt"](root/"private",WHO)
            report.start(regression=True,n04_sustained=True)
            for stage in CI["PHASES"][1:]:report.advance(stage)
            out=io.StringIO()
            with patch.dict(TV["batch"].__globals__,REPORT=report,adb=self.adb,shell=self.shell), \
                 patch.object(time,"monotonic",self.mono),patch.object(time,"sleep",self.sleep), \
                 patch.object(P["socket"],"if_nameindex",lambda:[(1,"lo")]),redirect_stdout(out):
                failed=TV["batch"](ABI,apk,root,DIGEST,regression=(None,self.mono()+budget))
            report.finish()
            body=report.export(root/"out",job);raw=(root/"out/receipt.json").read_bytes()
            assert body==CI["decode"](raw,WHO) and len(raw)<=8192
            assert {x.name for x in (root/"out").iterdir()}=={"receipt.json"} and not any(
                    a in raw for a in (b"Atlas",b"/sdcard/",b"http:",b"127.0.0.1",b"MediaSession"))
            return failed,body,raw,out.getvalue()
class ActualBoundary(unittest.TestCase):
    def test_normal_package_install_through_four_minutes_exit_and_cleanup(self):
        f=Emulator()
        failure,body,raw,trace=f.batch()
        self.assertEqual((failure,body["final"]),([],"VERIFIED_TV_ARM64_SUSTAINED_PLAYBACK"))
        self.assertEqual(body["tests"][ABI]["proof"],{CASE:list(PHASES)})
        self.assertEqual((f.cold,f.opens,f.backs,f.removed,f.bound,f.installed,f.hash_hits),(1,1,1,1,False,False,2))
        self.assertEqual(f.commands[-1],("uninstall",PKG))
        self.assertNotIn("N04_PLAYBACK_CHURN",trace)
        self.assertEqual([c for c in f.commands if c[:2]==("dumpsys","meminfo")],
                         [("dumpsys","meminfo","-s","--local",f.pid)]*4)
        self.assertIn("N04_OWNED_MEMORY_KB play_30:217000/281000 play_120:217000/281000 play_210:217000/281000 home_release:217000/281000",trace)
        self.assertNotIn(b"owned_memory",raw.lower())

    def test_optional_memory_failure_does_not_reduce_playback_or_retry(self):
        for mode in ("MEMINFO_TIMEOUT","MEMINFO_WRONG_PID"):
            with self.subTest(mode=mode):
                f=Emulator(mode)
                fail,body,_,trace=f.batch()
                self.assertEqual((fail,body["final"]),([],"VERIFIED_TV_ARM64_SUSTAINED_PLAYBACK"))
                self.assertEqual(body["tests"][ABI]["proof"],{CASE:list(PHASES)})
                self.assertEqual([c for c in f.commands if c[:2]==("dumpsys","meminfo")],
                                 [("dumpsys","meminfo","-s","--local",f.pid)])
                self.assertEqual(trace.count("N04_OWNED_MEMORY_NOT_WITNESSED"),1)
                self.assertEqual((f.opens,f.backs,f.removed,f.installed),(1,1,1,False))
        print("N04_REAL_BATCH_FAKE_ANDROID_TRUE_HTTP",len(raw),"B receipt, one normal launch/back")
    def test_too_short_after_boot_is_not_run_and_does_not_reset_play_or_claim_port(self):
        f=Emulator()
        fail,body,_,_=f.batch(500.)
        self.assertEqual((fail,body["tests"][ABI]["cases"]),([CASE],{CASE:"NOT_RUN"}))
        self.assertFalse(f.installed or f.cold or f.opens or f.bound or f.backs)
        self.assertFalse(any(c and c[0]=="reverse" for c in f.commands))
    def test_failed_scope_exact_bytes_or_only_partial_elapsed_does_not_claim_final(self):
        for fault,prefix,why in (("REPLACED_AFTER_INSTALL",0,"CURRENT_APK_HASH"),("WRONG_API",0,"DEVICE_SCOPE"),
                                 ("LONG_BUFFER",1,"PLAYING_NOT_WITNESSED"),("SERVICE_RETURNS",2,"SECOND_RELEASE"),
                                 ("STALE_REVERSE",2,"REVERSE_CLEANUP")):
            f=Emulator(fault)
            with self.subTest(fault=fault):
                fail,body,_,trace=f.batch()
                self.assertEqual((fail,body["final"]),([CASE],"INCOMPLETE"))
                self.assertEqual(body["tests"][ABI]["proof"].get(CASE,[]),list(PHASES[:prefix]))
                self.assertIn("N04_SUSTAINED_"+why,trace)
                self.assertFalse(f.installed)
    def test_external_failed_job_cannot_export_verified(self):
        f=Emulator()
        result,body,_,_=f.batch(job="failure")
        self.assertNotEqual(body["final"],"VERIFIED_TV_ARM64_SUSTAINED_PLAYBACK")
        self.assertFalse(f.installed or f.bound)
if __name__=="__main__":unittest.main(verbosity=2)
