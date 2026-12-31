"""Stock input plumbing for one new normal aspect persistence case, inactive locally."""
from pathlib import Path
from runpy import run_path
import re,time

D=Path(__file__).parent
CASE=run_path(str(D/"single-title-cold-aspect.py"))
LEASE=run_path(str(D/"private-catalogue-lease.py"))
RETURN=run_path(str(D/"return-to-original-home.py"))
ACTOR=run_path(str(D/"owned-scale-device.py"))
APP="com.fongmi.android.tv"
def need(ok,what):
    if not ok:raise ValueError(what)

class Driver:
    def __init__(self,tv,vod,proof,codec,engine,controls,observe,release_reader,service,launcher,
                 setup,apk,uid,capture,pixels,*,clock=time.monotonic,sleep=time.sleep):
        self.tv,self.vod,self.proof,self.codec,self.engine=tv,vod,proof,codec,engine
        self.controls,self.observe,self.release_reader,self.service=controls,observe,release_reader,service
        self.setup,self.apk,self.uid=setup,apk,uid
        self.launcher,self.capture,self.pixels=launcher,capture,pixels
        self.clock,self.sleep=clock,sleep
        self.original_pid=None;self.cold_pid=None;self.first=None;self.geometry={}
    def home(self):
        token=self.vod["current_window"](self.tv,"HomeActivity")
        need(type(token) is str and bool(re.fullmatch("[0-9a-f]{1,20}",token)),
             "P05_ACTUAL_HOME_UNWITNESSED")
        return token
    def body(self,j,anchor,label):
        anchor.verify(self.tv,"P05_STOCK_SAME_VOD_OWNER")
        raw=self.tv["shell"]("dumpsys","media_session",timeout=4)
        a=self.vod["observed_episode"](raw,label,self.proof)
        anchor.verify(self.tv,"P05_STOCK_SAME_VOD_OWNER")
        need(j.asset.phase()!="FORMAT_WRONG_REQUEST_SCOPE","P05_STOCK_BODY_WRONG_SCOPE")
        return a if (a is not None and self.codec["scope"](a,int(anchor.pid)) and
              a.owner==(int(anchor.pid),self.uid,0) and j.asset.phase()=="FORMAT_ALL_AUTHORED_BYTES") else None
    def view(self,anchor,name,cap):
        anchor.verify(self.tv,"P05_STOCK_SAME_VOD_OWNER")
        eligible={"OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO"}
        need(name in eligible,"P05_STOCK_KEEP_ADMITTED_VIEW")
        result=self.controls(name,timeout=cap)
        anchor.verify(self.tv,"P05_STOCK_SAME_VOD_OWNER")
        return result
    def enter(self,origin,j,cold,cut):
        need(type(cold) is bool and self.clock()+25<cut,"P05_STOCK_ENTER_BUDGET")
        home=self.home()
        active=self.tv["shell"]("pidof",APP,timeout=2)
        need(type(active) is str and re.fullmatch(r"[1-9][0-9]{0,9}",active)
             and self.observe["installed"](self.tv["shell"],APP)==self.apk,"P05_STOCK_SAME_APK")
        pid=int(active)
        if cold:
            need(origin is None and pid==self.cold_pid and pid!=self.original_pid,
                 "P05_STOCK_COLD_MUST_NOT_CONFIGURE")
            a=self.vod["catalog_navigation"](self.tv,j,lambda _:None)
        else:
            need(self.original_pid is None and isinstance(origin,str)
                 and re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin),
                 "P05_STOCK_WARM_CONFIGURATION")
            self.original_pid=pid
            # setup is restricted to the existing normal synthetic Settings source ingress.
            a=self.setup(self.tv,self.vod,origin,j,cut)
        need(a.pid==active and self.clock()<cut,"P05_STOCK_VOD_CATALOG_OWNER")
        label=self.vod["EPISODES"][1]
        inspect,key=self.vod["direct_detail"](self.tv,a,self.controls)
        initial=self.tv["wait"](inspect,"P05_STOCK_DETAIL_UNWITNESSED",min(cut-self.clock(),12.))
        self.vod["prime_detail"](self.tv,initial,inspect,key,lambda _:None)
        sel={**self.tv,"key":key}
        self.vod["choose_dpad"](sel,inspect,"episode",{label})
        need(self.clock()<cut,"P05_STOCK_ENTER_BUDGET")
        j.asset.arm()
        key("DPAD_CENTER")
        sample=lambda:self.body(j,a,label)
        self.tv["wait"](sample,"P05_STOCK_BODY_OWNED_TITLE_UNWITNESSED",min(cut-self.clock(),17.))
        self.vod["choose_dpad"](sel,inspect,"episode",{label})
        key("DPAD_CENTER")
        need(self.view(a,"OWNED_FULLSCREEN",5) and self.engine["active"](
            "EXO",lambda mode,timeout:self.view(a,mode,timeout),sample,self.codec["same"],self.tv["require"]),
             "P05_STOCK_ENGINE_NOT_ACTUALLY_EXO")
        raw=self.tv["shell"]("dumpsys","activity","activities",timeout=4)
        records=ACTOR["R"]["RESUMED"].findall(raw)
        got=sample()
        need(len(records)==1 and got is not None and self.clock()<cut,"P05_STOCK_RESUMED_ACTIVITY")
        return CASE["Scope"](self.apk,pid,self.uid,home,a.window,records[0],got.record_tag,
                             self.vod["SHOW"],label,"EXO",int(cold))
    def actor(self,scope,cut):
        return ACTOR["Actor"](self.tv,self.vod,self.codec,self.proof,self.controls,self.apk,
               self.observe["installed"],scope,cut,cut+13,self.capture,self.pixels,
               clock=self.clock,sleep=self.sleep)
    def current(self,scope):
        a=self.actor(scope,self.clock()+14)
        p=a.session()
        return p.state=="PLAYING"
    def scale(self,scope,expected,change,cut):
        a=self.actor(scope,cut)
        val=a.adjust(expected,change)
        self.geometry[scope]=(a.viewport,a.geo_owner)
        return val
    def compose(self,scope,mode,cut):
        # Require a prior explicitly observed no-write/full-view geometry.
        need(scope in self.geometry,"P05_STOCK_INITIAL_GEOMETRY_UNWITNESSED")
        a=self.actor(scope,cut)
        a.viewport,a.geo_owner=self.geometry[scope]
        return a.compose(mode,cut)
    def release(self,scope,cut):
        a=self.actor(scope,cut)
        need(a.full() and a.session().state=="PLAYING" and a.window(),"P05_STOCK_EXIT_FULLSCREEN")
        token=self.vod["DetailOwner"](str(scope.pid),scope.wms)
        read,key=self.vod["direct_detail"](self.tv,token,self.controls)
        key("BACK")
        detail=self.tv["wait"](read,"P05_STOCK_EXIT_DETAIL_UNWITNESSED",min(6.,cut-self.clock()))
        need(scope.episode in detail.order and read()==detail and self.clock()<cut,
             "P05_STOCK_EXIT_DETAIL_CHANGED")
        key("BACK")
        observed=lambda p,edge:self.observe["strict_release"](self.tv,self.vod,self.release_reader,p,
                              min(edge,self.clock()+8.),clock=self.clock,sleep=self.sleep)
        self.tv["wait"](lambda:self.vod["current_window"](self.tv,"VodActivity") or
                self.vod["current_window"](self.tv,"HomeActivity"),
                "P05_STOCK_EXIT_CATALOG_UNWITNESSED",min(6.,cut-self.clock()))
        return RETURN["run"](self.tv,self.vod,observed,scope.pid,scope.home,cut,
                clock=self.clock)=="P05_RETURN_ORIGINAL_OWNED_HOME"
    def cold_launch(self,scope,ledger,cut):
        result=LEASE["C"]["normal_cold"](self.tv,self.vod,self.release_reader,self.service,
                  self.observe["installed"],self.launcher,ledger,prior=scope.pid,sha=self.apk,
                  deadline=cut,clock=self.clock)
        self.cold_pid=result[0]
        return result
