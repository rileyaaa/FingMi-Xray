"""Actual generated TV history/backup, normal Home and alias methods, real GZIP/Gson
and exact SQLite DDL replay. Android framework/Room execution is a host double."""
import argparse,hashlib,json,re,runpy,sqlite3,subprocess,tempfile,sys
from pathlib import Path
D=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('generated',type=Path);p.add_argument('--expect-baseline-defect',action='store_true');p.add_argument('--backup-integrity',action='store_true');p.add_argument('--expect-incomplete-backup',action='store_true');a=p.parse_args()
assert not a.expect_incomplete_backup or a.backup_integrity
root=a.project.resolve(); gen=a.generated.resolve()
base=root/'app/src/main/java'; tv=root/'app/src/leanback/java'
prefix='com/fongmi/android/tv/'
gson=root/'m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar'
pin='96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d'
assert gson.stat().st_size==316396 and hashlib.sha256(gson.read_bytes()).hexdigest()==pin
assert pin in (root/'scripts/media-source/app-dlna.lock').read_text() and pin in (root/'scripts/media-source/assemble-maven.lock').read_text()
def gitid(path):
 b=path.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
assert gitid(base/prefix/'bean/Backup.java')=='e5628be9248c809b83fa045b0f6ac204b9ce90d7'
assert gitid(base/prefix/'db/dao/HistoryDao.java')=='ef213b1782b7fbdce76d9f0c53cc0ffaf1747d23'
schema=root/'app/schemas/com.fongmi.android.tv.db.AppDatabase/36.json'
assert gitid(schema)=='1ee24c7584726d8be24a3f86d15c859d8b6364a1'
history=(gen/prefix/'bean/History.java').read_text()
policy=(gen/prefix/'playback/vod/VodHistoryPolicy.java').read_text()
manager=(gen/prefix/'db/BackupManager.java').read_text()
backup=(gen/prefix/'bean/Backup.java').read_text()
home=(tv/prefix/'ui/activity/HomeActivity.java').read_text()
controller=(gen/prefix/'playback/vod/VodPlaybackController.java').read_text()
task=(root/'catvod/src/main/java/com/github/catvod/utils/Task.java').read_text()
archive=root/'catvod/src/main/java/com/github/catvod/utils/Archive.java'
assert gitid(archive)=='1338b4ea825a2b8a1c707f2397e1d1f9ea110225'
def block(src,label):
 i=src.index(label);j=src.index('{',i);depth=1
 while depth:
  j+=1;depth+=(src[j]=='{')-(src[j]=='}')
 return src[i:j+1]
check=D/'Harness.java.in'
h=check.read_text()
receipt='private boolean historyClearPending(History item)' in home
receipt_methods='\n'.join(block(home,name) for name in ('private boolean historyClearPending(','private void finishHistoryClear(','private void refreshHistoryAfterDelete(')) if receipt else ''
for marker,content in {
 '@HOME_DELETE@':block(home,'public void onItemDelete(History item)'),
 '@HOME_CLEAR@':block(home,'private void clearHistory('),
 '@HOME_CURRENT@':block(home,'public boolean isCurrentHistory('),
 '@HOME_RECEIPT@':receipt_methods,
 '@CLEAR_CALL@':'clearHistory(h.getCid());' if a.expect_baseline_defect else 'clearHistory(h);',
 '@ALIAS_REPLACE@':block(controller,'private void replaceVodId('),
 }.items():
 assert h.count(marker)==1;h=h.replace(marker,content)
