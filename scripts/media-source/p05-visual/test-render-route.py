"""Normal owned preference transit against exact stock parsers, fake ADB only."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import os
import runpy
from types import SimpleNamespace as N
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
R=runpy.run_path(str(Path(os.getenv("P05_ROUTE_FOR_TEST", str(ROOT/"render-route.py")))))
MEDIA=runpy.run_path(str(ROOT.parent/"tv-ci-media.py"))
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
        self.engine_reads=0;self.now=0.;self.touch_calls=0
        self.home_focus="title" if problem=="starting_title" else "vod"
        self.setting_focus="vod"
    def home_roles(self):
        return R["HOME_ROLES"][int(self.problem=="starting_title")]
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
        self.entered+=1;self.touch_calls+=1
        if self.problem=="old_second_entry" and self.entered>1:raise Stop("STOCK_RETURNED_HOME_NO_FOCUS")
        self.screen=S
    def option(self,n):
        if n=="player" and self.screen==S:self.touch_calls+=1;self.screen=P;self.focus="engine";return
        if n=="output" and self.screen==P:self.enter_output();return
        raise AssertionError("BAD_LEGACY_OPTION")
    def enter_output(self):
        self.screen=O;self.output_entries+=1
        if self.problem=="reopen_changed" and self.output_entries==2:self.render="SURFACE"
    def key(self,key):
        actual={H:self.home_focus,S:self.setting_focus}.get(self.screen,self.focus)
        at=(self.screen,actual,key);self.keys.append(at)
        if key=="BACK":
            self.screen={O:P,P:S,S:H}[self.screen]
            if self.screen==P:self.focus="output"
        elif self.screen==H:
            if key=="DPAD_DOWN" and self.home_focus=="title":self.home_focus="vod"
            elif key=="DPAD_RIGHT":
                ix=self.home_roles().index(self.home_focus)
                if self.problem=="home_pid":self.pid="92"
                self.home_focus=self.home_roles()[ix+(2 if self.problem=="home_skip" else 1)]
            elif key=="DPAD_CENTER" and self.home_focus=="setting":
                self.entered+=1;self.screen=S
            else:raise AssertionError("unexpected home navigation")
        elif self.screen==S:
            if key=="DPAD_DOWN":
                ix=R["SETTINGS_ROWS"].index(self.setting_focus)
                self.setting_focus=R["SETTINGS_ROWS"][ix+(2 if self.problem=="setting_skip" else 1)]
            elif key=="DPAD_CENTER" and self.setting_focus=="player":
                self.screen=P;self.focus="engine"
            else:raise AssertionError("unexpected settings navigation")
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
            self.engine_reads+=1
            def packet(answer):
                status=("WITNESSED",-1) if answer in ("EXO","MPV") else ("NO_MATCH",0)
                return MEDIA["engine_setting_packet"](N(returncode=0,stdout=
                    f"INSTRUMENTATION_STATUS: probe=ENGINE_SETTING_{answer}\n"
                    f"INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={status[0]}\nINSTRUMENTATION_CODE: {status[1]}\n"))
            if self.problem=="engine_command":return MEDIA["engine_setting_packet"](N(returncode=1,stdout="raw-not-logged"))
            if self.problem=="engine_bad_wire":return MEDIA["engine_setting_packet"](N(returncode=0,stdout="raw-not-logged"))
            if self.problem=="engine_before_already_mpv":return packet("MPV")
            if self.problem=="engine_no_focus" or self.problem=="touch_no_focus" and self.touch_calls:
                return packet("NOT_WITNESSED")
            if self.problem in ("engine_settling","engine_probe_owner_changed","engine_probe_late") and self.engine_reads==1:
                if self.problem=="engine_probe_owner_changed":self.pid="92"
                if self.problem=="engine_probe_late":self.now=11.25
                return packet("NOT_WITNESSED")
            if self.problem=="engine_post_settling" and self.engine_reads==2:return packet("NOT_WITNESSED")
            return packet("EXO" if self.problem=="engine_ignored" else self.mode)
        if mode!="RENDER_SETTING" or self.screen!=O:raise AssertionError("WRONG_HELPER_SCOPE")
        if self.problem=="owner_changed":self.pid="92"
        if self.problem=="wrong_initial_render":return N(observation="RENDER_PREF_TEXTURE")
        return N(observation="RENDER_PREF_"+self.render)
    def config_tree(self):
        self.req(self.screen in (H,S,P),"UI_OUTSIDE_NORMAL_PLAYER_SETTINGS")
        root=ET.Element("node",package=PKG,bounds="[0,0][960,540]")
        def shape(parent,role,coords,focus=False,text=None):
            a={"package":PKG,"resource-id":PKG+":id/"+role,"bounds":coords,"enabled":"true",
               "clickable":"true","focusable":"true","focused":"true" if focus else "false"}
            if text is not None:a["text"]=text
            return ET.SubElement(parent,"node",a)
        if self.screen==H:
            shape(root,"title","[8,9][945,40]",self.home_focus=="title",
                  "Other" if self.problem=="home_title" else R["HOME_TITLE"])
            grid=shape(root,"recycler","[0,41][958,535]")
            row=shape(grid,"row_content","[5,55][940,142]")
            row.set("class","androidx.leanback.widget.HorizontalGridView")
            labels={"vod":"Vod","live":"Live","search":"Search","keep":"Keep","connect":"Connect","setting":"Setting"}
            for i,key in enumerate(self.home_roles()):
                x=15+125*i
                item=shape(row,"",f"[{x},63][{x+105},135]",self.home_focus==key)
                item.set("resource-id","")
                leaf=shape(item,"text",f"[{x+4},106][{x+101},128]",False,labels[key])
                leaf.set("clickable","false");leaf.set("focusable","false")
            if self.problem=="home_focus_ambiguous":
                shape(root,"outside","[100,210][160,250]",True)
            return list(root.iter("node"))
        if self.screen==S:
            for i,role in enumerate(R["SETTINGS_ROWS"]):
                y=20+i*80
                box=f"[18,{y}][{940 if role=='player' else 840},{y+52}]"
                if role=="player" and self.problem=="setting_row_missing":continue
                shape(root,role,box,self.setting_focus==role)
            return list(root.iter("node"))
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
    def run(self):return R["setup"](self.methods(),VOD,self.controls,self.phase.append,78.,clock=lambda:self.now)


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
            self.assertEqual(sum(k[0]==P and k[2]=="DPAD_CENTER" for k in s.keys),1)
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

    def test_read_only_observer_settling_around_one_actual_selection(self):
        for reason in ("engine_settling","engine_post_settling"):
            with self.subTest(reason=reason):
                s=FakeTV(reason);self.assertTrue(s.run())
                self.assertEqual(s.engine_reads,3)
                self.assertEqual([k for k in s.keys if k==(P,"engine","DPAD_CENTER")],[(P,"engine","DPAD_CENTER")])
                self.assertEqual(s.phase,self.credit)
    def test_refusals_never_send_a_key_and_never_replay_bad_wire(self):
        for sample,reason,count in (
            ("engine_no_focus","P05_RENDER_EXO_FOCUSED_ROW_UNWITNESSED",2),
            ("engine_command","P05_RENDER_EXO_READ_COMMAND_FAILED",1),
            ("engine_bad_wire","P05_RENDER_EXO_PACKET_UNWITNESSED",1),
            ("engine_before_already_mpv","P05_RENDER_EXO_OBSERVED_OTHER",1),
            ("engine_probe_owner_changed","P05_RENDER_PROCESS_CHANGED",1),
            ("engine_probe_late","P05_RENDER_EXO_SAMPLE_DEADLINE",1)):
            with self.subTest(sample=sample):
                s=FakeTV(sample)
                with self.assertRaisesRegex(ValueError,"^"+reason+"$"):s.run()
                critical=[k for k in s.keys if k[0] in (P,O)]
                self.assertEqual((s.engine_reads,critical,s.phase,s.output_entries),(count,[],[],0))
    def test_renderer_ambiguous_or_failed_never_claims_texture_or_repeats_key(self):
        for sample,count in (("engine_ignored",0),("owner_changed",0),("wrong_initial_render",0),
                             ("render_no_effect",1),("reopen_changed",1)):
            s=FakeTV(sample)
            with self.assertRaises(Stop):s.run()
            self.assertNotIn(self.credit[-1],s.phase)
            self.assertEqual(sum(k[0]==O and k[2]=="DPAD_CENTER" for k in s.keys),count)


    def test_single_normal_remote_entry_and_stock_two_focus_paths(self):
        for initial,count in (("touch_no_focus",4),("starting_title",5)):
            with self.subTest(initial=initial):
                s=FakeTV(initial);self.assertTrue(s.run())
                self.assertEqual(s.touch_calls,0)
                self.assertEqual(s.entered,1)
                self.assertEqual([x[2] for x in s.keys if x[0]==H],
                    (["DPAD_DOWN"] if initial=="starting_title" else [])+["DPAD_RIGHT"]*count+["DPAD_CENTER"])
                self.assertEqual([x[2] for x in s.keys if x[0]==S and x[2]!="BACK"],
                    ["DPAD_DOWN"]*3+["DPAD_CENTER"])
                self.assertEqual(s.phase,self.credit)
    def test_unowned_or_wrong_neighbor_never_confirms_entry(self):
        for issue,entered,max_keys in (("home_title",0,0),("home_focus_ambiguous",0,0),
                ("home_skip",0,1),("home_pid",0,1),("setting_row_missing",1,5),("setting_skip",1,6)):
            with self.subTest(issue=issue):
                s=FakeTV(issue)
                with self.assertRaises(ValueError):s.run()
                self.assertEqual((s.entered,s.engine_reads,len(s.keys),s.touch_calls),(entered,0,max_keys,0))
                self.assertFalse(s.phase)


if __name__=="__main__":unittest.main(verbosity=2)
