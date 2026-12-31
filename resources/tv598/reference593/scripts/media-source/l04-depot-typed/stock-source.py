"""Narrow stock Settings adapter for the Depot fixture; no launch, permission or raw-state API."""
import re

PACKAGE="com.fongmi.android.tv"
NID=re.compile(r"[1-9][0-9]{0,8}\Z")

def require(ok,tag):
    if not ok:raise ValueError("DEPOT_TV_STOCK_"+tag)

class StockSource:
    """Driver from pinned tv-ci-live-import. Reuses its normal focus,
    form readback, single-confirm fence and existing owned XML cleanup."""
    def __init__(self, driver, imports, ledger, identity, *, cut,clock):
        self.d,self.m,self.ledger=driver,imports,ledger
        self.identity,self.cut,self.clock=identity,cut,clock
        self.next_kind="live"
        require(type(ledger.url) is str and self.bound_addr(ledger.url),"SHARED_ADDRESS")
        require(type(cut) is float and cut-clock()>120 and callable(identity),"ACTIVE_WINDOW")
    def bound_addr(self,addr):
        return (type(addr) is str and addr==self.ledger.url and self.m["exact_import_source"](addr,self.ledger.nonce) is True
                and re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}/atlas-import-[a-f0-9]{16}/atlas[.]m3u",addr) is not None)
    def pid(self):
        now=self.d.sh("pidof",PACKAGE,timeout=3)
        require(type(now) is str and NID.fullmatch(now) is not None and now==self.d.pid,"EXACT_PID")
        return now
    def source(self,kind,address):
        require(kind==self.next_kind and kind in ("live","vod") and self.bound_addr(address)
                and self.ledger.current==(0 if kind=="live" else 1)
                and self.clock()+55.<self.cut and self.identity() is True,"SOURCE_ADMISSION")
        pid=self.pid();home=self.d.screen("HomeActivity")
        self.d.home_settings()
        settings=self.d.screen("SettingActivity")
        require(self.pid()==pid and settings!=home,"SETTING_OWNER")
        ordered=[]
        def arm():
            require(not ordered and self.identity() is True and self.pid()==pid and self.clock()+40.<self.cut,
                    "FINAL_CONFIRM")
            ordered.append(self.clock())
        if kind=="live":
            self.d.enter(address,{""},arm)
            require(len(ordered)==1,"FENCE")
            self.d.selected(address,lambda:self.ledger.full("live",0,ordered[0],self.clock()) is not None)
        else:
            # Only the named stock VOD field, then reuse the same real
            # editable draft owner and explicit positive-confirm action.
            self.d.option("vod","SettingActivity")
            editor=self.d.wait(self.d.editor_view,"DEPOT_TV_STOCK_VOD_EDITOR",18.)
            require(editor is not None and self.pid()==pid,"VOD_EDITOR_OWNER")
            owner=self.d.fill_pending_source(address,{""})
            require(owner==editor[0],"VOD_EDITOR_CHANGED")
            self.d.confirm_source(owner,address,arm)
            require(len(ordered)==1,"FENCE")
            child_addr=self.ledger.origin+self.ledger.paths["child"]
            def readback():
                if self.d.owns(PACKAGE,"SettingActivity")!=settings or self.pid()!=pid:return None
                if self.ledger.full("child",1,ordered[0],self.clock()) is None:return None
                if self.d.editor_view():return None
                return self.d.has(lambda n:self.m["label"](n,"vodUrl",{"Atlas Depot Child",child_addr}),"SettingActivity")
            self.d.wait(readback,"DEPOT_TV_STOCK_VOD_CHILD_SELECTED",24.)
        require(self.d.owns(PACKAGE,"SettingActivity")==settings and self.pid()==pid
                and self.identity() is True and self.clock()+8.<self.cut,"READY_TO_RETURN")
        self.d.back_to_home()
        require(self.d.screen("HomeActivity")==home and self.pid()==pid and self.clock()<self.cut,"HOME_RETURN")
        self.next_kind="vod" if kind=="live" else None
        return ordered[0]
