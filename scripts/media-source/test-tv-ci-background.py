"""Run the real TV background finite gates against only synthetic API30 replies."""
from contextlib import contextmanager
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import Element, SubElement

HERE=Path(__file__).resolve().parent
BG=runpy.run_path(str(HERE/"tv-ci-background.py"))
PROOF=runpy.run_path(str(HERE/"tv-ci-media-proof.py"))
VOD=BG["VOD"]
Lifecycle=BG["Lifecycle"]
PKG,VIDEO,CATALOG,SETTING,PLAYER,HOME,SERVICE=(BG[k] for k in
    ("PKG","VIDEO","CATALOG","SETTING","PLAYER","HOME","SERVICE"))
LAUNCH="com.android.launcher3/.Launcher"
MEDIA_HEAD="MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"
SERV_HEAD=BG["SERVICE_HEAD"]+"\n"
ACT_HEAD="ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)\n"


class Stop(ValueError):
    pass


def require(ok,reason):
    if not ok:
        raise Stop(reason)


def activity(token,target,task):
    return f"ActivityRecord{{{token} u0 {target} t{task}}}"


def service(token="beef",pid="42"):
    return SERV_HEAD+f"  User 0 active services:\n  * ServiceRecord{{{token} u0 {SERVICE}}}\n    app=ProcessRecord{{12fe {pid}:{PKG}/u0a159}}\n"


def media(state=3,position=1000,stamp=12000,pid="42",tag="AtlasRecord",episode=None,rate=None):
    label=episode or VOD["EPISODES"][1]
    speed=(1.0 if state==3 else 0.0) if rate is None else rate
    return (MEDIA_HEAD+f"    {tag} {PKG}/{tag} (userId=0)\n      ownerPid={pid}, ownerUid=10159, userId=0\n"
            f"      package={PKG}\n      active=true\n      state=PlaybackState {{state={state}, position={position}, speed={speed}, updated={stamp}}}\n"
            f"      metadata: size=3, description={VOD['SHOW']}, {label}, {label}\n")


