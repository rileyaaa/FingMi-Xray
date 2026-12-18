import importlib.util
import json
from pathlib import Path
import runpy
import sys
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

d=Path(__file__).resolve().parent
vod=runpy.run_path(d/"tv-ci-vod.py")
spec=importlib.util.spec_from_file_location("keep_pair",d/"tv-ci-keep-site.py")
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)
SHOW=vod["SHOW"]
MP4=b"\0\0\0\0ftyp\0test"
MKV=b"\x1a\x45\xdf\xa3test-mkv"
PKG=vod["PKG"]


def tree(keys,*,mode="keep",focus=None):
    root=ET.Element("hierarchy")
    def add(owner,resource=None,xy="[8,8][392,389]",**flags):
        attrs={"package":PKG,"bounds":xy,"enabled":"true","visible-to-user":"true"}
        attrs.update(flags)
        if resource:attrs["resource-id"]=PKG+":id/"+resource
        return ET.SubElement(owner,"node",attrs)
    grid=add(root,"recycler","[0,0][400,400]")
    for i,key in enumerate(keys):
        start=i*85+15
        row=add(grid,xy=f"[17,{start}][376,{start+72}]",clickable="true",focusable="true",
                focused=("true" if key==focus else "false"))
        if mode=="keep":
            add(row,"name",f"[25,{start+5}][355,{start+36}]",text=SHOW)
        add(row,"site" if mode=="keep" else "text",f"[25,{start+38}][355,{start+60}]",text=m.SITES[key][1])
    return root


def fake_reverse(*,bad=False,failed_add=False):
    owned={}
    calls=[]
    class Stop(Exception):pass
    def require(proof,tag):
        if not proof:raise Stop(tag)
    def adb(*args,**kw):
        require(args[0]=="reverse","wrong adb command")
        calls.append(args)
        if args[1]=="--list":
            return "\n".join(f"device {k} {v}" for k,v in owned.items())
        if args[1]=="--no-rebind":
            mine,dest=args[2:]
            owned[mine]="tcp:1" if bad else dest
            if failed_add:raise Stop("add timed out")
            return ""
        if args[1]=="--remove":
            del owned[args[2]]
            return ""
        raise Stop("wrong command")
    return {"adb":adb,"require":require},calls,owned,Stop


