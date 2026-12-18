"""Ordinary Favorites fixture: no network, Android, storage API or user content."""
from contextlib import contextmanager
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
V=runpy.run_path(str(HERE/"tv-ci-vod.py"))
K=runpy.run_path(str(HERE/"tv-ci-keep.py"))
PKG=V["PKG"]


class Stop(Exception):
    pass


def node(id="",box="[0,0][1000,600]",text="",**attrs):
    return ET.Element("node",{"resource-id":PKG+":id/"+id if id else "", "package":PKG,
                              "bounds":box,"text":text,"enabled":"true",**attrs})


def keep_view(*, present=False, other=False, duplicate=False, both=False, delete=False, flattened=False):
    scope=node("progressLayout")
    if not present or both:
        scope.append(node("text","[10,10][50,40]",next(iter(V["EMPTY_CATEGORY"]))))
    if present:
        grid=node("recycler")
        scope.append(grid)
        for y in (0,200) if duplicate else (0,):
            card=node("",f"[0,{y}][150,{y+150}]",clickable="true",focusable="true")
            card.extend((node("name",f"[3,{y+90}][130,{y+125}]",V["SHOW"]),
                         node("site",f"[1,{y+3}][30,{y+32}]","Other" if other else V["SOURCE"])))
            if delete:card.append(node("delete",f"[0,{y}][150,{y+130}]"))
            grid.append(card)
    return list(scope.iter("node"))[1 if flattened else 0:]


def home_view(focus, shift=0):
    frame=node()
    title=node("title","[5,5][640,45]",V["SOURCE"],focusable="true",focused="true" if focus=="title" else "false")
    grid=node("recycler","[0,60][950,580]")
    row=node("row_content","[0,80][950,225]",**{"class":V["MENU_ROW"]})
    for i,role in enumerate(("vod","search","keep")):
        x=40+i*170+shift
        label=sorted(V["HOME_LABELS"][role])[0]
        item=node("",f"[{x},80][{x+150},207]",clickable="true",focusable="true",
                  focused="true" if focus==role else "false")
        item.append(node("text",f"[{x+3},103][{x+105},149]",label))
        row.append(item)
    grid.append(row)
    frame.extend((title,grid))
    return list(frame.iter("node"))


def detail_view(*, duplicate=False, saved=False, unknown=False):
    title=node("name","[10,10][90,35]",V["SHOW"])
    description={} if unknown else {"content-desc":"Keep, saved" if saved else "Keep, not saved"}
    action=node("keep","[20,60][75,100]",next(iter(V["HOME_LABELS"]["keep"])),clickable="true",**description)
    return [title,action,action] if duplicate else [title,action]