cfg=(base/prefix/'bean/Config.java').read_text()
cfg_fields=cfg[cfg.index('    @PrimaryKey'):cfg.index('    @Ignore')]
cfg_fields=cfg_fields.replace('@PrimaryKey(autoGenerate = true)','')
config_projection='package com.fongmi.android.tv.bean; import com.google.gson.annotations.SerializedName; public class Config{'+cfg_fields+'\n'.join(block(cfg,n) for n in ('public int getId()','public void setId(','public int getType()','public void setType(','public String getUrl()','public void setUrl('))+'}'
names={
 prefix+'bean/History.java':history, prefix+'bean/Backup.java':backup,
 prefix+'playback/vod/VodHistoryPolicy.java':policy,prefix+'db/BackupManager.java':manager,'Harness.java':h,
 'com/github/catvod/utils/Archive.java':archive.read_text(),
 'android/text/TextUtils.java':'package android.text; public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}',
 'android/view/View.java':'package android.view; public class View {public static final int GONE=8,VISIBLE=0;}',
 'android/util/Log.java':'package android.util; public class Log {public static void w(String t,String s,Object... args){}}',
 'androidx/media3/common/C.java':'package androidx.media3.common; public class C {public static final long TIME_UNSET=-99L;}',
 prefix+'App.java':'package com.fongmi.android.tv; public class App {static final com.google.gson.Gson g=new com.google.gson.Gson();public static com.google.gson.Gson gson(){return g;} public static void post(Runnable r){r.run();}}',
 prefix+'Constant.java':'package com.fongmi.android.tv; public class Constant {public static final long HISTORY_TIME=999999999999L;}',
 prefix+'R.java':'package com.fongmi.android.tv; public class R {public static final class string{public static final int play_backward=1,play_forward=2,play_backward_hint=3,play_forward_hint=4,history_change_failed=5;}}',
 prefix+'setting/SpeedSetting.java':'package com.fongmi.android.tv.setting; public class SpeedSetting{public static final float NORMAL=1f;}',
 prefix+'setting/Setting.java':'package com.fongmi.android.tv.setting; public class Setting{public static boolean off; public static boolean isIncognito(){return off;}}',
 prefix+'api/config/VodConfig.java':'package com.fongmi.android.tv.api.config; public class VodConfig {public static int cid=1;public static int getCid(){return cid;} public static VodConfig get(){return new VodConfig();}public com.fongmi.android.tv.bean.Site getSite(String key){return new com.fongmi.android.tv.bean.Site();}public static void restoreSourceState(Runnable r){r.run();}}',
 prefix+'bean/Site.java':'package com.fongmi.android.tv.bean; public class Site{String key;public String getKey(){return key;}public String getName(){return "test";}}',
 prefix+'bean/Config.java':config_projection,
 prefix+'bean/Live.java':'package com.fongmi.android.tv.bean; public class Live{String name;public String getName(){return name;}}',
 prefix+'bean/Keep.java':'package com.fongmi.android.tv.bean; public class Keep{String key;public String getKey(){return key;}public static int replaced;public static void replace(String from,String to){replaced++;}}',
 prefix+'bean/Flag.java':'package com.fongmi.android.tv.bean; public class Flag{public static Flag create(String s){return new Flag();} public String getFlag(){return "line";} public java.util.List<Episode> getEpisodes(){return java.util.List.of();}public Episode find(String s,boolean b){return new Episode();}}',
 prefix+'bean/Episode.java':'package com.fongmi.android.tv.bean; public class Episode{public static Episode create(String a,String b){return new Episode();}public String getName(){return "one";}public String getUrl(){return "episode";}public boolean matchesName(Episode e){return true;}}',
 prefix+'bean/Vod.java':'package com.fongmi.android.tv.bean; public class Vod{public String getName(){return "A";}public String getPic(){return "";}public void checkName(String s){} public java.util.List<Flag> getFlags(){return java.util.List.of();}}',
 prefix+'impl/Diffable.java':'package com.fongmi.android.tv.impl; public interface Diffable<T>{boolean isSameItem(T t);boolean isSameContent(T t);}',
 prefix+'impl/Callback.java':'package com.fongmi.android.tv.impl; public class Callback{public void success(){}public void error(){}}',
 prefix+'event/RefreshEvent.java':'package com.fongmi.android.tv.event; public class RefreshEvent{public static void history(){}}',
 prefix+'utils/Formatters.java':'package com.fongmi.android.tv.utils; public class Formatters{public static final java.time.format.DateTimeFormatter DATE=java.time.format.DateTimeFormatter.ISO_DATE;}',
 prefix+'utils/SourceUrl.java':'package com.fongmi.android.tv.utils; public class SourceUrl{public static boolean isResolved(String s){return false;}public static boolean same(String a,String b){return a.equals(b);}}',
 'com/github/catvod/utils/Task.java':'''package com.github.catvod.utils; public class Task{
 public static final java.util.concurrent.ConcurrentLinkedQueue<Runnable> pending=new java.util.concurrent.ConcurrentLinkedQueue<>();
 public static final java.util.concurrent.Executor serialExecutor=pending::add;
 '''+block(task,'public static void executeSerial(Runnable task)')+'}',
 'com/github/catvod/utils/Path.java':'''package com.github.catvod.utils; public class Path{
 public static void clear(java.io.File f){if(f!=null)f.delete();}
 public static String read(java.io.InputStream in)throws java.io.IOException{return new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);}
 public static void requireSpace(java.io.File f,long n)throws java.io.IOException{if(n>f.getUsableSpace())throw new java.io.IOException();}
 public static java.io.File create(java.io.File f)throws java.io.IOException{f.getParentFile().mkdirs();return f;}

 public static void move(java.io.File a,java.io.File b)throws java.io.IOException{java.nio.file.Files.move(a.toPath(),b.toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);}
 public static java.io.File backup(){return new java.io.File(System.getProperty("case.dir"));}
 public static java.io.File tv(){return backup();}public static java.util.List<java.io.File> list(java.io.File f){return java.util.List.of();}
 }''',
 'com/github/catvod/utils/Prefers.java':'package com.github.catvod.utils; public class Prefers{public static Prefers getPrefers(){return new Prefers();}public java.util.Map<String,?> getAll(){return java.util.Map.of();}public static void put(String k,Object v){}}',
 prefix+'db/AppDatabase.java':'''package com.fongmi.android.tv.db;
 import com.fongmi.android.tv.App;import com.fongmi.android.tv.bean.*;import java.util.*;
 public class AppDatabase {
 public static String SYMBOL=":";
 static final AppDatabase instance=new AppDatabase();public static AppDatabase get(){return instance;}
 public boolean failure,readFailure,traceConfig,inside; public int readCount,readsOutside;
 public java.util.concurrent.CountDownLatch restored,finishRestore;
 final Map<Integer,String> configRows=new TreeMap<>();
 private final ConfigRows configs=new ConfigRows();
 public void read(){readCount++;if(!inside)readsOutside++;if(readFailure)throw new IllegalStateException("fixture read failed");}
 public class ConfigRows extends Rows<Config>{
  public List<Config> findAll(){read();return configRows.values().stream().map(s->App.gson().fromJson(s,Config.class)).toList();}
  public void insertOrUpdate(List<Config> entries){entries.forEach(this::insertOrUpdate);}
  public void insertOrUpdate(Config c){int id=c.getId();
   if(id<=0){id=configRows.isEmpty()?1:Collections.max(configRows.keySet())+1;c.setId(id);}
   // Reproduce exact nullable URL/type/id shape; real SQLite replay below checks the DB trace.
   configRows.put(id,App.gson().toJson(c));
   if(traceConfig)System.out.println("DB CONFIG_PUT "+id+" "+c.getType()+" "+(c.getUrl()==null?"NULL":c.getUrl().isEmpty()?"EMPTY":Base64.getEncoder().encodeToString(c.getUrl().getBytes(java.nio.charset.StandardCharsets.UTF_8))));
  }
 }
 public int configCount(){return configRows.size();}
 public Config config(int id){String s=configRows.get(id);return s==null?null:App.gson().fromJson(s,Config.class);}

 private final Map<String,String> rows=new TreeMap<>();private final HistoryRows history=new HistoryRows();
 public void reset(){rows.clear();configRows.clear();failure=readFailure=inside=false;readCount=readsOutside=0;traceConfig=false;restored=finishRestore=null;System.out.println("DB RESET");}
 public class Rows<T>{public List<T> findAll(){read();return List.of();}public void insertOrUpdate(List<T> l){}}
 public class HistoryRows extends Rows<History>{
 History read(String s){return App.gson().fromJson(s,History.class);}
 public History find(int cid,String key){String s=rows.get(key);if(s==null)return null;History h=read(s);return h.getCid()==cid?h:null;}
 public List<History> find(int cid,long t){return rows.values().stream().map(this::read).filter(h->h.getCid()==cid).toList();}
 public List<History> findByName(int cid,String name){return find(cid,0).stream().filter(h->name.equals(h.getVodName())).toList();}
 public List<History> findAll(){AppDatabase.this.read();return rows.values().stream().map(this::read).toList();}
 public void insertOrUpdate(History h){rows.put(h.getKey(),h.toString());System.out.println("DB PUT "+h.getCid()+" "+h.getKey()+" "+h.getPosition());}
 public void insertOrUpdate(List<History> l){if(failure){failure=false;throw new IllegalStateException();}l.forEach(this::insertOrUpdate);}
 public void delete(int cid,String key){if(find(cid,key)!=null)rows.remove(key);System.out.println("DB DELETE "+cid+" "+key);}
 public void delete(int cid){rows.entrySet().removeIf(e->read(e.getValue()).getCid()==cid);System.out.println("DB DELETE_CID "+cid);}
 }
 public HistoryRows getHistoryDao(){return history;}public Rows<Site> getSiteDao(){return new Rows<>();}public Rows<Live> getLiveDao(){return new Rows<>();}
 public ConfigRows getConfigDao(){return configs;}public Rows<Keep> getKeepDao(){return new Rows<>();}
 public TrackRows getTrackDao(){return new TrackRows();}public static class TrackRows{public void delete(String key){}}
 public void clearAllTables(){rows.clear();configRows.clear();System.out.println("DB CLEAR");}
 public void runInTransaction(Runnable r){Map<String,String> before=new TreeMap<>(rows);Map<Integer,String> oldConfigs=new TreeMap<>(configRows);inside=true;System.out.println("DB BEGIN");try{r.run();if(restored!=null){restored.countDown();try{if(!finishRestore.await(4,java.util.concurrent.TimeUnit.SECONDS))throw new AssertionError("hold timeout");}catch(InterruptedException ex){throw new AssertionError(ex);}}
 System.out.println("DB COMMIT");}catch(RuntimeException e){rows.clear();rows.putAll(before);configRows.clear();configRows.putAll(oldConfigs);System.out.println("DB ROLLBACK");throw e;}finally{inside=false;}}
 }''',
 }
