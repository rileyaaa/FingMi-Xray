"""Local ownership, key/slider, and timestamp controls; device facade only."""
from dataclasses import replace
from pathlib import Path
import inspect
import runpy
import sys
from types import SimpleNamespace as N
import unittest
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
SRC=Path(sys.argv.pop(1))
C=runpy.run_path(str(HERE/"offset-case.py"))
# Optional read-only Runner A/B: import only the old controller, keeping
# the same fixtures and test assertions.
REMOTE=Path(sys.argv.pop(1)) if len(sys.argv)>1 and not sys.argv[1].startswith("-") and sys.argv[1].endswith(".py") else HERE/"offset-remote.py"
R=runpy.run_path(str(REMOTE))
WIRE=runpy.run_path(str(HERE/"offset-wire.py"))
V=runpy.run_path(str(SRC/"tv-ci-vod-codec.py"))
PKG=R["PKG"]
def req(value,code):
    if not value:raise ValueError(code)

def shellshape(mode,focus,value=None,*,wrong=False,tabs_case=""):
    root=ET.Element("root")
    def node(parent,id,box,text="",**props):
        return ET.SubElement(parent,"node",{"package":PKG,"resource-id":PKG+":id/"+id,
            "bounds":box,"enabled":"true","focusable":"true","clickable":"true",
            "focused":str(id==focus).lower(),"text":text,**props})
    if mode in ("STRIP","FULL"):
        layout=node(root,"progressLayout","[0,0][1280,720]",focusable="false",clickable="false")
        player=node(layout,"video","[0,0][1280,720]",focusable="true",clickable="false")
        player.set("focused",str(mode=="FULL").lower())
        if mode=="STRIP":
            panel=node(player,"control","[0,450][1250,700]",focusable="false",clickable="false")
            row=node(panel,"action","[0,490][1250,600]",focusable="false",clickable="false")
            for i,role in enumerate(R["RAIL"][:12]):
                node(row,role,f"[{5+100*i},500][{90+100*i},580]")
    if mode=="TRACK":
        node(root,"title","[5,5][250,50]","Select subtitle track")
        for i,peer in enumerate(("content","translate","search","choose","setting")):
            node(root,peer,f"[{260+46*i},5][{295+46*i},70]",**{"content-desc":"Subtitle settings" if peer=="setting" else ""})
        if focus=="foreignHeader":
            node(root,"foreignHeader","[200,5][244,70]")
        rec=node(root,"recycler","[0,82][520,240]")
        node(rec,"row","[5,85][510,125]","Atlas Offset")
    if mode=="SETTINGS":
        node(root,"heading","[810,0][1170,50]","Subtitle settings",focusable="false",clickable="false")
        tabs=node(root,"tabGroup","[810,60][1210,112]")
        tab_ids=R["TABS"] if tabs_case!="single_primary" else R["TABS"][:3]
        if tabs_case=="missing_required":tab_ids=tuple(x for x in tab_ids if x!="tabAdjust")
        for i,role in enumerate(tab_ids):
            width=100 if tabs_case in ("stock_overlap","wrong_geometry","header_reset","tab_unapplied",
                                       "popup_session","popup_switched","misdirected") else 90
            gap=2 if width==100 else 0
            left=810+(100-gap)*i
            if tabs_case=="wrong_geometry" and i==1:left-=14
            node(tabs,role,f"[{left},60][{left+width},112]")
        if tabs_case=="header_reset" and value is None:
            node(root,"reset","[1150,10][1210,55]")
        if tabs_case in ("adjust_header","double_header","foreign_header") and focus in ("subtitleResetAdjust","subtitleResetAdvanced"):
            node(root,focus,"[1150,10][1210,55]")
            if tabs_case=="double_header":node(root,"reset","[1100,10][1140,55]")
        if tabs_case=="duplicate_advanced":node(tabs,"tabAdvanced","[1105,60][1195,112]")
        if value is not None:
            node(root,"subtitleResetOffset","[1150,10][1210,55]")
            panel=node(root,"offset","[810,120][1210,310]")
            main=node(panel,"timeOffset","[810,130][1210,290]")
            node(main,"value","[1050,140][1200,180]",f"{value/1000:+.3f}s")
            node(main,"slider","[815,200][1195,252]",**{"content-desc":"Subtitle offset"})
            if wrong:node(panel,"secondaryOffset","[810,296][1210,315]")
    return list(root.iter("node"))

