"""Ordinary visible TV guide overlap readback, using actual fixture and
snapshot parser with an owned synthetic fake Android transport. No emulator,
screenshots, new test helper or private data."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import socket
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"tv-ci-live-guide.py"))
PKG=S["PKG"]
ORIGIN="http://127.0.0.1:3313"
SAMPLE=b"0000ftyp-synthetic-fixture"
EPOCH=1797582000
FIXTURE=S["fixture"](ORIGIN,EPOCH,(SAMPLE,SAMPLE),tuple(S["synthetic_logo"](i) for i in range(2)),
                     zone_offset_minutes=480,overlap=True)
EXPECTED=FIXTURE.overlap_intervals

def layout(kind="normal"):
    tree=ET.Element("hierarchy")
    def n(parent,resource,box,**fields):
        return ET.SubElement(parent,"node",{"package":PKG,"resource-id":PKG+":id/"+resource,
            "bounds":box,**fields})
    pane=n(tree,"epgData","[0,0][600,400]",selected="false")
    for i,(title,interval) in enumerate(zip(S["PROGRAMS"][0],EXPECTED)):
        selected=("true" if i==0 else "false")
        if kind=="both": selected="true"
        if kind=="none": selected="false"
        if kind=="second": selected="true" if i==1 else "false"
        if kind=="false_label": selected="false"
        if kind=="same_title" and i==1: title=S["PROGRAMS"][0][0]
        if kind=="wrong_time" and i==1: interval=EXPECTED[0]
        a=20+120*i
        row=n(pane,"row",f"[0,{a}][590,{a+100}]",enabled="true",focusable="true",clickable="true",selected=selected)
        if kind=="offscreen" and i==1:row.set("bounds",f"[0,{a}][790,{a+100}]")
        label=n(row,"title",f"[10,{a+5}][400,{a+45}]",text=title,selected="true" if kind=="false_label" else "false")
        n(row,"time",f"[10,{a+50}][300,{a+90}]",text=interval)
        if kind=="foreign" and i==1:row.set("package","other.app")
    if kind=="duplicate_pane":n(tree,"epgData","[0,0][600,400]",selected="false")
    if kind=="malformed":return "<hierarchy><bad"
    return ET.tostring(tree,encoding="unicode")

class Tests(unittest.TestCase):
    def test_real_xmltv_has_both_current_and_uses_same_known_labels(self):
        xml=ET.fromstring(FIXTURE.bodies[S["GUIDE"]])
        rows=[r for r in xml.findall("programme") if r.attrib["channel"]==S["IDS"][0]]
        self.assertEqual([r.find("title").text for r in rows],list(S["PROGRAMS"][0]))
        from datetime import datetime
        ranges=[(datetime.strptime(r.attrib["start"],"%Y%m%d%H%M%S %z").timestamp(),
                 datetime.strptime(r.attrib["stop"],"%Y%m%d%H%M%S %z").timestamp()) for r in rows]
        self.assertTrue(ranges[0][0]<ranges[1][0]<EPOCH<ranges[0][1]<=ranges[1][1])
        self.assertEqual(len(EXPECTED),2)
    def test_ordinary_selected_attribute_is_not_focus_or_child_decoration(self):
        self.assertIsNotNone(S["overlap_snapshot"](layout(),EXPECTED))
        for kind in ("both","none","second","same_title","offscreen","foreign","false_label",
                     "wrong_time","duplicate_pane","malformed"):
            with self.subTest(kind=kind):
                self.assertIsNone(S["overlap_snapshot"](layout(kind),EXPECTED))
    def journey(self,kind="normal"):
        events=[]; notes=[]; stage=["home"]; n=[0]; xml_path=[None]; current=["A"]
        def req(x,reason):
            if not x:raise ValueError(reason)
        def wait(fn,reason,timeout):
            value=fn();req(value,reason);return value
        @contextmanager
        def fixture(*_,**kw):
            req(kw["overlap"] is True,"EXPECTED_NEW_GUIDE")
            try:
                yield ORIGIN,SimpleNamespace(guide_overlap_intervals=EXPECTED),lambda _:True
            finally:
                events.append("REVERSE_REMOVED")
        def shell(*args,**kwargs):
            if args[:2]==("date","+%s"):return str(EPOCH)
            if args[:2]==("date","+%z"):return "+0800"
            if args==("pidof",PKG):return "99"
            if args[:2]==("uiautomator","dump"):
                req(stage[0]=="guide" and xml_path[0] is None,"WRONG_DUMP_OWNER")
                xml_path[0]=args[2];n[0]+=1;events.append("DUMP")
                if kind=="changed_owner" and n[0]==2:current[0]="B"
                return SimpleNamespace(returncode=0,stdout="")
            if args[0]=="cat":
                req(args[1]==xml_path[0],"WRONG_XML")
                shape=kind if kind in ("both","none","second","same_title","wrong_time","foreign","malformed") else "normal"
                if kind=="changed_selection" and n[0]==2:shape="second"
                return SimpleNamespace(returncode=0,stdout=layout(shape))
            if args[:2]==("rm","-f"):
                req(args[2]==xml_path[0],"WRONG_XML_REMOVAL")
                events.append("REMOVE_XML");xml_path[0]=None
                return SimpleNamespace(returncode=1 if kind=="cleanup" else 0,stdout="")
            raise AssertionError(args)
        def key(tv,value,reason):
            events.append(value)
            stage[0]={("player","DPAD_CENTER"):"list",("list","DPAD_RIGHT"):"guide",
                      ("guide","BACK"):"player",("player","BACK"):"home"}[(stage[0],value)]
        def ctl(mode,timeout):
            events.append(mode)
            return stage[0]=={"LG_PLAYER":"player","LNAV":"player","LG_LIST":"list","LG_ROWS":"guide"}[mode]
        def play(origin,server):stage[0]="player"
        tv=dict(require=req,wait=wait,shell=shell,select_playlist=play,d07_initial=lambda *_:None,
                d07_session=lambda:("0",3,1000),media_state=lambda:(0 if stage[0]=="home" else 3,0))
        guide={**S,"loopback_guide":fixture,"live_owner":lambda tv:(99,current[0])}
        vod={"dpad_key":key,"current_window":lambda tv,target:"A" if stage[0]=="home" else None}
        with patch.object(socket,"if_nameindex",return_value=[(1,"lo")]):
            try:result=S["run_test"](tv,vod,guide,SAMPLE,ctl,notes.append,abi="arm64-v8a",
                                      deadline=time.monotonic()+200,overlap=True)
            except ValueError as e:result=str(e)
        self.assertIsNone(xml_path[0])
        return result,events,notes
    def test_only_explicit_idle_without_xml_can_recapture(self):
        for kind in ("once","twice","owner","unknown","permission","cleanup","invalid"):
            with self.subTest(kind=kind):
                paths=[]; removed=[]
                def req(ok,why):
                    if not ok:raise ValueError(why)
                def shell(*args,**kwargs):
                    if args[0]=="uiautomator":
                        paths.append(args[2])
                        return SimpleNamespace(returncode=0,stdout="unknown" if kind=="unknown" else "ERROR: could not get idle state.")
                    if args[0]=="cat":
                        self.assertEqual(args[1],paths[-1])
                        if kind=="invalid":return SimpleNamespace(returncode=0,stdout="<bad")
                        if len(paths)==2 and kind!="twice":return SimpleNamespace(returncode=0,stdout=layout())
                        reason="Permission denied" if kind=="permission" else "No such file or directory"
                        return SimpleNamespace(returncode=1,stdout="cat: "+paths[-1]+": "+reason)
                    self.assertEqual(args,("rm","-f",paths[-1]))
                    removed.append(args[2])
                    return SimpleNamespace(returncode=int(kind=="cleanup"))
                def read():
                    return S["read_overlap_ui"](dict(shell=shell,require=req),time.monotonic()+55,lambda:kind!="owner")
                if kind=="once":self.assertIsNotNone(S["overlap_snapshot"](read(),EXPECTED))
                elif kind=="invalid":self.assertIsNone(S["overlap_snapshot"](read(),EXPECTED))
                else:
                    with self.assertRaises(ValueError):read()
                self.assertEqual(paths,removed)
                self.assertEqual(len(set(paths)),2 if kind in ("once","twice") else 1)

    def test_actual_normal_run_accepts_only_two_exact_selected_reads_and_real_exit_path(self):
        outcome,events,notes=self.journey()
        self.assertIs(outcome,True)
        self.assertEqual(events,["LG_PLAYER","LNAV","DPAD_CENTER","LG_LIST","DPAD_RIGHT","LG_ROWS",
                 "DUMP","REMOVE_XML","DUMP","REMOVE_XML","BACK","LG_PLAYER","BACK","REVERSE_REMOVED"])
        self.assertEqual(notes,["COMPLETE_XML_AND_EXACT_OVERLAPPING_ROWS_ONE_SELECTED",
                                "MATCHING_LOGO_BODY_NOT_PIXEL_PROOF","NORMAL_GUIDE_BACK_RETAINS_STATION",
                                "CLEAN_EXIT_NO_PLAYBACK"])
    def test_unqualified_overlap_never_reports_original_or_new_completion(self):
        for kind in ("both","none","second","wrong_time","foreign","malformed",
                      "changed_owner","changed_selection","cleanup"):
            with self.subTest(kind=kind):
                result,events,notes=self.journey(kind)
                self.assertIsNot(result,True)
                self.assertNotIn("CLEAN_EXIT_NO_PLAYBACK",notes)
                self.assertNotIn("COMPLETE_XML_AND_EXACT_CURRENT_PLUS_NEXT_ROWS",notes)
                self.assertNotIn("COMPLETE_XML_AND_EXACT_OVERLAPPING_ROWS_ONE_SELECTED",notes)
                self.assertEqual(events[-1],"REVERSE_REMOVED")

if __name__=="__main__":
    unittest.main(verbosity=2)
