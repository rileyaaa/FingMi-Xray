"""Exact Android XML role projection tests. Not an Android installation."""
from pathlib import Path
import runpy
from types import SimpleNamespace as N
from xml.etree import ElementTree as ET
import unittest

C=N(**runpy.run_path(str(Path(__file__).with_name("v02-filter-normal.py"))))

def tree(card=None,empty=False,option=None,focus=None):
    prefix=C.PKG
    root=ET.Element("hierarchy")
    def add(parent,key,b,txt="",**kw):
        d={"package":prefix,"enabled":"true","bounds":b,"resource-id":prefix+":id/"+key,"text":txt}
        d.update({k:str(v).lower() for k,v in kw.items()})
        return ET.SubElement(parent,"node",d)
    app=add(root,"frame","[0,0][1280,720]")
    tabs=add(app,"recycler","[40,20][1200,125]")
    tab=add(tabs,"text","[75,32][252,100]",C.W["CAT"],focusable=True,clickable=True,focused=focus=="TAB")
    pager=add(app,"pager","[0,140][1280,720]")
    pane=add(pager,"progressLayout","[0,160][1280,700]")
    nodes={"tab":tab,"pane":pane}
    if empty:nodes["empty"]=add(pane,"text","[562,400][744,435]","Nothing here 👀")
    if card is not None or option is not None:
        grid=add(pane,"recycler","[24,178][1256,669]")
        nodes["grid"]=grid
        if card is not None:
            obj=add(grid,"poster","[32,300][220,625]",focusable=True,clickable=True,focused=focus=="CARD")
            nodes["card"]=add(obj,"name","[35,585][212,622]",card)
        if option is not None:
            nodes["option"]=add(grid,"text","[35,200][144,255]",C.OPTION,focusable=True,clickable=True,
                                  selected=option,focused=focus=="OPTION")
    return root,nodes

def parse(r,pid="613",which=C.W["NORTH"],win="a123abc",pkg=C.PKG,activity=None):
    anchor=(win,pkg,activity or C.PKG+".ui.activity.VodActivity")
    return C.pane(N(owner=anchor,nodes=list(r.iter("node"))),pid,which,poster_labels={"Nothing here 👀"})

class RealLayout(unittest.TestCase):
    def test_stock_owned_empty_option_and_callback_states(self):
        goods=[
          (tree(empty=True,focus="TAB"),(True,None,None,"TAB")),
          (tree(option=False,focus="OPTION"),(False,None,False,"OPTION")),
          (tree(option=True,focus="TAB",card="Atlas Blue Original"),(False,"Atlas Blue Original",True,"TAB")),
          (tree(card="Atlas South Unfiltered",focus="CARD"),(False,"Atlas South Unfiltered",None,"OTHER"))]
        for (r,_),expected in goods:
            p=parse(r);self.assertIsNotNone(p)
            self.assertEqual((p.empty,p.card,p.option,p.focus[0]),expected)
    def test_hidden_filter_cannot_be_supplied_from_header_or_wrong_source(self):
        t,n=tree(option=False,focus="OPTION")
        self.assertIsNone(parse(t,which=C.W["SOUTH"]))
        n["grid"].remove(n["option"]);n["tab"].append(n["option"])
        p=parse(t);self.assertIsNotNone(p);self.assertIsNone(p.option)
    def test_foreign_activity_other_category_and_duplicate_target_fail(self):
        t,n=tree(empty=True,focus="TAB");self.assertIsNone(parse(t,activity=C.PKG+".ui.activity.HomeActivity"))
        self.assertIsNone(parse(t,pkg="android"))
        n["tab"].set("text","Wrong shelf");self.assertIsNone(parse(t))
        t,n=tree(option=True,focus="OPTION")
        n["grid"].append(ET.fromstring(ET.tostring(n["option"])))
        self.assertIsNone(parse(t))
    def test_clipped_button_two_focuses_and_stale_mixed_cards_fail(self):
        t,n=tree(option=True,focus="OPTION");n["option"].set("bounds","[0,100][140,130]")
        self.assertIsNone(parse(t))
        t,n=tree(option=False,focus="TAB");n["option"].set("focused","true")
        self.assertIsNone(parse(t))
        t,n=tree(card="Product stale wrong film",focus="CARD");self.assertIsNone(parse(t))
    def test_cannot_claim_empty_from_blank_panel_or_ambiguous_rendering(self):
        t,_=tree();self.assertIsNone(parse(t))
        t,_=tree(empty=True,card="Atlas Blue Original",focus="CARD");self.assertIsNone(parse(t))


