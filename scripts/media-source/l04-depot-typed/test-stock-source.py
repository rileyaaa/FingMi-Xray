"""Exact URL guard and ordinary actor wiring, modeled framework, with no Android."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS

P=Path(__file__).resolve().parent
A=run_path(str(P/"stock-source.py"));S=A["StockSource"]
m=run_path(str(P.parent/"tv-ci-live-import.py"))
url="http://127.0.0.1:16091/atlas-import-abcdef0123456798/atlas.m3u"
class Driver:
    pid="28194"
    def __init__(self,bad=None):
        self.now=20.;self.bad=bad;self.phase="HomeActivity";self.calls=[]
        self.l=NS(url=url,nonce="abcdef0123456798",current=0,origin="http://127.0.0.1:16091",
                  paths={"child":"/atlas-import-abcdef0123456798/child.json"},full=self.full)
    def mark(self,n):
        self.calls.append(n);self.now+=.2
    def clock(self):return self.now
    def operator(self):
        return not(self.bad=="identity-late" and "live-draft" in self.calls and "one-live-ok" not in self.calls)
    def full(self,k,i,_since,_until):
        assert (k,i) in (("live",0),("child",1))
        return None if self.bad=="unserved" and i==1 else ("1"*64,20.,23.)
    def sh(self,*a,timeout):
        assert a==("pidof","com.fongmi.android.tv") and timeout>0
        return "10102" if self.bad=="pid" else self.pid
    def screen(self,cls):
        if self.phase!=cls:raise ValueError("not expected view")
        return ("abcd01","display0","HomeActivity") if cls=="HomeActivity" else ("abcd02","display0","SettingActivity")
    def owns(self,pkg,cls):
        assert pkg=="com.fongmi.android.tv"
        return self.screen(cls)
    def home_settings(self):
        self.mark("real-home-settings");self.phase="SettingActivity"
    def enter(self,addr,old,arm):
        assert addr==url and old=={""}
        self.mark("live-draft");arm();self.mark("one-live-ok")
    def selected(self,addr,readback):
        assert addr==url and readback()
        self.mark("live-owned-readback")
    def option(self,res,cls):
        assert res=="vod" and cls=="SettingActivity"
        self.mark("vod-row")
    def wait(self,fn,code,seconds):
        assert seconds<=24
        q=fn()
        if not q:raise ValueError(code)
        return q
    def editor_view(self):
        if "one-vod-ok" in self.calls:return None
        if "vod-row" in self.calls:return (("ac3301","display0","SettingActivity"),{"class":"android.widget.EditText"})
    def fill_pending_source(self,addr,old):
        assert addr==url and old=={""}
        self.mark("vod-draft")
        if self.bad=="editor-owner":return ("bad00f","display0","SettingActivity")
        return self.editor_view()[0]
    def confirm_source(self,owner,addr,arm):
        assert owner==self.editor_view()[0] and addr==url
        arm();self.mark("one-vod-ok")
    def has(self,fn,cls):
        assert cls=="SettingActivity"
        n={"resource-id":"com.fongmi.android.tv:id/vodUrl","text":"Atlas Depot Child"}
        return self.bad!="wrong-child" and fn(n)
    def back_to_home(self):
        self.mark("one-normal-back");self.phase="HomeActivity"

cases=((None,None,2),("unserved","DEPOT_TV_STOCK_VOD_CHILD_SELECTED",2),
       ("editor-owner","DEPOT_TV_STOCK_VOD_EDITOR_CHANGED",1),
       ("identity-late","DEPOT_TV_STOCK_FINAL_CONFIRM",0),
       ("wrong-child","DEPOT_TV_STOCK_VOD_CHILD_SELECTED",2),
       ("pid","DEPOT_TV_STOCK_EXACT_PID",0),
       ("url","DEPOT_TV_STOCK_SOURCE_ADMISSION",0),
       ("stage","DEPOT_TV_STOCK_SOURCE_ADMISSION",0))
for bad,want,okcount in cases:
    d=Driver(bad)
    actor=S(d,m,d.l,d.operator,cut=950.,clock=d.clock)
    try:
        mark=actor.source("vod" if bad=="stage" else "live",url+"x" if bad=="url" else url)
        d.l.current=1
        end=actor.source("vod",url)
        assert mark<end
        actual=None
    except ValueError as e:actual=str(e)
    assert actual==want,(bad,actual,d.calls)
    assert sum(q in ("one-live-ok","one-vod-ok") for q in d.calls)==okcount
    if bad in ("pid","url","stage"):assert not d.calls
    if bad is None:assert d.phase=="HomeActivity" and d.calls.count("one-normal-back")==2
print("TV_DEPOT_NORMAL_SOURCE_ENTRY_HOST 8/8; actual stock import URL guard, fake device, no Android")
