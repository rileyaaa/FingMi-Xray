import pathlib,runpy
from xml.etree import ElementTree as E
d=pathlib.Path(__file__).resolve().parent
p=runpy.run_path(str(d/"ordinary-reveal-facts.py"))
P=p["PKG"];owner=("abe2","99333");receipt=(1,"completed-current-fixture")
def wire(mode,focus=None,bad=None):
    xml=E.Element("hierarchy")
    def add(parent,cls,box,role=None,**details):
        x=E.SubElement(parent,"node",{
          "package":P,"enabled":"true","class":cls,"bounds":"[%d,%d][%d,%d]"%box,**details})
        if role:x.set("resource-id",P+":id/"+role)
        return x
    root=add(xml,"android.widget.FrameLayout",(0,0,1920,1080))
    if mode=="home":
        toolbar=add(root,"android.widget.FrameLayout",(0,0,1920,160),"toolbar")
        add(toolbar,"android.widget.TextView",(30,20,420,100),"title",text="Atlas card size")
    grid=add(root,"androidx.leanback.widget.VerticalGridView",(0,160 if mode=="home" else 0,1920,1080),"recycler")
    shell=grid
    if bad in ("wrapped","bad_wrapper"):
        shell=add(grid,"androidx.leanback.widget.ListRowView",(25,167,1900,392),
                  clickable=str(bad=="bad_wrapper").lower(),focusable="false")
    menu=add(shell,"androidx.leanback.widget.HorizontalGridView",(35,176,1840,376),"row_content")
    for n,name in enumerate(("Vod","Search","Keep","Connect","Setting")):
        x=80+220*n
        choice=add(menu,"android.widget.FrameLayout",(x,180,x+202,375),
                   focusable="true",clickable="true",focused=str(mode=="home" and name=="Setting").lower())
        add(choice,"android.widget.TextView",(x+5,230,x+195,270),"text",
            text="Other" if name=="Keep" and bad=="bad_menu" else name)
    add(grid,"android.widget.TextView",(70,408,300,456),"text",text="History")
    add(grid,"android.widget.TextView",(70,488,352,536) if bad!="fit" else (70,457,352,468),"text",text="Recommend")
    if mode=="card":
        wrapper=add(grid,"android.widget.LinearLayout",(29,24,1880,915),focusable="false",clickable="false") if bad=="wrapped" else grid
        row=add(wrapper,"androidx.leanback.widget.HorizontalGridView",(43,28,1850,900),"row_content")
        for i,name in enumerate(p["LABELS"]):
            is_fo=i==focus
            w,h=(475,634) if is_fo else (432,576)
            if bad=="stale_size" and not is_fo:w,h=339,452
            x=100+i*510;y=180
            card=add(row,"android.widget.FrameLayout",(x,y,x+w,y+h+39),focusable="true",clickable="true",
                     focused=str(is_fo or bad=="both_focus").lower())
            add(card,"android.widget.ImageView",(x,y,x+w,y+h),"image")
            add(card,"android.widget.TextView",(x,y+h,x+w,y+h+39),"name",text=name if bad!="other_card" else "Unknown")
    return E.tostring(xml,encoding="unicode")

class Device:
    scope="A06_WARM_EXTRA_SYNTHETIC"
    def __init__(self,scenario,first):self.scenario=scenario;self.first=first;self.keys=[];self.at=1.;self.mode="home";self.focus=None
    def now(self):return self.at
    def live_owner(self):return owner
    def live_receipt(self):return (2,"different-fixture") if self.scenario=="changed_before_key" and self.keys else receipt
    def read(self,*,deadline):
        self.at+=.30
        w=wire(self.mode,self.focus,self.scenario)
        if self.scenario=="toolbar_stuck" and self.mode=="card":w=wire("home")
        if self.scenario=="return_scope" and len(self.keys)==3:w=wire("card",self.focus)
        if self.scenario=="return_menu" and len(self.keys)==3:w=wire("home",bad="bad_menu")
        mismatch=self.scenario=="owner_changed" and len(self.keys)==2
        return p["Frame"](("be1a","99333") if mismatch else owner,
                receipt if self.scenario!="wrong_catalogue" else (9,"old"),((1920,1080),320),self.at,w)
    def key(self,who,key):
        assert who==owner
        self.keys.append(key)
        if key=="DPAD_DOWN":self.mode="card";self.focus=self.first
        elif key in ("DPAD_RIGHT","DPAD_LEFT"):
            assert (key=="DPAD_RIGHT")== (self.focus==0)
            if self.scenario!="no_adjacent_transition":self.focus=1-self.focus
        elif key=="DPAD_UP":self.mode="home"
        else:raise AssertionError("no activation")
        return self.scenario!="key_not_acknowledged"
for scenario,count in (("normal",3),("wrapped",3),("bad_wrapper",0),("fit",0),("wrong_catalogue",0),("toolbar_stuck",1),("stale_size",1),("bad_menu",0),
                       ("both_focus",1),("other_card",1),("no_adjacent_transition",2),("owner_changed",2),("return_scope",3),("return_menu",3),
                       ("changed_before_key",1),("key_not_acknowledged",1)):
    for selected in (0,1):
        g=Device(scenario,selected)
        try:result=p["contrast"](g,owner=owner,source_receipt=receipt,deadline=65.)
        except ValueError as e:result=str(e)
        assert len(g.keys)==count,(scenario,g.keys,result)
        if scenario in ("normal","wrapped"):assert p["witness"](result)==((432,576),(432,576)),result
        else:assert isinstance(result,str) and result.startswith("A06_REVEAL_"),result
stock=runpy.run_path(str(d/"layout-snapshot.py"))
assert stock["whole"](list(E.fromstring(wire("home")).iter("node"))) is not None
for focus in (0,1):
    assert stock["whole"](list(E.fromstring(wire("card",focus)).iter("node"))) is None
print("A06_OPTIONAL_OWNED_REVEAL 32/32; exact card dimensions from the two nonfocused counterparts, no Android.")
print("A06_STOCK_TITLE_GUARD 3/3; focused recommendation hides toolbar, cannot reuse old identical title witness mid-row.")