class Fake:
    def __init__(self,kind="normal",enabled=False):
        self.kind,self.enabled=kind,enabled
        self.now=12.0; self.segment=12.0; self.pos=2800
        self.scene="video";self.pid="42"; self.task="abcd";self.window="bcd";self.tag="AtlasRecord";self.service_token="beef"
        self.return_reads=0;self.on_return=None;self.return_baseline=None;self.return_delay=0
        self.report=[];self.ops=[];self.retired=False; self.backgrounds=0
        self.pstamp=None; self.last_background=0; self.last_media=None
        self.tv={"shell":self.shell,"require":require,"wait":self.wait,"Stop":Stop}
        self.owner=SimpleNamespace(pid="42",window="bcd",verify=lambda tv,phase:require(self.scene=="video",phase))

    def clock(self):
        return self.now

    def wait(self,fun,reason,limit):
        end=self.now+limit
        while True:
            ans=fun()
            if ans:
                return ans
            require(self.now<end,reason)
            self.now+=.7

    def seekable(self):
        if self.pstamp is not None:
            return self.pos+(int((self.now-self.last_background)*200) if self.kind=="pause_drift" else 0)
        return self.pos+round((self.now-self.segment)*1000)

    def active(self):
        if self.scene=="video":
            return self.task,VIDEO,17
        if self.scene=="launcher":
            return "cafe", LAUNCH,18
        if self.scene=="foreign":
            return "cafe","android/.HiddenSurface",18
        return "f00d",CATALOG,17

    def shell(self,*args,**kwargs):
        if args==("pidof",PKG):
            return self.pid
        if args==("cmd","package","resolve-activity","--brief","--user","0","-a","android.intent.action.MAIN","-c","android.intent.category.HOME"):
            return (LAUNCH if self.kind!="unresolved_launcher" else "No activity found")
        token,target,task=self.active()
        if args==("dumpsys","window"):
            return f"  mCurrentFocus=Window{{{self.window if self.scene=='video' else token} u0 {target}}}"
        if args==("dumpsys","activity","activities"):
            raw=ACT_HEAD+f"  mResumedActivity: {activity(token,target,task)}\n"
            if self.scene in ("video","launcher","foreign"):
                raw+=f"  * Hist #2: {activity(self.task,VIDEO,17)}\n"
            raw+=f"  * Hist #1: {activity('f00d',CATALOG,17)}\n"
            return raw
        if args==("dumpsys","activity","services",SERVICE):
            if self.retired and self.kind=="remaining_service":
                return service()
            return (SERV_HEAD+"  (nothing)\n") if self.retired else service(self.service_token,self.pid)
        if args==("dumpsys","media_session"):
            if self.retired:
                return media() if self.kind=="remaining_session" else MEDIA_HEAD
            if self.scene=="video" and self.return_baseline and self.on_return:
                i=min(self.return_reads,len(self.on_return)-1)
                self.return_reads+=1
                state,delta_pos,delta_stamp,rate=self.on_return[i]
                if self.return_delay:
                    self.now+=self.return_delay
                if self.kind=="return_window_changed_during_read" and i==1:
                    self.window="bbb"
                if self.kind=="return_service_changed_during_read" and i==1:
                    self.service_token="bbbb"
                if self.kind=="return_session_changed_during_read" and i==1:
                    self.tag="OtherRecord"
                pos,stamp=self.return_baseline
                return media(state,pos+delta_pos,stamp+delta_stamp,pid=self.pid,tag=self.tag,rate=rate)
            if self.kind=="foreign_episode" and self.scene=="launcher":
                return media(3,self.seekable(),round(self.now*1000),episode=VOD["EPISODES"][2])
            if self.kind=="stale_on" and self.scene=="launcher":
                return self.last_media
            if self.kind=="regressed_publication" and self.scene=="launcher":
                return media(3,self.pos,round(self.segment*1000))
            self.last_media=media(2 if self.pstamp is not None else 3,self.seekable(),
                                  self.pstamp or round(self.now*1000),pid=self.pid,tag=self.tag)
            return self.last_media
        if args==("input","dpad","keyevent","KEYCODE_HOME"):
            require(self.scene=="video","UNOWNED_HOME")
            self.ops.append("HOME")
            self.backgrounds+=1
            self.now+=.25
            self.last_background=self.now
            if not self.enabled:
                self.pos=self.seekable()
                self.pstamp=round(self.now*1000)
            self.scene="foreign" if self.kind=="foreign_not_launcher" else "launcher"
            if self.kind=="replaced_task":self.task="cccc"
            if self.kind=="changed_service":self.service_token="ffff"
            if self.kind=="changed_session":self.tag="OtherTag"
            if self.kind=="slow_quick" and self.backgrounds==2:self.now+=4.0
            return SimpleNamespace(returncode=0,stdout="unknown" if self.kind=="home_ack" else "")
        if args[:3]==("am","start","-W"):
            require(self.scene=="launcher" and args==("am","start","-W","-a","android.intent.action.MAIN",
                    "-c","android.intent.category.LAUNCHER","-f","0x10200000","-n",HOME),"BAD_RETURN")
            self.ops.append("LAUNCHER_ENTRY")
            if self.kind=="return_ack":
                return SimpleNamespace(returncode=1,stdout="Status: error")
            if self.on_return and (self.enabled or self.backgrounds==1):
                proved=BG["episode_read"](PROOF,self.last_media)
                self.return_baseline=(proved.position,proved.updated)
            else:self.return_baseline=None
            self.now+=.35
            if self.pstamp is not None:
                self.segment=self.now
                self.pstamp=None
            if self.kind=="position_reset":
                self.pos=0
            if self.kind=="wrong_return_task":
                self.task="ffff"
            if self.kind=="return_window_changed":
                self.window="bbb"
            self.scene="video"
            return SimpleNamespace(returncode=0,stdout="Status: ok\n")
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            require(self.scene=="video","UNOWNED_BACK")
            self.ops.append("BACK")
            self.scene="catalog";self.retired=True
            if self.kind=="killed_on_stop":self.pid="43"
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(args)  # no force-stop, privileged release or blind media key

    def controls(self,mode,*,timeout):
        require(mode=="VOD_DETAIL" and timeout==8,"BAD_READ_ONLY_PROBE")
        return (False if self.kind=="unknown_stop_ui" else
                SimpleNamespace(detail=SimpleNamespace(order=(1,2,3),shape=((1,2,3,4),))))

    def run(self):
        t=Lifecycle(self.tv,PROOF,self.owner,clock=self.clock)
        baseline=t.enroll()
        (t.enabled if self.enabled else t.disabled)(baseline,self.report.append)
        t.stop(self.controls,self.report.append)