class PairProof(unittest.TestCase):
    def test_public_fixture_exact_identity_and_separate_bodies(self):
        tv,reverse,left,_=fake_reverse()
        with m.server(vod,tv,MP4,MKV) as (url,j):
            config=json.load(urlopen(url+m.CONFIG,timeout=2))
            self.assertEqual([x["key"] for x in config["sites"]],["atlas-north","atlas-south"])
            deadline=time.monotonic()+1
            while not j.config_received() and time.monotonic()<deadline:
                time.sleep(.005)
            self.assertTrue(j.config_received())
            for index,which in enumerate(("north","south")):
                r=config["sites"][index]
                self.assertEqual(r["api"],url+"/"+which+vod["API"])
                gate=j.mark()
                result=json.load(urlopen(r["api"]+"?ac=detail&ids=atlas-series",timeout=2))["list"][0]
                self.assertEqual((result["vod_id"],result["vod_name"]),("atlas-series",SHOW))
                deadline=time.monotonic()+1
                while not j.exact_after(which,"detail",gate) and time.monotonic()<deadline:
                    time.sleep(.005)
                self.assertTrue(j.exact_after(which,"detail",gate))
                self.assertIn(url+"/"+which+"/",result["vod_play_url"])
                self.assertNotIn(url+"/"+({"south","north"}-{which}).pop()+"/",result["vod_play_url"])
            for uri in ("/atlas-api.json","/other/atlas-api.json","/north/atlas-source.json",
                        "/north/atlas-api.json?ac=detail&ids=misidentified","/north//atlas-api.json"):
                with self.assertRaises(HTTPError) as caught:urlopen(url+uri,timeout=2)
                self.assertEqual(caught.exception.code,404)
        self.assertEqual(reverse[0],("reverse","--list"))
        creation=reverse[1]
        self.assertEqual(creation,("reverse","--no-rebind",creation[2],creation[2]))
        self.assertEqual(reverse[-2],("reverse","--remove",creation[2]))
        self.assertEqual(left,{})

    def test_head_and_old_request_never_credit(self):
        tv,_,_,_=fake_reverse()
        with m.server(vod,tv,MP4,MKV) as (url,j):
            full=url+"/north"+vod["API"]+"?ac=detail&ids=atlas-series"
            with urlopen(full,timeout=2) as stream:stream.read()
            gate=j.mark()
            with urlopen(Request(full,method="HEAD"),timeout=2) as stream:stream.read()
            self.assertFalse(j.exact_after("north","detail",gate))
            old=gate[0]-0.01
            j.start_catalog("north:detail",old)
            j.complete("north:detail",old)
            self.assertFalse(j.exact_after("north","detail",gate))

    def test_early_add_failure_cleanup_only_exact_owned_destination(self):
        tv,calls,owned,Stop=fake_reverse(failed_add=True)
        with self.assertRaisesRegex(Stop,"add timed out"):
            with m.server(vod,tv,MP4,MKV):self.fail("uncertain bridge may not serve")
        self.assertEqual(owned,{})
        self.assertEqual(len([c for c in calls if c[1]=="--remove"]),1)
        tv,calls,owned,Stop=fake_reverse(bad=True)
        with self.assertRaisesRegex(Stop,"PORT_OWNER_CHANGED"):
            with m.server(vod,tv,MP4,MKV):self.fail("foreign bridge may not serve")
        self.assertEqual(list(owned.values()),["tcp:1"])
        self.assertFalse(any(c[1]=="--remove" for c in calls))

    def test_competing_start_invalidates_even_if_no_body(self):
        now=[12.]
        j=m.SiteJournal(vod,lambda:now[0])
        old=j.mark()
        now[0]=13.
        j.start_catalog("north:detail",13.)
        j.complete("north:detail",13.)
        self.assertTrue(j.exact_after("north","detail",old))
        j.start_catalog("south:detail",14.)
        self.assertFalse(j.exact_after("north","detail",old))
        self.assertFalse(j.exact_after("south","detail",old))

    def test_swapped_site_is_not_rescued_by_same_title(self):
        args=tree(["north"])
        self.assertIsNone(m.rows(vod,list(args.iter("node")),{"south"},mode="keep"))
        self.assertIsNotNone(m.rows(vod,list(args.iter("node")),{"north"},mode="keep"))

    def test_rows_both_visible_same_title_and_one_exact_focused_site(self):
        args=tree(["north","south"],focus="south")
        result=m.rows(vod,list(args.iter("node")),{"south","north"},mode="keep")
        self.assertIsNotNone(result)
        self.assertEqual(result.focus,"south")
        self.assertIsNone(m.rows(vod,list(args.iter("node")),{"south"},mode="keep"))

    def test_same_owner_or_repeated_site_fails(self):
        args=tree(["north","north"])
        self.assertIsNone(m.rows(vod,list(args.iter("node")),{"north","south"},mode="keep"))
        args=tree(["north","south"])
        root=args.find("node")
        first,second=list(root)
        first.append(second.find("node[@resource-id='"+PKG+":id/site']"))
        root.remove(second)
        self.assertIsNone(m.rows(vod,list(args.iter("node")),{"north","south"},mode="keep"))

    def test_stale_focus_or_geometry_does_not_validate_dpad(self):
        before=tree(["north","south"],mode="sites",focus="north")
        after=tree(["north","south"],mode="sites",focus="south")
        get=lambda tree:m.rows(vod,list(tree.iter("node")),{"north","south"},mode="sites")
        self.assertTrue(m.next_move(get(before),get(after),"south"))
        self.assertFalse(m.next_move(get(before),get(before),"south"))
        self.assertFalse(m.next_move(get(after),get(after),"south"))
        after.find(".//node[@text='Atlas South TV']").set("bounds","[30,143][354,160]")
        self.assertFalse(m.next_move(get(before),get(after),"south"))

    def test_delete_overlay_other_owners_and_hidden_cards_fail(self):
        args=tree(["north","south"],focus="south")
        grid=args.find("node")
        row=list(grid)[1]
        ET.SubElement(row,"node",{"package":PKG,"resource-id":PKG+":id/delete",
                                 "bounds":"[29,112][53,129]","visible-to-user":"true"})
        self.assertIsNone(m.rows(vod,list(args.iter("node")),{"north","south"},mode="keep"))
        for changed in ("package","visible-to-user","enabled"):
            args=tree(["north","south"])
            args.find(".//node[@text='Atlas South TV']").set(changed,"false")
            self.assertIsNone(m.rows(vod,list(args.iter("node")),{"north","south"},mode="keep"))


    def test_ordinary_focus_then_single_activate_with_causal_gate(self):
        before=tree(["north","south"],mode="sites",focus="north")
        after=tree(["north","south"],mode="sites",focus="south")
        read=lambda root:m.rows(vod,list(root.iter("node")),m.SITES,mode="sites")
        issued=[]
        class Stop(Exception):pass
        def require(ok,why):
            if not ok:raise Stop(why)
        def wait(fn,why,_):
            for i in range(3):
                if result:=fn():return result
            raise Stop(why)
        calls=dict(vod,dpad_key=lambda tv,key,reason:issued.append(key))
        tv={"Stop":Stop,"require":require,"wait":wait}
        def marker():
            issued.append("MARK")
            return "REQUEST_GATE"
        result=m.confirm_move(tv,calls,"12","dead",lambda *a:read(after if issued else before),"south",marker)
        self.assertEqual("REQUEST_GATE",result)
        self.assertEqual(["DPAD_DOWN","MARK","DPAD_CENTER"],issued)
        issued.clear()
        with self.assertRaisesRegex(Stop,"FOCUS_DID_NOT_MOVE"):
            m.confirm_move(tv,calls,"12","dead",lambda *a:read(before),"south",marker)
        self.assertEqual(["DPAD_DOWN"],issued)
        issued.clear()
        with self.assertRaisesRegex(Stop,"PICKER_CHANGED"):
            order=iter((before,after))
            m.confirm_move(tv,calls,"12","dead",lambda *a:read(next(order)),"south",marker)
        self.assertEqual([],issued)

    def test_final_uses_returned_window_and_never_skips_reboot(self):
        from unittest.mock import patch
        from contextlib import contextmanager
        operations=[]
        @contextmanager
        def sandbox(*args):yield "loopback","test"
        class StrictRun:
            def __init__(self,*args):self.pids=iter(("101","102"))
            def enter_config(self,origin):return "100","aa"
            def add(self,pid,win,site):
                operations.append(("add",site))
                return "aa"
            def change_site(self,*args):return "aa"
            def open_keep(self,pid,home,side):
                self.window="keep-"+pid
                return self.window
            def cards(self,pid,window,want):
                self.verify(pane=window)
                operations.append(("cards",str(pid),tuple(sorted(want))))
            def verify(self,pane):
                if self.window!=pane:raise AssertionError("old pane identity")
            def restart(self,pid,site):
                operations.append(("restart",pid,site))
                return next(self.pids),"aa"
            def open_exact(self,pid,pane,want,target):
                self.verify(pane)
                operations.append(("open",target))
                return "d"
            def favorite(self,*args):operations.append(("remove",))
            def normal_back(self,pid,start,window,target):
                if start=="KeepActivity":self.verify(pane=window)
                self.window="back-"+pid
                return self.window
        with patch.object(m,"server",sandbox),patch.object(m,"CollectionRun",StrictRun):
            m.exercise({},vod,{},MP4,MKV,lambda phase:operations.append(("phase",phase)),None)
        self.assertEqual(operations,[("add","north"),("add","south"),("cards","100",("north","south")),
          ("phase","TWO_SAME_NAME_CARDS_SEPARATE_SITES"),("restart","100","south"),("cards","101",("north","south")),
          ("phase","TWO_SITE_CARDS_AFTER_RESTART"),("open","north"),("phase","NORTH_CARD_OPENED_ONLY_NORTH"),
          ("remove",),("cards","101",("south",)),("restart","101","south"),("cards","102",("south",)),
          ("open","south"),("phase","NORTH_REMOVAL_DID_NOT_DELETE_SOUTH")])


    def test_keep_toggle_uses_existing_fixed_stock_helper_with_same_owner(self):
        from unittest.mock import Mock
        physical=[]
        def require(ok,why):
            if not ok:raise ValueError(why)
        control=Mock(side_effect=lambda mode,timeout:physical.append((mode,timeout)) or True)
        ui=Mock(side_effect=AssertionError("legacy UI dump must not be used for detail preview"))
        flow=m.CollectionRun({"require":require,"wait":None,"shell":None,"ui":ui},
                             vod,{},None,control)
        seen=[]
        flow.require_owner=lambda *v:seen.append(v)
        flow.favorite("5","abc",False)
        flow.favorite("5","abc",True)
        self.assertEqual([("KP_ADD",8),("KP_REMOVE",8)],physical)
        self.assertEqual([("5","VideoActivity","abc")]*4,seen)
        self.assertFalse(ui.called)
        control.side_effect=lambda *_a,**_kw:False
        with self.assertRaisesRegex(ValueError,"TOGGLE_NOT_COMMITTED"):
            flow.favorite("5","abc",True)

    def test_no_namespace_or_wrong_attempt_rejected_before_loopback(self):
        from unittest.mock import patch, Mock
        class Stop(Exception):pass
        def req(ok,why):
            if not ok:raise Stop(why)
        bypass=Mock(side_effect=AssertionError("loopback must be gated"))
        planned=time.monotonic()+240
        args=dict(finish_at=planned,version=27,controls=lambda *a:True)
        with patch.object(m,"exercise",bypass):
            with patch.object(m.socket,"if_nameindex",return_value=((1,"lo"),(2,"eth0"))):
                with self.assertRaisesRegex(Stop,"WRONG_NAMESPACE"):
                    m.run({"require":req},vod,{},MP4,MKV,None,**args)
            with patch.object(m.socket,"if_nameindex",return_value=((1,"lo"),)):
                with self.assertRaisesRegex(Stop,"WRONG_SCOPE"):
                    m.run({"require":req},vod,{},MP4,MKV,None,**args)
                who={"attempt":"2"}
                report=type("Synthetic",(),{"who":who,"load":lambda self:{"v":27,"identity":who,"tests":{}}})()
                with self.assertRaisesRegex(Stop,"WRONG_SCOPE"):
                    m.run({"require":req,"REPORT":report},vod,{},MP4,MKV,None,**args)
        self.assertFalse(bypass.called)


if __name__=="__main__":
    unittest.main(verbosity=2)
