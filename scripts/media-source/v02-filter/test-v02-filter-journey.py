"""Exact V02 orchestration over a fake TV, using real disposable loopback."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as N
from xml.etree import ElementTree as ET
import runpy
import time
import unittest

M=N(**runpy.run_path(str(Path(__file__).with_name("test-v02-filter-normal.py"))))
Q=N(**runpy.run_path(str(Path(__file__).with_name("test-v02-filter-wire.py"))))
C,W=M.C,Q.W

class Stock:
    def __init__(self,p,*,defect=""):
        self.tv=self
        self.port=p
        self.pid="613"
        self.defect=defect
        self.screen_name="HomeActivity"
        self.site=W.NORTH
        self.selected=False
        self.filter=False
        self.category_index=0
        self.focus="TAB"
        self.trace=[]
        self.card=None
    def owns(self,pkg,cls=None):
        if pkg!=C.PKG or cls is not None and cls!=self.screen_name:return None
        anchor="a523abd" if self.screen_name=="HomeActivity" else "a123abc" if self.category_index==1 else "b123abc"
        if getattr(self,"menu",False):anchor="f123abc"
        return anchor,C.PKG,C.PKG+".ui.activity."+self.screen_name
    def screen(self,cls):
        identity=self.owns(C.PKG,cls)
        if identity is None:raise ValueError("FAKE_WRONG_SCREEN")
        return identity
    def wait(self,predicate,reason,seconds):
        for _ in range(6):
            result=predicate()
            if result:return result
            time.sleep(.01)
        raise ValueError(reason)
    def snapshot(self,pkg,cls=None):
        owner=self.owns(pkg,cls)
        if owner is None:return None
        if self.screen_name=="VodActivity":
            r,_=M.tree(card=self.card,empty=self.card is None and not self.filter,
                 option=self.selected if self.filter else None,focus=self.focus)
            return N(owner=owner,nodes=list(r.iter("node")))
        wrap=ET.Element("node",package=C.PKG,bounds="[0,0][1280,720]",enabled="true")
        def add(parent,id,txt,b):
            return ET.SubElement(parent,"node",{"package":C.PKG,"enabled":"true","bounds":b,
                  "resource-id":C.PKG+":id/"+id,"text":txt,"focusable":"true","clickable":"true"})
        if getattr(self,"menu",False):
            g=add(wrap,"recycler","","[15,30][1260,600]")
            for label,cell,bbox in (("V02 North","[60,100][460,180]","[80,115][300,165]"),
                                     ("V02 South","[60,230][460,305]","[80,242][300,280]")):
                row=add(g,"","",cell)
                row.set("resource-id","")
                row.set("focused",str(self.menu_focus==label).lower())
                add(row,"text",label,bbox)
            # Stock Home SiteDialog.create() has no visible action/mode column.
            if self.defect=="SITE_ACTION_COLUMN":
                add(wrap,"mode","Change","[500,390][750,490]")
            if self.defect=="SITE_THIRD_ROW":
                extra=add(g,"","","[60,320][460,395]")
                add(extra,"text","Unrelated site","[80,332][300,380]")
            if self.defect=="SITE_FOCUS_LOST":
                for row in g:row.set("focused","false")
        else:
            add(wrap,"title","V02 North" if self.site==W.NORTH else "V02 South","[20,30][270,100]")
        return N(owner=owner,nodes=list(wrap.iter("node")))
    def click(self,select,*,cls=None,anchor=None):
        a=self.snapshot(C.PKG,cls)
        assert a and a.owner==anchor
        it=[n for n in a.nodes if select(n)]
        assert len(it)==1
        txt=it[0].get("text")
        self.trace.append(("click",txt))
        if getattr(self,"menu",False):
            assert txt=="V02 South"
            self.menu=False
            self.site=W.SOUTH
            return
        if txt==W.CAT:
            if self.defect=="HIDDEN_EMPTY":return
            self.filter=True
            self.focus="OPTION"
            return
        assert txt==C.OPTION and self.filter
        self.selected=not self.selected
        self.focus="OPTION"
        self.fetch()
    def fetch(self):
        code,body=Q.get(self.port,Q.path(self.site,self.selected))
        assert code==200
        rows=body["list"]
        self.card=rows[0]["vod_name"] if rows else None
    def back(self,owner):
        assert owner==self.owns(C.PKG,"VodActivity")
        self.trace.append(("key","BACK"))
        if self.filter:
            self.filter=False
            self.focus="TAB"
        else:self.screen_name="HomeActivity"
    def key(self,owner,key):
        assert owner==self.owns(C.PKG)
        self.trace.append(("key",key))
        if getattr(self,"menu",False):
            if key=="DPAD_DOWN" and self.menu_focus=="V02 North":
                self.menu_focus="V02 South";return
            if key=="DPAD_CENTER" and self.menu_focus=="V02 South":
                self.menu=False;self.site=W.SOUTH;return
            raise AssertionError(key)
        if key=="DPAD_UP":
            if self.focus=="OPTION":
                self.focus="TAB";return
            assert self.focus=="TAB"
            if self.defect!="NO_REFRESH":self.fetch()
        else:raise AssertionError(key)
    def gate(self,key):
        self.trace.append(("home",key))
        if key=="MENU":
            assert self.screen_name=="HomeActivity"
            self.menu=True;self.menu_focus="V02 North"
        elif key=="DPAD_CENTER":
            assert self.screen_name=="HomeActivity" and not getattr(self,"menu",False)
            self.screen_name="VodActivity"
            self.category_index+=1
            self.filter=False
            self.selected=False
            self.focus="TAB"
            self.fetch()
        else:raise AssertionError(key)
    def helper(self):
        def home(nodes,source):
            return (source,) if [n for n in nodes if C.label(n,"title",source)] else None
        def nav(_tv,inspect,verify,report):
            # The product helper independently covers acquisition of VOD menu;
            # this model witnesses return/new-site without substituting a tap.
            a=inspect();verify();assert a and inspect()==a;report("HOME_SOURCE_MENU")
        return {"home_state":home,"acquire_home_vod":nav,
                "dpad_key":lambda _tv,k,_r:self.gate(k),"EMPTY_CATEGORY":{"Nothing here 👀"}}

class Full(unittest.TestCase):
    def test_actual_five_phase_orchestration_and_normal_exit(self):
        with W.loopback() as (p,j):
            driver=Stock(p);progress=[]
            case=C.Normal(driver,driver.helper(),j,time.monotonic()+620)
            self.assertTrue(case.test(progress.append))
            self.assertEqual(progress,list(W.STEPS)+["NORMAL_EXIT"])
            self.assertEqual(driver.trace,[("home","DPAD_CENTER"),("click",W.CAT),("click",C.OPTION),
                 ("key","DPAD_UP"),("key","DPAD_UP"),("click",C.OPTION),("key","BACK"),
                 ("key","BACK"),("home","MENU"),("key","DPAD_DOWN"),("key","DPAD_CENTER"),("home","DPAD_CENTER"),("key","BACK")])
            self.assertEqual(driver.screen_name,"HomeActivity")
    def test_hidden_grid_does_not_send_guessed_filter_key(self):
        with W.loopback() as (p,j):
            d=Stock(p,defect="HIDDEN_EMPTY");notes=[]
            with self.assertRaisesRegex(ValueError,"V02_LOCAL_EMPTY_FILTER_UNREACHABLE"):
                C.Normal(d,d.helper(),j,time.monotonic()+620).test(notes.append)
            self.assertEqual(notes,["INITIAL_EMPTY"]);self.assertNotIn(("click",C.OPTION),d.trace)
    def test_site_rejects_settings_variant_extra_row_or_no_actual_focus_before_any_choice(self):
        for defect in ("SITE_ACTION_COLUMN","SITE_THIRD_ROW","SITE_FOCUS_LOST"):
            with self.subTest(defect=defect), W.loopback() as (p,j):
                driver=Stock(p,defect=defect);notes=[]
                with self.assertRaisesRegex(ValueError,"V02_LOCAL_SITE_DIALOG_UNWITNESSED"):
                    C.Normal(driver,driver.helper(),j,time.monotonic()+620).test(notes.append)
                self.assertEqual(notes,list(W.STEPS[:4]))
                self.assertEqual(driver.trace[driver.trace.index(("home","MENU")):],[("home","MENU")])
    def test_no_new_refresh_body_does_not_use_old_bound_card(self):
        with W.loopback() as (p,j):
            d=Stock(p,defect="NO_REFRESH");notes=[]
            with self.assertRaisesRegex(ValueError,"V02_LOCAL_REFRESH_UNWITNESSED"):
                C.Normal(d,d.helper(),j,time.monotonic()+620).test(notes.append)
            self.assertEqual(notes,["INITIAL_EMPTY","FILTER_BLUE"])
            self.assertEqual(d.trace.count(("key","DPAD_UP")),2)

if __name__=="__main__":unittest.main(verbosity=2)
