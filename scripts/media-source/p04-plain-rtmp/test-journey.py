"""True FFmpeg TCP and catalogue; stock TV command doubles and no Android."""
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Reply
from urllib.request import urlopen
from unittest.mock import patch
import json,runpy,subprocess as sp,time,unittest
from io import StringIO

P=Path(__file__).resolve().parent
Q=runpy.run_path(str(P/"hosted.py"));J=Q["J"];BASE=P.parent
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
M=runpy.run_path(str(BASE/"tv-ci-media-proof.py"))
L=runpy.run_path(str(BASE/"l05-channel/release.py"))
A=runpy.run_path(str(BASE/"a05-selective-history/test-bounded-snapshot.py"))
APP=V["PKG"];A_EP="tcp:28373";B_EP="tcp:31902"

@contextmanager
def local_route(port):
    assert 1024<=port<=65535
    yield

def http(url):
    with urlopen(url,timeout=3) as r:
        raw=r.read()
        assert r.status==200 and len(raw)==int(r.headers["Content-Length"])
        return raw

class Origin(unittest.TestCase):
    def test_real_only_loopback_rtmp_and_frame_decode(self):
        with TemporaryDirectory() as d:
            media=J["create"](Path(d))
            with J["serve"](media,host_fixture=True) as w:
                before=w.sample();issued=time.monotonic()
                url=J["origin"](w.port);self.assertTrue(url.startswith("rtmp://127.0.0.1:"))
                p=sp.Popen(["/usr/bin/ffmpeg","-nostdin","-loglevel","error","-i",url,"-t","5",
                    "-map","0:v:0","-map","0:a:0","-f","framecrc","-"],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE)
                try:
                    end=time.monotonic()+12
                    while time.monotonic()<end and p.poll() is None:
                        if J["new_frames"](before,w.sample(),issued,time.monotonic()):break
                        time.sleep(.04)
                    else:
                        sample=w.sample()
                        if p.poll() is None:
                            self.fail("P04_HOST_SENDER_CLOCK_UNWITNESSED")
                        raw,err=p.communicate(timeout=3)
                        if p.returncode!=0 or not raw or err:
                            self.fail("P04_HOST_LOCAL_DECODE_UNWITNESSED")
                        if not sample.frame:
                            self.fail("P04_HOST_PROGRESS_NO_VIDEO_FRAME")
                        self.fail("P04_HOST_SENDER_PROGRESS_UNPAIRED")
                    raw,err=p.communicate(timeout=10)
                    self.assertEqual((p.returncode,err),(0,b""))
                    rows=raw.decode("ascii").splitlines()
                    self.assertEqual(sum(x.startswith("0,") for x in rows),60)
                    self.assertGreater(sum(x.startswith("1,") for x in rows),100)
                    print("P04_REAL_AUTHORED_LOCAL_RTMP 60 decoded H.264 frames and AAC packets; no Android",flush=True)
                finally:
                    if p.poll() is None:p.kill()
                    p.communicate(timeout=3)
            self.assertIsNotNone(w.proc.poll())
            self.assertFalse(w.reader.is_alive())
    def test_pinned_ffmpeg_6_and_7_progress_branches(self):
        # n6.1.1 print_report gates video frame= on ost->filter (stream
        # copy has none); n7.1.1 does not. Replay those bounded wire forms.
        argv=J["sender_argv"](Path("/synthetic/atlas.flv"),28373)
        def value(k):return argv[argv.index(k)+1]
        self.assertEqual((value("-filter:v"),value("-c:v"),value("-threads:v"),value("-c:a")),
                         ("null","libx264","1","copy"))
        self.assertNotIn("-c",argv)
        self.assertEqual(argv[-1],"rtmp://127.0.0.1:28373/app/atlas-qa")
        S=J["Sample"];initial=S(1.,0,0,("0A",),"PREPARED")
        for version,filtered,wants in ((6,False,False),(6,True,True),(7,False,True),(7,True,True)):
            with self.subTest(version=version,filtered=filtered):
                records=(["frame=24\n"] if version==7 or filtered else [])+["out_time_us=2000231\n","progress=continue\n"]
                writer=J["Writer"](Reply(stdout=iter(records)),28373)
                writer.reader.join(1)
                self.assertFalse(writer.reader.is_alive())
                outcome=S(3.4,writer.frame,writer.micros,("01",),writer.phase)
                self.assertIs(J["new_frames"](initial,outcome,1.1,3.5),wants)
        # Cover an entire 36s fixture at the bounded report cadence: the
        # final 4s must not become invalid just because 6.1 emits more ticks.
        traces=[]
        for i in range(168):
            traces.extend((f"frame={i*2}\n",f"out_time_us={i*214000}\n","progress=continue\n"))
        writer=J["Writer"](Reply(stdout=iter(traces)),28373)
        writer.reader.join(1)
        self.assertFalse(writer.invalid)
        self.assertEqual(writer.frame,334)
    def test_only_second_authored_url_and_exact_previews(self):
        mp4,mkv=(Q["fixed"](BASE,s) for s in (Q["MP4"],Q["MKV"]))
        with J["catalog"](V,mp4,mkv,28373,local_route) as (u,j):
            cfg=json.loads(http(u+V["CONFIG"]))
            self.assertEqual(cfg["sites"][0]["api"],u+V["API"])
            shape=json.loads(http(u+V["API"]+"?ac=detail&ids=atlas-series"))["list"][0]
            links=dict(x.split("$") for x in shape["vod_play_url"].split("#"))
            self.assertEqual(links[V["EPISODES"][1]],"rtmp://127.0.0.1:28373/app/atlas-qa")
            for k in (0,2):self.assertEqual(http(links[V["EPISODES"][k]]),mp4)
            self.assertFalse(j.has(V["MEDIA"][1]))
    def test_parallel_http_flv_and_exact_rtmp_route(self):
        with TemporaryDirectory() as temp:
            clip=J["create"](Path(temp))
            payload=J["T"]["render"](J,clip)
            mp4,mkv=(Q["fixed"](BASE,s) for s in (Q["MP4"],Q["MKV"]))
            with J["catalog"](V,mp4,mkv,28373,local_route,comparison=payload) as (u,l):
                detail=json.loads(http(u+V["API"]+"?ac=detail&ids=atlas-series"))["list"][0]
                entries=dict(x.split("$") for x in detail["vod_play_url"].split("#"))
                self.assertEqual(entries[V["EPISODES"][0]],u+J["T"]["FLV_PATH"])
                self.assertEqual(entries[V["EPISODES"][1]],J["origin"](28373))
                key=V["MEDIA"][0]; gate=l.untouched_media_gate(key)
                self.assertEqual(http(entries[V["EPISODES"][0]]),payload)
                self.assertTrue(l.full_file_after(key,gate))
                self.assertFalse(l.has(V["MEDIA"][1]))
                self.assertEqual(http(entries[V["EPISODES"][2]]),mp4)
                for bad in ("https://127.0.0.1:28373/app/atlas-qa", "rtmp://127.0.0.2:28373/app/atlas-qa",
                            "rtmp://127.0.0.1:28373/unknown"):
                    with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"P04_TRANSPORT_CONTROL_ISOLATION"):
                        J["T"]["fixture"](V,u,mp4,mkv,payload,bad)

    def test_sender_guard_requires_complete_new_frame_and_socket(self):
        S=J["Sample"]; start=S(1.,0,0,("0A",),"PREPARED")
        yes=S(4.,25,2_001_000,("01",),"STREAMING")
        self.assertTrue(J["new_frames"](start,yes,1.1,4.1))
        for row in (S(4.,0,0,("01",),"STREAMING"),S(4.,25,2_001_000,(),"STREAMING"),
                    S(4.,25,2_001_000,("0A",),"STREAMING"),S(4.,25,2_001_000,("01",),"FINISHED")):
            self.assertFalse(J["new_frames"](start,row,1.1,4.1))
        self.assertFalse(J["new_frames"](start,yes,4.,4.1))

