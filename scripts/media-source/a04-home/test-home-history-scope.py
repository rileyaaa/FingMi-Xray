"""A04 local guard tests; no device, mount, install or real user data."""
from hashlib import sha256
from pathlib import Path
import os
import runpy
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import patch
D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"home-history-scope.py"))
STORE=runpy.run_path(str(D.parent/"tv-ci-source-storage.py"))
PKG=M["PKG"];SHA="f"*64
SCOPE=(M["SCOPE"],M["ABI"],30,"1",SHA)
APP="/data/app/~~abc/"+PKG+"-AbC_123==/base.apk"
STAMP="    versionCode=593 minSdk=24\n    versionName=5.9.3\n    primaryCpuAbi=arm64-v8a\n"
XML=f'<hierarchy><node package="{PKG}" enabled="true" visible-to-user="true" bounds="[0,0][120,120]" resource-id="{PKG}:id/title" text="ATLAS"/></hierarchy>'
class Shell:
    def __init__(self,fault=None,now=17.):
        self.calls=[];self.fault=fault;self.now=now;self.read_count=0
    def clock(self):return self.now
    def ret(self,x,check,code=0):return x if check else SimpleNamespace(stdout=x,returncode=code)
    def shell(self,*a,timeout,check=True):
        self.calls.append(a)
        if a[:1]==("getprop",):
            return self.ret({"ro.build.version.sdk":"30","ro.kernel.qemu":"1","sys.boot_completed":"0" if self.fault=="no_boot" else "1"}[a[1]],check)
        if a==("pm","path",PKG):return self.ret("package:"+APP,check)
        if a==("sha256sum",APP):return self.ret(("e"*64 if self.fault=="wrong_hash" else SHA)+"  "+APP,check)
        if a==("dumpsys","package",PKG):return self.ret(STAMP.replace("arm64-v8a","x86_64") if self.fault=="wrong_abi" else STAMP,check)
        if a==("pidof",PKG):return self.ret("1234",check)
        if a==("dumpsys","window"):
            owner="b2" if self.fault=="after_owner" and self.read_count else "a1"
            return self.ret(f"mCurrentFocus=Window{{{owner} u0 {PKG}/.ui.activity.HomeActivity}}",check)
        if a[:1]==("test",):return self.ret("",check,0 if self.fault=="owned_name" else 1)
        if a[:2]==("uiautomator","dump"):
            self.read_count+=1
            if self.fault=="after_cut":self.now+=30.
            return self.ret("UI hierchary dumped to: "+a[-1],check)
        if a[:1]==("cat",):
            s=XML if self.fault!="foreign_xml" else XML.replace(PKG,"com.example.other",1)
            return self.ret(s,check)
        if a[:2]==("rm","-f"):return self.ret("",check,1 if self.fault=="cleanup" else 0)
        raise AssertionError(a)
    def wait(self,fn,why,seconds):return fn()
    def base(self):return {"shell":self.shell,"wait":self.wait,"adb":lambda *_a,**_k:None}

