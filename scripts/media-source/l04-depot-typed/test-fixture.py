"""Actual HTTP + exact SQL queries, modeled ordinary stock TV calls; not device evidence."""
from hashlib import sha1
import json,sqlite3,time
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError
from urllib.request import ProxyHandler,Request,build_opener

P=Path(__file__).resolve().parent
A=globals().get("DEPOT_TYPES") or run_path(str(P/"fixture.py"))
raw=(P.parents[2]/"app/src/main/java/com/fongmi/android/tv/db/dao/ConfigDao.java").read_bytes()
assert sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="08bf7c850dd98b95ccdb35cdc07e95614fb4cf66"
src=raw.decode()
typed="DELETE FROM Config WHERE url = :url AND type = :type"
untyped="DELETE FROM Config WHERE url = :url"
choice="SELECT * FROM Config WHERE type = :type ORDER BY time DESC LIMIT 1"
for q in (typed,untyped,choice):assert '@Query("'+q+'")' in src
thumb=run_path(str(P.parent/"a06-card-layout/catalogue.py"))["still_poster"]((44,109,176))
mp4=A["movie"]()
get=build_opener(ProxyHandler({}))

class Ordinary:
    def __init__(self,l,db,bad):
        self.l,self.db,self.bad=l,db,bad
        db.execute("CREATE TABLE Config(id INTEGER PRIMARY KEY, name TEXT, url TEXT, type INTEGER, time INTEGER)")
        db.execute("INSERT INTO Config VALUES(5,'Unrelated','unused',2,1)")
        self.where=A["Home"](3201,"ab1001","FongMi-Xray")
        self.traces=[];self.round=0;self.exits=0
    def grab(self,p,headers=None,status=200):
        assert p in self.l.paths.values() and self.l.origin.startswith("http://127.0.0.1:")
        with get.open(Request(self.l.origin+p,headers=headers or {}),timeout=2) as resp:
            assert resp.status==status
            data=resp.read()
        end=time.monotonic()+.4
        while self.l.inflight and time.monotonic()<end:time.sleep(.002)
        assert not self.l.inflight
        return data
    def home(self):return self.where
    def source(self,kind,url):
        assert url==self.l.url and kind in ("live","vod")
        self.traces.append(("source",kind))
        before=time.monotonic()
        body=self.grab(self.l.paths["shared"])
        if kind=="live":
            assert body==self.l.live and A["L"].encode() in body
            self.db.execute("INSERT INTO Config VALUES(1,'Live',?,1,1)",(url,))
        else:
            rows=json.loads(body)["urls"]
            assert rows==[{"name":A["V"],"url":self.l.origin+self.l.paths["child"]}]
            self.db.execute("INSERT INTO Config VALUES(2,'Depot',?,0,2)",(url,))
            self.grab(self.l.paths["child"]);self.grab(self.l.paths["catalogue"]);self.grab(self.l.paths["poster"])
            self.db.execute("INSERT INTO Config VALUES(3,?,?,0,3)",(A["V"],rows[0]["url"]))
            self.db.execute(untyped if self.bad=="old_prune" else typed,{"url":url,"type":0})
            self.where=A["Home"](self.where.pid,self.where.window,A["V"])
        return before
    def card(self,title):
        return title==A["TITLE"] and self.where.site==A["V"] and self.bad!="wrong_card"
    def live(self,station):
        self.traces.append(("live",station));assert station==A["L"]
        t=time.monotonic();n=len(mp4)
        body=self.grab(self.l.paths["movie"],{"Range":f"bytes=0-{n//2-1}"},206)
        if self.bad!="partial":body+=self.grab(self.l.paths["movie"],{"Range":f"bytes={n//2}-"},206)
        assert body==mp4[:len(body)]
        t1=time.monotonic()
        a=A["Play"](self.where.pid,"ab9001","idkey1",t1,station,1000,501)
        time.sleep(.26)
        b=A["Play"](self.where.pid,"ab9001","idkey2" if self.bad=="mixed_session" else "idkey1",
                    time.monotonic(),station,1300,741)
        return t,(a,b)
    def release(self,pid):
        assert pid==self.where.pid
        self.exits+=1
        return not(self.bad=="final_retained" and self.exits==2)
    def cold_home(self):
        self.traces.append(("cold",None))
        t=time.monotonic()
        row=self.db.execute(choice,{"type":0}).fetchone()
        assert row[1:3]==(A["V"],self.l.origin+self.l.paths["child"])
        self.grab(self.l.paths["child"]);self.grab(self.l.paths["catalogue"])
        live=self.db.execute(choice,{"type":1}).fetchone()
        if live and self.bad!="no_fresh_live":
            assert live[2]==self.l.url
            self.grab(self.l.paths["shared"])
        if self.bad=="early_live_bytes":
            self.grab(self.l.paths["movie"])
        if self.bad!="old_pid":self.where=A["Home"](3202,"ab1002",A["V"])
        return t,self.where

cases=((None,A["STEPS"][-1],3),("old_prune","DEPOT_TV_COLD_PRE_LIVE_DEFAULTS",2),
       ("wrong_card","DEPOT_TV_VOD_CURRENT_CHILD",1),("no_fresh_live","DEPOT_TV_COLD_PRE_LIVE_DEFAULTS",2),
       ("early_live_bytes","DEPOT_TV_COLD_PRE_LIVE_DEFAULTS",2),("partial","DEPOT_TV_OWNED_LIVE_MEDIA",0),
       ("mixed_session","DEPOT_TV_OWNED_LIVE_MEDIA",0),("old_pid","DEPOT_TV_FRESH_HOME",2),
       ("final_retained","DEPOT_TV_FINAL_RELEASE",3),("low_budget","DEPOT_TV_BUDGET",0))
for bad,want,n in cases:
    with A["serve"](mp4,thumb) as l,sqlite3.connect(":memory:") as db:
        d=Ordinary(l,db,bad);steps=[]
        try:out=A["journey"](l,d,steps.append,cut=time.monotonic()+(560 if bad=="low_budget" else 900))
        except ValueError as e:out=str(e)
        assert out==want and steps==list(A["STEPS"][:n]),(bad,out,steps,d.traces)
        assert db.execute("SELECT name FROM Config WHERE type=2").fetchone()==("Unrelated",)
        if bad=="old_prune":
            assert db.execute(choice,{"type":1}).fetchone() is None
            assert d.traces.count(("live",A["L"]))==1
        if bad is None:
            assert db.execute(choice,{"type":1}).fetchone()[2]==l.url
            assert d.traces==[("source","live"),("live",A["L"]),("source","vod"),("cold",None),("live",A["L"])]
            assert l.live!=l.depot and d.exits==2
        if bad=="low_budget":assert not d.traces and not l.rows
with A["serve"](mp4,thumb) as l:
    try:get.open(l.origin+"/not-a-fixture",timeout=2)
    except HTTPError as e:assert e.code==404
    else:raise AssertionError("unknown route accepted")
assert A["sha"](mp4)
print("TV_DEPOT_SHARED_ADDRESS_JOURNEY_HOST 11/11; true H.264/HTTP + exact production SQL + normal device doubles only")
