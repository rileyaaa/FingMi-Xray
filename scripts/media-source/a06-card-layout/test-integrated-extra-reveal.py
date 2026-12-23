"""Pinned stock navigation, true local catalogue, fake Android and wrapped card rows."""
import dataclasses
import time
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as E

D=Path(__file__).resolve().parent
Q=globals().get("STOCK_PROJECTION") or run_path(str(D/"test-stock-layout-journey.py"))
M=run_path(str(D/"test-ordinary-reveal-facts.py"))
J=Q["J"];C=J["C"];R=J["R"];PH=J["PHASES"];P=Q["PKG"]

def stock_header_tree(case):
    home=E.fromstring(M["wire"]("home",bad="fit"))
    grid=next(n for n in home.iter("node") if J["F"]["rid"](n,"recycler"))
    hist,rec=list(grid)[-2:]
    for n in (hist,rec):
        n.attrib.update({"class":"com.google.android.material.textview.MaterialTextView",
                         "focusable":"false","clickable":"false","focused":"false"})
    grid.set("focusable","true")
    if case=="header_child":E.SubElement(rec,"node",{**rec.attrib,"text":"Other"})
    if case=="header_focusable":hist.set("focusable","true")
    if case=="header_changed":rec.set("bounds","[70,459][352,469]")
    if case=="header_foreign_row":E.SubElement(grid,"node",{
        "class":"androidx.leanback.widget.HorizontalGridView","bounds":"[36,479][1840,1000]",
        "enabled":"true","package":P,"resource-id":P+":id/row_content",
        "focusable":"true","clickable":"false","focused":"false"})
    if case=="header_foreign_overlay":E.SubElement(home[0],"node",{
        "class":"android.widget.Button","bounds":"[36,840][197,1050]",
        "enabled":"true","package":P,"clickable":"true","focusable":"true","focused":"false"})
    return E.tostring(home,encoding="unicode")

class Guest(Q["Device"]):
    def __init__(self,origin,scenario):
        super().__init__(origin,screen=(1920,1080))
        self.scenario=scenario;self.facts=[];self.keys=[];self.card_focus=None
        self.visual_phase=None;self.extra_state=None;self.header_reads=0
    def active_extra(self):
        return (self.scene=="HomeActivity" and self.i==3 and len(self.facts)==self.hot+1 and
                (self.scenario!="warm" or self.hot==0) and (self.scenario!="cold" or self.hot==1))
    def sh(self,*a,timeout,check=True):
        if a[:3]==("input","dpad","keyevent") and a[3] in ("KEYCODE_DPAD_DOWN","KEYCODE_DPAD_LEFT","KEYCODE_DPAD_RIGHT","KEYCODE_DPAD_UP"):
            assert self.active_extra() and self.scenario not in ("spinner_missing","no_proven_clip")
            way=a[3].removeprefix("KEYCODE_")
            direction="DPAD_LEFT" if self.hot==0 else "DPAD_RIGHT"
            if way=="DPAD_DOWN":
                assert self.card_focus is None and self.visual_phase is None
                self.visual_phase=self.hot
                self.card_focus=1 if self.hot==0 else 0
            elif way==direction:
                assert self.visual_phase==self.hot and self.card_focus==(1 if self.hot==0 else 0)
                self.card_focus=1-self.card_focus
            elif way=="DPAD_UP":
                assert self.visual_phase==self.hot and self.card_focus==(0 if self.hot==0 else 1)
                self.card_focus=None
                if self.scenario!="return_hidden":
                    self.visual_phase=None;self.extra_state="back"
            else:raise AssertionError("unproven focus: no extra key")
            self.keys.append((self.hot,way))
            return Q["NS"](returncode=0,stdout="")
        if a==("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-f","0x10200000",
               "-n",Q["PREFS"]["HOME"]):
            self.extra_state=None
        result=super().sh(*a,timeout=timeout,check=check)
        if a[:2]==("uiautomator","dump") and self.active_extra():
            if self.scenario=="spinner_missing":
                x=E.fromstring(self.inflight[a[2]])
                grid=next(n for n in x.iter("node") if J["F"]["rid"](n,"recycler"))
                row=next(z for z in grid if any(J["F"]["rid"](n,"name") for n in z.iter("node")))
                grid.remove(row)
                self.inflight[a[2]]=E.tostring(x,encoding="unicode")
            elif self.card_focus is not None or self.visual_phase is not None:
                if self.scenario=="header_not_mounted":
                    self.inflight[a[2]]=stock_header_tree("good")
                    return result
                time.sleep(.19)
                bad="stale_size" if self.scenario=="unfocused_wrong_size" else "wrapped"
                self.inflight[a[2]]=M["wire"]("card",self.card_focus if self.card_focus is not None else 0,bad)
            else:
                bad="fit" if self.scenario=="no_proven_clip" else "wrapped"
                self.inflight[a[2]]=M["wire"]("home",bad=bad)
                if self.scenario.startswith("header_"):
                    self.header_reads+=1
                    case=self.scenario
                    if case in ("header_changed","header_absent") and self.header_reads<3:case="good"
                    self.inflight[a[2]]=(M["wire"]("home",bad="fit") if case=="header_absent"
                                        else stock_header_tree(case))
        return result
    def run_owned(self,ledger):
        return J["run"](D.parent,{"PKG":P,"shell":self.sh,"wait":self.wait,"require":Q["PREFS"]["need"]},
                        self.origin,ledger,self.seed,self.owns_bytes,deadline=time.monotonic()+900.,emit=self.facts.append)