class Fixture:
    def __init__(self,*, lost=False,no_fresh=False,sticky=False,scroll=False,skip=False,ignored=False,wrong_site=False,flattened=False):
        self.pid=100
        self.window="VideoActivity"
        self.home_focus="title"
        self.active=True
        self.saved=False
        self.return_to="VodActivity"
        self.new=False
        self.toggle=0
        self.stop=0
        self.lost,self.no_fresh,self.sticky=lost,no_fresh,sticky
        self.traces=[]
        self.notes=[]
        self.scroll,self.skip=scroll,skip
        self.shift=0
        self.ignored,self.wrong_site,self.flattened=ignored,wrong_site,flattened

    @contextmanager
    def catalog_server(self,tv,mp4,mkv):
        yield object(),SimpleNamespace(clock=lambda:10,
                newly_completed=lambda *a:self.new and a==("detail",10) and not self.no_fresh)

    def nav(self,pressed):
        if pressed=="BACK":
            self.window={"VideoActivity":self.return_to,"VodActivity":"HomeActivity"}[self.window]
            self.home_focus="title"
        elif pressed=="DPAD_DOWN":self.home_focus="vod"
        elif pressed=="DPAD_RIGHT":
            self.home_focus=("keep" if self.skip else {"vod":"search","search":"keep"}[self.home_focus])
            if self.scroll:self.shift-=6
        elif pressed=="DPAD_CENTER":
            assert (self.window,self.home_focus)==("HomeActivity","keep")
            self.window="KeepActivity"
        else:raise AssertionError(pressed)

    def shell(self,*args,timeout=None,check=True):
        ack=SimpleNamespace(returncode=0,stdout="")
        if args==("dumpsys","window"):
            return "  mCurrentFocus=Window{fa u0 "+PKG+"/.ui.activity."+self.window+"}"
        if args==("pidof",PKG):
            out=str(self.pid) if self.active else ""
            return out if check else SimpleNamespace(returncode=(0 if out else 1),stdout=out)
        if args[:3]==("input","dpad","keyevent"):
            self.nav(args[3].removeprefix("KEYCODE_"));return ack
        if args[:2]==("input","tap"):
            if self.window=="VideoActivity":
                self.toggle+=1
                if not self.ignored and not (self.sticky and self.toggle==2):
                    self.saved=not self.saved
            elif self.window=="KeepActivity":
                assert self.saved
                self.window,self.return_to,self.new="VideoActivity","KeepActivity",True
            else:raise AssertionError(self.window)
            return ack
        if args==("am","force-stop",PKG):
            self.stop+=1
            self.active=False
            if self.lost:self.saved=False
            return ack
        raise AssertionError(args)

    def ui(self):
        if self.window=="VideoActivity":return detail_view(saved=self.saved)
        if self.window=="KeepActivity":return keep_view(present=self.saved,other=self.wrong_site,flattened=self.flattened)
        assert self.window=="HomeActivity"
        return home_view(self.home_focus,self.shift)

    def start(self):
        assert not self.active
        self.pid+=1
        self.window,self.home_focus,self.active="HomeActivity","title",True
        return str(self.pid)

    @staticmethod
    def req(good,label):
        if not good:raise Stop(label)

    @staticmethod
    def wait(probe,reason,seconds):
        for _ in range(4):
            if out:=probe():return out
        raise Stop(reason)

    def run(self,*,direct=False):
        frames=[]
        def control(mode,timeout):
            assert timeout==8
            frames.append(mode)
            if mode in ("KP_ADD","KP_REMOVE"):
                assert self.window=="VideoActivity" and self.saved==(mode=="KP_REMOVE")
                old=self.saved
                self.shell("input","tap",40,60)
                return self.saved!=old
            if mode=="KP_HOME_OPEN" and self.window=="HomeActivity":
                self.window="KeepActivity"
                return True
            if mode=="KP_CARD_PRESENT" or mode=="KP_CARD_OPEN":
                assert self.window=="KeepActivity"
                if not self.saved or self.wrong_site:return False
                if mode=="KP_CARD_OPEN":self.shell("input","tap",10,50)
                return True
            if mode=="KP_EMPTY":
                return self.window=="KeepActivity" and not self.saved
            raise AssertionError(mode)
        def no_dump():
            raise AssertionError("WholeProof path must not depend on legacy dump after the catalog opened")
        self.frames=frames
        tv=dict(require=self.req,wait=self.wait,shell=self.shell,ui=no_dump if direct else self.ui,start=self.start,Stop=Stop)
        vod=dict(V,catalog_server=self.catalog_server,
                 show_catalog=lambda *a:V["DetailOwner"](str(self.pid),"fa"))
        K["run"](tv,vod,b"synthetic mp4",b"synthetic mkv",self.traces.append,note=self.notes.append,
                 controls=control if direct else None)