class FakeSettings:
    def __init__(self,kind,enabled):
        self.kind,self.enabled=kind,enabled
        self.active=HOME;self.role="vod";self.ops=[];self.changes=0
        self.tv={"shell":self.shell,"ui":self.ui,"settings":self.entry,"wait":self.wait,"require":require,"Stop":Stop}

    def entry(self):self.active=SETTING
    def wait(self,fn,reason,_seconds):
        for _ in range(3):
            got=fn()
            if got:return got
        raise Stop(reason)

    def shell(self,*args,**kwargs):
        if args==("pidof",PKG):return "42"
        if args==("dumpsys","window"):
            token={HOME:"aa",SETTING:"bb",PLAYER:"cc"}[self.active]
            return f"mCurrentFocus=Window{{{token} u0 {self.active}}}"
        require(args[:3]==("input","dpad","keyevent"),"UNSCOPED_SETTING_ACTION")
        name=args[3].removeprefix("KEYCODE_")
        self.ops.append((self.role,name))
        if name=="DPAD_CENTER":
            if self.active==SETTING and self.role=="player":
                self.active=PLAYER;self.role="engine"
            elif self.active==PLAYER and self.role=="background":
                self.changes+=1
                if self.kind!="ignored":self.enabled=not self.enabled
            else:
                raise AssertionError("blind toggle")
        elif name=="DPAD_DOWN":
            stages={"vod":"live","live":"wall","wall":"player","engine":"mpvConf" if self.kind=="mpv" else "output",
                    "mpvConf":"output","output":"subtitleServices","subtitleServices":"adblock"}
            self.role="wrong_control" if self.kind=="wrong_move" else stages[self.role]
        elif name=="DPAD_RIGHT":
            require(self.role=="adblock","UNSAFE_DIRECTION")
            self.role="background"
        elif name=="BACK":
            self.active={PLAYER:SETTING,SETTING:HOME}[self.active]
        else:
            raise AssertionError(name)
        return SimpleNamespace(returncode=0,stdout="")

    def ui(self):
        tree=Element("hierarchy")
        def node(p,r,box,text="",pkg=PKG,focusable=False,focused=False,click=False):
            a,b,c,d=box
            return SubElement(p,"node",{"package":pkg,"resource-id":pkg+":id/"+r,
                  "bounds":f"[{a},{b}][{c},{d}]","text":text,"enabled":"true",
                  "focusable":str(focusable).lower(),"focused":str(focused).lower(),"clickable":str(click).lower()})
        target="player" if self.active==SETTING else "background"
        card=node(tree,target,(0,400,900,500),focusable=True,focused=self.role==target,click=True)
        names=("Player setting","Background play") if self.kind not in ("zh-tw","zh-cn") else (("播放設定","背景播放") if self.kind=="zh-tw" else ("播放设置","后台播放"))
        title=node(card,"label",(16,415,260,460),text=names[self.active==PLAYER])
        if self.kind=="wrong_title" and self.active==PLAYER:title.set("text","Unknown")
        if self.active==PLAYER:
            switch=("開" if self.enabled else "關") if self.kind=="zh-tw" else (
                ("开" if self.enabled else "关") if self.kind=="zh-cn" else ("On" if self.enabled else "Off"))
            node(card,"backgroundText",(700,415,850,460),text=switch if self.kind!="unknown_value" else "Unknown")
        if self.role!=target:
            node(tree,self.role,(0,10,900,40),focusable=True,focused=True,click=True)
        return list(tree.iter("node"))