class Device:
    def __init__(self,fail=""):
        self.fail=fail;self.state="FULL";self.focus="";self.value=0;self.visible=None;self.keys=[]
        self.snapshots=0;self.hidden_reads=0
        self.chart={"STRIP":"a1","TRACK":"a2","SETTINGS":"a3","FULL":"a1"}
        self.owner=N(window="a1",pid="42")
        c=R["OffsetRemote"]
        options={"popup_playing":self.popup_playing} if "popup_playing" in inspect.signature(c).parameters else {}
        self.io=c({"shell":self.shell,"ui":self.ui},self.controls,self.owner,
                    lambda:sample(15000,5002),V,self.wait,lambda _extra=0:None,**options)
    def popup_playing(self):
        if self.state!="SETTINGS":return True
        if self.fail=="popup_switched":
            self.chart["SETTINGS"]="b7"
            return True
        return self.fail!="popup_session"
    def wait(self,check,code,seconds):
        for _ in range(10):
            if (v:=check()):return v
        raise ValueError(code)
    @staticmethod
    def _expect_readonly_scope(command,options):
        import re
        assert options=={"timeout":12,"check":False}
        assert re.fullmatch(r"umask 077; f=/data/local/tmp/fm593-offset-\d{1,24}\.xml; trap 'rm -f -- .*",command)
        assert 'uiautomator dump "$f" >/dev/null && cat -- "$f"' in command
        assert "input " not in command
    def ui(self):
        return shellshape(self.state,self.focus,self.visible,wrong=self.fail=="secondary",tabs_case=self.fail)
    def controls(self,mode,**kw):
        if mode=="OWNED_FULLSCREEN":
            self.hidden_reads+=1
            if self.fail=="hidden_changed" and self.hidden_reads==3 and self.snapshots==0:
                self.state="STRIP";self.focus="text"
            return self.state=="FULL" and self.fail not in ("listed_overlay","foreign_tree")
        if mode=="OFFSET_READ_ONLY":
            req(kw=={"timeout":8},"NONFIXED_HELPER_SCOPE")
            if self.fail=="foreign_tree":
                return WIRE["Snapshot"]((),"OFFSET_PACKET_UNWITNESSED")
            self.snapshots+=1
            if self.fail=="hidden_changed" and self.snapshots==3:
                self.state="STRIP";self.focus="text"
            source=self.ui()
            if self.fail=="ambiguous_visible" and self.state=="STRIP":
                target=next(n for n in source if R["ident"](n)=="action")
                ET.SubElement(target,"node",{"resource-id":PKG+":id/action","package":PKG,
                               "bounds":"[0,490][1250,600]","enabled":"true"})
                source=list(source[0].iter("node")) if len(source)==1 else [
                    n for root in source if R["ident"](root)=="progressLayout" for n in root.iter("node")]
            ids={};rows=[]
            parents={child:n for n in source for child in n}
            for node in source:
                if node.tag!="node":continue
                role=R["ident"](node)
                if role not in WIRE["IDS"]:role="_"
                geom=R["rect"](node)
                if geom is None:continue
                flags=sum((node.get(key)=="true")<<i for i,key in enumerate(("enabled","focusable","clickable","focused")))
                def lab(value,numeric=False):
                    if value in WIRE["TERMS"]:return str(WIRE["TERMS"].index(value))
                    if numeric and value and WIRE["VALUE"].fullmatch(value):return value
                    return "_"
                row=(ids.get(parents.get(node),0),role,*geom,flags,lab(node.get("text"),role=="value"),lab(node.get("content-desc")))
                rows.append(",".join(map(str,row)));ids[node]=len(rows)
            frame="INSTRUMENTATION_STATUS: probe=OFFSET_READ_ONLY;"+";".join(rows)
            return WIRE["parse"](N(returncode=0,stdout=frame+"\nINSTRUMENTATION_STATUS_CODE: 1\n"
                "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"))
        return False
    def shell(self,*a,**k):
        if a==("pidof",PKG):return "42"
        if a==("dumpsys","window"):
            ours=f"  mCurrentFocus=Window{{{self.chart[self.state]} u0 {PKG}/.ui.activity.VideoActivity}}"
            foreign="  mCurrentFocus=Window{b9 u0 org.example.synthetic/.Popup}"
            if self.fail=="foreign_window":return foreign
            return ours+"\n"+foreign if self.fail=="duplicate_window" else ours
        if a[:2]==("sh","-c"):
            self._expect_readonly_scope(a[2],k)
            root=ET.Element("hierarchy")
            self.snapshots+=1
            if self.fail=="idle_dump_missing":
                return N(returncode=1,stdout="")
            if self.fail=="hidden_changed" and self.snapshots==3:
                self.state="STRIP";self.focus="text"
            for n in self.ui():
                if R["ident"](n) in ("progressLayout","title","heading","tabGroup","setting","recycler","subtitleResetOffset","offset"):
                    root.append(n)
            if self.fail=="ambiguous_visible" and self.state=="STRIP":
                root.find(".//node[@resource-id='"+PKG+":id/action']").append(
                    ET.Element("node",{"resource-id":PKG+":id/action","package":PKG,
                                       "bounds":"[0,490][1250,600]","enabled":"true"}))
            if self.fail=="foreign_tree":
                root.append(ET.Element("node",{"package":"org.example.synthetic","bounds":"[80,80][600,300]"}))
            answer=ET.tostring(root,encoding="unicode")
            return N(returncode=0,stdout=answer)
        req(a[:3]==("input","dpad","keyevent"),"FAKE_UNSCOPED")
        key=a[-1].removeprefix("KEYCODE_")
        flag="--longpress" in a
        self.keys.append((self.state,self.focus,key,flag))
        if key=="MENU":
            req(self.state in ("FULL","STRIP") and not flag,"MENU_ON_NON_PLAYER")
            # Branch from the separately compiled exact VideoActivity.onToggle.
            self.state,self.focus=("STRIP","next") if self.state=="FULL" else ("FULL","")
        elif key=="BACK":
            req(self.state=="SETTINGS","WRONG_BACK")
            self.state="FULL";self.focus=""
        elif key=="DPAD_RIGHT" and self.state=="STRIP":
            idx=R["RAIL"].index(self.focus)
            self.focus=R["RAIL"][idx+1]
        elif key in ("DPAD_RIGHT","DPAD_LEFT") and self.state=="SETTINGS":
            if self.focus=="slider":
                req(flag,"NOT_ONE_LONG_PRESS")
                if self.fail!="ignored_long":
                    self.value+=(30100 if key=="DPAD_RIGHT" else -30100)
                self.visible=self.value
            else:
                req(not flag,"WRONG_LONG_PRESS")
                idx=R["TABS"].index(self.focus)
                self.focus=R["TABS"][idx+(1 if key=="DPAD_RIGHT" else -1)]
                if self.fail=="misdirected":self.focus="tabAdvanced"
                if self.fail!="tab_unapplied":
                    self.visible=self.value if self.focus=="tabOffset" else None
                if self.focus=="tabAdjust" and self.fail in ("adjust_header","double_header","foreign_header"):
                    self.focus="subtitleResetAdvanced" if self.fail=="foreign_header" else "subtitleResetAdjust"
                if self.focus=="tabOffset" and self.fail=="offset_header":self.focus="subtitleResetOffset"
        elif key=="DPAD_UP" and self.state=="TRACK" and self.focus=="row":
            self.focus="content"
        elif key in ("DPAD_LEFT","DPAD_RIGHT") and self.state=="TRACK":
            options=("content","translate","search","choose","setting")
            self.focus=options[options.index(self.focus)+(1 if key=="DPAD_RIGHT" else -1)]
        elif key=="DPAD_DOWN" and self.focus=="tabOffset":
            self.focus="slider"
        elif key=="DPAD_DOWN" and self.focus=="subtitleResetOffset":
            self.focus="tabOffset"
        elif key=="DPAD_DOWN" and self.focus=="subtitleResetAdjust":
            self.focus="tabAdjust"
        elif key=="DPAD_DOWN" and self.focus=="reset":
            self.focus="tabAppearance"
        elif key=="DPAD_UP" and self.focus=="tabOffset":
            self.focus="subtitleResetOffset"
        elif key=="DPAD_CENTER":
            if self.state=="STRIP" and self.focus=="text":
                self.state="TRACK";self.focus={
                    "header_focus":"content","row_first":"row","unknown_header":"foreignHeader"}.get(self.fail,"setting")
            elif self.state=="STRIP" and self.focus=="replay":
                self.state="FULL";self.focus=""
            elif self.state=="TRACK" and self.focus=="setting":
                self.state="SETTINGS";self.visible=None;self.focus="reset" if self.fail=="header_reset" else "tabAppearance"
            elif self.state=="SETTINGS" and self.focus=="tabOffset":
                self.visible=self.value
            elif self.state=="SETTINGS" and self.focus=="subtitleResetOffset":
                self.value=0;self.visible=0
            else:raise AssertionError("wrong fake action")
        else:raise AssertionError("unsupported key")
        return N(returncode=0,stdout="")