class Guard(unittest.TestCase):
    def test_only_isolated_first_api30_arm64_scope_and_absolute_budget(self):
        now=lambda:10.
        for network in ([(1,"lo")],[(1,"lo"),(2,"eth0")]):
            with patch.object(M["socket"],"if_nameindex",return_value=network):
                self.assertEqual(M["scope_valid"](SCOPE,660.,now),len(network)==1)
                for bad in (("OTHER",*SCOPE[1:]),(SCOPE[0],"armeabi-v7a",*SCOPE[2:]),(*SCOPE[:2],28,*SCOPE[3:]),
                            (*SCOPE[:3],"2",SCOPE[4]),(*SCOPE[:4],"not-sha")):
                    self.assertFalse(M["scope_valid"](bad,660.,now))
                self.assertFalse(M["scope_valid"](SCOPE,float("inf"),now))
                self.assertFalse(M["scope_valid"](SCOPE,52.,now))
                attempt=Shell()
                with self.assertRaisesRegex(ValueError,"^A04_CASE_SCOPE$"):
                    M["run"](attempt.base(),{},lambda:None,lambda _:None,scope=SCOPE,deadline=52.,
                             nonce="abcdef1234567890",fixture_root=D,clock=now)
                self.assertEqual([],attempt.calls)
    def test_real_package_output_bindings_and_no_after_earliest_guard(self):
        healthy=Shell()
        self.assertEqual(M["stock"](healthy.shell,SHA),"1234")
        for mode,why,called in (("no_boot","GUEST",3),("wrong_hash","INSTALLED_BYTES",5),("wrong_abi","APK_IDENTITY",6)):
            with self.subTest(mode=mode):
                state=Shell(mode)
                with self.assertRaisesRegex(ValueError,"^A04_CASE_"+why+"$"):M["stock"](state.shell,SHA)
                self.assertEqual(len(state.calls),called)
    def test_local_pin_shape_symlink_gaps_wrong_hash_and_distinct_fixed_bytes(self):
        with tempfile.TemporaryDirectory(prefix="a04-disposable-fixture-") as tmp:
            root=Path(tmp)
            blobs=(b"\0\0\0\0ftypaaaa",b"\0\0\0\0ftypbbbb")
            pins=[(f"{i}.mp4",len(blob),sha256(blob).hexdigest()) for i,blob in enumerate(blobs)]
            paths=[root/row[0] for row in pins]
            for path,data in zip(paths,blobs,strict=True):path.write_bytes(data)
            with patch.dict(M["clips"].__globals__,{"PINS":pins}):
                self.assertEqual(M["clips"](root),blobs)
                paths[0].write_bytes(blobs[1])
                with self.assertRaisesRegex(ValueError,"^A04_CASE_FIXTURE_BYTES$"):M["clips"](root)
                paths[0].unlink();paths[0].symlink_to(paths[1])
                with self.assertRaises(OSError):M["clips"](root)
                paths[0].unlink();os.link(paths[1],paths[0])
                with self.assertRaisesRegex(ValueError,"^A04_CASE_FIXTURE_PATH$"):M["clips"](root)
    def controller(self,guest,cut=52.,hard=89.):
        return M["wrappers"](guest.base(),STORE,cut,hard,"abcdef0123456789","1234",guest.clock)
    def test_current_owned_snapshot_and_each_safe_refusal(self):
        healthy=Shell();_,driver,_=self.controller(healthy)
        observed=driver.snapshot(PKG,"HomeActivity")
        self.assertEqual(observed.owner[:2],("a1",PKG))
        tmp=[a[-1] for a in healthy.calls if a[:2]==("uiautomator","dump")][0]
        self.assertEqual(healthy.calls[-1],("rm","-f",tmp))
        for fault in ("foreign_xml","after_owner"):
            fake=Shell(fault);_,driver,_=self.controller(fake)
            self.assertIsNone(driver.snapshot(PKG,"HomeActivity"))
            self.assertEqual(fake.calls[-1],("rm","-f",tmp))
    def test_existing_path_never_removed_late_dump_cleans_only_own_file(self):
        bad=Shell("owned_name")
        _,driver,_=self.controller(bad)
        with self.assertRaisesRegex(ValueError,"^A04_CASE_UI_PREEXISTING$"):driver.snapshot(PKG,"HomeActivity")
        self.assertFalse(any(a[0]=="rm" for a in bad.calls))
        late=Shell("after_cut",now=23.)
        _,driver,_=self.controller(late)
        with self.assertRaisesRegex(ValueError,"^A04_CASE_BOUND$"):driver.snapshot(PKG,"HomeActivity")
        taken=[a[-1] for a in late.calls if a[:2]==("uiautomator","dump")]
        self.assertEqual(late.calls[-1],("rm","-f",taken[0]))
        self.assertFalse(any(a[0]=="cat" for a in late.calls))
    def test_cleanup_failure_cannot_return_the_snapshot(self):
        fake=Shell("cleanup");_,driver,_=self.controller(fake)
        with self.assertRaisesRegex(ValueError,"^A04_CASE_UI_CLEANUP$"):driver.snapshot(PKG,"HomeActivity")
if __name__=="__main__":unittest.main(verbosity=2)
