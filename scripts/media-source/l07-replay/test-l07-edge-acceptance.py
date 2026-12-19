from contextlib import contextmanager,redirect_stdout
import io
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"l07-edge-acceptance.py"))
D=runpy.run_path(str(HERE/"test-l07-edge-journey.py"))
J=D["J"];F=D["F"]
ABI=S["ABI"];EXPECTED="d"*64; WHO={"attempt":"1","job":"android-test","run":"102","source":"e"*40}

class Receipt:
    def __init__(self):
        self.who=dict(WHO);self.item={"install":"NOT_RUN","cases":{},"phases":{}}
    def load(self):return {"identity":self.who,"phase":"ANDROID_READY","v":56,"tests":{ABI:self.item}}
    def install(self,abi,status,*,apk_sha256=None):
        assert abi==ABI;self.item["install"]=status
        if status=="VERIFIED":self.item["sha"]=apk_sha256
    def case(self,abi,c,status):
        assert abi==ABI; prev=self.item["cases"].get(c)
        assert status=="STARTED" and prev is None or prev=="STARTED" and status!="STARTED"
        self.item["cases"][c]=status
    def local_phase(self,abi,c,p):
        assert abi==ABI and self.item["cases"][c]=="STARTED";self.item["phases"].setdefault(c,[]).append(p)

class TVBatch(D["Rig"]):
    def __init__(self,mode=""):
        super().__init__(mode)
        self.installed=False;self.mapping={};self.freshes=0;self.uninstalled=0;self.helper=False
        self.calls=[];self.deadline=2100.;self.tv.update(shell=self.shell,adb=self.adb,Stop=D["Stop"],package_info=self.install)
    def install(self,abi,apk,sha):
        assert abi==ABI and sha==EXPECTED and apk.name==ABI+".apk"
        assert not self.installed;self.installed=True;self.calls.append("stock")
    def shell(self,*args,**opts):
        if args[:3]==("pm","list","packages"):
            return ("package:"+S["PKG"]) if self.installed else ""
        if args[0]=="getprop":return "30" if args[1]=="ro.build.version.sdk" else "1"
        if args==("date","+%s"):return "1797681600"
        if args==("date","+%z"):return "+0545"
        raise AssertionError(args)
    def adb(self,*args,**opts):
        if args==("reverse","--list"):
            return "\n".join(f"host {p} {q}" for p,q in self.mapping.items())
        if args[:2]==("reverse","--no-rebind"):
            p,q=args[2:];assert p==q and p not in self.mapping;self.mapping[p]=q
            return p[4:]
        if args[:2]==("reverse","--remove"):
            del self.mapping[args[2]]
            return SimpleNamespace(returncode=0)
        if args==("uninstall",S["PKG"]):
            assert self.installed and self.helper is False
            self.installed=False;self.uninstalled+=1;return "Success"
        raise AssertionError(args)
    def fresh(self,*a):
        if self.variant=="fresh-refused":return False
        self.freshes+=1;self.pid+=1;self.state="home";self.position=58000
        self.empty=self.freshes==1
        return True
    def clean(self,*a):return not self.mapping and not self.helper and self.variant!="dirty"
    @contextmanager
    def gateway(self,*a):
        yield self.tv
    @contextmanager
    def using(self,*a):
        assert not self.helper;self.helper=True
        try:yield self.controls
        finally:self.helper=False
    def exit(self,tv,control,pid,**kwargs):
        assert self.state in ("live","backup")
        self.state="home"
    def run_case(self):
        def make(name):
            suffix=lambda stem:f"l07-edge-{stem}.py"
            return {
                "tv-ci-local-sources.py":dict(fresh=self.fresh,clean_handoff=self.clean,line_gateway=self.gateway,
                                                same_install=lambda sh,h:self.installed and h==EXPECTED),
                "tv-ci-source-storage.py":{},
                "tv-ci-live-guide.py":self.guide,"tv-ci-vod.py":self.vod,
                "tv-ci-live-line.py":self.lines,"tv-ci-live-number.py":self.n,
                "v06-profile/session-release.py":{},"l06-guide/guide-acceptance.py":{
                    "release_reader":lambda *a,**k: (lambda pid:self.state=="home" and pid==self.pid and self.variant!="keeps-session")},
                suffix("fixture"):F,suffix("journey"):J,suffix("assets"):{"checked":lambda **kw:tuple(
                        b"\0\0\0\x18ftyp"+bytes([n])*2400 for n in (1,2,3))}
            }[name]
        report=Receipt()
        scope=runpy.run_path(str(HERE/"l07-edge-acceptance.py"))
        h=scope["batch"].__globals__
        output=io.StringIO()
        with patch.dict(h,{"module":lambda home,n:make(n)}),patch.object(h["socket"],"if_nameindex",lambda:[(1,"lo")]),redirect_stdout(output):
            failed=scope["batch"]({"REPLAY_EDGES_VERSION":56},{"PACKAGE":"synthetic-helper","helper":self.using},
                                self.tv,report,HERE/(ABI+".apk"),ABI,EXPECTED,HERE,self.deadline,clock=self.clock)
        return failed,report.item,output.getvalue()

class Acceptance(unittest.TestCase):
    def test_normal_two_independent_cases_bounded_cleanup(self):
        t=TVBatch();fail,report,lines=t.run_case()
        self.assertEqual(fail,[]);self.assertEqual(t.freshes,2);self.assertEqual(t.uninstalled,1)
        self.assertEqual(set(report["cases"].values()),{"VERIFIED"})
        self.assertEqual(tuple(report["phases"][S["CASES"][0]]),J["EMPTY"])
        self.assertEqual(tuple(report["phases"][S["CASES"][1]]),J["ARCHIVE"])
        self.assertEqual(t.mapping,{})
        self.assertFalse(t.helper)
        self.assertEqual(t.calls,["stock"])

    def test_fresh_or_scope_failure_never_hits_guest_input(self):
        for v in ("fresh-refused","dirty"):
            t=TVBatch(v);fail,report,lines=t.run_case()
            self.assertEqual(tuple(fail),S["CASES"])
            self.assertEqual(set(report["cases"].values()),{"NOT_RUN"})
            self.assertEqual(t.keys,[]);self.assertEqual(t.mapping,{})
            self.assertEqual(t.uninstalled,1)

    def test_home_without_session_release_does_not_mark_returns(self):
        t=TVBatch("keeps-session");fail,report,lines=t.run_case()
        self.assertEqual(tuple(fail),S["CASES"])
        self.assertEqual(set(report["cases"].values()),{"ASSERTION_NOT_MET"})
        self.assertEqual(len(report["phases"][S["CASES"][0]]),2)
        self.assertEqual(len(report["phases"][S["CASES"][1]]),3)
        self.assertIn("L07_EDGE_COMPLETE_RELEASE_UNWITNESSED",lines)
        self.assertEqual(t.mapping,{});self.assertEqual(t.uninstalled,1)

    def test_deadline_clamps_case_with_later_reserve_and_uninstall(self):
        a,b=S["CASES"];f=S["floor"]
        edge=2000.0+f(a)+f(b)+S["STOCK_CLEAN"]
        self.assertEqual(S["available"](edge,2000.,a,b),2000.+f(a))
        self.assertIsNone(S["available"](edge,edge-f(a)-S["STOCK_CLEAN"]+1,a,None))

if __name__=="__main__":unittest.main(verbosity=2)
