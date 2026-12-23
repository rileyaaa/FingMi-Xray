"""Ordinary live Depot history rows must follow the same restore/source owner.
Exact current methods, locked Gson, complete loopback bodies, SQLite replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,os,runpy,sqlite3,subprocess
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
SRC=ROOT/'app/src/main/java/com/fongmi/android/tv'
GSON=ROOT/'m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar'
RAW_PINS={'app/src/main/java/com/fongmi/android/tv/api/config/BaseConfig.java': 'ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc', 'app/src/main/java/com/fongmi/android/tv/api/config/LiveConfig.java': 'efadf7eb61b84bc6ea3995e144d33d1a617c821a', 'app/src/main/java/com/fongmi/android/tv/api/config/VodConfig.java': 'fcd670205d27460de51823072a06244a8269b1bd', 'app/src/main/java/com/fongmi/android/tv/db/BackupManager.java': '4d10afc56ca8c8236f089e838ad03caf4917c276', 'app/src/main/java/com/fongmi/android/tv/bean/Backup.java': 'e5628be9248c809b83fa045b0f6ac204b9ce90d7', 'app/src/main/java/com/fongmi/android/tv/bean/Config.java': '074624297ed7761765107aa29e34fc9c4de9ce61', 'app/src/main/java/com/fongmi/android/tv/bean/Depot.java': '631a14e9996777d9bf16641a4ed8996328af5379', 'catvod/src/main/java/com/github/catvod/utils/Archive.java': '1338b4ea825a2b8a1c707f2397e1d1f9ea110225'}
for f,expected in RAW_PINS.items():
 b=(ROOT/f).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(b)).encode()+b"\0"+b).hexdigest()==expected,f
PIN='96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d'
assert GSON.stat().st_size==316396 and hashlib.sha256(GSON.read_bytes()).hexdigest()==PIN
assert PIN+' 316396 central com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (ROOT/'scripts/media-source/assemble-maven.lock').read_text()
assert PIN+' gson-2.15.0.jar https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (ROOT/'scripts/media-source/app-dlna.lock').read_text()
def block(s,label):
 i=s.index(label);j=s.index('{',i);depth=1
 while depth:j+=1;depth+=(s[j]=='{')-(s[j]=='}')
 return s[i:j+1]
def blocks(s,*labels):return '\n'.join(block(s,k) for k in labels)
def run():
 for key in ('base','candidate'):
  g=runpy.run_path(str(D.parent/'tv-source.py'))
  base=g['vod_commit_base']((SRC/'api/config/BaseConfig.java').read_text())
  live=g['tv_ordinary_vod_live_sync'](g['live_config']((SRC/'api/config/LiveConfig.java').read_text()))
  if key=='candidate':
   base=g['tv_backup_source_base'](base);live=g['tv_live_depot_restore'](live)
  else:assert hashlib.sha256(live.encode()).hexdigest()=='8b9b0d0b6b24580322b4b9c73ea6d5492845d00b9b1fc30708c1472d0fa05f2e'
  depot=(SRC/'bean/Depot.java').read_text()
  c=(SRC/'bean/Config.java').read_text()
  template=(D/'DepotRestore.java.in').read_text()
  parts={
   'BASE':blocks(base,'    protected final BooleanSupplier loadOwner()','    protected final void changeLoadSelection(','    protected final void invalidateLoadSelection()','    protected final <T> T publishLoad('),
   'LIVE':blocks(live,'    private boolean newerCatalogPublished(','    private Live parseDepot('),
   'DEPOT':blocks(depot,'    public static List<Depot> arrayFrom(','    public String getUrl()','    public String getName()').replace('public static List<Depot> arrayFrom(', 'private static List<Depot> decode(',1),
   'CONFIG':blocks(c,'    public static Config find(Depot depot, int type)','    public static Config create(int type, String url, String name)','    public static void delete(String url, int type)','    public Config insert()','    public boolean isEmpty()'),
  }
  for k,v in parts.items(): assert template.count('/*'+k+'*/')==1;template=template.replace('/*'+k+'*/',v)
  with TemporaryDirectory(prefix='normal-live-depot-source-owner-') as tmp:
   p=Path(tmp);f=p/'DepotRestore.java';f.write_text(template)
   opt=['java','--add-modules','jdk.httpserver']
   subprocess.run([*opt,'-m','jdk.compiler/com.sun.tools.javac.Main','-cp',str(GSON),'-d',str(p),str(f)],check=True,timeout=25)
   cmd=[*opt,'-cp',str(p)+os.pathsep+str(GSON),'DepotRestore']
   if key=='base':
    neg=subprocess.run(cmd+['fixed'],capture_output=True,text=True,timeout=25)
    assert neg.returncode==1 and 'OLD_DEPOT_ROW_REINSERTED' in neg.stderr,neg.stderr[-1000:]
    print('EXACT_BASELINE_REINSERTS_RETIRED_DEPOT_HISTORY')
   out=subprocess.check_output(cmd+[('fixed' if key=='candidate' else 'old')],text=True,timeout=25)
   print(out,end='')
   count=0
   for line in out.splitlines():
    tok=line.split()
    if len(tok)!=4 or tok[:2]!=['DEPOT','SQL']:continue
    tag,events=tok[2:]
    with sqlite3.connect(':memory:') as db:
     db.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY,type INTEGER,url TEXT,UNIQUE(url,type)); INSERT INTO Config VALUES(1,0,'parent'),(2,1,'parent'),(3,2,'parent');")
     for e in events.split(','):
      if e=='NONE':continue
      if e=='insert':db.execute("INSERT INTO Config VALUES(4,1,'child')")
      elif e=='delete':db.execute("DELETE FROM Config WHERE url=:url AND type=:type",{'url':'parent','type':1})
      else:raise ValueError(e)
     expected=1 if tag=='normal' or key=='base' else 0
     assert db.execute("SELECT count(*) FROM Config WHERE url='child'").fetchone()==(expected,)
     assert db.execute("SELECT type FROM Config WHERE url='parent' ORDER BY type").fetchall()==([(0,),(2,)] if tag=='normal' else [(0,),(1,),(2,)])
    count+=1
   assert count==3
   print('LIVE_DEPOT_TRUE_SQLITE',key,'3/3')
if __name__=='__main__':run()