for pkg,classes in [('androidx.annotation',['NonNull','Nullable']),('androidx.room',['Entity','PrimaryKey'])]:
 for n in classes:names[pkg.replace('.','/')+'/'+n+'.java']='package '+pkg+'; public @interface '+n+' {}'
if a.backup_integrity:
 names['BackupIntegrity.java']=(D/'BackupIntegrity.java.in').read_text()
with tempfile.TemporaryDirectory(prefix='tv593-history-store-') as tmp:
 d=Path(tmp)
 for name,s in names.items():
  q=d/name;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(s)
 subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-cp',str(gson),'-d',tmp,*map(str,d.rglob('*.java'))],check=True,timeout=30)
 trace=subprocess.run(['java','-Dcase.dir='+tmp,'-cp',tmp+':'+str(gson),('BackupIntegrity' if a.backup_integrity else 'Harness')],check=True,capture_output=True,text=True,timeout=25).stdout
 print('\n'.join(x for x in trace.splitlines() if x.startswith(('RESULT ','HISTORY_STORE ','BACKUP_INTEGRITY '))))
if a.backup_integrity:
 integrity=runpy.run_path(str(D/'backup-integrity-replay.py'))
 integrity['check'](trace,schema,a.expect_incomplete_backup)
 sys.exit(0)
