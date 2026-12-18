
"""Stock RTSP fixture guard: fake Android and actual local tests in separate program."""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import runpy
import socket
import time
import unittest
from unittest.mock import patch

base=Path(__file__).parent
r=runpy.run_path(str(base/"tv-ci-vod-rtsp.py"))
run=r["run"]
Journal=runpy.run_path(str(base/"tv-ci-rtsp-fixture.py"))["Journal"]

class Stop(Exception):pass
def require(ok,msg):
    if not ok:raise Stop(msg)
def wait(f,msg,secs):
    got=f()
    require(bool(got),msg)
    return got

class Checks(unittest.TestCase):
    def scenario(self,scheme,*,rejects=0,body=True,fresh=True,wants_exit=True,close=True,
                 bad_lane=False,net=False,already_closed=False):
        wire=Journal()
        seen=[]
        keys=[]
        lifecycle=[]
        @contextmanager
        def fake_server(data,open_modes):
            self.assertEqual(data,b"authored")
            self.assertEqual(open_modes,("tcp",))
            lifecycle.append("tcp")
            try:yield "rtsp://127.0.0.1:30125",wire
            finally:lifecycle.append("tcp_closed")
        @contextmanager
        def reverse(_,port):
            self.assertEqual(port,30125)
            lifecycle.append("reverse")
            try:yield
            finally:lifecycle.append("unreverse")
        @contextmanager
        def catalog(tv,vod,mp4,mkv,target):
            self.assertEqual(target,scheme+"://127.0.0.1:30125/atlas-rtsp")
            yield "http://127.0.0.1:30126",object()
        owner=SimpleNamespace(pid="42",verify=lambda *_:None)
        vod={"EPISODES":("E01","E02","E03"),"show_catalog":lambda *_:owner,
             "PKG":"com.fongmi.android.tv","SHOW":"Atlas Series 593",
             "prime_detail":lambda *_:None,"choose_dpad":lambda *_:None,
             "current_window":lambda tv,key:"owned-catalog" if key=="VodActivity" else None}
        def key(k):
            keys.append(k)
            if k=="BACK" and close:wire.playback_closed=1
        vod["direct_detail"]=lambda *_:(lambda:SimpleNamespace(order=vod["EPISODES"]),key)
        def prove(_tv,_parse,label,witness,causal):
            self.assertIs(witness,owner)
            self.assertEqual(label,"E02")
            self.assertEqual(keys,["DPAD_CENTER"])
            wire.described=1
            wire.setup=wire.played=1 if fresh else 0
            wire.refused_udp=rejects
            wire.frames=24 if body else 0
            wire.playback_closed=1 if already_closed else 0
            require(causal(),"VOD_EPISODE_NOT_ADVANCING")
        vod["advance_episode"]=prove
        def shell(*a,**kw):
            if a==("pidof",vod["PKG"]):return "42"
            if a==("dumpsys","media_session"):return "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:"
            self.fail("unexpected normal command")
        who={"attempt":"2" if bad_lane else "1","source":"c"*40,"run":"300","job":"android-test"}
        source={"identity":who,"phase":"ANDROID_READY","v":26,"tests":{"arm64-v8a":{
            "install":"VERIFIED","cases":{"P04_RTSP" if scheme=="rtsp" else "P04_RTSPT":"STARTED"}}}}
        tv={"require":require,"wait":wait,"shell":shell,"Stop":Stop,"REPORT":SimpleNamespace(who=who,load=lambda:source)}
        proof={"parse":lambda *_:SimpleNamespace(active=False,status="SESSION_MISSING" if wants_exit else "PAUSED")}
        network=[(1,"lo"),(2,"eth0")] if net else [(1,"lo")]
        with patch.object(socket,"if_nameindex",return_value=network):
            with patch.dict(run.__globals__,{"clip":lambda:b"authored","serve":fake_server,"reverse_owned":reverse,"catalog":catalog}):
                try:
                    status=run(tv,vod,proof,b"mp4",b"mkv",seen.append,scheme=scheme,
                               controls=lambda *_:None,finish_at=time.monotonic()+125,version=26)
                except Stop as exc:
                    status=str(exc)
        return status,seen,keys,lifecycle

    def test_ordinary_rtsp_direct_and_fallback_rtspt_only_direct(self):
        for scheme,ref in (("rtsp",0),("rtsp",1),("rtspt",0)):
            with self.subTest(scheme=scheme,ref=ref):
                status,seen,keys,closed=self.scenario(scheme,rejects=ref)
                self.assertIs(status,True)
                self.assertEqual(seen,["USER_EPISODE_SELECTED","OWNED_TITLE_NEW_RTP_AND_CLOCK_ADVANCING",
                                      "NORMAL_BACK_AND_OWNED_RTP_RELEASE"])
                self.assertEqual(keys,["DPAD_CENTER","BACK"])
                self.assertEqual(closed,["tcp","reverse","unreverse","tcp_closed"])

    def test_no_transport_or_incompatible_fallback_cannot_report_playing(self):
        for options,why in ((dict(rejects=1),"RTSP_FIXTURE_TRANSPORT_POLICY_UNWITNESSED"),
                            (dict(body=False),"RTSP_FIXTURE_RTP_FRAMES_INCOMPLETE"),
                            (dict(fresh=False),"RTSP_FIXTURE_TCP_SETUP_NOT_WITNESSED")):
            status,seen,keys,_=self.scenario("rtspt",**options)
            self.assertEqual(status,why)
            self.assertEqual(seen,["USER_EPISODE_SELECTED"])
            self.assertEqual(keys,["DPAD_CENTER"])

    def test_pause_disconnect_before_back_and_socket_leaks_cannot_pass_release(self):
        for options,why in ((dict(wants_exit=False),"RTSP_BACK_DID_NOT_RELEASE"),
            (dict(close=False),"RTSP_BACK_DID_NOT_RELEASE"),
            (dict(already_closed=True),"RTSP_CONNECTION_CLOSED_BEFORE_BACK")):
            status,seen,keys,done=self.scenario("rtsp",**options)
            self.assertEqual(status,why)
            self.assertNotIn("NORMAL_BACK_AND_OWNED_RTP_RELEASE",seen)
            self.assertEqual(done[-2:],["unreverse","tcp_closed"])
            self.assertEqual(keys,["DPAD_CENTER"] if options.get("already_closed") else ["DPAD_CENTER","BACK"])

    def test_no_title_or_position_is_never_a_transport_failure_or_pass(self):
        w=Journal()
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_NO_NEW_TCP_CONNECTION")
        w.accepted_tcp=1
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_TCP_WITHOUT_VALID_METHOD")
        w.options_replied=1
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_OPTIONS_ONLY")
        w.describe_seen=1
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_DESCRIBE_WITHOUT_VALID_REPLY")
        w.described=w.setup=1
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_PLAY_NOT_WITNESSED")
        w.played=1;w.frames=25
        self.assertEqual(r["decline"](w,(0,0,0,0,0),"rtsp"),"RTSP_FIXTURE_RTP_SENT_BUT_STOCK_CLOCK_UNWITNESSED")

    def test_invalid_identity_and_namespace_stop_before_bind_or_key(self):
        for options,why in ((dict(bad_lane=True),"RTSP_CASE_SCOPE"),
                            (dict(net=True),"RTSP_LOOPBACK_NAMESPACE_REQUIRED")):
            result,seen,keys,done=self.scenario("rtsp",**options)
            self.assertEqual((result,seen,keys,done),(why,[],[],[]))

if __name__=="__main__":unittest.main(verbosity=2)