class RealHome(unittest.TestCase):
    def test_exact_vod_parser_resolves_role_by_owned_child_text_not_card_id(self):
        v=runpy.run_path(str(Path(__file__).resolve().parent.parent/"tv-ci-vod.py"))
        roles=v["HOME_LABELS"]
        canonical={key:sorted(vals,key=lambda n:(not n.isascii(),len(n),n))[0] for key,vals in roles.items()}
        own=("d123ade",C.PKG,C.PKG+".ui.activity.HomeActivity")
        class Model:
            def __init__(self,initial,fault=""):
                self.focus=initial;self.fault=fault;self.keys=[]
                self.x=0
            def screen(self,cls):
                assert cls=="HomeActivity";return own
            def owns(self,*_):
                return own if self.fault!="changeOwner" or not self.keys else ("other",own[1],own[2])
            def snapshot(self,*_):
                root=ET.Element("hierarchy")
                def n(parent,group,x,txt="",**kw):
                    d={"package":C.PKG,"enabled":"true","class":"android.widget.FrameLayout","resource-id":C.PKG+":id/"+group,
                       "bounds":x,"text":txt}
                    d.update({k:str(v).lower() for k,v in kw.items()})
                    return ET.SubElement(parent,"node",d)
                app=n(root,"decor","[0,0][1280,720]")
                n(app,"title","[20,25][210,80]","Clean Home",focusable=True,focused=self.focus=="title")
                grid=n(app,"recycler","[0,95][1280,720]")
                row=n(grid,"row_content","[30,130][1250,260]")
                row.set("class",v["MENU_ROW"])
                for i,name in enumerate(roles):
                    j=35+190*i
                    if self.fault=="changeShape" and self.keys and i==2:j+=5
                    z=4 if self.fault=="zoom" and self.focus==name else 0
                    card=n(row,"",f"[{j-z},{145-z}][{j+158+z},{246+z}]",
                           focused=self.focus==name,focusable=True,clickable=True)
                    card.set("resource-id","")
                    n(card,"text",f"[{j+5-z},164][{j+142+z},227]",canonical[name])
                return N(owner=self.owns(),nodes=list(root.iter("node")))
            def key(self,owner,key):
                assert owner==self.owns()
                self.keys.append(key)
                if self.fault in ("","zoom"):
                    all_roles=tuple(roles)
                    self.focus=all_roles[0] if key=="DPAD_DOWN" else all_roles[all_roles.index(self.focus)+1]
                elif self.fault=="jump":
                    self.focus="setting"
            def wait(self,predicate,reason,_):
                for _ in range(2):
                    a=predicate()
                    if a:return a
                raise ValueError(reason)
        d=Model("vod")
        self.assertEqual(C.focus_home_setting(d,v),own)
        self.assertEqual(d.keys,["DPAD_RIGHT"]*5)
        d=Model("vod","zoom")
        self.assertEqual(C.focus_home_setting(d,v),own)
        self.assertEqual(d.keys,["DPAD_RIGHT"]*5)
        d=Model("title")
        self.assertEqual(C.focus_home_setting(d,v),own)
        self.assertEqual(d.keys,["DPAD_DOWN"]+["DPAD_RIGHT"]*5)
        for case in ("jump","changeOwner","changeShape"):
            d=Model("vod",case)
            with self.assertRaisesRegex(ValueError,"V02_LOCAL_SETUP_HOME_"):
                C.focus_home_setting(d,v)
            self.assertEqual(d.keys,["DPAD_RIGHT"])

if __name__=="__main__":unittest.main(verbosity=2)