class Keep(unittest.TestCase):
    def test_exact_owned_card_or_exact_empty(self):
        self.assertIsInstance(K["keep_state"](V,keep_view(present=True)),K["Target"])
        empty=K["keep_state"](V,keep_view())
        self.assertEqual(empty[0],"EMPTY")
        for opts in ("other","duplicate","both","delete"):
            with self.subTest(opts=opts):
                self.assertIsNone(K["keep_state"](V,keep_view(present=True,**{opts:True})))
    def test_detail_ack_not_same_as_storage_and_site(self):
        f=Fixture(ignored=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_ADD_NOT_ACKNOWLEDGED"):f.run()
        self.assertEqual((f.toggle,f.stop,f.traces),(1,0,[]))
        self.assertEqual(f.notes,[])
        other=Fixture(wrong_site=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_ADDED_CARD_MISSING"):other.run()
        self.assertEqual(other.notes,["DETAIL_FAVORITE_ADD_CONFIRMED","COLLECTION_EXACT_SITE_UNWITNESSED"])
        self.assertEqual(other.traces,[])

    def test_flattened_wrapper_keeps_exact_card_and_empty_witness(self):
        f=Fixture(flattened=True)
        f.run()
        self.assertEqual(f.traces[-1],"REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART")
        self.assertIsNone(K["keep_state"](V,keep_view(present=True,other=True,flattened=True)))
        self.assertEqual(K["explain_card"](V,keep_view(present=True,other=True,flattened=True)),
                         "COLLECTION_EXACT_SITE_UNWITNESSED")

    def test_direct_path_ordinary_add_card_restart_remove_without_idle_dump(self):
        f=Fixture()
        f.run(direct=True)
        self.assertEqual((f.toggle,f.stop,f.saved),(2,2,False))
        self.assertEqual(f.frames,["KP_ADD","KP_HOME_OPEN","KP_CARD_PRESENT","KP_HOME_OPEN","KP_CARD_PRESENT",
                                 "KP_CARD_OPEN","KP_REMOVE","KP_EMPTY","KP_HOME_OPEN","KP_EMPTY"])
        self.assertEqual(f.traces[-1],"REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART")

    def test_direct_candidate_refuses_without_fresh_data_or_exact_site(self):
        for options,why in (({"ignored":True},"TV_KEEP_KP_ADD_UNWITNESSED"),
                            ({"wrong_site":True},"TV_KEEP_KP_CARD_PRESENT_UNWITNESSED"),
                            ({"no_fresh":True},"TV_KEEP_FRESH_DETAIL_BODY_MISSING"),
                            ({"sticky":True},"TV_KEEP_KP_REMOVE_UNWITNESSED")):
            with self.subTest(why=why):
                f=Fixture(**options)
                with self.assertRaisesRegex(Stop,why):f.run(direct=True)
                self.assertNotIn("REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART",f.traces)
                self.assertNotIn("KP_EMPTY",f.frames)

    def test_two_detail_actions_not_actionable(self):
        self.assertIsNotNone(K["detail_action"](V,detail_view()))
        self.assertIsNone(K["detail_action"](V,detail_view(duplicate=True)))
    def test_synthetic_add_reopen_open_remove_reopen(self):
        f=Fixture()
        f.run()
        self.assertEqual((f.toggle,f.stop,f.saved),(2,2,False))
        self.assertEqual(f.traces, ["ADDED_EXACT_SERIES_AND_SITE","SAVED_CARD_IN_NEW_PROCESS",
                        "SAVED_CARD_OPENED_NEW_DETAIL","REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART"])
    def test_shallow_open_and_stale_detail_do_not_mark_persistence(self):
        f=Fixture(lost=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_RESTART_CARD_MISSING"):f.run()
        self.assertEqual(f.traces,["ADDED_EXACT_SERIES_AND_SITE"])
        self.assertEqual(f.toggle,1)
        f=Fixture(no_fresh=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_FRESH_DETAIL_BODY_MISSING"):f.run()
        self.assertNotIn("SAVED_CARD_OPENED_NEW_DETAIL",f.traces)
        self.assertEqual(f.toggle,1)
    def test_actual_parsed_row_accepts_same_named_neighbor_when_leanback_scrolls(self):
        f=Fixture(scroll=True)
        f.run()
        self.assertEqual(f.toggle,2)
        self.assertEqual(f.traces[-1],"REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART")

    def test_wrong_neighbor_is_not_accepted_or_activated(self):
        f=Fixture(skip=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_FOCUS_DID_NOT_MOVE"):f.run()
        self.assertEqual(f.notes,["DETAIL_FAVORITE_ADD_CONFIRMED","HOME_MOVE_NOT_CONFIRMED"])
        self.assertEqual(f.traces,[])
        self.assertEqual((f.toggle,f.stop),(1,0))

    def test_focus_has_to_repeat_after_transient_and_remain_on_owned_row(self):
        a,b,c=(V["home_state"](home_view(x,k)) for x,k in (("vod",0),("search",0),("search",-20)))
        identity=K["home_menu_identity"](a)
        steps=iter((b,a,c,c))
        proof=K["observe_home_move"](lambda:next(steps),identity,{"search"})
        self.assertEqual([proof(),proof(),proof(),proof()],[None,None,None,c])
        other=V["HomeState"](b.surface,("vod","search","keep"),b.shapes[:-1]+((("Wrong",)+b.shapes[-1][1:]),),"search")
        bad=K["observe_home_move"](lambda:other,identity,{"search"})
        self.assertIsNone(bad())
        self.assertIsNone(bad())

    def test_never_mark_removal_if_card_is_still_present(self):
        f=Fixture(sticky=True)
        with self.assertRaisesRegex(Stop,"TV_KEEP_REMOVE_NOT_ACKNOWLEDGED"):f.run()
        self.assertEqual(f.stop,1)
        self.assertTrue(f.saved)
        self.assertNotIn("REMOVED_CARD_STAYS_REMOVED_AFTER_RESTART",f.traces)


if __name__=="__main__":
    unittest.main(verbosity=2)
