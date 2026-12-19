"""Actual local HTTP/range/MP4 plus fake TV surfaces; no Android result."""
from http.client import HTTPConnection
from pathlib import Path
import runpy
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
M=runpy.run_path(str(HERE/"tv-ci-live-import.py"))
P=runpy.run_path(str(HERE/"tv-ci-media-proof.py"))
ST=runpy.run_path(str(HERE/"tv-ci-source-storage.py"))
TXT,M3U,BAD,EMPTY,TA,MA=(M[k] for k in ("TXT","M3U","BAD","EMPTY","TPLAY","MPLAY"))
HDR,VAL=M["HEADER"],M["VALUE"]
NONCE="e135abcd01234567"
PKG=M["PKG"]
HEAD="MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"


def fetch(f,key,*,method="GET",headers=None):
    port=int(f.base.rsplit(":",1)[1])
    with_socket=HTTPConnection("127.0.0.1",port,timeout=2)
    try:
        with_socket.request(method,f.paths[key],headers=headers or {})
        resp=with_socket.getresponse()
        raw=resp.read()
        return resp.status,raw
    finally:
        with_socket.close()


class Bridge:
    def __init__(self):
        self.port=None
        self.owned=False
        self.calls=[]
    def adb(self,*a,timeout,check=True):
        self.calls.append(a[:2])
        if a==("reverse","--list"):
            return f"emulator {self.port} {self.port}" if self.owned else ""
        if a[:2]==("reverse","--no-rebind"):
            assert len(a)==4 and a[2]==a[3]
            self.port=a[2];self.owned=True
            return ""
        if a[:2]==("reverse","--remove"):
            assert self.owned and a[2]==self.port
            self.owned=False
            return ""
        raise AssertionError(a)


class FakeUI:
    def __init__(self,fixture,fault=""):
        self.f,self.fault=fixture,fault
        self.field=""
        self.visible=""
        self.surface="Home"
        self.error=None
        self.plays=[]
        self.hits=[]
        self.toast_reads=0
    def home_settings(self):
        assert self.surface=="Home"
        self.surface="Settings"
    def enter(self,value,old,arm):
        assert self.surface=="Settings" and self.field in old
        idx=next(k for k in (TXT,M3U,BAD,EMPTY) if self.f.url(k)==value)
        self.field=value
        arm()
        self.hits.append(idx)
        if self.fault=="no_response" and idx==BAD:
            status,bits=fetch(self.f,idx,method="HEAD")
            assert status==200 and bits==b""
            self.error=BAD  # a queued lookalike is not a completed post-key body.
            return
        status,bits=fetch(self.f,idx)
        assert status==200 and bits==self.f.data[idx]
        self.error=idx if idx in (BAD,EMPTY) else None
        if self.error is None:self.visible=value
    def selected(self,value,received):
        self.wait(lambda:received() and value==self.visible,"L04_IMPORT_SELECTED_SOURCE_UNWITNESSED",1)
    def back_to_home(self):
        assert self.surface=="Settings"
        self.surface="Home"
    def rejected(self,*,empty=False):
        self.toast_reads+=1
        if self.fault=="no_toast":
            return False
        return self.error==(EMPTY if empty else BAD)
    def wait(self,action,code,seconds):
        # HTTP response bytes can be delivered immediately before the writer
        # publishes completion. The guest path polls too; never assume order
        # from Python thread scheduling.
        until=time.monotonic()+.25
        while time.monotonic()<until:
            if action():return
            time.sleep(.003)
        raise ValueError(code)
    def choose_history(self,value,arm):
        assert self.surface=="Settings" and self.error and value==self.f.url(M3U)
        self.field=self.visible=value
        self.error=None
        arm()
        status,bits=fetch(self.f,M3U)
        self.hits.append(M3U)
        assert status==200 and bits==self.f.data[M3U]
    def play(self,caption,received,arm):
        assert self.surface=="Home"
        key=TA if caption=="Atlas593" else MA
        if self.fault=="early_get":
            status,_=fetch(self.f,key,headers={HDR:VAL} if key==MA else {})
        arm()
        if self.fault!="early_get":
            hdr={HDR:VAL} if key==MA else {}
            if key==MA and self.fault=="wrong_header":hdr={HDR:"unrelated"}
            if key==TA and self.fault=="header_spread":hdr={HDR:VAL}
            status,bits=fetch(self.f,key,headers=hdr)
            self.hits.append(key)
            assert status in (200,412) and bits
        self.wait(lambda:received(time.monotonic()),"L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",1)
        self.plays.append(caption); self.surface="Live"
        return caption
    def exit_live(self,owner):
        assert self.surface=="Live" and self.plays[-1]==owner
        self.surface="Home"