class Tests(unittest.TestCase):
    def test_actual_lifecycle_positive_off_and_on(self):
        for enabled,phases,ops in (
           (False,["OFF_PAUSED_HELD","OFF_RESUMED_ORIGINAL_TIME","OFF_QUICK_RETURN_ORIGINAL"],["HOME","LAUNCHER_ENTRY","HOME","LAUNCHER_ENTRY","BACK"]),
           (True,["ON_ADVANCED_IN_LAUNCHER","ON_RETURNED_ORIGINAL_TIME"],["HOME","LAUNCHER_ENTRY","BACK"])):
            with self.subTest(enabled=enabled):
                f=Fake(enabled=enabled);f.run()
                self.assertEqual(f.ops,ops)
                self.assertEqual(f.report,[*phases,"NORMAL_BACK_ORIGINAL_CATALOG","NORMAL_BACK_SESSION_SERVICE_RELEASED"])
                self.assertEqual(f.pid,"42")

    def test_actual_lifecycle_negative_edges_and_scope(self):
        cases=(
          ("unresolved_launcher",False,"BG_LAUNCHER_UNRESOLVED",[]),
          ("home_ack",False,"BG_HOME_KEY_ACK",["HOME"]),
          ("foreign_not_launcher",False,"BG_LAUNCHER_NOT_RESUMED",["HOME"]),
          ("replaced_task",False,"BG_ACTIVITY_REPLACED",["HOME"]),
          ("changed_service",True,"BG_RECORD_CHANGED",["HOME"]),
          ("changed_session",True,"BG_RECORD_CHANGED",["HOME"]),
          ("foreign_episode",True,"BG_SESSION_REPLACED",["HOME"]),
          ("stale_on",True,"BG_PLAYBACK_NOT_ADVANCING",["HOME"]),
          ("regressed_publication",True,"BG_PUBLICATION_REPLACED",["HOME"]),
          ("pause_drift",False,"BG_OFF_POSITION_NOT_HELD",["HOME"]),
          ("position_reset",False,"BG_POSITION_CONTINUITY_UNPROVEN",["HOME","LAUNCHER_ENTRY"]),
          ("return_ack",True,"BG_NORMAL_RETURN_ACK",["HOME","LAUNCHER_ENTRY"]),
          ("wrong_return_task",True,"BG_ACTIVITY_REPLACED",["HOME","LAUNCHER_ENTRY"]),
          ("slow_quick",False,"BG_QUICK_WINDOW_EXCEEDED",["HOME","LAUNCHER_ENTRY","HOME"]),
          ("unknown_stop_ui",True,"BG_STOP_SURFACE_UNWITNESSED",["HOME","LAUNCHER_ENTRY"]),
          ("remaining_service",True,"BG_STOP_SERVICE_NOT_RELEASED",["HOME","LAUNCHER_ENTRY","BACK"]),
          ("remaining_session",True,"BG_STOP_SERVICE_NOT_RELEASED",["HOME","LAUNCHER_ENTRY","BACK"]),
          ("killed_on_stop",True,"BG_PID_REPLACED",["HOME","LAUNCHER_ENTRY","BACK"]),
        )
        for kind,enabled,reason,ops in cases:
            with self.subTest(kind=kind):
                f=Fake(kind,enabled)
                with self.assertRaisesRegex(Stop,"^"+reason+"$"):f.run()
                self.assertEqual(f.ops,ops)
                self.assertNotIn("NORMAL_BACK_SESSION_SERVICE_RELEASED",f.report)

    def test_off_first_return_waits_for_mature_publications_without_second_launch(self):
        f=Fake(enabled=False)
        f.on_return=[(3,100,100,None),(3,140,150,None),(3,800,880,None),(3,1450,1525,None)]
        f.run()
        self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY","HOME","LAUNCHER_ENTRY","BACK"])
        self.assertEqual(f.report[:4],["OFF_PAUSED_HELD","OFF_RETURN_COALESCED_PUBLICATION_RECOVERED",
                                      "OFF_RESUMED_ORIGINAL_TIME","OFF_QUICK_RETURN_ORIGINAL"])
        late=Fake(enabled=False)
        late.on_return=f.on_return
        late.return_delay=3.5
        with self.assertRaisesRegex(Stop,"^BG_OFF_RETURN_BUDGET_EXPIRED$"):late.run()
        self.assertEqual(late.report,["OFF_PAUSED_HELD"])
        self.assertEqual(late.ops,["HOME","LAUNCHER_ENTRY"])

    def test_off_micro_edges_never_override_rewind_or_lost_output(self):
        expected=(3,100,120,None)
        for name,sequence,reason in (
                ("rewind",[expected,(3,90,170,None),(3,950,1050,None)],"BG_OFF_RETURN_POSITION_REWOUND"),
                ("clock",[expected,(3,150,110,None),(3,950,1050,None)],"BG_OFF_RETURN_PUBLICATION_REGRESSED"),
                ("jump",[expected,(3,4000,170,None),(3,4200,1050,None)],"BG_OFF_RETURN_POSITION_JUMPED"),
                ("pause",[expected,(2,110,180,None),(3,950,1050,None)],"BG_OFF_RETURN_PLAY_STATE_CHANGED"),
                ("no mature evidence",[expected,(3,120,380,None)],"BG_OFF_RETURN_BUDGET_EXPIRED"),
                ("far delayed",[expected,(3,500,7120,None)],"BG_OFF_RETURN_PUBLICATION_GAP")):
            with self.subTest(name=name):
                f=Fake(enabled=False);f.on_return=sequence
                with self.assertRaisesRegex(Stop,"^"+reason+"$"):f.run()
                self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY"])
                self.assertEqual(f.report,["OFF_PAUSED_HELD"])

    def test_real_on_return_accepts_only_mature_same_owner_publications(self):
        # These models are possible sources of the old aggregate failure,
        # not claims regarding the unseen on-device position values.
        pairs=(
            ("short_publication",[(3,100,100,None),(3,150,150,None),(3,950,950,None),(3,1650,1650,None)],
             ["ON_RETURN_COALESCED_PUBLICATION_RECOVERED"]),
            ("tiny_progress",[(3,100,100,None),(3,125,380,None),(3,850,950,None),(3,1550,1650,None)],[]),
            ("owned_buffering",[(3,100,100,None),(6,120,150,None),(3,200,350,None),(3,850,950,None),(3,1550,1650,None)],
             ["ON_RETURN_TRANSIENT_PUBLICATION_RECOVERED"]),
            ("duplicate_identical",[(3,100,100,None),(3,100,100,None),(3,700,800,None),(3,1400,1500,None)],[]),
        )
        for kind,series,notes in pairs:
            with self.subTest(kind=kind):
                f=Fake(enabled=True);f.on_return=series
                # Demonstrate why older fixed first-pair handling stops
                # on these distinct rapid or near-zero observations.
                if kind in ("short_publication","tiny_progress"):
                    a,b=(BG["episode_read"](PROOF,media(state,4000+p,12000+t,rate=rate))
                         for state,p,t,rate in series[:2])
                    old=PROOF["publication_pair"](a,b,.7)
                    self.assertEqual(old,{"short_publication":"POSITION_PUBLICATION_INVALID",
                                          "tiny_progress":"POSITION_PROGRESS_TOO_SMALL"}[kind])
                f.run()
                self.assertEqual(f.report,["ON_ADVANCED_IN_LAUNCHER",*notes,"ON_RETURNED_ORIGINAL_TIME",
                                           "NORMAL_BACK_ORIGINAL_CATALOG","NORMAL_BACK_SESSION_SERVICE_RELEASED"])
                self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY","BACK"])

    def test_real_on_return_fails_closed_without_resending_or_catching_up(self):
        exact=(3,100,100,None); valid=(3,850,950,None)
        cases=(
            ("rewind_before_anchor",[(3,-10,100,None),valid],"BG_ON_RETURN_POSITION_REWOUND",1,0),
            ("rewind_after_micro_even_above_baseline",[exact,(3,150,150,None),(3,120,500,None),valid],
             "BG_ON_RETURN_POSITION_REWOUND",3,0),
            ("buffering_reset",[exact,(6,-20,150,None),valid],"BG_ON_RETURN_POSITION_REWOUND",2,0),
            ("old_stamp",[exact,(3,150,50,None),valid],"BG_ON_RETURN_PUBLICATION_REGRESSED",2,0),
            ("same_stamp_changed",[exact,(3,120,100,None),valid],"BG_ON_RETURN_PUBLICATION_CONTRADICTORY",2,0),
            ("micro_jump",[exact,(3,1900,150,None),valid],"BG_ON_RETURN_POSITION_JUMPED",2,0),
            ("cumulative_jump",[exact,(3,1000,150,None),(3,1800,700,None),valid],
             "BG_ON_RETURN_POSITION_JUMPED",3,0),
            ("gap",[exact,(3,1000,7100,None),valid],"BG_ON_RETURN_PUBLICATION_GAP",2,0),
            ("rate",[exact,(3,170,480,1.5),valid],"BG_ON_RETURN_RATE_CHANGED",2,0),
            ("paused",[exact,(2,110,200,None),valid],"BG_ON_RETURN_STATE_CHANGED",2,0),
            ("unknown_position",[(3,-999999,100,None),valid],"BG_ON_RETURN_POSITION_UNAVAILABLE",1,0),
            ("no_publication",[(3,0,0,None)],"BG_ON_RETURN_NO_PUBLICATION",12,0),
            ("stalled",[exact,(3,120,480,None)],"BG_ON_RETURN_PROGRESS_STALLED",12,0),
            ("coalescence_unresolved",[exact,(3,150,150,None)],"BG_ON_RETURN_COALESCENCE_UNRESOLVED",12,0),
            ("transient_unresolved",[exact,(6,120,480,None)],"BG_ON_RETURN_TRANSIENT_NOT_RECOVERED",12,0),
            ("late_positive", [exact,valid],"BG_ON_RETURN_PROGRESS_STALLED",2,4.0),
            ("return_window_changed",[exact,valid],"BG_ON_RETURN_WINDOW_CHANGED",0,0),
            ("return_window_changed_during_read",[exact,valid],"BG_ON_RETURN_WINDOW_CHANGED",2,0),
            ("return_service_changed_during_read",[exact,valid],"BG_RECORD_CHANGED",2,0),
            ("return_session_changed_during_read",[exact,valid],"BG_RECORD_CHANGED",2,0),
        )
        for kind,series,reason,reads,delay in cases:
            with self.subTest(kind=kind):
                f=Fake(kind,enabled=True);f.on_return=series;f.return_delay=delay
                with self.assertRaisesRegex(Stop,"^"+reason+"$"):f.run()
                self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY"])
                self.assertEqual(f.report,["ON_ADVANCED_IN_LAUNCHER"])
                self.assertEqual(f.return_reads,reads)

    def test_actual_setting_readback_and_changed_only_when_needed(self):
        for kind,after,before in (("normal",False,False),("normal",True,False),("mpv",False,True),
                                   ("zh-tw",True,False),("zh-cn",False,True)):
            with self.subTest(kind=kind,before=before):
                f=FakeSettings(kind,before);BG["set_background"](f.tv,"42",after)
                self.assertIs(f.enabled,after)
                self.assertEqual(f.changes,int(before!=after))
                self.assertEqual(f.active,HOME)

    def test_actual_setting_refuses_unverified(self):
        for kind,expect in (("ignored","BG_SETTING_CHANGE_UNWITNESSED"),("wrong_title","BG_SETTING_FOCUS_UNAVAILABLE"),
                            ("unknown_value","BG_SETTING_FOCUS_UNAVAILABLE"),("wrong_move","BG_SETTING_MOVE_UNWITNESSED")):
            with self.subTest(kind=kind):
                f=FakeSettings(kind,False)
                with self.assertRaisesRegex(Stop,"^"+expect+"$"):BG["set_background"](f.tv,"42",True)
                self.assertEqual(f.changes,int(kind=="ignored"))

    def test_public_diagnostic_parsing_exact_or_refuse(self):
        self.assertEqual(BG["service_state"](service()),("beef","42"))
        self.assertIs(BG["service_state"](SERV_HEAD+"  (nothing)"),BG["ABSENT"])
        for bad in ("(nothing)",SERV_HEAD,SERV_HEAD+"  (nothing)\nServiceRecord{x}",
                    service().replace("u0 ", "u10 "),service().replace("42:", "0:"),service()+service()):
            with self.subTest(bad=bad):
                self.assertIsNone(BG["service_state"](bad))
        raw=ACT_HEAD+f"  mResumedActivity: {activity('ab',VIDEO,71)}\n    * Hist #2: {activity('ab',VIDEO,71)}\n"
        r,h=BG["activity_records"](raw)
        self.assertEqual((r.task,r.token,r.component),(71,"ab",BG["component"](VIDEO)))
        self.assertEqual(h,(r,))
        self.assertIsNone(BG["activity_records"](raw+f" ResumedActivity: {activity('cd',LAUNCH,99)}\n")[0])
        self.assertIsNone(BG["window_owner"]("mCurrentFocus=null"))
        self.assertIsNone(BG["launcher_from_resolution"](LAUNCH+"\n"+VIDEO))
        self.assertIsNone(BG["launcher_from_resolution"](VIDEO))
        self.assertIs(BG["episode_read"](PROOF,MEDIA_HEAD),BG["ABSENT"])
        self.assertIsNone(BG["episode_read"](PROOF,"User Records:"))
        self.assertIs(BG["episode_read"](PROOF,media(episode=VOD["EPISODES"][0])),BG["OTHER_ITEM"])
        self.assertIs(BG["episode_read"](PROOF,media()+media()),None)
        self.assertEqual(BG["episode_read"](PROOF,media(state=2)).status,"PAUSED")

    def test_run_entry_never_substitutes_media_or_freshness(self):
        glob=BG["run"].__globals__
        calls=[]
        @contextmanager
        def fixture(tv,mp4,mkv):
            self.assertEqual((mp4,mkv),(b"fixed mp4",b"fixed mkv"))
            yield "http://127.0.0.1:1234",SimpleNamespace(gate=lambda path: (calls.append(("gate",path)),3)[1],
                follows=lambda path,gate:gate==3 and path==VOD["MEDIA"][1])
        def lifecycle(*args):
            return SimpleNamespace(enroll=lambda:"baseline",disabled=lambda base,report: calls.append(base),
                                    stop=lambda controls,report:calls.append("normal-stop"))
        extras={"catalog_server":fixture,"show_catalog":lambda *args:SimpleNamespace(pid="42"),
                "direct_detail":lambda *args:(lambda:"shape",lambda key:calls.append(key)),
                "prime_detail":lambda *args:None,
                "choose_dpad":lambda tv,read,row,name:calls.append((row,name))}
        f=Fake()
        with patch.dict(VOD,extras),patch.dict(glob,{"set_background":lambda *args:calls.append("setting"),"Lifecycle":lifecycle}):
            self.assertTrue(BG["run"](f.tv,PROOF,b"fixed mp4",b"fixed mkv",calls.append,controls=f.controls,enabled=False))
        self.assertEqual(calls,["setting","SETTING_OFF_READBACK",("episode",{VOD["EPISODES"][1]}),
              ("gate",VOD["MEDIA"][1]),"DPAD_CENTER","OWNED_SECOND_EPISODE_PLAYING","baseline","normal-stop"])


if __name__=="__main__":
    unittest.main(verbosity=2)
