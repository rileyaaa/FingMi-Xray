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


def media(state=3,position=1000,stamp=12000,pid="42",tag="AtlasRecord",episode=None):
    label=episode or VOD["EPISODES"][1]
    speed=1.0 if state==3 else 0.0
    return (MEDIA_HEAD+f"    {tag} {PKG}/{tag} (userId=0)\n      ownerPid={pid}, ownerUid=10159, userId=0\n"
            f"      package={PKG}\n      active=true\n      state=PlaybackState {{state={state}, position={position}, speed={speed}, updated={stamp}}}\n"
            f"      metadata: size=3, description={VOD['SHOW']}, {label}, {label}\n")


class Fake:
    def __init__(self,kind="normal",enabled=False):
        self.kind,self.enabled=kind,enabled
        self.now=12.0; self.segment=12.0; self.pos=2800
        self.scene="video";self.pid="42"; self.task="abcd";self.tag="AtlasRecord";self.service_token="beef"
        self.report=[];self.ops=[];self.retired=False; self.backgrounds=0
        self.pstamp=None; self.last_background=0; self.last_media=None
        self.tv={"shell":self.shell,"require":require,"wait":self.wait,"Stop":Stop}
        self.owner=SimpleNamespace(pid="42",verify=lambda tv,phase:require(self.scene=="video",phase))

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
            return f"  mCurrentFocus=Window{{{token} u0 {target}}}"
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
            self.now+=.35
            if self.pstamp is not None:
                self.segment=self.now
                self.pstamp=None
            if self.kind=="position_reset":
                self.pos=0
            if self.kind=="wrong_return_task":
                self.task="ffff"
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
