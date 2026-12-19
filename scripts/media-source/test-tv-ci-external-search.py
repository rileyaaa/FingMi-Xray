"""Offline tests of the combined ordinary Android TV chooser/search lane and receipt."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import socket
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
CI,LANE,ADAPTER=(runpy.run_path(str(HERE/x)) for x in
    ("tv-ci-receipt.py","tv-ci-lane.py","tv-ci-external-search.py"))
ABI="arm64-v8a"
SHA="a"*64
OTHER="b"*64
WHO={"run":"778","attempt":"1","source":"c"*40,"job":"android-test"}
CASES=CI["EXTERNAL_SEARCH_CASES"]
STEPS=CI["EXTERNAL_SEARCH_STEPS"]

CALLS=[]
def adb(*parts,timeout=20,check=True):
    CALLS.append((parts,timeout,check))
    return "fixture"

def shell(*parts,timeout=20,check=True):
    import shlex
    return adb("shell",shlex.join(parts),timeout=timeout,check=check)

class Stopped(Exception):pass

class Tests(unittest.TestCase):
    def setUp(self):
        self.t=TemporaryDirectory(prefix="tv-p10-v09-receipt-")
        self.addCleanup(self.t.cleanup)
        self.d=Path(self.t.name)
        self.r=CI["Receipt"](self.d/"receipt",WHO)
        self.r.start(regression=True,external_search=True)
        for phase in CI["PHASES"][1:]:self.r.advance(phase)
        self.r.install(ABI,"STARTED")
        self.r.install(ABI,"VERIFIED",apk_sha256=SHA)
        self.inputs=[]
        self.behavior=""
        self.end=time.monotonic()+1100.
    def package(self,*_):
        self.inputs.append("same-job stock/companion checked")
        return self.d/"p10-fixture.apk",OTHER if self.behavior=="foreign" else SHA,OTHER
    @contextmanager
    def helper(self,*_):
        self.inputs.append("owned normal UI helper")
        yield lambda *_:True
    def p10(self,*args,deadline,progress):
        *_,emit=args
        self.inputs.append("P10 synthetic remote")
        milestones=STEPS[CASES[0]]
        if self.behavior=="early":
            progress(milestones[0])
            emit({"case":CASES[0],"diagnostic":"P10_OWNED_CHOOSER_RETURN_VERIFIED","phases":list(milestones)})
            raise AssertionError("Premature PASS acquired")
        for x in milestones:progress(x)
        emit({"case":CASES[0],"diagnostic":"P10_OWNED_CHOOSER_RETURN_VERIFIED","phases":list(milestones)})
    def v09(self,*args,deadline):
        *_,report=args
        self.inputs.append("V09 synthetic remote")
        for x in STEPS[CASES[1]]:report(x)
        return True
    def load(self,file):
        return {"p10-external/staging.py":{"verify":self.package},"tv-ci-vod.py":{},
            "p10-external/tv-ci-external-player.py":{"Scope":tuple_scope,"run":self.p10},
            "v09-local/normal.py":{"run":self.v09}}[file]
    def planned(self,expected=SHA):
        return dict(ADAPTER["plan"](CI,{"helper":self.helper,"MEDIA":{}},{"adb":adb,"shell":shell,"Stop":Stopped},self.r,
            self.d/"test-pair"/"arm64-v8a.apk",ABI,expected,self.end,
            lambda case,key:self.r.local_phase(ABI,case,key)))
    def test_order_and_valid_exact_scoped_dual_result(self):
        for key in CASES:
            self.r.case(ABI,key,"STARTED")
            tasks=self.planned()
            self.assertEqual(tuple(tasks),CASES)
            with patch.dict(ADAPTER["plan"].__globals__,load=self.load):
                self.assertIs(tasks[key](),True)
            self.r.case(ABI,key,"VERIFIED")
        self.r.finish()
        d=self.r.load()
        self.assertEqual(d["final"],"VERIFIED_TV_ARM64_EXTERNAL_SEARCH")
        self.assertEqual(self.inputs,["same-job stock/companion checked","owned normal UI helper",
                                     "P10 synthetic remote","V09 synthetic remote"])
    def test_premature_success_preserves_prefix_but_never_passes(self):
        self.behavior="early";case=CASES[0]
        self.r.case(ABI,case,"STARTED")
        with patch.dict(ADAPTER["plan"].__globals__,load=self.load),self.assertRaisesRegex(ValueError,"P10_FINAL_CONTRACT"):
            self.planned()[case]()
        with self.assertRaises(ValueError):self.r.case(ABI,case,"VERIFIED")
        self.r.case(ABI,case,"ASSERTION_NOT_MET");self.r.finish()
        self.assertEqual(self.r.load()["tests"][ABI]["proof"][case],[STEPS[case][0]])
        self.assertEqual(self.r.load()["final"],"INCOMPLETE")
    def test_other_stock_never_reaches_companion_or_guest(self):
        self.r.case(ABI,CASES[0],"STARTED")
        with patch.dict(ADAPTER["plan"].__globals__,load=self.load):
            with self.assertRaisesRegex(ValueError,"APK_IDENTITY"):self.planned(OTHER)[CASES[0]]()
            self.assertFalse(self.inputs)
            self.behavior="foreign"
            with self.assertRaisesRegex(ValueError,"P10_STOCK_APK_IDENTITY"):self.planned()[CASES[0]]()
        self.assertEqual(self.inputs,["same-job stock/companion checked"])
    def test_low_budget_and_other_case_are_not_side_effects(self):
        self.end=time.monotonic()+200.
        with patch.dict(ADAPTER["plan"].__globals__,load=self.load):
            for x in CASES:self.assertIs(self.planned()[x](),False)
        self.assertFalse(self.inputs)
    def test_730_seconds_reserved_for_v09_before_any_p10_reset(self):
        end=time.monotonic()+730.
        self.assertFalse(ADAPTER["admit_before_reset"](CASES[0],end))
        self.assertTrue(ADAPTER["admit_before_reset"](CASES[1],end))
        self.assertTrue(ADAPTER["admit_before_reset"](CASES[0],time.monotonic()+1100.))
    def test_absolute_cut_allows_only_own_cleanup_and_restores_original_shell(self):
        CALLS.clear()
        old=adb
        clock=[100.]
        with patch.object(ADAPTER["time"],"monotonic",lambda:clock[0]):
            with ADAPTER["bounded_device"]({"adb":adb,"shell":shell,"Stop":Stopped},105.,120.) as e:
                e["adb"]("reverse","--no-rebind","tcp:12345","tcp:12345",timeout=4)
                clock[0]=104.
                e["shell"]("input","keyevent","KEYCODE_DPAD_RIGHT",timeout=15)
                self.assertLess(CALLS[-1][1],1)
                clock[0]=106.
                with self.assertRaisesRegex(Stopped,"P10_DEADLINE"):e["shell"]("input","keyevent","KEYCODE_DPAD_CENTER")
                with self.assertRaisesRegex(Stopped,"P10_DEADLINE"):e["adb"]("reverse","--remove","tcp:54321")
                e["adb"]("reverse","--remove","tcp:12345")
                e["shell"]("rm","-f","/data/local/tmp/p10-fixture-view-123.xml",timeout=2)
                e["adb"]("uninstall","org.fingmi593.p10atlas")
                self.assertEqual(len(CALLS),5)
            self.assertIs(adb,old)
    def test_successful_reverse_at_cutoff_restores_only_the_new_mapping(self):
        fake_clock=[101.]
        p10_port="tcp:12345"
        other="tcp:54321"
        routes={other:other}
        operations=[]
        def fake(*a,timeout=20,check=True):
            if a==("reverse","--no-rebind",p10_port,p10_port):
                self.assertTrue(check)
                routes[p10_port]=p10_port
                fake_clock[0]=110.01
                operations.append("created")
            elif a==("reverse","--remove",p10_port):
                self.assertTrue(check)
                self.assertLessEqual(timeout,3)
                del routes[p10_port]
                operations.append("removed")
            else:self.fail("unexpected ADB command")
            return "ok"
        with patch.dict(globals(),adb=fake), patch.object(time,"monotonic",lambda:fake_clock[0]):
            with ADAPTER["bounded_device"]({"adb":fake,"Stop":Stopped},110.,124.) as timed:
                with self.assertRaisesRegex(Stopped,"^P10_DEADLINE$"):
                    timed["adb"]("reverse","--no-rebind",p10_port,p10_port)
                with self.assertRaisesRegex(Stopped,"^P10_DEADLINE$"):
                    timed["adb"]("reverse","--remove",other)
        self.assertEqual((routes,operations),({other:other},["created","removed"]))

    def test_previous_companion_help_or_reverse_blocks_any_fresh_reset(self):
        calls=[]
        state={"companion":"","reader":"","reverse":""}
        def sh(*a,timeout=4,check=True):
            calls.append(a)
            if a[:2]==("pm","path"):
                value=state["companion" if a[2]=="org.fingmi593.p10atlas" else "reader"]
                return SimpleNamespace(returncode=int(not value),stdout=value)
            if a[:2]==("pm","clear"):return "Success"
            if a[0]=="am":return "Status: ok"
            if a==("dumpsys","window"):return "mCurrentFocus=com.fongmi.android.tv/.activity.HomeActivity"
            if a==("dumpsys","activity","activities"):return "ResumedActivity com.fongmi.android.tv/.activity.HomeActivity"
            if a[0]=="pidof":return "427"
            self.fail("unexpected guest input")
        def reverse(*a,timeout=4):
            self.assertEqual(a,("reverse","--list"))
            calls.append(a)
            return state["reverse"]
        runner={"shell":sh,"adb":reverse,"Stop":Stopped,"HOME":"synthetic Home"}
        for key,value in (("companion","package:/fixture/base.apk"),("reader","package:/reader/base.apk"),
                          ("reverse","local tcp:12345 tcp:12345")):
            with self.subTest(key=key):
                state[key]=value
                calls.clear()
                with self.assertRaisesRegex(Stopped,"TV_EXTERNAL_SEARCH_PREVIOUS_FIXTURE_PRESENT"):
                    ADAPTER["fresh_home"](runner,time.monotonic()+50.)
                self.assertNotIn(("pm","clear","com.fongmi.android.tv"),calls)
                self.assertFalse(any(x[0]=="am" for x in calls))
                state[key]=""
        calls.clear()
        ADAPTER["fresh_home"](runner,time.monotonic()+50.)
        self.assertEqual(calls[:3],[("pm","path","org.fingmi593.p10atlas"),("pm","path","org.fingmi593.wholeproof"),("reverse","--list")])
        self.assertIn(("pm","clear","com.fongmi.android.tv"),calls)

    def test_new_receipt_only_accepts_the_two_unfinished_search_steps(self):
        self.r=CI["Receipt"](self.d/"tail-receipt",WHO)
        self.r.start(regression=True,external_search_tail=True)
        for phase in CI["PHASES"][1:]:self.r.advance(phase)
        self.r.install(ABI,"STARTED")
        self.r.install(ABI,"VERIFIED",apk_sha256=SHA)
        tail_cases=("P10_EXTERNAL","V09_SEARCH_TAIL")
        values=CI["EXTERNAL_SEARCH_TAIL_STEPS"]
        reached=[]
        def p10(*args,deadline,progress,fast_picker):
            assert fast_picker is True
            self.p10(*args,deadline=deadline,progress=progress)
        def tail(*args,deadline):
            _,_,scope,record=args
            self.assertEqual(scope,("V09_TAIL",ABI,30,"1",True,True))
            reached.append("B_TO_C_ONLY")
            record(values[tail_cases[1]][0])
            with self.assertRaises(ValueError):
                self.r.case(ABI,tail_cases[1],"VERIFIED")
            record(values[tail_cases[1]][1])
            return True
        def load(file):
            if file=="v09-local/normal.py":return {"run_tail":tail}
            if file=="p10-external/tv-ci-external-player.py":return {"Scope":tuple_scope,"run":p10}
            return self.load(file)
        def plan(tail=True):
            return dict(ADAPTER["plan"](CI,{"helper":self.helper,"MEDIA":{}},
                {"adb":adb,"shell":shell,"Stop":Stopped},self.r,self.d/"test-pair"/"arm64-v8a.apk",ABI,SHA,self.end,
                lambda case,key:self.r.local_phase(ABI,case,key),tail=tail))
        with self.assertRaises(ValueError):self.r.case(ABI,"V09_SEARCH_DETAIL","STARTED")
        with patch.dict(ADAPTER["plan"].__globals__,load=load):
            self.r.case(ABI,tail_cases[0],"STARTED")
            with self.assertRaisesRegex(ValueError,"TV_EXTERNAL_SEARCH_APK_IDENTITY"):
                plan(tail=False)[tail_cases[0]]()
            self.assertFalse(self.inputs)
            self.assertEqual(tuple(plan()),tail_cases)
            self.assertTrue(plan()[tail_cases[0]]())
            self.r.case(ABI,tail_cases[0],"VERIFIED")
            self.r.case(ABI,tail_cases[1],"STARTED")
            with self.assertRaises(ValueError):
                self.r.local_phase(ABI,tail_cases[1],"V09_REOPEN_SAME_SITE")
            self.assertTrue(plan()[tail_cases[1]]())
            self.r.case(ABI,tail_cases[1],"VERIFIED")
        self.r.finish()
        result=self.r.load()
        self.assertEqual(result["v"],41)
        self.assertEqual(result["final"],"VERIFIED_TV_ARM64_EXTERNAL_SEARCH_TAIL")
        self.assertEqual(reached,["B_TO_C_ONLY"])
        self.assertEqual(result["tests"][ABI]["proof"][tail_cases[1]],list(values[tail_cases[1]]))
        self.assertLess(len(CI["encode"](result)),8192)

    def test_old_or_mixed_identity_never_reaches_new_profile_tasks(self):
        with self.assertRaises(ValueError):
            CI["Receipt"](self.d/"mixed",WHO).start(regression=True,external_search=True,external_search_tail=True)
        self.r.case(ABI,CASES[0],"STARTED")
        tasks=dict(ADAPTER["plan"](CI,{"helper":self.helper,"MEDIA":{}},{"adb":adb,"shell":shell,"Stop":Stopped},self.r,
            self.d/"test-pair"/"arm64-v8a.apk",ABI,SHA,self.end,lambda *_:None,tail=True))
        with patch.dict(ADAPTER["plan"].__globals__,load=self.load),self.assertRaisesRegex(ValueError,"APK_IDENTITY"):
            tasks["P10_EXTERNAL"]()
        self.assertFalse(self.inputs)
        self.assertTrue(ADAPTER["admit_before_reset"]("V09_SEARCH_TAIL",time.monotonic()+730))
        self.assertFalse(ADAPTER["admit_before_reset"]("V09_SEARCH_TAIL",time.monotonic()+200))

    def test_recent_lane_is_independent_and_keeps_only_two_verified_phases(self):
        from contextlib import redirect_stdout
        import io
        self.r=CI["Receipt"](self.d/"recent-receipt",WHO)
        self.r.start(regression=True,external_recent=True)
        for phase in CI["PHASES"][1:]:self.r.advance(phase)
        self.r.install(ABI,"STARTED")
        self.r.install(ABI,"VERIFIED",apk_sha256=SHA)
        rc,rv=CI["EXTERNAL_RECENT_CASES"]
        def p10(*xs,deadline,progress,fast_picker):
            self.assertIs(fast_picker,True)
            self.p10(*xs,deadline=deadline,progress=progress)
        bad=False
        def recent(*args,deadline,note):
            _,_,scope,record=args
            self.assertEqual(scope,("V09_RECENT_TAIL",ABI,30,"1",True,True))
            note("V09_UNKNOWN_PRIVATE" if bad else "V09_RECENT_C_SEEDED")
            note("V09_RECENT_C_WINDOW_ENTERED")
            for phase in CI["EXTERNAL_RECENT_STEPS"][rv]:record(phase)
            return True
        def load(file):
            if file=="v09-local/normal.py":
                self.fail("unsupported repeated older search lane")
            if file=="v09-local/recent-tail.py":return {"run":recent}
            if file=="p10-external/tv-ci-external-player.py":return {"Scope":tuple_scope,"run":p10}
            return self.load(file)
        def plan(tail=False,recent=True):
            return dict(ADAPTER["plan"](CI,{"helper":self.helper,"MEDIA":{}},
                {"adb":adb,"shell":shell,"Stop":Stopped},self.r,self.d/"test-pair"/"arm64-v8a.apk",
                ABI,SHA,self.end,lambda case,key:self.r.local_phase(ABI,case,key),tail=tail,recent=recent))
        with self.assertRaisesRegex(ValueError,"TV_EXTERNAL_SEARCH_SCOPE"):plan(tail=True)
        with patch.dict(ADAPTER["plan"].__globals__,load=load):
            self.r.case(ABI,rc,"STARTED")
            with self.assertRaisesRegex(ValueError,"TV_EXTERNAL_SEARCH_APK_IDENTITY"):
                plan(tail=True,recent=False)[rc]()
            self.assertFalse(self.inputs)
            self.assertEqual(tuple(plan()),(rc,rv))
            self.assertIs(plan()[rc](),True)
            self.r.case(ABI,rc,"VERIFIED")
            self.r.case(ABI,rv,"STARTED")
            with self.assertRaises(ValueError):self.r.local_phase(ABI,rv,"V09_COLLIDING_CARDS")
            bad=True
            with self.assertRaisesRegex(ValueError,"^V09_RECENT_OBSERVATION_SCOPE$"):plan()[rv]()
            self.assertNotIn(rv,self.r.load()["tests"][ABI]["proof"])
            bad=False
            seen=io.StringIO()
            with redirect_stdout(seen):self.assertIs(plan()[rv](),True)
            self.assertEqual(seen.getvalue().splitlines(),[
                f"{ABI} {rv} OBSERVATION V09_RECENT_C_SEEDED",
                f"{ABI} {rv} OBSERVATION V09_RECENT_C_WINDOW_ENTERED"])
            self.r.case(ABI,rv,"VERIFIED")
        self.r.finish();body=self.r.load()
        self.assertEqual((body["v"],body["final"]),(42,"VERIFIED_TV_ARM64_EXTERNAL_RECENT"))
        self.assertEqual(body["tests"][ABI]["proof"][rv],list(CI["EXTERNAL_RECENT_STEPS"][rv]))
        self.assertLess(len(CI["encode"](body)),8192)

    def test_recent_marker_does_not_select_old_scopes_or_relax_marker_bound(self):
        a=self.d/".ac";a.mkdir(mode=0o700); h=a/"fingmi593-tv-test"
        token="20261219t003500z-01"
        for scope,expected in (("tv-external-recent",True),("tv-external-search-tail",False),
                              ("tv-external-recent-",False),("tv-external-search",False)):
            m=f"mode=full\nscope={scope}\nrun={token}\n"
            h.write_text(m)
            self.assertLess(len(m.encode()),65)
            self.assertIs(LANE["tv_external_recent"](self.d),expected)
            if expected:self.assertTrue(LANE["tv_external_search"](self.d))
        h.write_text(f"mode=full\nscope=tv-external-recent\nrun={token}\n ")
        self.assertFalse(LANE["tv_external_recent"](self.d))

    def test_only_exact_existing_marker_selects_new_scope(self):
        a=self.d/".ac";a.mkdir(mode=0o700)
        m=a/"fingmi593-tv-test"
        for scope,match in (("tv-external-search",True),("tv-subtitle-offset",False),
                            ("tv-regression",False),("tv-external-search-v2",False)):
            m.write_text("mode=full\nscope="+scope+"\nrun=20261218t191105z-01\n")
            self.assertIs(LANE["tv_external_search"](self.d),match)
        for scope,want in (("tv-external-search-tail",True),("tv-external-search",False),
                           ("tv-external-search-tail-junk",False),("tv-subtitle-offset",False)):
            m.write_text("mode=full\nscope="+scope+"\nrun=20261218t191105z-01\n")
            self.assertIs(LANE["tv_external_search_tail"](self.d),want)
            if want:self.assertTrue(LANE["tv_external_search"](self.d))
        m.write_text("mode=full\nscope=tv-external-search\nrun=20261218t191105z-00\n")
        self.assertFalse(LANE["tv_external_search"](self.d))
        m.write_text("mode=full\nscope=tv-external-search-tail\nrun=20261218t191105z-00\n")
        self.assertFalse(LANE["tv_external_search_tail"](self.d))

def tuple_scope(*xs):
    assert xs[:2]==(SHA,OTHER) and xs[2:]==(ABI,30,True,True,True,CASES[0])
    return xs

if __name__=="__main__":unittest.main(verbosity=2)