class ConnectionDouble:
    def __init__(self,mode):
        self.now=0.;self.rows={};self.mode=mode;self.events=[]
        self.actor=J["Routes"](self.api("active"),self.api("clean"),lambda:self.now,12.,45.)
    def api(self,owner):
        def invoke(*p,timeout,check=True):
            assert p[0]=="reverse" and timeout>0
            self.events.append((owner,*p))
            if p[1]=="--list":return "".join(" ".join(s)+"\n" for s in self.rows.values())
            if p[1]=="--no-rebind":
                assert owner=="active" and p[2]==p[3] and p[2] not in self.rows and not check
                n=p[2];self.rows[n]=(n,n) if self.mode=="two" else ("emulator-5554",n,n)
                if self.mode=="late-first" or (self.mode=="late-second" and n==B_EP):self.now=12.
                return Reply(returncode=int(self.mode=="uncertain-ack"),stdout="")
            assert p[1]=="--remove" and owner=="clean" and not check
            del self.rows[p[-1]]
            return Reply(returncode=0,stdout="")
        return invoke

class Lifecycle(unittest.TestCase):
    def test_two_live_owned_routes_closed_in_reverse_order(self):
        for mode in ("ordinary","two"):
            c=ConnectionDouble(mode)
            with c.actor.route(28373),c.actor.route(31902):self.assertEqual(set(c.rows),{A_EP,B_EP})
            c.actor.finish()
            self.assertEqual([p[-1] for p in c.events if "--remove" in p],[B_EP,A_EP])
    def test_late_exact_ack_never_grants_active_work(self):
        for mode in ("late-first","late-second"):
            c=ConnectionDouble(mode)
            with self.assertRaisesRegex(ValueError,"P04_RTMP_REVERSE_TIME"):
                with c.actor.route(28373),c.actor.route(31902):self.fail("late")
            c.actor.finish()
    def test_no_foreign_unverified_or_switched_reverse_delete(self):
        c=ConnectionDouble("ordinary");c.rows[B_EP]=(B_EP,B_EP)
        with self.assertRaisesRegex(ValueError,"P04_RTMP_REVERSE_NOT_ISOLATED"):
            with c.actor.route(28373):self.fail("foreign")
        self.assertNotIn("--remove",str(c.events))
        for mode in ("uncertain-ack","switched"):
            c=ConnectionDouble(mode)
            with self.assertRaisesRegex(ValueError,"P04_RTMP_REVERSE_NOT_OWNED"):
                with c.actor.route(28373):c.rows[A_EP]=("wrong-device",A_EP,A_EP)
            self.assertNotIn("--remove",str(c.events))

