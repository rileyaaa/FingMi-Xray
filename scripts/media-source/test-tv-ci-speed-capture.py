from dataclasses import make_dataclass
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

d=Path(__file__).resolve().parent
capture=runpy.run_path(str(d/"tv-ci-speed-capture.py"))
clock=runpy.run_path(str(d/"tv-ci-speed-clock.py"))
Media=make_dataclass("Media",["owner","record_tag","title","status","active","speed","position","updated"])
PID=21
def measure(at,*,tag="view",pid=PID):
    return clock["Snapshot"](Media((pid,"tv",0),tag,"TITLE_MATCH","PLAYING",True,2,4500,at-50),at,at+10)


def reply(ticks,*,prefix=None,suffix="",rcode=0):
    rows="/".join(",".join(map(str,p)) for p in ticks)
    wire=[capture["PREFIX"] if prefix is None else prefix,*capture["FINISH"]]
    raw="\n".join([wire[0]+rows,*wire[1:]])+"\n"+suffix
    return SimpleNamespace(returncode=rcode,stdout=raw)


class Capture(unittest.TestCase):
    def test_exact_pinned_normal_mp4(self):
        data=capture["fixture"](d/"fixtures")
        self.assertEqual((len(data),data[4:8]),(182910,b"ftyp"))

    def test_only_one_fixed_helper_action(self):
        calls=[]
        ticks=[(10000+i*425,10034+i*425,(10000+i*850)//250) for i in range(6)]
        def shell(*args,**kwargs):
            calls.append((args,kwargs))
            return reply(ticks)
        frames=capture["capture"](shell)
        self.assertEqual(len(frames),6)
        self.assertEqual(calls,[(("am","instrument","-w","-r","-e","mode","SPEED_CLOCK",capture["TARGET"]),
                                {"timeout":9,"check":False})])
        self.assertEqual(capture["observed"](frames,after=9980,before=12350),"SPEED_DECODE_2X")
        fabricated=[(10000+i*425,10034+i*425,40+i*3) for i in range(6)]
        self.assertEqual(capture["observed"](capture["receive"](reply(fabricated)),after=9980,before=12350),
                         "SPEED_DECODE_CLOCK_INCONSISTENT")

    def test_non_synthetic_clock_wrong_packet_and_nonmonotonic_host_bracket(self):
        good=[(10000+i*425,10034+i*425,40+i*3) for i in range(6)]
        for wrong in (reply(good,rcode=1),reply(good,suffix="not a single bounded packet"),
                      reply(good,prefix="INSTRUMENTATION_STATUS: probe=BG_CLOCK_PRIVATE;"),
                      reply(good[:4]),reply(good[:-1]+[good[-2]]),reply([*(good[:-1]),(12500,12650,71)]),
                      reply([*good[:-1],(12600,12620,240)])):
            self.assertEqual(capture["receive"](wrong),())

    def test_clock_requires_same_pid_and_playback_session_before_after(self):
        probes=[]
        def prove():
            probes.append("capture")
            return ("fake-frames",)
        def classify(frames,**guard):
            self.assertEqual(frames,("fake-frames",))
            self.assertEqual(guard,{"after":9990,"before":12340})
            return "SPEED_DECODE_2X"
        f=clock["diagnose_rate"]
        a=measure(9980)
        self.assertEqual(f(prove,lambda:measure(12340),a,PID,2,9500,classify),"SPEED_DECODE_2X")
        for next_one in (measure(12340,tag="next"),measure(12340,pid=41),measure(9985),None):
            self.assertEqual(f(prove,lambda:next_one,a,PID,2,9500,classify),"SPEED_DECODE_UNWITNESSED")
        self.assertEqual(f(prove,lambda:measure(12340),a,PID,2,9990,classify),"SPEED_DECODE_UNWITNESSED")
        self.assertEqual(probes,["capture"]*5)


    def test_visual_diagnosis_cannot_turn_failed_published_position_into_pass(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        import time
        class Stop(Exception):pass
        def require(ok,why):
            if not ok:raise Stop(why)
        def wait(fn,why,_):
            if value:=fn():return value
            raise Stop(why)
        guest_stamp=(10100,13200,13600,16700,18900)
        sample=iter(zip(guest_stamp,(2500,5600,6300,9400,13800),(1,1,2,2,2)))
        active=None
        slot=0
        def shell(*args,**kwargs):
            nonlocal active,slot
            if args==("cat","/proc/uptime"):
                if slot%2==0:active=next(sample)
                offset=(slot%2)*10
                slot+=1
                return f"{(active[0]+100+offset)/1000:.2f} 3.00"
            if args==("dumpsys","media_session"):return "OWNED"
            raise AssertionError("unexpected launch input")
        phases=[];notes=[];actions=[]
        def controls(mode,**kwargs):
            actions.append(mode)
            return SimpleNamespace(guest_ms=13320) if mode=="SPEED_TOGGLE" else True
        def actual(raw,label,proof):
            self.assertEqual((raw,label),("OWNED","E03"))
            t,pos,rate=active
            return Media((PID,"tv",0),"episode-three-owner","TITLE_MATCH","PLAYING",True,rate,pos,t)
        @contextmanager
        def fixture(_tv,_mp4,_mkv,*,third_mp4):
            self.assertEqual(third_mp4,b"fixture")
            yield "loopback",SimpleNamespace(untouched_media_gate=lambda _:8,full_file_after=lambda *_:True)
        who={"attempt":"1"}
        report=SimpleNamespace(who=who,load=lambda:{"v":29,"identity":who,"phase":"ANDROID_READY",
               "tests":{"arm64-v8a":{"install":"VERIFIED","cases":{"P07_SPEED":"STARTED"}}}})
        owner=SimpleNamespace(pid=str(PID),verify=lambda *_:None)
        vod={"EPISODES":("E01","E02","E03"),"MEDIA":("aa","bb","cc"),"catalog_server":fixture,
             "show_catalog":lambda *_:owner,"direct_detail":lambda *_:(lambda:True,lambda *_:None),
             "prime_detail":lambda *_:None,"choose_dpad":lambda *_:None,
             "advance_episode":lambda *_:None,"observed_episode":actual}
        obs={"fixture":lambda _:b"fixture","capture":lambda _:("MOCK_OPTICAL",),
             "observed":lambda frames,**fences:"SPEED_DECODE_2X" if
                 frames==("MOCK_OPTICAL",) and fences=={"after":16810,"before":19000} else "WRONG_FENCE"}
        tv=dict(require=require,wait=wait,shell=shell,REPORT=report,Stop=Stop)
        with patch("socket.if_nameindex",return_value=((1,"lo"),)):
            with self.assertRaisesRegex(Stop,"^TV_SPEED_POSITION_NOT_AT_RATE$"):
                clock["run"](tv,vod,{},b"",b"",controls,phases.append,deadline=time.monotonic()+155.,
                             version=29,optical=obs,note=notes.append)
        self.assertEqual(notes,["SPEED_DECODE_2X"])
        self.assertEqual(phases,["BASELINE_EXACT_EPISODE_AND_ONE_X_CLOCK"])
        self.assertEqual(actions,["OWNED_FULLSCREEN","SPEED_TOGGLE"])


if __name__=="__main__":
    unittest.main(verbosity=2)
