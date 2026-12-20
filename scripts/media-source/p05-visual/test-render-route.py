"""Normal owned preference transit against exact stock parsers, fake ADB only."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import runpy
from types import SimpleNamespace as N
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
R=runpy.run_path(str(ROOT/"render-route.py"))
VOD=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
OLD=runpy.run_path(str(ROOT.parent/"tv-ci-render-choice.py"))
ENGINE=runpy.run_path(str(ROOT.parent/"tv-ci-av1-engine-ab.py"))
PKG=R["APP"]
H,S,P,O=(R[n] for n in ("HOME","SETTINGS","PLAYER","OUTPUT"))


class Stop(ValueError):pass


class FakeTV:
    def __init__(self,problem="",destination="preload"):
        self.problem,self.destination=problem,destination
        self.screen,self.episode=H,0
        self.focus,self.mode,self.render="engine","EXO","SURFACE"
        self.entered=0;self.output_entries=0;self.pid="91";self.phase=[];self.keys=[]
    def window(self):return {H:"a1",S:"a2",P:"a3",O:"b"+str(self.output_entries)}[self.screen]
    def shell(self,*a,**kw):
        if a==("pidof",PKG):return self.pid
        if a==("dumpsys","window"):
            return "  mCurrentFocus=Window{"+self.window()+" u0 "+PKG+"/.ui.activity."+self.screen+"}"
        if a[:3]==("input","dpad","keyevent"):
            self.key(a[3][8:]);return N(returncode=0,stdout="")
        raise AssertionError(a[:2])
    def settings(self):
        self.req(self.screen==H,"START_HOME")
        self.entered+=1
        if self.problem=="old_second_entry" and self.entered>1:raise Stop("STOCK_RETURNED_HOME_NO_FOCUS")
        self.screen=S
    def option(self,n):
        if n=="player" and self.screen==S:self.screen=P;self.focus="engine";return
        if n=="output" and self.screen==P:self.enter_output();return
        raise AssertionError("BAD_LEGACY_OPTION")
    def enter_output(self):
        self.screen=O;self.output_entries+=1
        if self.problem=="reopen_changed" and self.output_entries==2:self.render="SURFACE"
    def key(self,key):
        at=(self.screen,self.focus,key);self.keys.append(at)
        if key=="BACK":
            self.screen={O:P,P:S,S:H}[self.screen]
            if self.screen==P:self.focus="output"
        elif self.screen==P:
            if key=="DPAD_CENTER" and self.focus=="engine":self.mode="MPV"
            elif key=="DPAD_CENTER" and self.focus=="output":self.enter_output()
            elif key=="DPAD_DOWN" and self.focus=="engine":self.focus="output" if self.problem=="wrong_neighbour" else "mpvConf"
            elif key=="DPAD_DOWN" and self.focus=="mpvConf":self.focus=self.destination
            elif key=="DPAD_LEFT" and self.focus in ("preload","danmaku"):
                self.focus={"preload":"output","danmaku":"preload"}[self.focus]
            else:raise AssertionError("unexpected player navigation")
        elif self.screen==O and key=="DPAD_CENTER":
            if self.problem!="render_no_effect":self.render="TEXTURE"
        else:raise AssertionError("unexpected setting input")
    def controls(self,mode,**_):
        if mode=="ENGINE_SETTING":
            self.req(self.screen==P and self.focus=="engine","FAKE_ENGINE_CONTEXT")
            return N(engine="EXO" if self.problem=="engine_ignored" else self.mode)
        if mode!="RENDER_SETTING" or self.screen!=O:raise AssertionError("WRONG_HELPER_SCOPE")
        if self.problem=="owner_changed":self.pid="92"
        if self.problem=="wrong_initial_render":return N(observation="RENDER_PREF_TEXTURE")
        return N(observation="RENDER_PREF_"+self.render)
    def config_tree(self):
        self.req(self.screen==P,"UI_OUTSIDE_NORMAL_PLAYER_SETTINGS")
        root=ET.Element("node",package=PKG,bounds="[0,0][960,540]")
        def shape(parent,role,coords,focus=False,text=None):
            a={"package":PKG,"resource-id":PKG+":id/"+role,"bounds":coords,"enabled":"true",
               "clickable":"true","focusable":"true","focused":"true" if focus else "false"}
            if text is not None:a["text"]=text
            return ET.SubElement(parent,"node",a)
        e=shape(root,"engine","[24,65][936,100]",self.focus=="engine")
        label=shape(e,"engineText","[740,68][932,97]",False,self.mode)
        if self.problem=="bad_engine_label":label.set("text","EXO")
        shape(root,"mpvConf","[24,120][936,158]",self.focus=="mpvConf")
        cols=shape(root,"outputRow","[24,180][936,216]")
        for n,coords in zip(R["COLS"],("[24,180][314,216]","[331,180][622,216]","[639,180][936,216]")):
            shape(root if self.problem=="different_parent" and n=="output" else cols,n,coords,self.focus==n)
        if self.problem=="duplicate_focus":shape(root,"extra","[24,222][314,260]",True)
        if self.problem=="wrong_neighbour" and self.focus=="output":pass
        return list(root.iter("node"))
    @staticmethod
    def req(ok,why):
        if not ok:raise Stop(why)
    def wait(self,p,reason,deadline):
        self.req(deadline>0.,"FAKE_DEADLINE")
        for _ in range(3):
            found=p()
            if found:return found
        raise Stop(reason)
    def methods(self):return {"shell":self.shell,"settings":self.settings,"open_option":self.option,
      "require":self.req,"wait":self.wait,"ui":self.config_tree,"Stop":Stop}
    def run(self):return R["setup"](self.methods(),VOD,self.controls,self.phase.append,78.,clock=lambda:0.)


class Route(unittest.TestCase):
    credit=["FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED","MPV_TEXTURE_SETTING_NORMAL_READBACK"]
    def test_exact_legacy_second_entry_refusal_and_single_visit_positive(self):
        old=FakeTV("old_second_entry")
        self.assertEqual(ENGINE["choose"](old.methods(),VOD,old.controls,"MPV"),"MPV")
        with self.assertRaises(Stop):OLD["select"](old.methods(),VOD,old.controls,old.phase.append)
        self.assertEqual(old.entered,2)
        self.assertFalse(old.phase)
        self.assertEqual(old.output_entries,0)
        new=FakeTV("old_second_entry");self.assertTrue(new.run())
        self.assertEqual((new.entered,new.output_entries,new.screen,new.phase),(1,2,H,self.credit))
        self.assertEqual(len([k for k in new.keys if k[0]==O and k[2]=="DPAD_CENTER"]),1)
    def test_selects_actual_focus_moves_not_selected_guess(self):
        for row,count in (("output",0),("preload",1),("danmaku",2)):
            s=FakeTV(destination=row);self.assertTrue(s.run())
            self.assertEqual(sum(k[2]=="DPAD_LEFT" for k in s.keys),count)
            self.assertEqual(s.phase,self.credit)
    def test_false_hierarchy_or_next_focus_cannot_open_output(self):
        for sample in ("duplicate_focus","bad_engine_label","different_parent","wrong_neighbour"):
            s=FakeTV(sample)
            with self.assertRaises(Stop):s.run()
            self.assertEqual(s.output_entries,0)
            self.assertEqual(s.phase,self.credit[:1])
            self.assertEqual(sum(k[2]=="DPAD_CENTER" for k in s.keys),1)
    def test_finite_failure_code_does_not_echo_raw_device_text(self):
        H=runpy.run_path(str(ROOT/"hosted.py"))
        pair=H["STEPS"]
        for suffix,seen,expect,note in (("contains raw node dump",pair[:1],"P05_RENDER_ROUTE_UNWITNESSED",False),
            ("FORMAT_PAIR_DETAIL_UNWITNESSED",pair[:2],"P05_CATALOG_ROUTE_UNWITNESSED",True),
            ("ADB_SHELL_TIMEOUT",pair[:4],"P05_DISPLAY_PAIR_UNWITNESSED",True),
            ("P05_RENDER_OUTPUT_ROW_FOCUS_UNWITNESSED",pair[:1],"P05_RENDER_OUTPUT_ROW_FOCUS_UNWITNESSED",False),
            ("FORMAT_PAIR_INVALID_RESPONSE_SCOPE",("NOT_A_PROOF",),"P05_STOCK_ROUTE_UNWITNESSED",False)):
            with self.subTest(reason=suffix):
                buf=StringIO()
                with redirect_stdout(buf):got=H["failure_code"](Stop(suffix),seen)
                self.assertEqual(got,expect)
                self.assertEqual(buf.getvalue(),f"P05_FINITE_STOCK_REFUSAL {suffix}\n" if note else "")

    def test_renderer_ambiguous_or_failed_never_claims_texture_or_repeats_key(self):
        for sample,count in (("engine_ignored",0),("owner_changed",0),("wrong_initial_render",0),
                             ("render_no_effect",1),("reopen_changed",1)):
            s=FakeTV(sample)
            with self.assertRaises(Stop):s.run()
            self.assertNotIn(self.credit[-1],s.phase)
            self.assertEqual(sum(k[0]==O and k[2]=="DPAD_CENTER" for k in s.keys),count)


if __name__=="__main__":unittest.main(verbosity=2)