class Guest(A["FullStock"]):
    def __init__(self,base,mode):
        super().__init__(base,"normal");self.mode=mode;self.new=[]
        self.tv["require"]=J["need"]
        if mode=="prefill":self.active="existing synthetic value"
    def shell(self,*a,timeout,check=True):
        assert a[:2]!=("input","tap")
        if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            if self.stage=="editor":
                self.keys.append(("editor","DPAD_CENTER"))
                assert self.focus=="positive" and self.editor==self.origin+V["CONFIG"]
                data=json.loads(http(self.editor));self.new.append("config")
                assert data["sites"][0]["api"]==self.origin+V["API"]
                body=json.loads(http(self.origin+V["API"]));self.new.append("home")
                assert type(body["list"]) is list
                self.stage="settings"; self.title=V["SOURCE"]
                self.active=self.editor if self.mode!="bad-readback" else ""
                if self.mode=="replaced":self.pid="809"
                return Reply(stdout="",returncode=0)
            if self.stage=="settings" and self.mode=="premature":http(self.origin+V["CONFIG"])
        return super().shell(*a,timeout=timeout,check=check)

class Setup(unittest.TestCase):
    def test_exact_app_config_then_same_window_normal_back(self):
        for mode,bad in (("normal",None),("prefill","A05_STOCK_EDITOR_VALUE"),
                ("premature","P04_RTMP_INPUT_PREMATURE_CATALOG"),("bad-readback","P04_RTMP_INPUT_SAVE_UNWITNESSED"),
                ("replaced","P04_RTMP_INPUT_SAVE_UNWITNESSED"),("wrong-apk","P04_RTMP_DPAD_FRESH_INPUT_SCOPE")):
            with self.subTest(mode=mode),J["catalog"](V,Q["fixed"](BASE,Q["MP4"]),Q["fixed"](BASE,Q["MKV"]),28373,local_route) as (u,log):
                g=Guest(u,mode);approved=[]
                def ready(tv,j,rep):
                    self.assertEqual((j,g.stage,g.pid,g.title),(log,"home","732",V["SOURCE"]))
                    approved.append("normal-nav");return "catalog-start"
                call=lambda:J["input_catalog"](g.tv,{**V,"catalog_navigation":ready},u,log,
                           time.monotonic()+270,lambda _:mode!="wrong-apk")
                if bad:
                    with self.assertRaisesRegex(ValueError,bad):call()
                    self.assertEqual(approved,[])
                    self.assertNotIn(("settings","BACK"),g.keys)
                    if mode in {"prefill","wrong-apk","premature"}:self.assertNotIn(("editor","DPAD_CENTER"),g.keys)
                else:
                    self.assertEqual(call(),"catalog-start")
                    self.assertEqual(approved,["normal-nav"])
                    self.assertEqual(g.new,["config","home"])
                    self.assertEqual(g.keys,[("home","DPAD_CENTER"),("settings","DPAD_CENTER"),("editor","DPAD_DOWN"),
                                             ("editor","DPAD_CENTER"),("settings","BACK")])

