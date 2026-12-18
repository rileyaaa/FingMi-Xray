from contextlib import contextmanager
from pathlib import Path
import runpy
from types import SimpleNamespace
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
import time
import unittest

D=Path(__file__).resolve().parent
line=runpy.run_path(str(D/"tv-ci-live-line.py"))
vod=runpy.run_path(str(D/"tv-ci-vod.py"))
K=line["PATHS"]
M=b"\0\0\0\0ftyp"+b"A"*120
N=b"\0\0\0\0ftyp"+b"B"*120
class Stop(Exception):pass
def req(ok,why):
    if not ok:raise Stop(why)


class Lines(unittest.TestCase):
    def test_fixture_same_station_named_order_exact(self):
        f=line["Fixture"](18020,M,N)
        m=f.route(K[0])[2].decode().splitlines()
        self.assertEqual(m,["#EXTM3U",'#EXTINF:-1 tvg-chno="1" group-title="Atlas",Fixture0',
           "http://127.0.0.1:18020/atlas-line-one.mp4$Atlas Primary",
           "http://127.0.0.1:18020/atlas-line-two.mp4$Atlas Alternate"])
        for stray in ("//atlas-line-one.mp4",K[1]+"?external=none",K[2]+"/"):
            self.assertIsNone(f.route(stray))
        for wrong in (0,65536,1.,True):
            with self.assertRaisesRegex(ValueError,"FIXTURE_SCOPE"):line["Fixture"](wrong,M,N)
        with self.assertRaisesRegex(ValueError,"FIXTURE_SCOPE"):line["Fixture"](18020,M,M)

    def test_untouched_line_then_full_ranged_body_only(self):
        ticks=[1.]
        j=line["Lines"](line["Fixture"](18020,M,N).data,clock=lambda:ticks[0])
        j.arm()
        self.assertEqual(j.summary(),"LINE_NEW_GET_MISSING")
        ticks[0]=2.
        j.start_catalog(K[2],2.)
        self.assertEqual(j.summary(),"LINE_NEW_BODY_INCOMPLETE")
        j.complete_span(K[2],2.,0,48,len(N))
        self.assertEqual(j.summary(),"LINE_NEW_BODY_INCOMPLETE")
        j.complete_span(K[2],2.,49,len(N),len(N)) # one missing byte
        self.assertEqual(j.summary(),"LINE_NEW_BODY_INCOMPLETE")
        j.complete_span(K[2],2.,47,51,len(N))
        self.assertEqual(j.summary(),"LINE_NEW_COMPLETE_BODY")
        j.start_catalog(K[2],0.5) # a prior request delivered late
        self.assertEqual(j.summary(),"LINE_GET_PREDATES_ACTION")

    def test_action_gate_rejects_prior_get_and_wrong_size(self):
        j=line["Lines"](line["Fixture"](18020,M,N).data)
        j.start_catalog(K[2],time.monotonic())
        with self.assertRaisesRegex(ValueError,"ALREADY_REQUESTED"):j.arm()
        j=line["Lines"](line["Fixture"](18020,M,N).data)
        j.arm();t=time.monotonic()+0.5;j.start_catalog(K[2],t)
        j.complete_span(K[2],t,0,16,len(N)+1)
        self.assertEqual(j.summary(),"LINE_EVIDENCE_INVALID")

    def test_actual_loopback_head_range_and_owned_reverse_cleanup(self):
        routes={};calls=[]
        def adb(*args,**kw):
            calls.append(args)
            if args[1]=="--list":return "\n".join(f"local {a} {b}" for a,b in routes.items())
            if args[1]=="--no-rebind":routes[args[2]]=args[3]
            if args[1]=="--remove":del routes[args[2]]
        tv={"adb":adb,"require":req}
        def eventually(test):
            until=time.monotonic()+0.5
            while time.monotonic()<until:
                if test():return
                time.sleep(.01)
            self.fail("missing response marker")
        with line["server"](tv,vod,M,N) as (origin,host):
            for path in K[:2]:
                with urlopen(origin+path,timeout=2) as response:response.read()
                eventually(lambda:host.journal.full(path))
            host.journal.arm()
            with urlopen(Request(origin+K[2],method="HEAD"),timeout=2) as response:response.read()
            self.assertEqual(host.journal.summary(),"LINE_NEW_GET_MISSING")
            for a,b in ((0,47),(48,len(N)-1)):
                with urlopen(Request(origin+K[2],headers={"Range":f"bytes={a}-{b}"}),timeout=2) as response:
                    self.assertEqual(response.status,206)
                    self.assertEqual(response.read(),N[a:b+1])
            eventually(lambda:host.journal.summary()=="LINE_NEW_COMPLETE_BODY")
            with self.assertRaises(HTTPError) as result:urlopen(origin+"/foreign.mp4",timeout=2)
            self.assertEqual(result.exception.code,404)
        self.assertEqual(routes,{})
        self.assertEqual(len([r for r in calls if r[1]=="--remove"]),1)

    def drive(self,*,early=False,action=True,playing=True,read=True,stale=False,clear=True,refusal=None,by_long=False,long_rejected=False,replace_after_long=False,request_on_long=False,timed=False,remote=False,late=False):
        events=[];notes=[];window=[(12,"aa")]
        j=line["Lines"](line["Fixture"](18020,M,N).data)
        base=time.monotonic()
        tick=[base]
        select="LIVE_LINE_SELECT_REMOTE" if remote else "LIVE_LINE_SELECT_OPEN" if by_long else "LIVE_LINE_SELECT"
        read_mode="LIVE_LINE_READ_REMOTE" if remote else "LIVE_LINE_READ_OPEN" if by_long else "LIVE_LINE_READ"
        def deliver(path):
            ts=(base+0.6 if path==K[2] and not early else time.monotonic())
            j.start_catalog(path,ts)
            j.complete_media_file(path,ts)
        deliver(K[0]);deliver(K[1])
        if early:deliver(K[2])
        def calibrate(*_):
            if timed:return (tick[0],tick[0],10.+tick[0]-base)
            follows=select in events
            at=base
            return (at+(1.01 if follows else 0),at+(1.01 if follows else 0),11.01 if follows else 10.)
        def controls(mode,*,timeout):
            events.append(mode)
            if mode=="LIVE_EXIT_READY":return clear
            if mode==select and refusal is not None:
                return SimpleNamespace(reason=refusal)
            if mode==select and action:
                if remote and request_on_long:
                    j.start_catalog(K[2],base+0.10);j.complete_media_file(K[2],base+0.10)
                if timed:
                    click_ms=round((10.+tick[0]-base+4.)*1000)
                    stamp=tick[0]+4.3
                    if not request_on_long:
                        j.start_catalog(K[2],stamp);j.complete_media_file(K[2],stamp)
                    tick[0]+=(10.05 if late else 4.75)
                    return SimpleNamespace(guest_ms=click_ms)
                if not (remote and request_on_long):deliver(K[2])
                if stale:window[0]=(13,"bb")
                return SimpleNamespace(guest_ms=10500)
            return mode==read_mode and read
        def wait(fn,reason,seconds):
            for _ in range(3):
                if got:=fn():return got
            raise Stop(reason)
        def shell(*args,timeout,check):
            self.assertEqual(args,("input","dpad","keyevent","--longpress","KEYCODE_DPAD_CENTER"))
            self.assertTrue(by_long and not remote and not check and timeout==5)
            events.append("LONG_OK")
            if timed:tick[0]+=5.75
            if replace_after_long:window[0]=(13,"replacement")
            if request_on_long:
                j.start_catalog(K[2],base+0.10);j.complete_media_file(K[2],base+0.10)
            return SimpleNamespace(returncode=1 if long_rejected else 0,stdout="")
        tv={"require":req,"wait":wait,"shell":shell,"Stop":Stop,
            "D07Progress":lambda expected:SimpleNamespace(witnessed=lambda sample,_:
                   expected==sample[0] and sample[1]==3),
            "d07_session":lambda:("0",3 if playing or select not in events else 2,1000),
            "select_playlist":lambda origin,_:events.append("PLAYLIST")}
        guide={"live_owner":lambda *_:window[0]}
        def end(*args,station,**kwargs):
            self.assertEqual(station,"0")
            events.append("BACK_RELEASE")
        try:
            result=line["exercise"](tv,vod,{"exit_without_overlay":end,"clock_read":calibrate},guide,controls,
                 "http://127.0.0.1:18020",SimpleNamespace(journal=j),events.append,notes.append,
                 deadline=time.monotonic()+160.,clock=(lambda:tick[0]) if timed else time.monotonic,dpad=by_long,
                 open_by_long_ok=by_long,focus_long_ok=remote)
        except Stop as exc:result=str(exc)
        return result,events,notes

    def test_order_has_one_action_one_read_and_verified_back(self):
        result,stages,notes=self.drive()
        self.assertTrue(result)
        self.assertEqual(stages,["PLAYLIST","LINE_PRIMARY_SAME_STATION_PLAYING","LIVE_EXIT_READY","LIVE_LINE_SELECT",
          "LINE_EXACT_CONTROL_ACTIVATED","LINE_ALTERNATE_NEW_BODY_AND_SAME_STATION_PLAYING","LIVE_EXIT_READY","LIVE_LINE_READ",
          "LINE_EXACT_ALTERNATE_LABEL","BACK_RELEASE","LINE_NORMAL_EXIT"])
        self.assertEqual(notes,[])

    def test_control_and_body_do_not_fake_playing_or_alternate_label(self):
        for kwargs,error in [
           ({"action":False},"LINE_CONTROL_NOT_ACTIVATED"),
           ({"playing":False},"LINE_ALTERNATE_NOT_PLAYING"),
           ({"read":False},"LINE_ALTERNATE_LABEL_NOT_READ"),
           ({"stale":True},"LINE_OWNER_CHANGED"),
           ({"early":True},"LINE_INITIAL_WRONG_BODY"),
           ({"clear":False},"LINE_PLAYER_SURFACE_UNWITNESSED"),
           ({"refusal":"LIVE_LINE_CHIP_UNWITNESSED"},"LINE_CONTROL_LIVE_LINE_CHIP_UNWITNESSED")]:
            result,events,notes=self.drive(**kwargs)
            self.assertEqual(result,error)
            self.assertNotIn("BACK_RELEASE",events)
            self.assertNotIn("LINE_NORMAL_EXIT",events)
            if not kwargs.get("playing",True):self.assertEqual(notes,["LINE_NEW_COMPLETE_BODY"])
            if not kwargs.get("clear",True):self.assertNotIn("LIVE_LINE_SELECT",events)

    def test_long_ok_is_single_per_open_and_not_the_alternate_click(self):
        result,stage,notes=self.drive(by_long=True)
        self.assertTrue(result)
        self.assertEqual(stage,["PLAYLIST","LINE_PRIMARY_SAME_STATION_PLAYING","LIVE_EXIT_READY","LONG_OK",
                                "LIVE_LINE_SELECT_OPEN","LINE_EXACT_CONTROL_ACTIVATED",
                                "LINE_ALTERNATE_NEW_BODY_AND_SAME_STATION_PLAYING","LIVE_EXIT_READY","LONG_OK",
                                "LIVE_LINE_READ_OPEN","LINE_EXACT_ALTERNATE_LABEL","BACK_RELEASE","LINE_NORMAL_EXIT"])
        self.assertEqual(notes,[])
        for changes,why in [({"long_rejected":True},"LINE_LONG_OK_NOT_ACKNOWLEDGED"),
                            ({"replace_after_long":True},"LINE_OWNER_CHANGED"),
                            ({"request_on_long":True},"LINE_ALTERNATE_NOT_PLAYING"),
                            ({"clear":False},"LINE_PLAYER_SURFACE_UNWITNESSED")]:
            result,stage,notes=self.drive(by_long=True,**changes)
            self.assertEqual(result,why); self.assertNotIn("LINE_NORMAL_EXIT",stage)
            self.assertEqual(stage.count("LONG_OK"),0 if changes.get("clear") is False else 1)
            if changes.get("request_on_long"):self.assertEqual(notes,["LINE_GET_PREDATES_ACTION"])
            else:self.assertNotIn("LINE_EXACT_CONTROL_ACTIVATED",stage)

    def test_combined_remote_separate_entry_and_never_use_external_long_ok(self):
        results,steps,diag=self.drive(by_long=True,remote=True,timed=True)
        self.assertTrue(results)
        self.assertEqual(steps,["PLAYLIST","LINE_PRIMARY_SAME_STATION_PLAYING","LIVE_EXIT_READY",
            "LIVE_LINE_SELECT_REMOTE","LINE_EXACT_CONTROL_ACTIVATED","LINE_ALTERNATE_NEW_BODY_AND_SAME_STATION_PLAYING",
            "LIVE_EXIT_READY","LIVE_LINE_READ_REMOTE","LINE_EXACT_ALTERNATE_LABEL","BACK_RELEASE","LINE_NORMAL_EXIT"])
        self.assertEqual(diag,[])

    def test_combined_remote_refuses_body_before_line_or_unbounded_calibration(self):
        for opts,why in (({"request_on_long":True},"LINE_ALTERNATE_NOT_PLAYING"),
                         ({"late":True},"LINE_ACTION_CLOCK_UNWITNESSED"),
                         ({"read":False},"LINE_ALTERNATE_LABEL_NOT_READ")):
            with self.subTest(opts=opts):
                outcome,steps,diag=self.drive(by_long=True,remote=True,timed=True,**opts)
                self.assertEqual(outcome,why)
                self.assertNotIn("BACK_RELEASE",steps)
                if opts.get("request_on_long"):
                    self.assertEqual(diag,["LINE_GET_PREDATES_ACTION"])

    def test_new_remote_strict_fixed_wire(self):
        media=runpy.run_path(str(D/"tv-ci-media.py"))
        fact=media["parse_control_output"]
        denied="LIVE_LINE_REMOTE_FOCUS_UNWITNESSED"
        def packet(mark,success=True):
            return ("INSTRUMENTATION_STATUS: probe="+mark+"\nINSTRUMENTATION_STATUS_CODE: 1\n"
                    +"INSTRUMENTATION_RESULT: signal="+("WITNESSED" if success else "NO_MATCH")+"\n"
                    +"INSTRUMENTATION_CODE: "+("-1" if success else "0"))
        self.assertEqual(fact("LIVE_LINE_SELECT_REMOTE",SimpleNamespace(returncode=0,stdout=packet("LIVE_LINE_PRIVATE;123"))).guest_ms,123)
        self.assertTrue(fact("LIVE_LINE_READ_REMOTE",SimpleNamespace(returncode=0,stdout=packet("LIVE_LINE_ALTERNATE_LABEL"))))
        for scope in ("LIVE_LINE_SELECT_REMOTE","LIVE_LINE_READ_REMOTE"):
            self.assertEqual(fact(scope,SimpleNamespace(returncode=0,stdout=packet(denied,False))).reason,denied)
            for raw in (packet(denied),packet("LIVE_LINE_ALTERNATE_LABEL")+"\nEXTRA",
                        packet(denied+" UNEXPECTED",False),"outside\n"+packet("LIVE_LINE_PRIVATE;123")):
                self.assertFalse(fact(scope,SimpleNamespace(returncode=0,stdout=raw)))

    def test_long_ok_readiness_does_not_consume_click_calibration(self):
        result,stages,notes=self.drive(by_long=True,timed=True)
        self.assertIs(result,True)
        self.assertEqual(stages.count("LIVE_LINE_SELECT_OPEN"),1)
        self.assertEqual(stages[-1],"LINE_NORMAL_EXIT")
        self.assertEqual(notes,[])

    def test_real_five_second_banner_outlasts_old_helper(self):
        polls=[]
        redraw=[0]
        def controls(mode,*,timeout):
            self.assertEqual((mode,timeout),("LIVE_EXIT_READY",5))
            redraw[0]+=125
            polls.append(redraw[0])
            return redraw[0]>=5000
        def wait(predicate,reason,limit):
            self.assertEqual(limit,10)
            for i in range(80):
                if predicate():return True
            raise Stop(reason)
        self.assertFalse(any(t>=5000 for t in range(125,30*125+1,125)))
        self.assertTrue(line["await_clear"](wait,controls,lambda:None,"WRONG"))
        self.assertEqual(polls[-1],5000)

    def test_alt_get_must_follow_real_click_not_menu_or_preflight(self):
        f=line["click_latest"]
        self.assertAlmostEqual(f((100.,100.01,10.),(101.1,101.11,11.1),10500),100.512)
        self.assertIsNone(f((100.,100.01,10.),(102.1,102.11,11.1),10500))
        self.assertIsNone(f((100.,100.01,10.),(101.1,101.11,11.1),9900))
        self.assertIsNone(f((100.,100.01,10.),(101.1,101.11,11.1),11200))
        j=line["Lines"](line["Fixture"](18020,M,N).data,clock=lambda:100.)
        j.arm()
        j.start_catalog(K[2],100.5)
        j.complete_media_file(K[2],100.5)
        self.assertEqual(j.summary(100.512),"LINE_GET_PREDATES_ACTION")

    def test_reject_scope_before_fixture_creation(self):
        def no_server(*_):raise AssertionError("must not create server outside correct namespace")
        tv={"require":req,"REPORT":object()}
        with patch.dict(line["run"].__globals__,server=no_server):
            with patch.object(line["socket"],"if_nameindex",return_value=((1,"lo"),(2,"eth0"))):
                with self.assertRaisesRegex(Stop,"WRONG_SCOPE"):
                    line["run"](tv,vod,{},None,M,N,lambda *a:True,None,None,
                                deadline=time.monotonic()+160.,version=29)

if __name__=="__main__":
    unittest.main(verbosity=2)
