"""Run the exact older settings functions and reviewed A06 D-pad shape against fake Android."""
import ast,hashlib,re,runpy,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import xml.etree.ElementTree as ET

D=Path(__file__).resolve().parent; B=D.parent
ROUTE=runpy.run_path(str(D/"settings_route.py"))
ENG=runpy.run_path(str(B/"tv-ci-av1-engine-ab.py"))
VOD=runpy.run_path(str(B/"tv-ci-vod.py")); APP=ENG["PKG"]
class Stop(RuntimeError):pass
def require(ok,reason):
    if not ok:raise Stop(reason)
def projected(path,pin,name,scope):
    raw=path.read_bytes()
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==pin,"FIXTURE_INPUT")
    rules=ast.parse(raw)
    total=[n for n in rules.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in name]
    require(len(total)==len(name),"FIXTURE_INPUT")
    exec(compile(ast.Module(body=total,type_ignores=[]),str(path),"exec"),scope)
    return scope

Fixture=projected(B/"a06-settings/test-dispatch.py","08c3d31bdb52f71c397f3e25375efc470cee550b",
                   {"Guest"},dict(ET=ET,P=APP,NS=NS,FILE="unused in fake"))["Guest"]
class Device(Fixture):
    def __init__(self,variant=""):
        super().__init__(variant);self.pid="427";self.frame=12;self.xml={};self.setting_anchor=None;self.reads=0
    def activate(self):
        if self.page=="HomeActivity":
            super().activate()
            self.focus="vod";self.setting_anchor=self.frame
        elif self.page=="SettingActivity":
            require(self.focus=="player","UNSAFE_ACTIVATION")
            self.page="SettingPlayerActivity";self.frame+=1;self.focus="engine"
        else:raise AssertionError("this is a read-only EXO setting")
    def key(self,k):
        if self.page=="SettingPlayerActivity" and k=="BACK":
            self.keys.append((self.page,k,self.focus));self.page="SettingActivity";self.frame=self.setting_anchor;self.focus="player";return
        if self.page=="SettingActivity" and k=="BACK":
            self.keys.append((self.page,k,self.focus));self.page="HomeActivity";self.frame=12;self.focus="settings";return
        if self.page=="SettingActivity" and self.focus=="vod" and k=="DPAD_DOWN":
            self.keys.append((self.page,k,self.focus))
            if self.issue=="PLAYER_FOCUS_STUCK":return
            if self.issue=="PLAYER_CLOCK":self.now+=115;return
            self.focus="player"
            return
        return super().key(k)
    def shell(self,*cmd,timeout=20,check=True):
        if cmd[:2]==("input","tap"):
            self.calls.append(cmd);self.keys.append((self.page,"TAP_SWALLOWED",self.focus))
            return "" if check else NS(returncode=0,stdout="")
        return super().shell(*cmd,timeout=timeout,check=check)
    def tree(self):
        if self.page=="HomeActivity":return super().tree()
        root=ET.Element("hierarchy")
        deco=ET.SubElement(root,"node",{"package":APP,"bounds":"[0,0][640,480]"})
        for i,r in enumerate(("vod","player")):
            el=ET.SubElement(deco,"node",{"package":APP,"resource-id":APP+":id/"+r,
                "bounds":f"[30,{50+i*90}][535,{105+i*90}]","text":"","enabled":"true",
                "focused":"true" if self.focus==r else "false","clickable":"true","focusable":"true"})
            if r=="player" and self.issue=="PLAYER_MISSING":deco.remove(el)
        return ET.tostring(root,encoding="unicode")
    def wait(self,claim,reason,seconds=20):
        end=self.now+seconds
        while self.now<end:
            seen=claim()
            if seen and self.now<end:return seen
            self.now+=.21
        raise Stop(reason)
    def control(self,mode,*,timeout):
        require(self.page=="SettingPlayerActivity" and mode=="ENGINE_SETTING" and self.pid=="427","UNSAFE_READ")
        self.reads+=1
        return NS(engine="MPV" if self.issue=="WRONG_ENGINE" else "EXO")
    def tv(self):
        def not_old(*_):raise AssertionError("never use the previous stock tap")
        return dict(shell=self.shell,wait=self.wait,require=require,Stop=Stop,settings=not_old,open_option=not_old)

