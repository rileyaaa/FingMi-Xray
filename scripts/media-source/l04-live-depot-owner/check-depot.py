"""TV Live Depot ordinary owner and persistence; no external media/source."""
from pathlib import Path
import hashlib,re,runpy,sqlite3,subprocess,tempfile
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
JAVA=ROOT/"app/src/main/java/com/fongmi/android/tv"
FILES={"BaseConfig.java":JAVA/"api/config/BaseConfig.java",
       "LiveConfig.java":JAVA/"api/config/LiveConfig.java",
       "Config.java":JAVA/"bean/Config.java",
       "ConfigDao.java":JAVA/"db/dao/ConfigDao.java"}
pins={"BaseConfig.java":"ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc",
      "LiveConfig.java":"efadf7eb61b84bc6ea3995e144d33d1a617c821a",
      "Config.java":"074624297ed7761765107aa29e34fc9c4de9ce61",
      "ConfigDao.java":"08bf7c850dd98b95ccdb35cdc07e95614fb4cf66"}
def src(k):
 b=FILES[k].read_bytes()
 assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==pins[k]
 return b.decode()
def fn(s,key):
 i=s.index(key); j=s.index("{",i);d=1
 while d:
  j+=1;d+=(s[j]=="{")-(s[j]=="}")
 return s[i:j+1]
def blocks(s,*ks):return "\n".join(fn(s,k) for k in ks)
base,live,config,dao=(src(k) for k in pins)
sql={k:key for k,key in (
 ("delete-any",'DELETE FROM Config WHERE url = :url'),
 ("delete-1",'DELETE FROM Config WHERE url = :url AND type = :type'))}
assert all(f'@Query("{v}")' in dao for v in sql.values())
original="        if (publishLoad(request.current(), () -> !newerTextPublished(request))) Config.delete(config.getUrl());"
before="        if (publishLoad(request.current(), () -> !newerCatalogPublished(request))) Config.delete(config.getUrl());"
after="""        publishLoad(request.current(), () -> {
            if (!newerCatalogPublished(request)) Config.delete(config.getUrl(), LIVE);
            return null;
        });"""
assert live.count(original)==1
generator=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
actual=generator["tv_live_depot_restore"](generator["tv_ordinary_vod_live_sync"](generator["live_config"](live)))
assert actual.count(after)==1 and before not in actual
with tempfile.TemporaryDirectory(prefix="live-depot-normal-") as tmp:
 for variant in ("published","candidate"):
  candidate=variant=="candidate"
  m=actual if candidate else actual.replace(after,before)
  text=(D/"DepotLiveOwnership.java.in").read_text()
  text=text.replace("BASE_METHODS",blocks(base,"    protected final BooleanSupplier loadOwner(",
       "    protected final void changeLoadSelection(","    protected final void invalidateLoadSelection(","    protected final <T> T publishLoad("))
  text=text.replace("CONFIG_DELETE",blocks(config,"    public static void delete(String url)","    public static void delete(String url, int type)"))
  text=text.replace("LIVE_METHODS",blocks(m,"    private Live parseDepot(","    private boolean newerCatalogPublished("))
  p=Path(tmp)/"DepotLiveOwnership.java";p.write_text(text)
  out=subprocess.check_output(["java","--add-modules","jdk.httpserver",str(p),variant],timeout=45,text=True)
  print(out,end="",flush=True)
  lines=re.findall(r"(?m)^L04_DEPOT (shared-url|already-retired|selection-order) ([a-z0-9,-]+)$",out)
  assert [x for x,_ in lines]==["shared-url","already-retired","selection-order"]
  for label,seq in lines:
   with sqlite3.connect(":memory:") as db:
    db.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY,url TEXT,type INTEGER); INSERT INTO Config VALUES(1,'parent',0),(2,'parent',1),(3,'parent',2),(4,'other',1);")
    for k in seq.split(","):
     if k!="select":db.execute(sql[k],{"url":"parent","type":1})
    types=[i[0] for i in db.execute("SELECT type FROM Config WHERE url='parent' ORDER BY type")]
    assert types==([0,1,2] if label=="already-retired" else [0,2] if candidate else [])
    assert db.execute("SELECT count(*) FROM Config WHERE url='other'").fetchone()==(1,)
  print("L04_DEPOT_REAL_SQLITE",variant,"3/3")
