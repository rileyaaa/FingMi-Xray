"""Exact TV source methods, synthetic loopback and real SQLite default-query replay."""
from contextlib import closing
from pathlib import Path
import hashlib
import re
import runpy
import sqlite3
import subprocess
import tempfile
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
JAVA=ROOT/"app/src/main/java/com/fongmi/android/tv"
PATHS={"BaseConfig.java":JAVA/"api/config/BaseConfig.java",
       "LiveConfig.java":JAVA/"api/config/LiveConfig.java",
       "Config.java":JAVA/"bean/Config.java",
       "ConfigDialog.java":ROOT/"app/src/leanback/java/com/fongmi/android/tv/ui/dialog/ConfigDialog.java"}

PINS={"BaseConfig.java":"ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc",
  "LiveConfig.java":"efadf7eb61b84bc6ea3995e144d33d1a617c821a",
  "Config.java":"074624297ed7761765107aa29e34fc9c4de9ce61",
  "ConfigDialog.java":"d227cb2cb8bc9ae3e1c670902f0cd59b19f8fecd"}
def get(name):
    b=PATHS[name].read_bytes()
    assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==PINS[name],name
    return b.decode()
def block(s,mark):
    begin=s.index(mark);end=s.index("{",begin);count=1
    while count:
        end+=1
        count+= (s[end]=="{")-(s[end]=="}")
    return s[begin:end+1]
gen=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
base=gen["vod_commit_base"](get("BaseConfig.java"))
term="if (config.getType() == VOD || config.getType() == LIVE) {"
assert base.count(term)==1
prior=base.replace(term,"if (config.getType() == VOD) {")

live=get("LiveConfig.java");row=get("Config.java");dialog=get("ConfigDialog.java")
selection=("    private void completeLoad(","    private void markLoadCompleted(",
           "    protected final BooleanSupplier loadOwner(","    protected final void changeLoadSelection(",
           "    protected final void invalidateLoadSelection(")
types={"ordinary-same-row":1,"ordinary-different-row":1,"clear-before-commit":1,
       "valid-live":1,"valid-vod":0,"valid-wall":2}
with tempfile.TemporaryDirectory(prefix="l04-normal-live-commit-") as tmp:
  for label in ("published","candidate"):
    raw=prior if label=="published" else base
    assert raw.count("config.update()")==2
    java=(D/"LiveSelection.java.in").read_text()
    java=java.replace("BASE_METHODS","\n".join(block(raw,k) for k in selection))
    java=java.replace("LIVE_METHODS","\n".join(block(live,k) for k in ("    public LiveConfig config(","    public LiveConfig clear()")))
    java=java.replace("DIALOG_METHOD",block(dialog,"    private void commit(").replace("private void","void",1))
    java=java.replace("CONFIG_METHODS","\n".join(block(row,k) for k in ("    public Config save()","    public Config update()","    public boolean equals(")).replace("@Nullable ","").replace("System.currentTimeMillis()","db.clock.incrementAndGet()"))
    f=Path(tmp)/"LiveSelection.java";f.write_text(java)
    result=subprocess.check_output(["java","--add-modules","jdk.httpserver",str(f),label],timeout=35,text=True)
    print(result,end="",flush=True)
    seen=set()
    for match in re.finditer(r"(?m)^L04_LIVE_DEFAULT ([\w-]+) ([abc]) ([^\n]+)$",result):
        name,expect,changes=match.groups()
        kind=types[name];initial="c" if name=="clear-before-commit" else "a"
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE Config(id INTEGER PRIMARY KEY, url TEXT, type INTEGER, time INTEGER)")
            db.execute("INSERT INTO Config VALUES (27,?,?,1)",(initial,kind))
            if changes!="none":
                for op in changes.split(","):
                    u,id_,t=op.split("@")
                    db.execute("INSERT OR REPLACE INTO Config VALUES (?,?,?,?)",(int(id_),u,kind,int(t)))
            assert db.execute("SELECT url FROM Config WHERE type = :type ORDER BY time DESC LIMIT 1",{"type":kind}).fetchone()==(expect,)
        seen.add(name)
    assert seen==set(types)
    print("L04_LIVE_DEFAULT_REAL_SQLITE",label,"6/6")