WARM=[(0,"DPAD_DOWN"),(0,"DPAD_LEFT"),(0,"DPAD_UP")]
COLD=[(1,"DPAD_DOWN"),(1,"DPAD_RIGHT"),(1,"DPAD_UP")]
for s,expected,keys in (
    ("both",PH,WARM+COLD),("warm",PH,WARM),("cold",PH,COLD),
    ("no_proven_clip","A06_CARD_LABEL",[]),("spinner_missing","A06_CARD_LABEL",[]),
    ("unfocused_wrong_size","A06_REVEAL_UNFOCUSED_DIMENSIONS",WARM[:1]),
    ("return_hidden","A06_REVEAL_ROLE",WARM),
    ("header_positive",PH,WARM+COLD),
    ("header_not_mounted","A06_REVEAL_TOOLBAR_NOT_RETIRED_IN_CARD_ROW",WARM[:1]),
    ("header_changed","A06_REVEAL_HOME_ANCHOR_CHANGED",[]),
    ("header_absent","A06_REVEAL_HEADER_ROUTE_ROLE",[]),
    ("header_child","A06_CARD_LABEL",[]),("header_focusable","A06_CARD_LABEL",[]),
    ("header_foreign_row","A06_CARD_LABEL",[]),("header_foreign_overlay","A06_CARD_LABEL",[]),
):
    with C["fixture"]() as (url,ledger):
        g=Guest(url,s)
        try:got=g.run_owned(ledger)
        except ValueError as e:got=str(e)
        assert got==expected,(s,got,g.facts,g.keys)
        assert not g.inflight and g.keys==keys,(s,g.keys,g.cleanup)
        if expected==PH:
            assert tuple(g.facts)==PH[:-1] and (g.hot,g.size_keys,g.i)==(2,4,2),(s,g.facts,g.hot,g.i)
        else:
            assert tuple(g.facts)==PH[:1] and (g.hot,g.size_keys,g.i)==(0,1,3),(s,g.facts,g.hot,g.i)
proofs=R["P"]
take0=proofs["CardWitness"](0,(432,576),(2.,2.3))
take1=proofs["CardWitness"](1,(432,576),(3.,3.3))
cert=proofs["RevealEvidence"](("aa81","22001"),(1,"local-catalogue"),((1920,1080),320),1.,4.,(take0,take1))
assert proofs["witness"](cert)==((432,576),(432,576))
for bad in (dataclasses.replace(cert,cards=(take0,dataclasses.replace(take1,sampled=(2.2,2.5)))),
            dataclasses.replace(cert,cards=(take0,take0)),
            dataclasses.replace(cert,cards=(take0,dataclasses.replace(take1,dims=(339,452)))),
            dataclasses.replace(cert,returned_at=3.3)):
    try:proofs["witness"](bad)
    except ValueError:continue
    raise AssertionError("artificial pair was accepted")
for case in ("header_positive","header_child","header_focusable","header_foreign_row","header_foreign_overlay"):
    tree=stock_header_tree(case)
    owner=("83bb","23456");token=(1,"complete-new-catalogue")
    f=proofs["Frame"](owner,token,((1920,1080),320),800.0,tree)
    try:proofs["home"](f,clipped=True)
    except ValueError as e:assert str(e)=="A06_REVEAL_CLIP_NOT_PROVEN",(case,str(e))
    else:raise AssertionError("header shape must not qualify as clipped")
print("A06_INTEGRATED_STOCK_EXTRA_REVEAL 15/15; real localhost bodies, normal Settings traversal and fake Android only")
print("A06_HEADER_NOT_CLIPPING 5/5; neither header presence nor the Down key proves recommendation visibility")
print("A06_DISTINCT_NONFOCUSED_PAIR_WITNESS 5/5; times, dimensions, ownership chain and capture order")
