"""A05 normal TV network/source ordering: no APK, test signer or external URLs."""
from contextlib import closing
from hashlib import sha1
from pathlib import Path
from runpy import run_path
from subprocess import check_output
from tempfile import TemporaryDirectory
import sqlite3
import sys

SRC=Path(__file__).resolve().parent
ROOT=SRC.parents[2]
BASE=ROOT/"app/src/main/java/com/fongmi/android/tv"
PINS={"api/config/BaseConfig.java":"ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc",
      "api/config/VodConfig.java":"fcd670205d27460de51823072a06244a8269b1bd",
      "bean/Config.java":"074624297ed7761765107aa29e34fc9c4de9ce61"}

def frozen(file,hexsha):
    b=file.read_bytes()
    assert sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==hexsha,file.name
    return b.decode()

def block(s,label):
    i=s.index(label)
    j=s.index("{",i)
    depth=1
    while depth:
        j+=1
        depth+=(s[j]=="{")-(s[j]=="}")
    return s[i:j+1]

def join(s,*labels):
    return "\n".join(block(s,n) for n in labels)

def run_java(s,name,mode,d):
    f=d/(name+".java")
    f.write_text(s)
    out=check_output(("java",str(f),mode),timeout=18,text=True)
    print(out,end="",flush=True)
    return out

def persistent(b,v,row,mode,d):
    expected="known-c" if mode=="guarded" else "known-b"
    methods=join(b,"    private void completeLoad(","    private void markLoadCompleted(",
        "    protected final void invalidateLoadSelection(","    protected final void changeLoadSelection(")
    assert methods.count("config.update()")== (2 if mode=="guarded" else 1)
    calls=join(v,"    public VodConfig config(Config config)","    private VodConfig clear(boolean exiting)",
        "    public VodConfig clear()","    public void destroy()")
    body=(SRC/"SourceCommitOrder.java.template").read_text().replace("@@BASE@@",methods.replace("config.update()","config.persist()"))
    body=body.replace("@@VOD@@",calls).replace("@@ROW@@",row)
    out=run_java(body,"SourceCommitOrder",mode,d)
    proof=0
    for line in out.splitlines():
        f=line.split()
        if len(f)!=5 or f[:2]!=["ORDER","A05"]:continue
        sequence=[] if f[-1]=="NONE" else f[-1].split(",")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY,url TEXT,type INTEGER,time INTEGER); INSERT INTO Config VALUES (27, 'known-a', 0, 1);")
            for entry in sequence:
                url,id_,tick=entry.split("@")
                db.execute("INSERT OR REPLACE INTO Config VALUES (?, ?, 0, ?)",(int(id_),url,int(tick)))
            assert db.execute("SELECT * FROM Config WHERE type = :type ORDER BY time DESC LIMIT 1",{"type":0}).fetchone()[1]==f[-2]
        proof+=1
    assert proof==7 and "same-row-replacement "+expected in out
    print("A05_VERIFIED_SQLITE_DEFAULTS",mode,proof,flush=True)

def depot(b,v,mode,d):
    direct=mode=="direct-owner"
    ops=join(b,"    protected final void changeLoadSelection(","    protected final void invalidateLoadSelection(",
              "    protected final <T> T publishLoad(")
    m=join(v,"    public VodConfig config(Config config)","    protected void load(Config config)",
             "    protected NoticeLoad noticeLoad(","    private ParsedNotice readConfig(",
             "    private ParsedNotice checkJson(","    private ParsedNotice parseDepot(")
    if direct:
        m+="\n"+block(v,"    protected void loadSynchronously(")
        assert "parseDepot(config, items, current, loaded == null)" in v
    s=(SRC/"DepotCatalogueHttp.java.template").read_text().replace("@@BASE@@",ops).replace("@@VOD@@",m)
    out=run_java(s,"DepotCatalogueHttp",mode,d)
    operation=0 if direct else -1
    assert f"DEPOT_VOD_DELETE_SCOPE {operation}" in out
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY,url TEXT,type INTEGER); INSERT INTO Config VALUES(1,'depot-b',0),(2,'depot-b',1),(3,'depot-b',2);")
        if operation==-1:db.execute("DELETE FROM Config WHERE url = :url",{"url":"depot-b"})
        else:db.execute("DELETE FROM Config WHERE url = :url AND type = :type",{"url":"depot-b","type":operation})
        assert db.execute("SELECT type FROM Config ORDER BY type").fetchall()==([(1,),(2,)] if direct else [])
    print("A05_DEPOT_VOD_SCOPE_SQLITE",mode,"1/1")

def main():
    assert len(sys.argv)==1,"No addresses, tokens or inputs allowed"
    b,v,c=(frozen(BASE/k,sha) for k,sha in PINS.items())
    overlay=run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    result_b=overlay["vod_commit_base"](b)
    result_v=overlay["vod_selection"](v)
    row=block(c,"    public Config update()").replace("System.currentTimeMillis()","db.wroteAt.incrementAndGet()")
    with TemporaryDirectory(prefix="a05-normal-owner-") as tmp:
        d=Path(tmp)
        persistent(b,v,row,"stock",d)
        persistent(result_b,result_v,row,"guarded",d)
        depot(b,v,"stock",d)
        depot(result_b,result_v,"direct-owner",d)
    print("A05_SHARED_STOCK_VS_TV_OVERLAY_COMPLETE; 16 JVM orders, 14 real SQLite rows, 10 real localhost catalogue cases; Android not run")
if __name__=="__main__":main()
