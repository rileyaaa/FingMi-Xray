"""Exercise the v78 runner and receipt with controlled fake device replies only."""
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import runpy
import tempfile
import unittest

BASE=Path(__file__).resolve().parent.parent
R=runpy.run_path(str(BASE/"a07-recovery/hosted.py"))
J=R["J"]
M=runpy.run_path(str(BASE/"a07-local/test-journey.py"))
C=M["RECEIPT"]
ABI=R["ABI"];PKG=R["PKG"];CASE=R["CASE"];STEPS=R["STEPS"];PIN="1"*64
WHO={"run":"45","attempt":"1","source":"1"*40,"job":"android-test"}
HOME=M["HOME"]; PRIOR=M["LIVE"]; RECOVERED=("recovered",PKG,PRIOR[2])

class Guest(M["Fake"]):
    def __init__(self,deny=""):
        super().__init__()
        self.deny=deny;self.installed=False;self.helper=False;self.revoke_ok=False
        self.grant_possible=False;self.choice=[];self.calls=[];self.uninstalls=0;self.starts=0
    def sh(self,*a,timeout=5,check=True):
        self.calls.append(a)
        if a[:4]==("pm","list","packages",PKG):
            return "package:"+PKG if self.installed else ""
        if a[0]=="getprop":return {"ro.build.version.sdk":"30","ro.kernel.qemu":"1","sys.boot_completed":"1"}[a[1]]
        if a[0]=="mkdir" and check:
            super().sh(*a,timeout=timeout,check=False)
            if self.deny=="late-mkdir":self.sleep(800.)
            return ""
        return super().sh(*a,timeout=timeout,check=check)
    def adb(self,*a,timeout=19,check=True):
        if a==("uninstall",PKG):
            self.uninstalls+=1
            if self.deny=="uninstall":return "Failure"
            self.installed=False;return "Success"
        return super().adb(*a,timeout=timeout)
    def choose_file(self,_S,location,*,existing_grant=False,recovery_selector=None):
        leaf=Path(location[1]).name
        if not self.choice:
            assert leaf=="empty.m3u" and not existing_grant and recovery_selector is None
            self.grant_possible=True
        else:
            assert self.choice==["empty.m3u"] and leaf=="recovery.m3u" and existing_grant and callable(recovery_selector)
            if self.deny=="focus":raise ValueError("A07_RECOVERY_FILE_FOCUS_NOT_WITNESSED")
        self.choice.append(leaf)
        return HOME
    def revoke(self):
        self.revoke_ok=self.deny!="revoke"
        return self.revoke_ok
    def home_function(self,fn,hook):
        super().home_function(fn,hook)
        self.starts+=1
        if self.starts==2 and self.deny!="stale-window":self.status=RECOVERED
    def key(self,owner,key):
        assert owner==self.status and owner in (PRIOR,RECOVERED) and key=="BACK"
        self.keys.append(key)
        if not (self.starts==2 and self.deny=="return"):
            self.status=HOME
    def controls(self,mode,*,timeout):
        if self.starts==1:
            self.sleep(.14)
            return self.deny!="no-error" and mode in (R["CODE"],R["READY"])
        assert self.status==RECOVERED
        self.frames.append(mode);self.sleep(.09)
        return mode=="LG_PLAYER" or (mode==J["EARLY"] and self.now-self.began<30)
    def sess_absent(self,raw,user):
        return raw=="empty" and user==0
    def install(self,abi,apk,pin,*,install_timeout):
        assert abi==ABI and pin==PIN and apk.name=="arm64-v8a.apk" and not self.installed
        self.installed=True

def launch(d,root,output,*,deadline=970.,ready=True):
    report=C["Receipt"](root/"bounded",WHO);report.start(regression=True,a07_recovery=True)
    if ready:
        for label in C["PHASES"][1:]:report.advance(label)
    runner={"shell":d.sh,"adb":d.adb,"package_info":d.install,"Stop":RuntimeError}
    @contextmanager
    def helper(_tv,_tmp,who):
        assert who==WHO and d.installed and not d.helper
        d.helper=True
        try:yield d.controls
        finally:d.helper=False
    media={"PACKAGE":"org.fingmi593.wholeproof","helper":helper}
    @contextmanager
    def gateway(*_):yield runner
    def read(name):
        if name=="tv-ci-local-sources.py":
            return {"clean_handoff":lambda *_:not d.helper,"line_gateway":gateway,
                    "fresh":lambda *_:True,"same_install":lambda sh,pin:pin==PIN and d.installed}
        if name=="v06-profile/session-release.py":return {"complete_stack_absent":d.sess_absent}
        if name=="l05-channel/release.py":return {"service_status":lambda raw:raw}
        src=runpy.run_path(str(BASE/name))
        if name=="tv-ci-live-import.py":
            src["driver"]=lambda *_args,**_kw:d
        return src
    with patch.dict(R["batch"].__globals__,read=read), patch.dict(J,
            choose=lambda actor,*args,**kw:actor.choose_file(*args,**kw),
            scoped_parse=lambda _proof:d.parse),patch.object(R["socket"],"if_nameindex",return_value=[(1,"lo")]),redirect_stdout(output):
        result=R["batch"](C,media,runner,report,root/"arm64-v8a.apk",ABI,PIN,BASE,deadline,clock=d.clock,sleep=d.sleep)
    return report,result

