"""Run the exact hosted case and real launcher actor only against a regular fake ADB."""
import hashlib,pathlib,runpy,tempfile,unittest
from unittest.mock import patch
D=pathlib.Path(__file__).resolve().parent
Y=runpy.run_path(str(D/"hosted.py"));C=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
F=runpy.run_path(str(D/"test-launcher-intent.py"));A=F["A"]
WHO={"run":"51999999","attempt":"1","source":"a"*40,"job":"android-test"}
ABI="arm64-v8a";CASE=Y["LAUNCH_CASE"];STEPS=Y["LAUNCH_STEPS"]
PAYLOAD=b"no real apk in this host rehearsal";PIN=hashlib.sha256(PAYLOAD).hexdigest()
class Refused(ValueError):pass
class Host(unittest.TestCase):
    def actual(self,kind):
        with tempfile.TemporaryDirectory() as temp:
            p=pathlib.Path(temp);f=p/"arm64-v8a.apk";f.write_bytes(PAYLOAD)
            rc=C["Receipt"](p/"journal",WHO);rc.start(regression=True,a03_launch_intent=True)
            for v in ("RUNNER_READY","AVD_READY","ANDROID_READY"):rc.advance(v)
            g=F["Boundary"]("new task" if kind=="partial" else "");install=[];uninstall=[];dispatch=[]
            live=False
            def apk(a,x,sha,*,install_timeout):
                nonlocal live
                self.assertFalse(live);self.assertEqual((a,x,sha),(ABI,f,PIN));self.assertEqual(install_timeout,155)
                self.assertEqual(x.read_bytes(),PAYLOAD);install.append(sha);live=True
            def shell(*a,timeout,check=True):
                if a==("pm","list","packages",Y["PKG"]):
                    return "package:"+Y["PKG"] if live else ""
                return g.poll("shell",*a,timeout=timeout,check=check)
            def adb(*a,timeout=0,check=True):
                nonlocal live
                if a==("reverse","--list"):return ""
                if a==("uninstall",Y["PKG"]) and live:
                    uninstall.append(1);live=False;return "Success"
                raise AssertionError(a)
            def fresh(r,pin,cut,storage,clock,sleep):
                self.assertTrue(live);self.assertEqual(pin,PIN)
                self.assertTrue(clock()<cut);return True
            def same(_r,pin):return live and pin==PIN
            def mod(name):
                dispatch.append(name)
                if name=="tv-ci-local-sources.py":return {"fresh":fresh,"same_install":same}
                if name=="tv-ci-source-storage.py":return {}
                if name=="l05-channel/release.py":return {"service_status":lambda raw:"RELEASED" if raw=="CLEAN_SERVICE" else "PRESENT"}
                if name=="v06-profile/session-release.py":return {"complete_stack_absent":lambda raw,u:raw=="CLEAN_MEDIA" and u==0}
                if name=="a03-home-task/launcher-intent.py":return A
                raise AssertionError(name)
            runner={"Stop":Refused,"package_info":apk,"shell":shell,"adb":adb}
            with patch.dict(Y["batch"].__globals__,script=mod),patch.object(Y["socket"],"if_nameindex",lambda:[(1,"lo")]):
                failed=Y["batch"](C,runner,rc,f,ABI,PIN,500. if kind=="budget" else 810.,clock=g.d.clock,
                    sleep=lambda d:setattr(g.d,"t",g.d.t+d),launcher_intent=True)
            rc.finish()
            body=rc.export(p/"out","success"); row=body["tests"][ABI]
            if kind=="budget":
                self.assertEqual((install,uninstall,dispatch,g.strict_launch),([],[],[],[]))
                self.assertEqual((row["install"],row["cases"]),("NOT_RUN",{}))
            else:
                self.assertEqual(install,[PIN]);self.assertEqual(uninstall,[1])
                self.assertEqual(dispatch[-1],"a03-home-task/launcher-intent.py")
                self.assertEqual(len(g.strict_launch),1)
                self.assertEqual(row["apk_sha256"],PIN)
                self.assertEqual(tuple(row["proof"][CASE]),STEPS[:1] if kind=="partial" else STEPS)
            self.assertEqual(C["complete"](body),kind=="success")
            self.assertEqual(failed,[] if kind=="success" else [CASE])
            self.assertEqual(tuple(k.name for k in (p/"out").iterdir()),("receipt.json",))
            self.assertLess((p/"out/receipt.json").stat().st_size,8193)
    def test_real_batch_only_stock_prefix_and_cleanup(self):
        for k in ("success","partial","budget"):
            with self.subTest(k=k):self.actual(k)
if __name__=="__main__":unittest.main(verbosity=2)