class Checks(unittest.TestCase):
    def test_legacy_exact_normal_tap_refusal_is_collapsed(self):
        d=Device()
        def matcher(_label,want,scroll=0):
            n=next((x for x in ET.fromstring(d.tree()).iter("node") if want(x)),None)
            if n is None:raise Stop("NOT_VISIBLE_HOME_ITEM")
            return n
        def bounds(n):return tuple(map(int,re.findall(r"\d+",n.get("bounds",""))))
        env=projected(B/"tv-emulator-test.py","9dc73612b8e014bb6cb5aacbb54e398e15502d81",
             {"settings","open_option","home_item","tap"},dict(PKG=APP,require=require,shell=d.shell,
              wait=d.wait,find=matcher,bounds=bounds,ui=lambda:list(ET.fromstring(d.tree()).iter("node")),
              focus=lambda name:d.page==name,locate=lambda a,p:next((n for n in a if p(n)),None),time=time))
        tv={**d.tv(),"settings":env["settings"],"open_option":env["open_option"]}
        with patch.object(time,"sleep",d.sleep),self.assertRaisesRegex(Stop,"^SETTINGS_FOCUS$"):
            ENG["choose"](tv,VOD,d.control,"EXO")
        self.assertEqual(d.keys,[("HomeActivity","TAP_SWALLOWED","vod")]*2)
        self.assertEqual(d.reads,0)
    def test_true_pinned_remote_adapter_and_original_readback(self):
        for variant,start in (("",'vod'),("HOME_TITLE_OPTIONAL_LIVE","title"),("HOME_ZOOM_BOUND_CHANGED","vod")):
            with self.subTest(variant=variant):
                d=Device(variant);d.focus=start
                with patch.object(time,"monotonic",d.mono):
                    t=ROUTE["attach"](d.tv(),B,d.now+400.)
                    self.assertEqual(ENG["choose"](t,VOD,d.control,"EXO"),"EXO")
                self.assertEqual(d.page,"HomeActivity")
                self.assertEqual(d.reads,1);self.assertEqual(d.xml,{})
                self.assertEqual([k for _,k,_ in d.keys].count("DPAD_CENTER"),2)
                self.assertNotIn("TAP_SWALLOWED",[k for _,k,_ in d.keys])
                self.assertEqual(d.keys[-2:],[
                    ('SettingPlayerActivity','BACK','engine'),('SettingActivity','BACK','player')])
    def test_no_guess_no_key_after_refusal(self):
        for variant,code,entered,allow_down in (
          ("HOME_FOREIGN_FOCUS","P05_EXIT_HOME_A06_HOME_FUNCTION_ROW_UNWITNESSED",0,0),
          ("HOME_SKIP","P05_EXIT_HOME_A06_HOME_FOCUS_MOVE_UNWITNESSED",0,0),
          ("HOME_PID_CHANGED","P05_EXIT_HOME_A06_HOME_OWNER_CHANGED",0,0),
          ("HOME_WINDOW_CHANGED","P05_EXIT_HOME_A06_HOME_OWNER_CHANGED",0,0),
          ("PLAYER_MISSING","P05_EXIT_PLAYER_A06_SETTINGS_FOCUS_UNWITNESSED",1,0),
          ("PLAYER_FOCUS_STUCK","P05_EXIT_PLAYER_A06_SETTINGS_FOCUS_NO_PROGRESSION",1,1),
          ("PLAYER_CLOCK","P05_EXIT_PLAYER_A06_ACTIVE_DEADLINE",1,1),
          ("WRONG_ENGINE","AV1_AB_SETTING_NOT_CONFIRMED",2,1),
        ):
            with self.subTest(variant=variant):
                d=Device(variant)
                with patch.object(time,"monotonic",d.mono),self.assertRaisesRegex((Stop,ValueError),"^"+code+"$"):
                    ENG["choose"](ROUTE["attach"](d.tv(),B,d.now+400.),VOD,d.control,"EXO")
                self.assertEqual([k for _,k,_ in d.keys].count("DPAD_CENTER"),entered)
                self.assertEqual(sum(p=="SettingActivity" and k=="DPAD_DOWN" for p,k,_ in d.keys),allow_down)
                self.assertFalse(any(k in ("TAP_SWALLOWED","BACK") for _,k,_ in d.keys))
                self.assertEqual(d.xml,{})
    def test_exact_engine_and_distinct_later_catalog_settings_share_no_guard(self):
        d=Device()
        raw=d.tv()
        seen=[]
        raw.update(settings=lambda:seen.append("catalog settings"),
                   open_option=lambda name:seen.append(("catalog option",name)))
        with patch.object(time,"monotonic",d.mono):
            # Existing shared preflight is exact pinned source. The later
            # settings entry is the actual source of the additional call,
            # not a second trigger or another EXO request.
            fmt=runpy.run_path(str(B/"tv-ci-format-pair.py"))
            trace=[]
            g=ROUTE["engine_only"](raw,ENG,B,d.now+400.)
            fmt["setting_preflight"](raw,VOD,g,d.control,"P05_H264_ASPECT_EXIT","EXO",trace.append)
            self.assertEqual(trace,["FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED"])
            self.assertEqual(d.reads,1)
            self.assertEqual(d.page,"HomeActivity")
            raw["settings"]()
            raw["open_option"]("vod")
            self.assertEqual(seen,["catalog settings",("catalog option","vod")])
            with self.assertRaisesRegex(ValueError,"^P05_EXIT_ENGINE_PREFLIGHT_SCOPE$"):
                g["choose"](raw,VOD,d.control,"EXO")
            self.assertEqual(d.reads,1)
        self.assertNotIn("TAP_SWALLOWED",[k for _,k,_ in d.keys])

    def test_baseline_leaked_one_use_settings_wrapper_into_catalog(self):
        d=Device()
        raw=d.tv()
        fmt=runpy.run_path(str(B/"tv-ci-format-pair.py"))
        with patch.object(time,"monotonic",d.mono):
            wrong=ROUTE["attach"](raw,B,d.now+400.)
            trace=[]
            fmt["setting_preflight"](wrong,VOD,ENG,d.control,"P05_H264_ASPECT_EXIT","EXO",trace.append)
            self.assertEqual(trace,["FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED"])
            self.assertEqual(d.reads,1)
            with self.assertRaisesRegex(ValueError,"^P05_EXIT_SETTINGS_CALL_ORDER$"):
                wrong["settings"]()

    def test_scope_and_budget_refuse_before_side_effect(self):
        d=Device()
        with patch.object(time,"monotonic",d.mono):
            with self.assertRaisesRegex(ValueError,"OWNER_OR_BUDGET"):ROUTE["attach"](d.tv(),B,d.now+200.)
            t=ROUTE["attach"](d.tv(),B,d.now+400.)
            with self.assertRaisesRegex(ValueError,"CALL_SCOPE"):t["open_option"]("vod")
            with self.assertRaisesRegex(ValueError,"CALL_SCOPE"):t["open_option"]("player")
        self.assertEqual(d.keys,[])
if __name__=="__main__":unittest.main(verbosity=2)