def sample(p,u,*,tag="Session",owner=(42,10042,0)):
    return N(position=p,updated=u,title="TITLE_MATCH",status="PLAYING",speed=1.,owner=owner,
             active=True,record_tag=tag)

class Band:
    def __init__(self,phase,negative=""):
        self.phase=phase;self.part=0;self.sample_count=0;self.ticks=0;self.clock0=10000
        self.asks=[];self.negative=negative;self.records=[]
        self.parts=C["SLICES"][phase][1]
    def wait(self,fn,label,_seconds):
        self.sample_count=0;self.ticks=0
        s=fn()
        if not s:raise ValueError(label)
        self.part+=1
        return s
    def sample(self):
        a,b,_=self.parts[self.part]
        self.sample_count+=1
        return sample((a+b)//2+(self.sample_count-1)*550,
            self.clock0+50000*self.part+(self.sample_count-1)*550,
            tag="OTHER" if self.negative=="different_owner" and self.sample_count==2 else "Session")
    def tick(self):
        self.ticks+=1
        return self.clock0+50000*self.part+(self.ticks-1)*550+50+(4000 if self.negative=="slow" and self.ticks==2 else 0)
    def view(self,mode,*,timeout):
        self.asks.append(mode)
        flag=self.parts[self.part][2]
        return self.negative!="wrong_pixels" and mode==("CUEOVERLAY" if flag else "CUEEMPTY")