class PlaybackClock:
    """Drive the real Tv.play closure, not a fake success verdict."""
    def __init__(self,fault=""):
        self.fault=fault
        self.at=time.monotonic()
        self.screen_name="HomeActivity"
        self.owner="aa"
        self.number=0
        self.protocol=[]
    def now(self):
        self.at+=.01
        return self.at
    def sleep(self,d):self.at+=d
    def sh(self,*args,timeout,check=True):
        if args==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            self.protocol.append("open")
            self.screen_name="LiveActivity"
            return SimpleNamespace(returncode=0,stdout="")
        assert args==("dumpsys","media_session")
        self.number+=1
        owner=21 if self.fault!="wrong_pid" else 22
        if self.fault=="wrong_after" and self.number>1:self.owner="bb"
        tag="S" if self.fault!="new_record" or self.number<2 else "R"
        label="AtlasStandby" if self.fault!="wrong_title" else "Atlas593"
        progress=500 if self.fault=="frozen" else self.number*1000
        stamp=1000 if self.fault=="frozen" else self.number*1000
        return (HEAD+f"    {tag} {PKG}/{tag} (userId=0)\n"
                f"       ownerPid={owner}, ownerUid=10123, userId=0\n"
                f"       package={PKG}\n       active=true\n"
                f"       metadata: size=2, description={label}, null, null\n"
                f"       state=PlaybackState {{state=PLAYING(3), position={progress}, speed=1.0, updated={stamp}}}\n")

    def make(self):
        owner=self
        class Surface:
            def __init__(self,tv,until):
                self.tv=tv;self.sh=tv["shell"];self.wait=tv["wait"]
            def owns(self,pkg,activity=None):
                if pkg==PKG and (activity is None or activity==owner.screen_name):
                    return (owner.owner,PKG,owner.screen_name)
            def screen(self,cls):
                hit=self.owns(PKG,cls);assert hit
                return hit
            def click(self,test,*,cls):
                assert test({"resource-id":PKG+":id/text","text":"Live"})
                self.key(self.screen(cls),"DPAD_CENTER")
        bound=M["Bound"]({"shell":self.sh},self.now()+100,self.now,self.sleep)
        result=M["driver"]({"Driver":Surface},P,bound,bound,NONCE)
        result.pid="21"
        # This fixture tests the playback clock after a known activation.
        # The actual Home navigation is tested in the independent owned UI fixture.
        def open_known(goal,arm):
            assert goal=="live"
            result.next_action=arm
            result.key(result.screen("HomeActivity"),"DPAD_CENTER")
            assert result.next_action is None
        result.home_function=open_known
        return result
    def go(self):
        return self.make().play("AtlasStandby",lambda when:self.fault!="no_body",lambda:self.protocol.append("fence"))