class Evidence(unittest.TestCase):
    def test_complete_tail_uses_real_journey_and_bounded_receipt(self):
        g=Guest(); out=StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            report,fail=launch(g,Path(tmp),out)
            body=report.load()
            self.assertEqual(fail,[]);self.assertEqual(body["v"],78)
            self.assertEqual(body["tests"][ABI]["proof"],{CASE:list(STEPS)})
            self.assertTrue(C["complete"](body));self.assertEqual(body["tests"][ABI]["apk_sha256"],PIN)
            self.assertLess((report.folder/"receipt.json").stat().st_size,8192)
            report.finish()
            failed=report.export(Path(tmp)/"failed-job","failure")
            self.assertEqual(failed["final"],"INCOMPLETE")
        self.assertEqual(g.choice,["empty.m3u","recovery.m3u"])
        self.assertEqual(g.keys,["HOME_LIVE_CENTER","BACK","HOME_LIVE_CENTER","BACK"])
        self.assertEqual(g.uninstalls,1)
        self.assertTrue(g.revoke_ok and not g.guest and not g.dirs and not g.installed)
        self.assertIn("EMPTY_BASELINE_REESTABLISHED_UNSCORED",out.getvalue())
        self.assertNotIn("A07_EMPTY_LOCAL_MEDIA_REJECTED",out.getvalue())

    def test_seed_is_necessary_but_never_counts(self):
        for refusal,n,start in (("no-error",1,1),("focus",1,1),("stale-window",2,2)):
            g=Guest(refusal);out=StringIO()
            with self.subTest(refusal=refusal),tempfile.TemporaryDirectory() as tmp:
                report,result=launch(g,Path(tmp),out)
                self.assertEqual(result,[CASE]);self.assertEqual(report.load()["tests"][ABI]["proof"],{})
                self.assertEqual((len(g.choice),g.starts),(n,start))
                self.assertTrue(not g.guest and not g.dirs and not g.installed and g.revoke_ok)

    def test_return_or_revocation_failure_preserves_only_recovery(self):
        for refusal in ("return","revoke"):
            g=Guest(refusal);out=StringIO()
            with self.subTest(refusal=refusal),tempfile.TemporaryDirectory() as tmp:
                report,result=launch(g,Path(tmp),out)
                self.assertEqual(result,[CASE]);self.assertEqual(report.load()["tests"][ABI]["proof"],{CASE:[STEPS[0]]})
                self.assertNotIn(STEPS[1],out.getvalue())
                self.assertFalse(g.guest or g.dirs or g.installed)

    def test_uninstall_failure_never_finalizes_cleanup(self):
        g=Guest("uninstall");out=StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            with self.assertRaisesRegex(ValueError,"STOCK_CLEANUP"):launch(g,path,out)
            data=C["Receipt"](path/"bounded",WHO).load()
            self.assertEqual(data["tests"][ABI]["proof"],{CASE:[STEPS[0]]})
            self.assertFalse(C["complete"](data))
            self.assertNotIn(STEPS[1],out.getvalue())
            self.assertTrue(g.revoke_ok and not g.guest and not g.dirs)

    def test_acknowledged_late_mkdir_is_cleaned_without_keys(self):
        # 10 + 800 exceeds the 738s active cutoff, but not the 863s file cutoff.
        g=Guest("late-mkdir");out=StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            report,result=launch(g,Path(tmp),out)
            self.assertEqual(result,[CASE]);self.assertEqual(report.load()["tests"][ABI]["proof"],{})
            self.assertFalse(g.dirs or g.guest or g.keys or g.installed)

    def test_before_boot_or_out_of_time_never_touches_guest(self):
        g=Guest()
        with tempfile.TemporaryDirectory() as tmp,self.assertRaisesRegex(ValueError,"A07_RECOVERY_SCOPE"):
            launch(g,Path(tmp),StringIO(),ready=False)
        with tempfile.TemporaryDirectory() as tmp:
            report,result=launch(g,Path(tmp),StringIO(),deadline=908.)
            self.assertEqual(result,[CASE]);self.assertEqual(report.load()["tests"][ABI]["install"],"NOT_RUN")
        self.assertFalse(g.calls)

    def test_v76_retains_old_schema_but_v78_refuses_seed_fact(self):
        self.assertEqual(C["case_order"](76),("A07_LOCAL_RECOVERY",))
        self.assertEqual(C["SCOPED_STEPS"][76]["A07_LOCAL_RECOVERY"][0],"A07_EMPTY_LOCAL_MEDIA_REJECTED")
        with tempfile.TemporaryDirectory() as tmp:
            report=C["Receipt"](Path(tmp)/"bounded",WHO);report.start(regression=True,a07_recovery=True)
            for stage in C["PHASES"][1:]:report.advance(stage)
            report.install(ABI,"STARTED");report.install(ABI,"VERIFIED",apk_sha256=PIN);report.case(ABI,CASE,"STARTED")
            with self.assertRaisesRegex(ValueError,"LOCAL_REPLAY_PROOF_ORDER"):
                report.local_phase(ABI,CASE,"A07_EMPTY_LOCAL_MEDIA_REJECTED")

if __name__=="__main__":unittest.main(verbosity=2)