class Test(unittest.TestCase):
    def test_real_offset_control_route_both_signs_and_reset(self):
        d=Device()
        for prev,ops,target in ((0,(),0),(0,("RIGHT_LONG",),30100),(30100,("RESET","LEFT_LONG"),-30100),
                                (-30100,("RESET",),0)):
            d.io.setting(prev,ops,target)
        self.assertEqual(d.state,"FULL")
        self.assertEqual([(area,focus,key) for area,focus,key,long in d.keys if long],
                         [("SETTINGS","slider","DPAD_RIGHT"),("SETTINGS","slider","DPAD_LEFT")])
        self.assertEqual(sum(p=="subtitleResetOffset" and k=="DPAD_CENTER" for _,p,k,_ in d.keys),2)
        self.assertFalse(any(p in ("fingmiXray","replay") and k=="DPAD_CENTER" for _,p,k,_ in d.keys))
    def test_actual_single_primary_layout_is_operable(self):
        d=Device("single_primary")
        for prev,ops,target in ((0,(),0),(0,("RIGHT_LONG",),30100),
                                (30100,("RESET","LEFT_LONG"),-30100),(-30100,("RESET",),0)):
            d.io.setting(prev,ops,target)
        self.assertEqual(d.value,0)
        self.assertEqual(d.state,"FULL")
        self.assertFalse(any(f=="tabAdvanced" and k=="DPAD_CENTER" for _,f,k,_ in d.keys))
    def test_malformed_mandatory_or_optional_tab_never_authorizes_settings_key(self):
        for reason in ("missing_required","duplicate_advanced"):
            with self.subTest(reason=reason):
                d=Device(reason)
                label="PRIMARY_TABS" if reason=="missing_required" else "OPTIONAL_TAB"
                with self.assertRaisesRegex(ValueError,"^OFFSET_SETTINGS_ENTER_"+label+"_NOT_WITNESSED$"):
                    d.io.setting(0,(),0)
                self.assertFalse(any(phase=="SETTINGS" for phase,*_ in d.keys))
    def test_unavailable_settings_projection_is_not_a_shape_or_product_result(self):
        d=Device()
        read=d.io.view
        def project(mode,timeout):
            if d.state=="SETTINGS" and mode=="OFFSET_READ_ONLY":
                return WIRE["Snapshot"]((),"OFFSET_PACKET_UNWITNESSED")
            return read(mode,timeout)
        d.io.view=project
        with self.assertRaisesRegex(ValueError,"^OFFSET_SETTINGS_ENTER_PROJECTION_NOT_WITNESSED$"):
            d.io.setting(0,(),0)
        self.assertFalse(any(phase=="SETTINGS" for phase,*_ in d.keys))
    def test_settings_owner_lost_is_distinct_from_projection(self):
        d=Device()
        read=d.io.window
        d.io.window=lambda:None if d.state=="SETTINGS" else read()
        with self.assertRaisesRegex(ValueError,"^OFFSET_SETTINGS_ENTER_OWNER_NOT_WITNESSED$"):
            d.io.setting(0,(),0)
        self.assertFalse(any(phase=="SETTINGS" for phase,*_ in d.keys))
    def test_new_fixed_reasons_preserve_receipt_runner_grammar(self):
        import re
        for phase in ("ENTER","NAVIGATE","OPEN","RESET","ADJUST"):
            for reason in ("PROJECTION","STRUCTURE_OR_FOCUS","OWNER","UNSTABLE","EXPECTED_READBACK","TAB_GEOMETRY","INPUT_FOCUS",
                "TITLE_OR_TABS","PRIMARY_TABS","OPTIONAL_TAB","NONOFFSET_HEADER","OFFSET_EXTRA_CONTROL","OFFSET_CONTROL","OFFSET_VALUE","OFFSET_HEADER","FOCUS_ROLE"):
                self.assertIsNotNone(re.fullmatch(r"OFFSET_[A-Z_]{3,59}",
                    f"OFFSET_SETTINGS_{phase}_{reason}_NOT_WITNESSED"))
    def test_stock_overlapping_tabs_adjacent_keys_and_no_tab_center(self):
        d=Device("stock_overlap")
        for prev,ops,target in ((0,(),0),(0,("RIGHT_LONG",),30100),(30100,("RESET","LEFT_LONG"),-30100),
                                (-30100,("RESET",),0)):
            d.io.setting(prev,ops,target)
        actions=[(f,k) for area,f,k,long in d.keys if area=="SETTINGS" and not long]
        self.assertEqual(actions.count(("tabAppearance","DPAD_RIGHT")),4)
        self.assertEqual(actions.count(("tabAdjust","DPAD_RIGHT")),4)
        self.assertFalse(any(f in R["TABS"] and k=="DPAD_CENTER" for f,k in actions))
        self.assertEqual(d.state,"FULL")

    def test_appearance_reset_uses_ordinary_down_not_activation(self):
        d=Device("header_reset")
        d.io.setting(0,(),0)
        setup=[(f,k) for area,f,k,_ in d.keys if area=="SETTINGS"]
        self.assertEqual(setup,[("reset","DPAD_DOWN"),("tabAppearance","DPAD_RIGHT"),
                                ("tabAdjust","DPAD_RIGHT"),("tabOffset","BACK")])

    def test_stock_header_handoff_goes_down_to_its_own_tab_never_center(self):
        for variant,role in (("adjust_header","subtitleResetAdjust"),("offset_header","subtitleResetOffset")):
            d=Device(variant)
            d.io.setting(0,(),0)
            setup=[(f,k) for area,f,k,_ in d.keys if area=="SETTINGS"]
            self.assertEqual([key for focus,key in setup if focus==role],["DPAD_DOWN"])
            self.assertEqual(d.state,"FULL")
            self.assertFalse(any(k=="DPAD_CENTER" for _,k in setup))

    def test_wrong_or_multiply_visible_header_is_not_followed(self):
        for variant,reason in (("double_header","NONOFFSET_HEADER"),("foreign_header","EXPECTED_READBACK")):
            d=Device(variant)
            with self.assertRaisesRegex(ValueError,"^OFFSET_SETTINGS_NAVIGATE_"+reason+"_NOT_WITNESSED$"):
                d.io.setting(0,(),0)
            self.assertEqual([k for area,_,k,_ in d.keys if area=="SETTINGS"],["DPAD_RIGHT"])

    def test_untrusted_tab_geometry_or_popup_owner_never_delivers_key(self):
        for reason in ("wrong_geometry","popup_session","popup_switched"):
            with self.subTest(reason=reason):
                d=Device(reason)
                expected="OFFSET_SETTINGS_ENTER_TAB_GEOMETRY_NOT_WITNESSED" if reason=="wrong_geometry" else "OFFSET_POPUP_SESSION_CHANGED"
                with self.assertRaisesRegex(ValueError,"^"+expected+"$"):d.io.setting(0,(),0)
                self.assertFalse(any(area=="SETTINGS" for area,*_ in d.keys))

    def test_unconfirmed_tab_switch_has_no_speculative_activation(self):
        for reason in ("tab_unapplied","misdirected"):
            with self.subTest(reason=reason):
                d=Device(reason)
                expected="OFFSET_SETTINGS_OPEN_EXPECTED_READBACK_NOT_WITNESSED" if reason=="tab_unapplied" else "OFFSET_SETTINGS_NAVIGATE_EXPECTED_READBACK_NOT_WITNESSED"
                with self.assertRaisesRegex(ValueError,"^"+expected+"$"):d.io.setting(0,(),0)
                self.assertEqual([k for area,_,k,_ in d.keys if area=="SETTINGS"],
                                 ["DPAD_RIGHT","DPAD_RIGHT"] if reason=="tab_unapplied" else ["DPAD_RIGHT"])

    def test_track_pinned_header_neighbours_never_activate_wrong_action(self):
        for initial in ("header_focus","row_first"):
            d=Device(initial)
            d.io.setting(0,(),0)
            track=[(focus,key) for phase,focus,key,_ in d.keys if phase=="TRACK"]
            expected=[("content","DPAD_RIGHT"),("translate","DPAD_RIGHT"),("search","DPAD_RIGHT"),
                      ("choose","DPAD_RIGHT"),("setting","DPAD_CENTER")]
            if initial=="row_first":expected.insert(0,("row","DPAD_UP"))
            self.assertEqual(track,expected)

    def test_unknown_track_focus_gives_specific_reason_and_no_track_key(self):
        d=Device("unknown_header")
        with self.assertRaisesRegex(ValueError,"^OFFSET_TRACK_STRUCTURE_OR_FOCUS_NOT_WITNESSED$"):
            d.io.setting(0,(),0)
        self.assertFalse(any(phase=="TRACK" for phase,*_ in d.keys))

    def test_bad_or_duplicate_snapshot_never_authorizes_a_key(self):
        for raw,code in (("ignored",0),("<!DOCTYPE hierarchy><hierarchy></hierarchy>",0),
                         ("<hierarchy></hierarchy>",1),("<hierarchy></other></hierarchy>",0),
                         ("<hierarchy></hierarchy>"+"x"*180_000,0)):
            self.assertEqual(R["snapshot"](lambda *_a:WIRE["parse"](N(returncode=code,stdout=raw))),())
    def test_visible_stable_strip_never_sends_menu(self):
        d=Device();d.state="STRIP";d.focus="replay"
        d.io.replay()
        self.assertEqual(d.keys,[("STRIP","replay","DPAD_CENTER",False)])
        self.assertGreaterEqual(d.hidden_reads,2)
    def test_clean_hidden_strip_has_one_menu_after_two_witnesses(self):
        d=Device()
        d.io.replay()
        self.assertEqual(sum(k=="MENU" for _,_,k,_ in d.keys),1)
        self.assertGreaterEqual(d.hidden_reads,2)
    def test_foreign_or_ambiguous_player_never_sends_menu(self):
        for failure in ("ambiguous_visible","foreign_tree","foreign_window","duplicate_window","listed_overlay"):
            with self.subTest(failure=failure):
                d=Device(failure)
                if failure=="ambiguous_visible":d.state="STRIP";d.focus="text"
                wanted={"ambiguous_visible":"PLAYER_STRUCTURE","foreign_tree":"PLAYER_PROJECTION",
                        "foreign_window":"PLAYER_WINDOW_OWNER","duplicate_window":"PLAYER_WINDOW_OWNER",
                        "listed_overlay":"HIDDEN_OWNER"}[failure]
                with self.assertRaisesRegex(ValueError,"OFFSET_TEXT_RAIL_"+wanted+"_NOT_WITNESSED"):
                    d.io.strip("text")
                self.assertEqual(d.keys,[])
    def test_clean_player_that_changes_before_menu_rejects_the_key(self):
        d=Device("hidden_changed")
        with self.assertRaisesRegex(ValueError,"HIDDEN_SURFACE_CHANGED"):
            d.io.strip("text")
        self.assertEqual(d.keys,[])
    def test_replay_is_one_normal_activation(self):
        d=Device()
        d.io.replay()
        self.assertEqual([k for _,role,k,_ in d.keys if role=="replay"],["DPAD_CENTER"])
    def test_ignored_long_key_or_visible_secondary_never_gets_repeated(self):
        for reason in ("ignored_long","secondary"):
            d=Device(reason)
            stage=("ADJUST_EXPECTED_READBACK" if reason=="ignored_long" else "NAVIGATE_OFFSET_EXTRA_CONTROL")
            with self.assertRaisesRegex(ValueError,"^OFFSET_SETTINGS_"+stage+"_NOT_WITNESSED$"):
                d.io.setting(0,("RIGHT_LONG",),30100)
            self.assertEqual(sum(a[3] for a in d.keys),int(reason=="ignored_long"))
    def test_duplicate_and_foreign_controls(self):
        for faulty in (True,False):
            nodes=shellshape("SETTINGS","slider",30100,wrong=faulty)
            if not faulty:
                target=next(n for n in nodes if R["ident"](n)=="subtitleResetOffset")
                target.set("package","org.example.synthetic")
            self.assertIsNone(R["read"](nodes,"a3","SETTINGS"))
    def test_protocol_ownership_and_scope(self):
        self.assertTrue(C["allowable"](C["Scope"]("arm64-v8a",30,"P08_OFFSET","1",True,True)))
        for changes in ({"sdk":28},{"attempt":"2"},{"abi":"armeabi-v7a"},{"case":"P08_SRT"},{"exact_stock":1}):
            self.assertFalse(C["allowable"](replace(C["Scope"]("arm64-v8a",30,"P08_OFFSET","1",True,True),**changes)))
    def test_all_temporal_phases_and_kept_clock_required(self):
        for index,phase in enumerate(C["SLICES"]):
            op=Band(phase)
            C["observe"](op,V,phase,42,sample(100,1000),op.records.append)
            self.assertEqual(op.asks,["CUEEMPTY","CUEOVERLAY","CUEEMPTY"])
            self.assertEqual(op.records,[C["STAGES"][index]])
    def test_broken_idle_dump_no_longer_prevents_known_owned_rail(self):
        d=Device("idle_dump_missing")
        d.io.setting(0,(),0)
        self.assertEqual(sum(k[2]=="MENU" for k in d.keys),1)
        self.assertEqual(d.value,0)
    def test_known_hidden_state_does_not_depend_on_any_independent_projection(self):
        d=Device()
        normal=d.controls
        def with_no_projection(mode,**kw):
            if mode=="OFFSET_READ_ONLY" and d.state=="FULL":
                raise AssertionError("hidden state must rely on directly witnessed fullscreen")
            return normal(mode,**kw)
        d.io.controls=with_no_projection
        d.io.setting(0,(),0)
        self.assertEqual(sum(k[2]=="MENU" for k in d.keys),1)
        self.assertGreaterEqual(d.hidden_reads,3)
    def test_surface_fault_is_classified_without_claiming_it_reached_settings(self):
        d=Device("foreign_tree")
        with self.assertRaisesRegex(ValueError,"OFFSET_TEXT_RAIL_PLAYER_PROJECTION_NOT_WITNESSED"):
            d.io.strip("text")
        self.assertFalse(d.keys)
    def test_instrumentation_projection_rejects_malformed_or_arbitrary_fields(self):
        good="0,progressLayout,0,0,1280,720,1,_,_;1,video,0,0,1280,720,11,_,_"
        def packet(wire):
            return N(returncode=0,stdout="INSTRUMENTATION_STATUS: probe=OFFSET_READ_ONLY;"+wire+
                "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
        self.assertTrue(WIRE["parse"](packet(good)))
        for bad in (good.replace("video","foreign"),good.replace("11,_,_","11,https://example.invalid,_"),
                    good.replace("1,video","2,video"),good.replace("720,11","5000,11"),
                    good.replace("11,_,_","31,_,_"),good+";"+"9,x"*6000):
            self.assertFalse(WIRE["parse"](packet(bad)))
    def test_mismatched_visual_or_old_playback_is_no_credit(self):
        for reason in ("wrong_pixels","different_owner","slow"):
            ops=Band("DELAY",reason)
            with self.assertRaisesRegex(ValueError,"EDGE_UNWITNESSED"):
                C["observe"](ops,V,"DELAY",42,sample(100,1000),ops.records.append)
            self.assertEqual(ops.records,[])
    def test_unowned_step_old_clock_and_out_of_phase_rejected(self):
        before=sample(75000,10000);after=sample(75500,10500)
        band=(73000,81500)
        self.assertTrue(C["in_sample"](before,after,10100,10600,*band,42,V))
        for a,b,x,y in ((before,after,9000,11000),(before,after,10100,14000),
                        (before,sample(75500,10500,owner=(43,10042,0)),10100,10600),
                        (sample(72000,10000),after,10100,10600),(before,after,10100,10450)):
            self.assertFalse(C["in_sample"](a,b,x,y,*band,42,V))
    def test_all_phases_use_one_attested_movie_then_back_and_release(self):
        # Exercise the actual composition point; network, UI and guest clock are mocked here.
        from contextlib import contextmanager
        from unittest.mock import patch
        G=C["run"].__globals__
        stamps=[]; events=[]; state=N(mode="START",seq=0,old=7000)
        owner=N(pid="42",window="aa",verify=lambda *_:None)
        @contextmanager
        def catalog(_,mp4,mkv):
            self.assertEqual(mkv,(HERE/"data/timed.mkv").read_bytes())
            self.assertEqual(mp4,b"PINNED-TEST-INTRO");events.append("start")
            try:yield "http://127.0.0.1:38101",N(untouched_media_gate=lambda p:8,
                full_file_after=lambda path,gate:(path,gate)==("/atlas-ep02.mkv",8))
            finally:events.append("reverse_removed")
        def next_sample():
            state.old+=1
            return sample(7500 if state.mode!="REPLAY" else 950,15000+state.old)
        def shell(*args,**kw):
            if args[0]=="getprop":return "30" if args[1]=="ro.build.version.sdk" else "1"
            if args[0]=="pidof":return "42"
            self.assertEqual(args[:2],("dumpsys","media_session"))
            return "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n"
        def key(k):
            events.append(k)
        class Ui:
            def __init__(self,*_,popup_playing):
                self.popup_playing=popup_playing
            def setting(self,old,commands,new):
                events.append((old,commands,new));state.mode="SET"
            def replay(self):state.mode="REPLAY";events.append("replay")
        def wait(fn,label,seconds):
            v=fn()
            req(v,label)
            return v
        def replay_phase(io,codec,phase,pid,prior,report):
            inner=Band(phase)
            inner.clock0=prior.updated+1000
            result=C["observe"](inner,V,phase,pid,prior,report)
            self.assertGreater(result.position,1000)
        fake_runpy=N(run_path=lambda _:{ "OffsetRemote":Ui})
        def fake_fixture(p,pin):
            return (HERE/"data/timed.mkv").read_bytes() if pin==C["MOVIE"] else b"PINNED-TEST-INTRO"
        def prime_detail(tv_arg,detail,inspect,detail_key,report):
            self.assertIs(tv_arg,tv)
            self.assertIs(detail_key,key)
            self.assertEqual(detail.order,vod["EPISODES"])
            self.assertEqual(inspect(),detail)
        vod={"catalog_server":catalog,"EPISODES":("one","two","three"),"SHOW":"Atlas Series 593",
             "MEDIA":("/atlas-ep01.mp4","/atlas-ep02.mkv","/atlas-ep03.mp4"),
             "show_catalog":lambda *_:owner,
             "direct_detail":lambda *_:(lambda:N(order=vod["EPISODES"]),key),
             "prime_detail":prime_detail,"choose_dpad":lambda *_:None,
             "observed_episode":lambda *_:next_sample(),"current_window":lambda *_:"home"}
        tv={"shell":shell,"wait":wait,"adb":lambda *_a,**_k:""}
        proof={"parse":lambda *_:N(status="SESSION_MISSING")}
        scope=C["Scope"]("arm64-v8a",30,"P08_OFFSET","1",True,True)
        with patch.dict(G,runpy=fake_runpy,fixture=fake_fixture,observe=replay_phase,
                        socket=N(if_nameindex=lambda:[(1,"lo")]),time=N(monotonic=lambda:100.)):
            self.assertTrue(C["run"](tv,vod,proof,V,lambda *_a,**_k:True,
                                     scope,"pinned.mp4",stamps.append,deadline=800.))
        self.assertEqual(stamps,list(C["STAGES"]))
        self.assertEqual(events.count("replay"),4)
        self.assertEqual(events[-3:],["BACK","BACK","reverse_removed"])

if __name__=="__main__":unittest.main(verbosity=2)