class Import(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload=M["clip"]()

    def pair(self):
        bridge=Bridge()
        clock=time.monotonic
        active=M["Bound"]({"adb":bridge.adb},clock()+20,clock,time.sleep)
        clean=M["Bound"]({"adb":bridge.adb},clock()+32,clock,time.sleep)
        return M["server"](active,clean,NONCE,self.payload),bridge

    def test_normal_three_journeys_recover_bad_and_zero_byte(self):
        phases=[]
        cm,bridge=self.pair()
        with cm as f:
            d=FakeUI(f)
            self.assertTrue(M["exercise"](d,f,phases.append,check_empty=True))
        self.assertEqual(tuple(phases),M["RECORDS"]+M["EMPTY_RECORDS"])
        self.assertEqual(d.hits,[TXT,TA,M3U,MA,BAD,M3U,MA,EMPTY,M3U,MA])
        self.assertEqual(d.plays,["Atlas593","AtlasStandby","AtlasStandby","AtlasStandby"])
        self.assertFalse(bridge.owned)
        self.assertEqual(bridge.calls.count(("reverse","--remove")),1)

    def refused(self,fault,required,completed):
        phases=[]
        cm,bridge=self.pair()
        with cm as f:
            d=FakeUI(f,fault)
            with self.assertRaisesRegex(ValueError,required):
                M["exercise"](d,f,phases.append)
        self.assertEqual(tuple(phases),M["RECORDS"][:completed])
        self.assertFalse(bridge.owned)
        return d

    def test_bad_response_without_toast_is_not_recovery(self):
        d=self.refused("no_toast","L04_IMPORT_ERROR_TOAST_NOT_WITNESSED",2)
        self.assertEqual(d.hits[-1],BAD)
        self.assertEqual(d.plays.count("AtlasStandby"),1)

    def test_head_only_response_remains_distinct_from_a_missing_toast(self):
        d=self.refused("no_response","L04_IMPORT_BAD_RESPONSE_BODY_NOT_WITNESSED",2)
        self.assertEqual(d.hits[-1],BAD)
        self.assertEqual(d.toast_reads,1)  # only the pre-key no-stale check
        self.assertEqual(d.plays.count("AtlasStandby"),1)

    def test_missing_or_wrong_custom_header_not_playing(self):
        self.refused("wrong_header","L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",1)

    def test_header_spread_into_txt_rejected(self):
        self.refused("header_spread","L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",0)

    def test_before_key_request_not_new_media(self):
        self.refused("early_get","L04_IMPORT_MEDIA_OR_PROGRESS_NOT_WITNESSED",0)

    def test_ranged_body_requires_all_bytes_same_gated_epoch(self):
        cm,_=self.pair()
        with cm as f:
            n=f.fence(MA)
            begin=time.monotonic()
            status,received=fetch(f,MA,method="HEAD")
            self.assertEqual((status,received),(200,b""))
            self.assertFalse(f.done(MA,n,time.monotonic()))
            status,received=fetch(f,MA,headers={HDR:VAL,"Range":"bytes=0-19"})
            self.assertEqual((status,received),(206,self.payload[:20]))
            self.assertFalse(f.done(MA,n,time.monotonic()))
            status,received=fetch(f,MA,headers={HDR:VAL,"Range":"bytes=20-"})
            self.assertEqual((status,received),(206,self.payload[20:]))
            FakeUI(f).wait(lambda:f.done(MA,n,time.monotonic()),"range full delivery",1)
            self.assertFalse(f.done(MA,n,begin))
            n2=f.fence(MA)
            self.assertFalse(f.done(MA,n2,time.monotonic()))

    def test_exact_header_binds_only_fixture_lane(self):
        cm,_=self.pair()
        with cm as f:
            pending=f.fence(MA)
            self.assertEqual(fetch(f,MA)[0],412)
            self.assertEqual(fetch(f,MA,headers={HDR:VAL}),(200,self.payload))
            self.assertFalse(f.done(MA,pending,time.monotonic()))
            self.assertEqual(fetch(f,TXT,headers={HDR:VAL})[0],412)

    def test_only_one_exact_rejection_enqueued_by_the_live_pid(self):
        fn=M["rejected_toast"]
        def entry(pid,msg):
            return f"    TextToastRecord{{bad0 {pid}:{PKG}/u0a123 token=t text={msg} duration=1}}"
        def dump(*records):
            return "Current Notification Manager state:\n  Toast Queue:\n"+"\n".join(records)+"\n  \n  Notification List:\n"
        bad=entry("21","配置取得失敗\n"+M["REJECTED"])
        empty=entry("21","配置取得失败")
        self.assertTrue(fn(dump(bad),"21"))
        self.assertTrue(fn(dump(empty),"21",empty=True))
        self.assertFalse(fn(dump(entry("22","配置取得失敗\n"+M["REJECTED"])),"21"))
        self.assertFalse(fn(dump(bad),"21",empty=True))
        self.assertFalse(fn(dump(empty),"21"))
        self.assertFalse(fn(dump(bad,bad),"21"))
        self.assertFalse(fn(" Notification List:\n"+bad+"\n", "21"))
        self.assertFalse(fn(dump(empty)+bad, "21"))
        self.assertFalse(fn("  Toast Queue:\n"+bad, "21"))
        self.assertFalse(fn(dump(bad).replace("\n  Toast Queue:","\n Toast Queue:"),"21"))
        self.assertFalse(fn(dump(bad).replace("\n    TextToastRecord","\n  TextToastRecord"),"21"))
        self.assertFalse(fn(dump(bad).replace("Current Notification Manager state:","  Notification List:"),"21"))
        self.assertFalse(fn(dump(bad.replace("duration=1","duration=0")),"21"))
        self.assertIn("QUEUED",M["RECORDS"][2])
        self.assertIn("QUEUED",M["EMPTY_RECORDS"][0])

    def test_actual_player_requires_window_owner_title_new_body_and_increasing_time(self):
        good=PlaybackClock()
        self.assertEqual(good.go(),("aa",PKG,"LiveActivity"))
        self.assertEqual(good.protocol,["fence","open"])
        for fault, reason in (("wrong_pid","MEDIA_OR_PROGRESS_NOT_WITNESSED"),
                              ("wrong_title","MEDIA_OR_PROGRESS_NOT_WITNESSED"),
                              ("no_body","MEDIA_OR_PROGRESS_NOT_WITNESSED"),
                              ("frozen","MEDIA_OR_PROGRESS_NOT_WITNESSED"),
                              ("new_record","SESSION_CHANGED"),("wrong_after","LIVE_WINDOW_CHANGED")):
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,reason):
                PlaybackClock(fault).go()

    def test_reverse_success_crossing_active_cut_is_cleaned_not_passing(self):
        mp4=self.payload
        t=PlaybackClock()
        class Late(Bridge):
            def adb(self,*a,**kw):
                out=super().adb(*a,**kw)
                if a[:2]==("reverse","--no-rebind"):t.at=self.cut+.1
                return out
        io=Late()
        io.cut=t.now()+10.
        a=M["Bound"]({"adb":io.adb},io.cut,t.now,t.sleep)
        b=M["Bound"]({"adb":io.adb},io.cut+20,t.now,t.sleep)
        with self.assertRaisesRegex(ValueError,"L04_IMPORT_DEADLINE"):
            with M["server"](a,b,NONCE,mp4):raise AssertionError("late bind admitted")
        self.assertFalse(io.owned)
        self.assertEqual(io.calls.count(("reverse","--remove")),1)

    def test_clip_decodes_h264_actual(self):
        with tempfile.TemporaryDirectory() as work:
            p=Path(work)/"synthetic.mp4";p.write_bytes(self.payload)
            frame=subprocess.check_output(("ffprobe","-v","error","-count_frames","-show_entries",
                 "stream=codec_name,nb_read_frames:format=duration","-of","default=nw=1",str(p)))
        self.assertIn(b"codec_name=h264",frame)
        self.assertIn(b"nb_read_frames=272",frame)
        self.assertIn(b"duration=34.000000",frame)

    def test_low_time_or_wrong_install_never_touches_fake_android(self):
        pin="a"*64;who={"attempt":"1"};now=time.monotonic()
        row={"install":"VERIFIED","apk_sha256":pin,"cases":{M["CASE"]:"STARTED"}}
        body={"v":44,"phase":"ANDROID_READY","tests":{M["ABI"]:row},"identity":who}
        r=SimpleNamespace(load=lambda:body,who=who)
        tv={"REPORT":r}
        with patch.object(M["socket"],"if_nameindex",return_value=[(1,"lo")]):
            for bad,time_budget in ((pin,21),("c"*64,900)):
                with self.assertRaisesRegex(ValueError,"L04_IMPORT_NOT_RUN_SCOPE"):
                    M["run"](tv,lambda p:None,version=44,apk_sha256=bad,deadline=now+time_budget)

if __name__=="__main__":
    simulated=runpy.run_path(str(HERE/"test-tv-ci-live-import-owned-ui.py"))
    OwnedUI,HomeUI,LiveFromHome=simulated["OwnedUI"],simulated["HomeUI"],simulated["LiveFromHome"]
    unittest.main(verbosity=2)