FIRST="""MEDIA SESSION SERVICE (dumpsys media_session)

0 sessions listeners.
Global priority session is null
User Records:
Record for full_user=0
  Volume key long-press listener: null
  Volume key long-press listener package: null
  Media key listener: null
  Media key listener package: null
  OnMediaKeyEventDispatchedListener: added 0 listener(s)
  OnMediaKeyEventSessionChangedListener: added 0 listener(s)
  Last MediaButtonReceiver: null
"""
LAST="Audio playback (lastly played comes first)\n"

class ActualPlayerShape:
    def __init__(self,case):
        self.case=case;self.keys=[];self.started=None
        self.window="ca62";self.pid="3351";self.release=False
        self.proof=[]
    def require(self,x,y):J["need"](x,y)
    def shell(self,k,*a,timeout=4):
        if k=="pidof":return self.pid
        if a[:2]==("activity","services"):
            return L["SERVICE_HEAD"]+"\n"+(f"  * ServiceRecord{{33d4 u0 {L['COMPONENT']}}}" if self.case=="service" else "  (nothing)")
        assert a==("media_session",)
        if self.release:return FIRST+"  Media button session is null\n  Sessions Stack - have 0 sessions:\n"+LAST
        elapsed=int(1000*(time.monotonic()-self.started));update=200_000+elapsed
        pos=200 if self.case=="frozen" else elapsed+20
        title=V["EPISODES"][0] if self.case=="wrong-episode" else V["EPISODES"][1]
        return FIRST+f"""  Media button session is {APP}/Fixture (userId=0)
  Sessions Stack - have 1 sessions:
    Fixture {APP}/Fixture (userId=0)
      ownerPid={self.pid}, ownerUid=10371, userId=0
      package={APP}
      launchIntent=null
      mediaButtonReceiver=null
      active=true
      flags=3
      rating type=0
      controllers: 0
      state=PlaybackState {{state=PLAYING(3), position={pos}, speed=1.0, updated={update}}}
      audioAttrs=null
      volumeType=1, controlType=2, max=15, current=3
      metadata: count=3, description={V["SHOW"]}, {title}
      queueTitle=null, size=0
"""+LAST
    def wait(self,f,why,sec=4):
        for _ in range(5):
            if (v:=f()):return v
            time.sleep(.23)
        raise ValueError(why)
    def key(self,k):
        self.keys.append(k)
        if k=="DPAD_CENTER":self.started=time.monotonic()
        elif k=="BACK":self.release=True
        else:raise AssertionError(k)
    def sample(self):
        if self.started is None:return J["Sample"](time.monotonic(),0,0,("0A",),"PREPARED")
        if self.case=="no-connection":return J["Sample"](time.monotonic(),0,0,("0A",),"PREPARED")
        if self.case=="no-frames":return J["Sample"](time.monotonic(),0,0,("01",),"STREAMING")
        return J["Sample"](time.monotonic(),26,2_200_000,() if self.release else ("01",),"STREAMING")
    def case_run(self):
        tv={"require":self.require,"wait":self.wait,"shell":self.shell,"Stop":ValueError}
        owner=Reply(pid=self.pid,window=self.window,verify=lambda *_:True)
        view=Reply(focus=("episode",V["EPISODES"][1]),order=V["EPISODES"])
        vod={**V,"direct_detail":lambda *_:(lambda:view,self.key),"prime_detail":lambda *_:None,
          "choose_dpad":lambda *_:None,
          "current_window":lambda _,role: "cb46" if self.release and role=="HomeActivity" else None}
        with patch.dict(J["exercise"].__globals__,{"input_catalog":lambda *_:owner}):
            return J["exercise"](tv,vod,M,lambda *_:None,self,"literal-localhost",None,L,self.proof.append,lambda _:True,
                                 time.monotonic()+80.)

