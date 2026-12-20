"""Ordinary switch and late-guide sidecar with real localhost + fake Android."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import runpy
import time
from urllib.request import Request
from unittest import TestCase,main
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
cold=runpy.run_path(str(ROOT/"test-guide-cold-journey.py"))
wire=runpy.run_path(str(ROOT/"test-guide-late-wire.py"))
late=wire["late"];base=wire["base"];fixture=wire["fixture"]
Fake=cold["Fake"]; Stop=cold["Stop"]

class Refusal:
    def __init__(self,reason):self.reason=reason
    def __bool__(self):return False


class LateFake(Fake):
    def __init__(self,variant="normal"):
        super().__init__(variant)
        self.station=0;self.hold=None;self.future=None;self.refetched=False
        self.pool=ThreadPoolExecutor(1); self.probes=[];self.drawer_at=None
        self.transition=None;self.focus_calls=[];self.public_focus_changed=False;self.a_guide_reads=0
    def shell(self,*args,**kw):
        if args==("dumpsys","window","displays"):
            self.focus_calls.append(args)
            line=super().shell("dumpsys","window")
            if self.transition=="null":line="  mCurrentFocus=null"
            if self.transition=="other":line=line.replace("com.fongmi.android.tv/.ui.activity.LiveActivity","com.test.other/.Activity")
            if self.transition=="token":line=line.replace("{a1 ","{f4 ")
            return late["FOCUS"]["HEADER"]+"\n  Display: mDisplayId=0 stacks=1\n"+line
        if args==("dumpsys","window") and self.public_focus_changed and self.variant=="anr_history":
            line=super().shell(*args)
            # API30 default dump outputs 'Last ANR' before the current display.
            return ("Last ANR continued\nWINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"+
                    "  Display: mDisplayId=0 stacks=1\n  mCurrentFocus=Window{dead u0 com.old.tv/.NoLongerCurrent}\n"+
                    "WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"+
                    "  Display: mDisplayId=0 stacks=1\n"+line)
        return super().shell(*args)
    def read(self):
        if getattr(self,"variant",None)=="slow_a_picture" and self.station==0 and self.state=="GUIDE":
            time.sleep(.75)
        v=super().read()
        return (str(self.station),v[1],v[2]) if v else None
    def request(self,path,head=False):
        # This preceding-day TCP response is deliberately withheld until
        # the second station is proven. Unrelated synthetic calls stay short.
        if head or path!="/day/atlas-593-one/2026-12-18":
            return super().request(path,head)
        self.log.append((self.epoch,"GET",path))
        with wire["urlopen"](Request(self.origin+path),timeout=2 if self.variant=="old_cancel_local" else 22) as reply:
            return reply.read()
    def select(self,origin,server):
        self.origin=origin;self.state="LIVE"
        self.request("/live.m3u");self.request(base["CLIPS"][0])
        self.request("/day/atlas-593-one/2026-12-19")
        self.future=self.pool.submit(self.request,"/day/atlas-593-one/2026-12-18")
    def wait(self,p,label,budget):
        if label not in {"GUIDE_LATE_A_EXIT_PLAYER_UNWITNESSED","GUIDE_LATE_B_EXIT_PLAYER_UNWITNESSED"}:return super().wait(p,label,budget)
        end=time.monotonic()+min(7,budget)
        while time.monotonic()<end:
            got=p()
            if got:return got
            time.sleep(.025)
        raise Stop(label)
    def controls(self,mode,timeout):
        self.probes.append((mode,timeout))
        if mode=="LNAV" and self.station==0 and not self.public_focus_changed:
            self.public_focus_changed=True
            if self.variant in {"null","other","token"}:self.transition=self.variant
            if self.variant=="pid_changed":self.pid+=1
        if mode=="LG_PLAYER" and timeout==4:
            stuck=self.variant==("b_stuck_open" if self.station else "a_stuck_open")
            if not stuck and self.drawer_at is not None and self.state=="GUIDE" and time.monotonic()>=self.drawer_at+5:
                self.state="LIVE"
            return self.state=="LIVE"
        if mode=="LG_PLAYER" and timeout==6:return self.state=="LIVE"
        if mode=="LG_LIST" and timeout==6:return self.state=="LIST"
        if mode=="LG_ROWS":
            self.a_guide_reads+=1
            if self.variant=="slow_a_picture" and self.a_guide_reads==1:time.sleep(3.75)
            if self.drawer_at is not None and time.monotonic()>=self.drawer_at+5:self.state="LIVE"
            return self.station==0 and self.state=="GUIDE"
        if mode=="LG_SECOND_LIST":return self.station==1 and self.state=="LIST"
        if mode=="LG_SECOND_ROWS":
            expected=1.0<=timeout<=4.0
            if not expected:raise AssertionError("B panel read not time-bound")
            if self.variant=="b_after_wrong" and self.hold.is_set():return False
            if self.variant=="b_time":
                return Refusal("LIVE_GUIDE_SECOND_TIME_FORMAT")
            if self.variant=="b_unknown_reason":
                return Refusal("LIVE_GUIDE_SECOND_UNAUTHORED")
            if self.variant=="refetched" and self.hold.is_set() and not self.refetched:
                self.request("/day/atlas-593-two/2026-12-19")
                self.refetched=True
                time.sleep(.02)
            return self.station==1 and self.state=="GUIDE"
        return super().controls(mode,timeout)
    def key(self,tv,key,code):
        if self.station==0 and key=="DPAD_RIGHT" and self.variant in {"a_retained","a_fullscreen","a_no_rows"}:
            self.require(self.state=="LIST","MOCK_A_GUIDE_OWNER")
            self.keys.append((self.epoch,self.state,key))
            self.drawer_at=time.monotonic()
            self.state={"a_retained":"LIST","a_fullscreen":"LIVE","a_no_rows":"UNKNOWN_A_PANE"}[self.variant]
            return
        if self.station==1 and key=="DPAD_RIGHT" and self.variant in {"b_retained","b_fullscreen","b_no_rows","b_time","b_unknown_reason"}:
            self.require(self.state=="LIST","MOCK_B_GUIDE_OWNER")
            self.keys.append((self.epoch,self.state,key))
            self.state={"b_retained":"LIST","b_fullscreen":"LIVE","b_no_rows":"UNKNOWN_B_PANE","b_time":"UNKNOWN_B_PANE","b_unknown_reason":"UNKNOWN_B_PANE"}[self.variant]
            return
        if key!="DPAD_DOWN":
            ans=super().key(tv,key,code)
            if key=="DPAD_RIGHT":self.drawer_at=time.monotonic()
            return ans
        self.require(self.state=="LIVE" and self.station==0,"MOCK_SWITCH_SURFACE")
        self.keys.append((self.epoch,self.state,key))
        if self.variant=="too_early":
            self.hold.set()
            self.future.result(timeout=3)
            # Let the completed old body reach the ledger before B opens.
            time.sleep(.04)
        if self.variant!="wrong_station":self.station=1
        self.pos=0
        self.fetch_b()
        self.request("/day/atlas-593-two/2026-12-19")
    def fetch_b(self):
        path=base["CLIPS"][1]
        if self.variant in {"first_32k","first_96"}:
            limit=32768 if self.variant=="first_32k" else 96
            req=Request(self.origin+path,headers={"Range":f"bytes=0-{limit-1}"})
            with wire["urlopen"](req,timeout=2) as response:
                expected=self.sample_b if self.sample_b is not None else fixture
                self.assert_range(response,expected,limit)
            return
        if self.variant not in {"ranged","ranged_gap","ranged_head","duplicate_whole","full_flood","repeated_partial"}:
            self.request(path)
            return
        if self.variant in {"duplicate_whole","full_flood"}:
            expected=fixture if self.sample_b is None else self.sample_b
            for _ in range(2 if self.variant=="duplicate_whole" else 5):self.require(self.request(path)==expected,"MOCK_FIXED_BODY_MISMATCH")
            return
        limit=len(fixture)//2
        second=limit+1 if self.variant=="ranged_gap" else limit
        parts=[]
        extents=((0,limit-1),(0,limit-1)) if self.variant=="repeated_partial" else ((0,limit-1),(second,len(fixture)-1))
        for index,(lo,hi) in enumerate(extents):
            method="HEAD" if self.variant=="ranged_head" and index else "GET"
            req=Request(self.origin+path,method=method,headers={"Range":f"bytes={lo}-{hi}"})
            with wire["urlopen"](req,timeout=2) as resp:
                assert resp.status==206 and resp.headers["Content-Range"]==f"bytes {lo}-{hi}/{len(fixture)}"
                value=resp.read()
                assert value==(fixture[lo:hi+1] if method=="GET" else b"")
                parts.append(value)
        if self.variant=="ranged":assert b"".join(parts)==fixture
    @staticmethod
    def assert_range(response,asset,limit):
        assert response.status==206 and response.headers["Content-Range"]==f"bytes 0-{min(limit,len(asset))-1}/{len(asset)}"
        assert response.read()==asset[:limit]

    def run_late(self,sample_b=None):
        self.sample_b=sample_b
        serve=late["run"].__globals__["serve"]
        @contextmanager
        def test_serve(*args,**kwargs):
            with serve(*args,**kwargs) as con:
                self.hold=con[-1]
                yield con
        tv={"require":self.require,"wait":self.wait,"shell":self.shell,"adb":self.adb,
            "Clip":wire["wire"]["Clip"],"D07Requests":wire["wire"]["D07Requests"],"D07Progress":wire["wire"]["D07Progress"],"select_playlist":self.select,
            "d07_initial":self.d07,"d07_session":self.read,
            "media_state":lambda:(0,-1) if self.state=="HOME" else (3,self.pos)}
        vod={"current_window":lambda _tv,n:self.state=="HOME" and n=="HomeActivity","dpad_key":self.key}
        try:
            with patch.object(late["socket"],"if_nameindex",lambda:[(1,"lo")]),                  patch.dict(late["run"].__globals__,{"serve":test_serve}):
                return late["run"](tv,vod,base,fixture,self.controls,
                            lambda live_pid:self.pid==live_pid and self.state=="HOME" and self.variant!="session_remains",
                            self.phases.append,stock=("arm64-v8a",30,True,True),deadline=time.monotonic()+420,timed_witness=True, sample_b=sample_b)
        finally:
            self.pool.shutdown(wait=True)


class LateJourney(TestCase):
    @staticmethod
    def capture_fact(target, fn):
        from contextlib import redirect_stdout
        from io import StringIO
        log=StringIO()
        try:
            with redirect_stdout(log):return fn()
        finally:
            target.extend(l.removeprefix("GUIDE_LATE_NONCREDIT ") for l in log.getvalue().splitlines()
                          if l.startswith("GUIDE_LATE_NONCREDIT "))

    def test_real_localhost_scoped_display_ignores_r1_legacy_anr_focus(self):
        f=LateFake("anr_history")
        self.assertTrue(f.run_late())
        self.assertTrue(f.focus_calls)
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_first_owned_navigation_never_presses_or_retries_on_an_actual_contradiction(self):
        for variant,code in (("null","GUIDE_LATE_DISPLAY_FOCUS_NULL"),("other","GUIDE_LATE_DISPLAY_OTHER_WINDOW"),
                             ("token","GUIDE_LATE_DISPLAY_TOKEN_CHANGED"),("pid_changed","GUIDE_LATE_DISPLAY_PROCESS_CHANGED")):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^"+code+"$"):f.run_late()
                self.assertFalse(f.keys)
                self.assertFalse(f.phases)
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_only_current_single_default_display_has_a_live_witness(self):
        w=late["FOCUS"];decode=w["decode"];h=w["HEADER"]+"\n"
        body="  Display: mDisplayId=0 stacks=2\n  mCurrentFocus=Window{a1 u0 com.fongmi.android.tv/.ui.activity.LiveActivity}\n"
        self.assertEqual(decode(h+body,"LiveActivity"),("a1",None))
        self.assertEqual(decode(h+body.replace("LiveActivity","HomeActivity"),"HomeActivity"),("a1",None))
        for bad in ("x"+h+body,h+body+h+body,h+body+body,h+body.replace("Id=0","Id=2"),
                    h+body+"  mCurrentFocus=null\n",h+"  mCurrentFocus=null\n"+body,h+body.replace(" u0 "," u10 "),
                    h+body.replace("{a1","{malformed"), h+body.replace("LiveActivity","LiveActivity EXITING")):
            self.assertIsNone(decode(bad,"LiveActivity")[0])

    def test_actual_loopback_switch_then_only_old_reply_release(self):
        f=LateFake();actual=[]
        self.assertTrue(self.capture_fact(actual,f.run_late))
        self.assertEqual(actual,["A_PROGRAMME_AND_PLAYING_BEFORE_SWITCH","B_NEW_RESPONSE_AND_PLAYING_NOT_FULL_MEDIA",
            "B_FIXED_MEDIA_BYTES_COVERED","B_VISIBLE_PROGRAMME_BEFORE_A_RELEASE","A_DELAYED_BODY_FINISHED",
            "B_VISIBLE_PROGRAMME_AFTER_A_RELEASE","B_RETAINED_WITHOUT_REFETCH_AND_ADVANCING",
            "B_NORMAL_BACK_RELEASE_WITNESSED"])
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT","DPAD_DOWN",
                                                  "DPAD_CENTER","DPAD_RIGHT","BACK"])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_slow_a_snapshot_preserves_current_playing_before_only_one_guide_read(self):
        f=LateFake("slow_a_picture")
        self.assertTrue(f.run_late())
        self.assertEqual(f.a_guide_reads,1)
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT","DPAD_DOWN",
                                                  "DPAD_CENTER","DPAD_RIGHT","BACK"])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_existing_socket_close_observation_cannot_report_completed_old_body(self):
        f=LateFake("old_cancel_local")
        actual=[]
        self.assertTrue(self.capture_fact(actual,f.run_late))
        self.assertEqual(f.phases,["OLD_CONNECTION_CLOSED_B_RETAINED"])
        self.assertIn("A_DELAYED_TRANSPORT_DISCONNECTED",actual)
        self.assertNotIn("A_DELAYED_BODY_FINISHED",actual)
        accept=runpy.run_path(str(ROOT/"guide-acceptance.py"))
        with self.assertRaisesRegex(ValueError,"^GUIDE_LATE_BODY_NOT_DELIVERED$"):
            accept["late_phase"](f.phases[0])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_first_drawer_classifies_refusal_without_another_key(self):
        for variant,reason in (("a_retained","A_CHANNEL_LIST_RETAINED"),
                               ("a_fullscreen","A_FULLSCREEN_WITHOUT_GUIDE"),
                               ("a_no_rows","A_PROGRAMME_PANE_OR_ROWS_UNWITNESSED")):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_"+reason+"$"):
                    f.run_late()
                self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT"])
                self.assertEqual(f.a_guide_reads,1)
                self.assertFalse(f.phases)
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_a_close_without_stable_fullscreen_never_sends_b_key(self):
        f=LateFake("a_stuck_open")
        with self.assertRaisesRegex(Stop,"^GUIDE_LATE_A_EXIT_PLAYER_UNWITNESSED$"):f.run_late()
        self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT"])
        self.assertFalse(f.phases)
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_compact_fixture_full_first_range_without_relaxing_coverage(self):
        load=runpy.run_path(str(ROOT/"guide-acceptance.py"))
        small=load["compact_second_clip"](ROOT.parent)
        self.assertNotEqual(small,fixture)
        self.assertLess(len(small),32768)
        for asset,variant,witness in ((None,"first_32k",False),(small,"first_32k",True),(small,"first_96",False)):
            with self.subTest(variant=variant,witness=witness):
                f=LateFake(variant)
                if witness:
                    self.assertTrue(f.run_late(asset))
                    self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
                    self.assertEqual([k for _,_,k in f.keys].count("BACK"),1)
                else:
                    actual=[]
                    with self.assertRaisesRegex(Stop,"^GUIDE_LATE_B_MEDIA_COVERAGE_MISSING$"):
                        self.capture_fact(actual,lambda:f.run_late(asset))
                    self.assertEqual(actual,["A_PROGRAMME_AND_PLAYING_BEFORE_SWITCH","B_NEW_RESPONSE_AND_PLAYING_NOT_FULL_MEDIA"])
                    self.assertEqual(f.phases,[])
                    self.assertEqual([k for _,_,k in f.keys].count("DPAD_RIGHT"),1)
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_same_fixed_clip_can_arrive_in_two_real_http_ranges(self):
        f=LateFake("ranged")
        self.assertTrue(f.run_late())
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual([k for _,_,k in f.keys].count("BACK"),1)
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_repeated_fixed_b_bodies_after_key_still_witness_only_same_station(self):
        f=LateFake("duplicate_whole")
        small=runpy.run_path(str(ROOT/"guide-acceptance.py"))["compact_second_clip"](ROOT.parent)
        self.assertLess(len(small),32768)
        self.assertTrue(f.run_late(small))
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual([k for _,_,k in f.keys].count("DPAD_DOWN"),1)
        self.assertEqual([k for _,_,k in f.keys].count("BACK"),1)
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_no_gap_head_repeated_partial_or_full_body_flood_credit(self):
        for variant in ("ranged_gap","ranged_head","repeated_partial","full_flood"):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_B_MEDIA_COVERAGE_MISSING$"):f.run_late()
                self.assertEqual(f.phases,[])
                self.assertEqual([k for _,_,k in f.keys].count("DPAD_RIGHT"),1)
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_b_after_one_dpad_right_distinguishes_states_without_trying_again(self):
        for variant,why in (("b_retained","B_CHANNEL_LIST_RETAINED"),
                            ("b_fullscreen","B_FULLSCREEN_WITHOUT_GUIDE"),
                            ("b_no_rows","B_PROGRAMME_PANE_OR_ROWS_UNWITNESSED")):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_"+why+"$"):f.run_late()
                self.assertEqual(f.phases,[])
                self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT","DPAD_DOWN",
                                                          "DPAD_CENTER","DPAD_RIGHT"])
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_finite_reason_does_not_probe_again_or_accept_untrusted_wire(self):
        for variant,reason,extra in (
                ("b_time","B_TIME_FORMAT",[]),
                ("b_unknown_reason","B_PROGRAMME_PANE_OR_ROWS_UNWITNESSED",[("LG_SECOND_LIST",6),("LG_PLAYER",6)])):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_"+reason+"$"):f.run_late()
                self.assertEqual(f.phases,[])
                self.assertEqual(len(f.keys),5)
                self.assertEqual([i for i in f.probes if i[1]==6],extra)
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_wrong_title_early_reply_and_b_refetch_are_not_false_passes(self):
        for variant,why in (("wrong_station","B_MEDIA_UNWITNESSED"),("too_early","OLD_RESPONSE_OR_CANCEL_UNWITNESSED"),
                            ("b_after_wrong","B_AFTER_PROGRAMME_UNWITNESSED"),
                            ("b_stuck_open","B_EXIT_PLAYER_UNWITNESSED"),
                            ("refetched","LEDGER_B_PROGRAMME_REFETCHED"),("session_remains","NORMAL_EXIT_UNWITNESSED")):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                actual=[]
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_"+why+"$"):
                    self.capture_fact(actual,f.run_late)
                self.assertNotIn("B_NORMAL_BACK_RELEASE_WITNESSED",actual)
                if variant=="refetched":
                    self.assertIn("B_VISIBLE_PROGRAMME_AFTER_A_RELEASE",actual)
                    self.assertNotIn("B_RETAINED_WITHOUT_REFETCH_AND_ADVANCING",actual)
                self.assertEqual(f.phases,[])
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))
                self.assertEqual([k for _,_,k in f.keys].count("DPAD_DOWN"),1)
                if variant in ("b_after_wrong","b_stuck_open"):
                    self.assertEqual([k for _,_,k in f.keys].count("BACK"),0)


if __name__=="__main__":main(verbosity=2)
