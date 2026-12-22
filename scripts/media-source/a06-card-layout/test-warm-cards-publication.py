"""Same ordinary warm size settings after exact local HTTP, delayed view on fake Android only."""
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as E
import time

def exercises(path,mode,already=None):
    root=Path(path).resolve()
    q=already if already is not None else run_path(str(root/"test-stock-layout-journey.py"))
    assert Path(q["__file__"]).resolve()==root/"test-stock-layout-journey.py"
    C,J,A,F=q["C"],q["J"],q["A"],q["F"]
    def waiting(raw,scenario):
        x=E.fromstring(raw)
        grid=next(n for n in x.iter("node") if n.get("resource-id")==q["PKG"]+":id/recycler")
        orig=[n for n in grid if any(F["rid"](z,"name") for z in n.iter("node"))][0]
        if scenario=="duplicate":
            card=list(orig)[0]
            card.append(E.fromstring(E.tostring(list(card)[-1])))
            return E.tostring(x,encoding="unicode")
        grid.remove(orig)
        if scenario=="absent":return E.tostring(x,encoding="unicode")
        area=grid if scenario!="overlay" else x[0]
        frame=E.SubElement(area,"node",{"package":q["PKG"],"enabled":"true",
           "class":"android.widget.FrameLayout","bounds":"[120,240][1800,620]"})
        E.SubElement(frame,"node",{"package":q["PKG"],"enabled":"true","clickable":"false","focusable":"false",
            "class":"android.widget.ProgressBar","bounds":"[900,350][942,392]"})
        return E.tostring(x,encoding="unicode")
    class Guest(q["Device"]):
        def __init__(self,base,scenario):
            super().__init__(base,screen=(1920,1080));self.scenario=scenario;self.samples=0;self.facts=[]
        def sh(self,*a,timeout,check=True):
            o=super().sh(*a,timeout=timeout,check=check)
            if (a[:2]==("uiautomator","dump") and self.scene=="HomeActivity" and self.i==3
                    and self.hot==0 and self.size_keys==1 and len(self.facts)==1):
                self.samples+=1
                if self.scenario=="owner_changed" and self.samples==2:self.pid+=100
                if self.scenario=="persist" or self.samples==1:
                    self.inflight[a[2]]=waiting(self.inflight[a[2]],self.scenario)
            return o
        def play(self,ledger):
            offset=0.
            def clock():return time.monotonic()+offset
            def sleep(seconds):
                nonlocal offset
                if self.scenario=="expired" and self.samples==1:
                    offset+=36.
                else:time.sleep(seconds)
            return J["run"](root.parent,{"PKG":q["PKG"],"shell":self.sh,
                    "wait":self.wait,"require":q["PREFS"]["need"]},self.origin,
                    ledger,self.seed,self.owns_bytes,deadline=clock()+900.,emit=self.facts.append,
                    clock=clock,sleep=sleep)
    for scenario in ("transient","persist","absent","overlay","duplicate","owner_changed","expired"):
        expected=("A06_CARD_LABEL" if mode=="old" else
            {"transient":J["PHASES"],"persist":"A06_LAYOUT_EXTRA_PRESENTATION_NOT_PUBLISHED",
             "absent":"A06_CARD_LABEL","overlay":"A06_CARD_LABEL","duplicate":"A06_CARD_LABEL",
             "owner_changed":"A06_LAYOUT_SAMPLE_HOME_CHANGED",
             "expired":"A06_LAYOUT_HOME_CARD_MEASUREMENT_SCOPE"}[scenario])
        with C["fixture"]() as (url,ledger):
            dev=Guest(url,scenario)
            try:result=dev.play(ledger)
            except ValueError as reason:result=str(reason)
            assert result==expected,(mode,scenario,result,dev.samples,dev.facts)
            assert not dev.inflight
            if result==J["PHASES"]:
                assert tuple(dev.facts)==J["PHASES"][:-1] and (dev.samples,dev.hot,dev.size_keys)==(3,2,4),(dev.facts,dev.samples,dev.hot,dev.size_keys)
            else:
                assert tuple(dev.facts)==J["PHASES"][:1] and (dev.hot,dev.size_keys)==(0,1)
                assert dev.samples==(2 if mode=="new" and scenario in ("owner_changed","persist") else 1)
    print("A06_WARM_CARD_PUBLISH_"+mode.upper()+" 7/7; true HTTP, ordinary Settings, fake Android; never count spinner")

if __name__=="__main__":
    import sys
    exercises(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent, "old" if len(sys.argv)>1 else "new",globals().get("STOCK_PROJECTION"))