class Playback(unittest.TestCase):
    def test_real_session_parser_and_exit_gates(self):
        for name,phase in (("normal",2),("service",2),("frozen",1),("wrong-episode",1)):
            with self.subTest(name=name):
                g=ActualPlayerShape(name)
                if name=="normal":self.assertTrue(g.case_run())
                else:
                    with self.assertRaisesRegex(ValueError,"(P04_RTMP_APP_CLOCK_[A-Z_]+|P04_RTMP_DID_NOT_RELEASE)"):g.case_run()
                self.assertEqual(g.proof,list(J["STEPS"][:phase]))
                self.assertEqual(g.keys,["DPAD_CENTER","BACK"] if phase==2 else ["DPAD_CENTER"])

    def test_sender_only_keeps_distinct_diagnostic_reasons(self):
        g=ActualPlayerShape("normal")
        g.started=time.monotonic()-.8
        raw=g.shell("dumpsys","media_session")
        read=lambda:J["StockClockObservation"](V,M,V["EPISODES"][1],g.pid)
        def check(body,want):
            c=read();c.accept(body,10.,J["need"])
            self.assertEqual(c.reason(),"P04_RTMP_APP_CLOCK_"+want)
        check("", "OWNER_NOT_READ")
        with self.assertRaisesRegex(ValueError,"VOD_RECORD_OWNER_MISMATCH"):
            read().accept(raw.replace("ownerPid=3351","ownerPid=7654"),10.,J["need"])
        check(raw.replace("ownerPid=3351","ownerPid=7654").replace("PLAYING(3)","BUFFERING(6)"),"OWNER_NOT_READ")
        check(raw.replace(V["SHOW"],"unrelated"),"SHOW_NOT_READ")
        check(raw.replace("PLAYING(3)","BUFFERING(6)"),"SHOW_BUFFERING")
        check(raw.replace("PLAYING(3)","ERROR(7)"),"SHOW_ERROR")
        check(raw.replace(V["EPISODES"][1],V["EPISODES"][0]),"DIFFERENT_AUTHORED_EPISODE")
        check(raw,"ONE_PUBLICATION")
        c=read();c.accept(raw,10.,J["need"]);c.accept(raw,10.5,J["need"])
        self.assertEqual(c.reason(),"P04_RTMP_APP_CLOCK_STALE_PUBLICATION")
        for failure,report in (("frozen","POSITION_NOT_FORWARD"),("wrong-episode","DIFFERENT_AUTHORED_EPISODE")):
            guest=ActualPlayerShape(failure)
            with self.assertRaisesRegex(ValueError,"^P04_RTMP_APP_CLOCK_"+report+"$"):
                guest.case_run()
            self.assertEqual(guest.proof,[J["STEPS"][0]])
            self.assertEqual(guest.keys,["DPAD_CENTER"])

    def test_one_fresh_baseline_after_a_verified_clock_gap(self):
        from re import sub
        g=ActualPlayerShape("normal")
        g.started=time.monotonic()
        raw=g.shell("dumpsys","media_session")
        def row(p,t):
            return sub(r"updated=[0-9]+",f"updated={t}",sub(r"position=[0-9]+",f"position={p}",raw))
        all_rows=[(0.,row(170,200_000)),(2.,row(170,200_000)),(8.1,row(1100,208_000)),(11.1,row(4100,211_000))]
        def run(cases,old=False,requests=None):
            at=[0.]; owner=Reply(pid=g.pid,verify=lambda *_:True)
            def wait(fn,why,sec):
                self.assertEqual(sec,20)
                for idx,(stamp,value) in enumerate(cases):
                    at[0]=stamp
                    sh["text"]=value
                    if fn():return True
                raise ValueError(why)
            def clock():return at[0]
            sh={}
            tv={"wait":wait,"require":J["need"],"shell":lambda *_:sh["text"]}
            req=iter(requests or [True]*len(cases)).__next__
            if old:
                with patch.dict(V["advance_episode"].__globals__,{"time":Reply(monotonic=clock)}):
                    V["advance_episode"](tv,M,V["EPISODES"][1],owner,req)
            else:
                c=J["StockClockObservation"](V,M,V["EPISODES"][1],g.pid)
                c.wait(tv,owner,req,clock)
                return c
        with self.assertRaisesRegex(ValueError,"VOD_EPISODE_NOT_ADVANCING"):
            run(all_rows,old=True)
        self.assertTrue(run(all_rows).reanchored)
        stop="VOD_EPISODE_NOT_ADVANCING"
        for name,cases,requests in (
            ("only_gap",all_rows[:-1],None),
            ("before_frames",all_rows,[True,True,False,True]),
            ("gap_not_monotonic",all_rows[:2]+[(8.1,row(100,208_000)),all_rows[-1]],None),
            ("same_publication",all_rows[:-1]+[(11.1,row(1100,208_000))],None),
            ("same_stamp_gap",all_rows[:2]+[(8.1,row(1100,200_000)),all_rows[-1]],None),
            ("too_far_forward",all_rows[:2]+[(8.1,row(17_000,208_000)),all_rows[-1]],None),
            ("gap_unpaired",all_rows[:2]+[(3.,row(1100,208_000)),(6.,all_rows[-1][1])],None),
            ("wrong_episode",all_rows[:-1]+[(11.1,all_rows[-1][1].replace(V["EPISODES"][1],V["EPISODES"][0]))],None),
            ("second_gap",all_rows[:-1]+[(16.1,row(2000,216_000)),(19.1,row(5000,219_000))],None)):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,stop):
                run(cases,requests=requests)
        changed=all_rows[:-1]+[(11.1,all_rows[-1][1].replace("Fixture ","Another ").replace("/Fixture","/Another"))]
        with self.assertRaisesRegex(ValueError,"VOD_RECORD_REPLACED"):
            run(changed)
        print("P04_CLOCK_GAP_STABLE_PAIR old refused, new accepted; 10 negatives still reject",flush=True)

    def test_exact_normal_actor_calibrates_http_without_scoring_it(self):
        class Compared(ActualPlayerShape):
            def __init__(self,mode):
                super().__init__("normal")
                self.mode=mode
                self.first=None
            def shell(self,k,*a,timeout=4):
                if k=="dumpsys" and a==("media_session",) and self.started is None:
                    self.started=self.first
                    try:
                        raw=super().shell(k,*a,timeout=timeout)
                        if self.mode!="other_episode":
                            return raw.replace(V["EPISODES"][1],V["EPISODES"][0])
                        return raw
                    finally:self.started=None
                return super().shell(k,*a,timeout=timeout)
        with TemporaryDirectory() as temp:
            clip=J["create"](Path(temp))
            payload=J["T"]["render"](J,clip)
            mp4,mkv=(Q["fixed"](BASE,s) for s in (Q["MP4"],Q["MKV"]))
            for mode,want in (("normal","HTTP_E01_BODY_AND_STOCK_CLOCK_VERIFIED"),
                              ("other_episode","HTTP_E01_CLOCK_UNWITNESSED"),
                              ("no_http","HTTP_E01_BODY_UNWITNESSED")):
                with self.subTest(mode=mode):
                    g=Compared(mode)
                    tv={"require":g.require,"wait":g.wait,"shell":g.shell,"Stop":ValueError}
                    own=Reply(pid=g.pid,window=g.window,verify=lambda *_:True)
                    view=Reply(focus=("episode",V["EPISODES"][1]),order=V["EPISODES"])
                    vod={**V,"direct_detail":lambda *_:(lambda:view,g.key),"prime_detail":lambda *_:None,
                         "choose_dpad":lambda *_:None,
                         "current_window":lambda _,role:"cb46" if g.release and role=="HomeActivity" else None}
                    def normal_entry(_tv,_vod,base,ledger,deadline,owns):
                        g.first=time.monotonic()
                        if mode!="no_http":
                            self.assertEqual(http(base+J["T"]["FLV_PATH"]),payload)
                        return own
                    with J["catalog"](V,mp4,mkv,28373,local_route,comparison=payload) as (u,l):
                        recorded=StringIO()
                        with patch.dict(J["exercise"].__globals__,{"input_catalog":normal_entry}), redirect_stdout(recorded):
                            self.assertTrue(J["exercise"](tv,vod,M,lambda *_:None,g,u,l,L,g.proof.append,
                                                           lambda _:True,time.monotonic()+120.,comparison=True))
                    self.assertIn("P04_TRANSPORT_CONTROL "+want,recorded.getvalue())
                    self.assertEqual(g.keys,["DPAD_CENTER","BACK"])
                    self.assertEqual(g.proof,list(J["STEPS"][:2]))
        print("P04_HTTP_AND_RTMP_ACTOR 3/3, real HTTP body and fake device: control branches do not count as RTMP stages",flush=True)

    def test_first_media_refusal_never_credits_server_only(self):
        for mode,reason in (("no-connection","P04_RTMP_LOCAL_CONNECTION_UNWITNESSED"),
                            ("no-frames","P04_RTMP_CONNECTED_FRAMES_UNWITNESSED")):
            g=ActualPlayerShape(mode)
            with self.assertRaisesRegex(ValueError,reason):g.case_run()
            self.assertEqual(g.proof,[J["STEPS"][0]])
            self.assertEqual(g.keys,["DPAD_CENTER"])

if __name__=="__main__":
    # Preserve the same CI preflight command; the stock-only optical tail
    # reuses its normal fake window/media boundary but performs no app I/O.
    OpticalTail=runpy.run_path(str(P/"test-optical-tail.py"))["Tests"]
    unittest.main(verbosity=2)
