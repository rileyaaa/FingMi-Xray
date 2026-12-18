from pathlib import Path
import runpy
from types import SimpleNamespace as N
import unittest

M=runpy.run_path(str(Path(__file__).with_name("tv-ci-render-choice.py")))
P=M["PKG"]


class Probe:
    def __init__(self,fail=""):
        self.fail=fail
        self.screen="HomeActivity"
        self.state="RENDER_PREF_SURFACE" if fail!="wrong_start" else "RENDER_PREF_TEXTURE"
        self.window="a1"
        self.reentered=0
        self.keys=[]
        self.status=[]
        self.pid="42"

    def shell(self,*args,**_):
        if args[0]=="pidof":
            return self.pid
        maps=dict(HomeActivity="a1",SettingActivity="a2",SettingPlayerActivity="a3",
                  SettingOutputActivity="a4" if self.reentered==1 else "b4")
        return "  mCurrentFocus=Window{"+maps[self.screen]+" u0 "+P+"/.ui.activity."+self.screen+"}"

    def settings(self):self.screen="SettingActivity"
    def open(self,which):
        if which=="player" and self.screen=="SettingActivity":
            self.screen="SettingPlayerActivity"
        elif which=="output" and self.screen=="SettingPlayerActivity":
            self.screen="SettingOutputActivity";self.reentered+=1
            if self.reentered==2 and self.fail=="reopen_reverted":
                self.state="RENDER_PREF_SURFACE"
        else:raise AssertionError("not the normal route")

    def key(self,_tv,key,msg):
        self.keys.append((self.screen,key))
        if key=="DPAD_CENTER":
            if self.screen!="SettingOutputActivity":
                raise AssertionError("wrong focused surface")
            self.req(self.fail!="unsafe_press",msg)
            if self.fail=="process_changed":self.pid="65"
            if self.fail!="did_not_update":self.state="RENDER_PREF_TEXTURE"
        elif key=="BACK":
            self.screen={"SettingOutputActivity":"SettingPlayerActivity","SettingPlayerActivity":"SettingActivity",
                         "SettingActivity":"HomeActivity"}[self.screen]

    def read(self,mode,**_):
        if mode=="ENGINE_SETTING":
            return N(engine="MPV" if self.fail!="wrong_engine" else "EXO")
        assert self.screen=="SettingOutputActivity" and mode=="RENDER_SETTING"
        return N(observation=self.state)

    def req(self,cond,msg):
        if not cond:raise ValueError(msg)

    def wait(self,f,msg,_):
        answer=f();self.req(answer,msg);return answer

    def run(self):
        tv={"require":self.req,"wait":self.wait,"shell":self.shell,"settings":self.settings,"open_option":self.open}
        return M["select"](tv,{"PKG":P,"dpad_key":self.key},self.read,self.status.append)


class Tests(unittest.TestCase):
    def test_toggle_once_and_reopen_readback_not_frame(self):
        s=Probe()
        self.assertTrue(s.run())
        self.assertEqual(s.reentered,2)
        self.assertEqual(s.keys.count(("SettingOutputActivity","DPAD_CENTER")),1)
        self.assertEqual(s.status,["MPV_TEXTURE_SETTING_NORMAL_READBACK"])
        self.assertEqual(s.screen,"HomeActivity")

    def test_wrong_initial_engine_or_unreadable_initial_render_does_not_enter_new_mode(self):
        for failure in ("wrong_engine","wrong_start"):
            s=Probe(failure)
            with self.assertRaises(ValueError):s.run()
            self.assertFalse(s.keys)
            self.assertFalse(s.status)

    def test_no_automatic_retry_or_false_settings_evidence(self):
        for failure in ("unsafe_press","did_not_update","reopen_reverted","process_changed"):
            s=Probe(failure)
            with self.assertRaises(ValueError):s.run()
            self.assertEqual(s.keys.count(("SettingOutputActivity","DPAD_CENTER")),1)
            self.assertFalse(s.status)

if __name__=="__main__": unittest.main(verbosity=2)
