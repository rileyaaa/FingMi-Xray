from pathlib import Path
import runpy
from types import SimpleNamespace as N
import unittest

HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"tv-ci-background-optical.py"))
BASE=runpy.run_path(str(HERE/"test-tv-ci-background.py"))
BG=BASE["BG"]
def point(t,pos):
    return BG["Point"](N(speed=1,position=pos),t/1000,(t-10,t+10))
a,b=point(1100,10250),point(1670,15500)
base_frames=((1020,1080,10250),(1610,1670,10750),(2160,2220,11250))
jump_frames=((1020,1080,10250),(1610,1670,15500),(2160,2220,16000))

class Tests(unittest.TestCase):
    def test_fixture_exact(self):
        self.assertEqual(len(S["fixture"]()),S["PIN"][0])

    def test_private_wire_strict(self):
        rows="1010,1050,12/1300,1340,13/1600,1630,14"
        raw=S["PREFIX"]+rows+"\n"+"\n".join(S["FINISH"])+"\n"
        good=N(returncode=0,stdout=raw)
        self.assertEqual(S["private_samples"](good),((1010,1050,3000),(1300,1340,3250),(1600,1630,3500)))
        for bad in (raw+"n\n",raw.replace("1340","1440"),raw.replace("1600","1050"),
                    raw.replace(",14",",264"),raw.replace("WITNESSED","NO_MATCH"),raw*8,
                    raw.replace(",13",",person")):
            self.assertEqual(S["private_samples"](N(returncode=0,stdout=bad)),())
        self.assertFalse(S["private_samples"](N(returncode=1,stdout=raw)))

    def test_clock_calibration_bounded(self):
        times=iter([10.002,10.034]); calls=[]
        def sh(*args,**opts):
            calls.append((args,opts))
            return "7.01 50.00"
        self.assertEqual(S["offset"](sh,lambda:next(times)),(2980,3026))
        self.assertEqual(calls,[(("cat","/proc/uptime"),{"timeout":.8})])
        self.assertEqual(S["combine"]((2980,3026),(3000,3039)),(3000,3026))
        self.assertIsNone(S["combine"]((2980,3026),(3030,3039)))

    def test_identical_publisher_readings_split_visible_results(self):
        self.assertEqual(S["classify"](a,b,base_frames),S["CONTINUOUS"])
        self.assertEqual(S["classify"](a,b,jump_frames),S["GAP"])
        invalid=(base_frames[:2],base_frames[:1]+((1610,1670,10250),)+base_frames[2:],
                 base_frames[:1]+((1610,2500,10750),)+base_frames[2:],
                 base_frames[:2]+((2160,2220,10750),),((0,30,10250),*base_frames[1:]))
        for samples in invalid:
            self.assertEqual(S["classify"](a,b,samples),S["UNWITNESSED"])

    def test_actual_v19_failure_and_accepted_phases_unchanged(self):
        class Spy:
            def __init__(self):
                self.events=[]
            def start(self):
                assert f.ops==["HOME"]
                self.events.append("start")
            def finish(self):
                self.events.append("finish")
            def observe_failure(self,x,y):
                assert x.wire is not None and y.wire is not None
                self.events.append("diagnostic")
        for optical in (None,Spy()):
            f=BASE["Fake"]()
            f.on_return=[(3,250,400,None),(3,5500,520,None),(3,6200,1200,None)]
            life=BG["Lifecycle"](f.tv,BASE["PROOF"],f.owner,clock=f.clock)
            initial=life.enroll()
            with self.assertRaisesRegex(BASE["Stop"],"^BG_OFF_RETURN_POSITION_JUMPED$"):
                life.disabled(initial,f.report.append,optical=optical)
            self.assertEqual(f.report,["OFF_PAUSED_HELD"])
            self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY"])
            self.assertIsNone(life.optical)
            if optical is not None:
                self.assertEqual(optical.events,["start","diagnostic","finish"])

    def test_publication_gap_preserves_failure_and_early_private_evidence(self):
        # A delayed final publication lies outside the fixed approved helper
        # capture. An independently read coalesced *early* pair may still
        # distinguish actual moving frames from stale publisher position.
        # Never report this as the completed OFF return.
        def sample(t,pos,updated):
            media=N(title="TITLE_MATCH",status="PLAYING",position=pos,updated=updated,speed=1)
            return BG["Point"](media,t/1000,(t-10,t+10),"same-window")
        a=sample(1100,10250,12000)
        middle=sample(2250,10250,12150)
        gap=sample(7750,11000,18300)
        frames=((1020,1080,10250),(2210,2270,11250),(2710,2770,11750))
        class Spy:
            def __init__(self):self.pairs=[]
            def observe_failure(self,a,b):self.pairs.append((a,b))
        class Life:
            def __init__(self,points):
                self.points=iter(points);self.now=0
                self.optical=Spy();self.gap_note=None;self.bundled_off_return=False
                self.record=object();self.proof=BASE["PROOF"]
            def clock(self):return self.now
            def req(self,condition,label):
                if not condition:raise BASE["Stop"](label)
            def read(self,*a,**k):
                point=next(self.points);self.now=point.at;return point
            def wait(self,fn,label,seconds):
                for _ in range(12):
                    value=fn()
                    if value is not None:return value
                raise BASE["Stop"](label)
        def advance(life):
            return BG["Lifecycle"].advance(life,"foreground",off_return_note=lambda _:None)
        life=Life([a,middle,gap])
        with self.assertRaisesRegex(BASE["Stop"],"^BG_OFF_RETURN_PUBLICATION_GAP$"):
            advance(life)
        self.assertEqual(life.optical.pairs,[(a,middle)])
        self.assertEqual(S["classify"](a,middle,frames),S["CONTINUOUS"])
        self.assertEqual(S["classify"](a,middle,frames[:1]+((2210,2270,10250),)+frames[2:]),S["UNWITNESSED"])
        no_early=Life([a,gap])
        with self.assertRaisesRegex(BASE["Stop"],"^BG_OFF_RETURN_PUBLICATION_GAP$"):
            advance(no_early)
        self.assertEqual(no_early.optical.pairs,[(a,gap)])
        self.assertEqual(S["classify"](a,gap,frames),S["UNWITNESSED"])
        foreign=BG["Point"](middle.media,middle.at,middle.wire,"other-window")
        wrong=Life([a,foreign,gap])
        with self.assertRaisesRegex(BASE["Stop"],"^BG_OFF_RETURN_PUBLICATION_GAP$"):
            advance(wrong)
        self.assertEqual(wrong.optical.pairs,[(a,gap)])
        good=Life([a,sample(2250,11250,13000)])
        self.assertEqual(advance(good).media.position,11250)
        self.assertEqual(good.optical.pairs,[])

    def test_wire_never_leaves_observer_or_accepts_replaced_owner(self):
        raw=S["PREFIX"]+"1010,1050,12/1300,1340,13/1600,1630,14\n"+"\n".join(S["FINISH"])+"\n"
        origin="owned"
        owner_calls=iter((origin,"new"))
        times=iter((1.000,1.030,1.960,1.990))
        ops=[]; notes=[]
        def sh(*args,**opts):
            ops.append(args)
            if args==("cat","/proc/uptime"):
                return "0.50 9.00" if len(ops)==1 else "1.46 9.00"
            return N(returncode=0,stdout=raw)
        observer=S["Observation"](sh,lambda:next(owner_calls),notes.append,clock=lambda:next(times))
        observer.read_private()
        self.assertFalse(observer.frames)
        self.assertFalse(notes)
        self.assertEqual(ops,[("cat","/proc/uptime"),("am","instrument","-w","-r","-e","mode","BG_CLOCK",S["TARGET"]),
                              ("cat","/proc/uptime")])
        observer.observe_failure(a,b)
        observer.finish()
        self.assertEqual(notes,[S["OBSERVER_UNAVAILABLE"]])

    def test_prearms_with_same_pid_then_accepts_only_matching_foreground_window(self):
        raw=S["PREFIX"]+"100,120,41/650,670,43/1200,1220,45\n"+"\n".join(S["FINISH"])+"\n"
        owner=(("video-token","VideoActivity"),"19")
        calls=[]; notes=[]
        times=iter((1.0,1.015,2.0,2.015))
        def shell(*args,**opts):
            calls.append(args)
            if args==("cat","/proc/uptime"):
                return "0.10 4.20" if len(calls)==1 else "1.10 9.20"
            assert args[:3]==("am","instrument","-w")
            return N(returncode=0,stdout=raw)
        o=S["Observation"](shell,lambda:owner,notes.append,clock=lambda:next(times),lead=lambda:"19")
        o.read_private()
        self.assertEqual(o.owner,owner)
        self.assertEqual(len(o.frames),3)
        self.assertEqual(o.reason,S["TIMELINE_UNWITNESSED"])
        o.thread=N(join=lambda **_:None,is_alive=lambda:False)
        wrong=BG["Point"](b.media,b.at,b.wire,"other-window")
        o.observe_failure(BG["Point"](a.media,a.at,a.wire,"video-token"),wrong)
        o.finish()
        self.assertEqual(notes,[S["OWNER_UNWITNESSED"]])

    def test_bad_clock_and_helper_are_distinct_without_raw_result(self):
        outcomes=[]
        for clock_raw,helper in (("not-a-clock",None),("0.50 6.00",N(returncode=0,stdout="not-a-frame"))):
            o=S["Observation"](lambda *a,**k:clock_raw if a[0]=="cat" else helper,lambda:None,
                               outcomes.append,clock=lambda:1.0,lead=lambda:"11")
            o.read_private()
            o.thread=N(join=lambda **_:None,is_alive=lambda:False)
            o.observe_failure(a,b)
            o.finish()
        self.assertEqual(outcomes,[S["CLOCK_UNWITNESSED"],S["PROBE_UNWITNESSED"]])

if __name__=="__main__":
    unittest.main(verbosity=2)
