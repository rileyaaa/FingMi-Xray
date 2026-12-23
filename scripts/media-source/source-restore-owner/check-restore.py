"""A normal generated settings archive restores the accepted sources before the UI reload.
Exact product JVM methods, in-process Room/Android doubles, real gzip/Gson/SQLite."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,os,runpy,subprocess,sqlite3
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
SRC=ROOT/'app/src/main/java/com/fongmi/android/tv'
GSON=ROOT/'m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar'
RAW_PINS={'app/src/main/java/com/fongmi/android/tv/api/config/BaseConfig.java': 'ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc', 'app/src/main/java/com/fongmi/android/tv/api/config/LiveConfig.java': 'efadf7eb61b84bc6ea3995e144d33d1a617c821a', 'app/src/main/java/com/fongmi/android/tv/api/config/VodConfig.java': 'fcd670205d27460de51823072a06244a8269b1bd', 'app/src/main/java/com/fongmi/android/tv/db/BackupManager.java': '4d10afc56ca8c8236f089e838ad03caf4917c276', 'app/src/main/java/com/fongmi/android/tv/bean/Backup.java': 'e5628be9248c809b83fa045b0f6ac204b9ce90d7', 'app/src/main/java/com/fongmi/android/tv/bean/Config.java': '074624297ed7761765107aa29e34fc9c4de9ce61', 'app/src/main/java/com/fongmi/android/tv/bean/Depot.java': '631a14e9996777d9bf16641a4ed8996328af5379', 'catvod/src/main/java/com/github/catvod/utils/Archive.java': '1338b4ea825a2b8a1c707f2397e1d1f9ea110225'}
for f,expected in RAW_PINS.items():
 b=(ROOT/f).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(b)).encode()+b"\0"+b).hexdigest()==expected,f
P=ROOT/'catvod/src/main/java/com/github/catvod/utils/Archive.java'
pin='96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d'
assert GSON.stat().st_size==316396 and hashlib.sha256(GSON.read_bytes()).hexdigest()==pin
locks=ROOT/'scripts/media-source'
assert pin+' 316396 central com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (locks/'assemble-maven.lock').read_text()
assert pin+' gson-2.15.0.jar https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (locks/'app-dlna.lock').read_text()
def block(s,label):
 i=s.index(label);j=s.index('{',i);depth=1
 while depth:
  j+=1;depth+=(s[j]=='{')-(s[j]=='}')
 return s[i:j+1]
def check_sql(out):
 count=0
 for line in out.splitlines():
  p=line.split()
  if len(p)!=6 or p[:2]!=['RESTORE','SQL']:continue
  _,_,label,ty,wanted,events=p
  ty=int(ty)
  with sqlite3.connect(':memory:') as db:
   db.executescript('CREATE TABLE Config(id INTEGER PRIMARY KEY,type INTEGER,url TEXT,time INTEGER);')
   for event in events.split(','):
    if event=='CLEAR':db.execute('DELETE FROM Config');continue
    _,row,t,key,when=event.split('@')
    db.execute('INSERT OR REPLACE INTO Config VALUES (?,?,?,?)',(int(row),int(t),key,int(when)))
   found=db.execute('SELECT url FROM Config WHERE type=? ORDER BY time DESC LIMIT 1',(ty,)).fetchone()
   assert found==(wanted,),line
  count+=1
 assert count==9,count
 print('RESTORE_REAL_SQLITE_DEFAULTS 9/9')
def run():
 for mode in ('base','candidate'):
  m=runpy.run_path(str(D.parent/'tv-source.py'))
  b=m['vod_commit_base']((SRC/'api/config/BaseConfig.java').read_text())
  manager=(SRC/'db/BackupManager.java').read_text()
  vod=(SRC/'api/config/VodConfig.java').read_text()
  if mode=='candidate':
   b=m['tv_backup_source_base'](b);manager=m['tv_backup_manager'](manager);vod=m['tv_vod_backup_source'](vod)
  else:
   assert hashlib.sha256(b.encode()).hexdigest()=='34425fe248e8fd1e470c3c06512b18a079da0930caf59e9be5469eebb1b3d201'
   assert hashlib.sha256(manager.encode()).hexdigest()=='0e330c0935fb817c72e08474d90d7cd03c567591e8c76bcdcad86b55144cfdc4'
  methods='\n'.join(block(b,label) for label in ('    private void completeLoad(', '    private void markLoadCompleted(', '    protected final BooleanSupplier loadOwner()', '    protected final void changeLoadSelection(', '    protected final void invalidateLoadSelection()', '    protected final <T> T publishLoad('))
  wrapper=''
  if mode=='candidate':
   methods+='\n'+block(b,'    protected static void restoreSelections(')
   wrapper=block(vod,'    public static void restoreSourceState(')
  # The actual Backup bean, including normal JSON parsing, archive fields,
  # transaction calls, preference typing and serialization, is unmodified.
  backup=(SRC/'bean/Backup.java').read_text()
  assert hashlib.sha256(backup.encode()).hexdigest()=='bb3814b2e009ecb2452273a8d4ce3bc16bd5bb254ac5f0cf420a67dbae3af53f'
  backup=backup[backup.index('public class Backup {'):].replace('public class Backup {','static final class Backup {',1)
  config=(SRC/'bean/Config.java').read_text()
  config_methods='\n'.join(block(config,label) for label in ('    public boolean isEmpty()', '    public Config save()', '    public Config update()'))
  source=(D/'RestoreOrder.java.in').read_text()
  for old,new in [('/*BASE*/',methods),('/*VOD_WRAPPER*/',wrapper),('/*MANAGER*/','\n'.join(block(manager,k) for k in ('    public static void restore(File file, Callback callback)', '    private static boolean restore(File file)', '    private static void post(Callback callback, boolean success)'))),('/*BACKUP*/',backup),('/*CONFIG*/',config_methods),('/*READ_GZIP*/',block(P.read_text(),'    public static String readGzip('))]:
   assert source.count(old)==1
   source=source.replace(old,new)
  with TemporaryDirectory(prefix='tv593-normal-restore-') as tmp:
   p=Path(tmp);f=p/'RestoreOrder.java';f.write_text(source)
   subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-cp',str(GSON),'-d',str(p),str(f)],check=True,timeout=25)
   cmd=['java','-cp',str(p)+os.pathsep+str(GSON),'RestoreOrder']
   bad=None
   if mode=='base':
    bad=subprocess.run(cmd+['new',str(p)],capture_output=True,text=True,timeout=25)
    assert bad.returncode==1 and 'RETIRED_SOURCE_REPLACED_RESTORE' in bad.stderr,bad.stderr[-1000:]
    print('EXACT_BASELINE_FAILS_RESTORE_OWNERSHIP')
   proc=subprocess.run(cmd+[('old' if mode=='base' else 'new'),str(p)],capture_output=True,text=True,timeout=30)
   print(proc.stdout,end='')
   if proc.returncode:raise RuntimeError(proc.stderr[-1500:])
   check_sql(proc.stdout)
   print('RESTORE_SOURCE_CONTRACT',mode,'9 scenarios + real SQLite')
if __name__=='__main__':run()