fail={x.split()[1] for x in trace.splitlines() if x.startswith('RESULT ') and x.endswith(' FAIL')}
# All cases are independent of actual device or online content. Old failure list is fixed.
old={'MANUAL_DELETE_PENDING','ALIAS_OLD_KEY','RESTORE_QUEUED','RESTORE_LATE_PLAYBACK','RESTORE_NEW_DETAIL','RESTORE_STALE_HOME','RESTORE_OLD_CLEAR','RESTORE_OLD_ALIAS','DELETE_THEN_REVISIT','TRANSIENT_COPY_AND_GSON','RESTORE_CONCURRENT_DELETE'}
assert fail==(old if a.expect_baseline_defect else set()),fail
ddl=next(x['createSql'] for x in json.loads(schema.read_text())['database']['entities'] if x['tableName']=='History').replace('${TABLE_NAME}','History')
delete=re.search(r'@Query\("(DELETE FROM History WHERE cid = :cid AND `key` = :key)"\)',(base/prefix/'db/dao/HistoryDao.java').read_text())[1]
expected={
 'manual-delete':[(1,'site:A:1',14000),(2,'site:B:2',4000)] if a.expect_baseline_defect else [(2,'site:B:2',4000)],
 'alias-rename':[(1,'site:A:1',14000),(1,'site:C:1',14000)] if a.expect_baseline_defect else [(1,'site:C:1',14000)],
 'restore-queued':[(1,'site:A:1',14000 if a.expect_baseline_defect else 9000),(2,'site:B:2',3300)],
 'restore-late':[(1,'site:A:1',22000),(2,'site:B:2',3300)],
 'restore-delete':[(2,'site:B:2',3300)] if a.expect_baseline_defect else [(1,'site:A:1',9000),(2,'site:B:2',3300)],
 'restore-clear':[(2,'site:B:2',3300)] if a.expect_baseline_defect else [(1,'site:A:1',9000),(2,'site:B:2',3300)],
 'restore-alias':[(1,'site:C:1',1200),(2,'site:B:2',3300)] if a.expect_baseline_defect else [(1,'site:A:1',9000),(2,'site:B:2',3300)],
 'rollback':[(1,'site:A:1',16000)],'invalid':[(1,'site:A:1',16000)],
 'profile':[(1,'site:A:1',5000),(2,'site:A:2',7000)], 'delete-revisit':[(1,'site:A:1',26000)],
 'incognito':[],
 'restore-concurrent-delete':[(2,'site:B:2',3300)] if a.expect_baseline_defect else [(1,'site:A:1',9000),(2,'site:B:2',3300)],
 'transient-owner':[(1,'site:A:1',1200 if a.expect_baseline_defect else 9000),(1,'site:C:1',7700),(2,'site:B:2',3300)],
}
count=0
with sqlite3.connect(':memory:',isolation_level=None) as db:
 db.execute(ddl)
 label=None
 def receipt():
  if label is not None:
   actual=db.execute('SELECT cid,`key`,position FROM History ORDER BY cid,`key`').fetchall()
   assert actual==expected[label],(label,actual)
 for v in trace.splitlines():
  args=v.split()
  if not args:continue
  if args[0]=='CASE':
   receipt();label=args[1];count+=1;continue
  if args[0]!='DB':continue
  event=args[1]
  if event in ('RESET','CLEAR'):db.execute('DELETE FROM History')
  elif event in ('BEGIN','COMMIT','ROLLBACK'):db.execute(event)
  elif event=='PUT':
   cid,key,pos=args[2:];db.execute('INSERT OR REPLACE INTO History(`key`,revSort,revPlay,createTime,opening,ending,position,duration,speed,scale,cid) VALUES(?,0,0,42,0,0,?,60000,1.0,0,?)',(key,int(pos),int(cid)))
  elif event=='DELETE':db.execute(delete,dict(cid=int(args[2]),key=args[3]))
  elif event=='DELETE_CID':db.execute('DELETE FROM History WHERE cid=?',(int(args[2]),))
  else:raise AssertionError(event)
 receipt()
assert count==len(expected)
print(f'REAL_SQLITE_HISTORY_STORE {count}/{len(expected)} (exact Room36 history table and scoped DAO deletes)')
