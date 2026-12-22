"""Observe exact owned stock Home geometry and an already completed local catalogue."""
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as ET
import re,time

ROOT=Path(__file__).resolve().parent
F=run_path(str(ROOT/"card-layout-facts.py"))
W=run_path(str(ROOT/"default-window-metrics.py"))
PKG=F["PKG"]
SOURCE="Atlas card size"
HOME=re.compile(r"(?:com[.]fongmi[.]android[.]tv)?[.]ui[.]activity[.]HomeActivity\Z")
def need(ok,why):
    if not ok:raise ValueError("A06_LAYOUT_"+why)

def owner(driver):
    a=driver.owns(PKG,"HomeActivity")
    if (type(a) is not tuple or len(a)!=3 or type(a[0]) is not str or not F["WINDOW"].fullmatch(a[0])
         or a[1]!=PKG or type(a[2]) is not str or HOME.fullmatch(a[2]) is None
         or type(driver.pid) is not str or F["PID"].fullmatch(driver.pid) is None):
        return None
    return a,driver.pid

def whole(nodes):
    if type(nodes) is not list or not 8<=len(nodes)<=1100:return None
    if len(set(nodes))!=len(nodes):return None
    childs={x for n in nodes for x in n if x.tag=="node"}
    roots=[n for n in nodes if n not in childs]
    if len(roots)!=1:return None
    r=roots[0]
    # The stock capture supplies a real root with all descendant links;
    # never replace it by a set filtered to just the two desired cards.
    if not set(nodes)<=set(r.iter("node")):return None
    named=[n for n in r.iter("node") if (F["rid"](n,"title") and F["active"](n))]
    if len(named)!=1 or named[0].get("text")!=SOURCE:return None
    xml=ET.Element("hierarchy");xml.append(r)
    return ET.tostring(xml,encoding="unicode")

def reader(driver,receipt,*,facts,clock=time.monotonic):
    """Must receive the stock-owned Driver and read-only per-epoch HTTP proof.
    It has no input or settings command, and surfaces no XML/raw dumps.
    """
    need(facts.get("SOURCE_TOKEN")==F["SOURCE_TOKEN"] and facts.get("inspect").__code__.co_filename==F["inspect"].__code__.co_filename,"FACTORY_IDENTITY")
    def sample(index,cut,*,allow_loading=False,visible_clip=None):
        begin=clock()
        need(type(cut) is float and 0<cut-begin<=18 and callable(receipt),"SAMPLE_BUDGET")
        entrance=owner(driver)
        need(entrance is not None,"SAMPLE_HOME_OWNER")
        a,pid=entrance
        token=receipt(pid,begin)
        need(token is not None,"FRESH_CATALOGUE")
        def screen():
            left=cut-clock()
            need(left>.10,"SAMPLE_BUDGET")
            return W["read"](driver.sh,entrance[0],cut,clock=clock)
        m=screen()
        need(owner(driver)==entrance and clock()<cut,"DISPLAY_OWNER_CHANGED")
        body=driver.snapshot(PKG,"HomeActivity")
        need(body is not None and body.owner==a and owner(driver)==entrance and clock()<cut,"SAMPLE_HOME_CHANGED")
        serialized=whole(body.nodes)
        need(serialized is not None,"SAMPLE_CATALOGUE_TITLE")
        m2=screen()
        end=clock()
        need(m2==m and owner(driver)==entrance and end<cut and receipt(pid,end)==token and clock()<cut,
             "SAMPLE_BACKLINK_CHANGED")
        try:
            return facts["inspect"](serialized,pid=pid,window=a[0],screen=m.screen,density=m.density,
                source="ATLAS_CARD_LAYOUT",index=index,time=end,verified_header=True,allow_loading=allow_loading)
        except ValueError as error:
            # Preserve every strict failure unless the exact failed sample
            # itself proves that the captions cannot fit in the owned Home.
            if str(error)!="A06_CARD_LABEL" or index!=3 or not callable(visible_clip):raise
            found=visible_clip(serialized,entrance,token,m.screen,m.density,end)
            if found is None:raise
            return found
    return sample
