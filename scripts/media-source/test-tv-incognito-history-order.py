from pathlib import Path
import subprocess,tempfile,sys,runpy,hashlib,json,re,sqlite3
HERE=Path(__file__).resolve().parent
D=HERE/"incognito-history-order"
BASE=HERE.parents[1]
def git_id(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
source=BASE/"app/src/main/java/com/fongmi/android/tv/playback/vod/VodHistoryPolicy.java"
original=source.read_bytes()
assert git_id(original)=="14831896ec3242aff89f9df4ac90469ec7d2d75f"
gen=HERE/"tv-source.py"
args=tuple(sys.argv[1:])
assert args in ((),("--expect-pinned-original",))
old=bool(args)
if old:assert git_id(gen.read_bytes())=="38a1bccccc4fb86bfc07d7158576a5d381d5b3a9"
stage=runpy.run_path(str(gen))
task=(BASE/"catvod/src/main/java/com/github/catvod/utils/Task.java").read_text()
start=task.index("    public static void executeSerial(Runnable task)")
body=task[start:task.index("\n    }",start)+6]
assert "serialExecutor.execute(task)" in body
HIST=(BASE/"app/src/main/java/com/fongmi/android/tv/bean/History.java").read_text()
assert "getHistoryDao().delete(getCid(), getKey())" in HIST and "getTrackDao().delete(getKey())" in HIST
java=original.decode()
if hasattr(stage,"get") and "tv_incognito_history_order" in stage:
    java=stage["tv_incognito_history_order"](java)
names={
"android/text/TextUtils.java":"package android.text; public class TextUtils{public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}",
"androidx/media3/common/C.java":"package androidx.media3.common; public class C{public static final long TIME_UNSET=-99L;}",
"com/fongmi/android/tv/api/config/VodConfig.java":"package com.fongmi.android.tv.api.config; public class VodConfig{public static int cid=1; public static int getCid(){return cid;}}",
"com/fongmi/android/tv/bean/Flag.java":"package com.fongmi.android.tv.bean; public class Flag{public String getFlag(){return \"base\";}public java.util.List<Episode> getEpisodes(){return java.util.List.of();}}",
"com/fongmi/android/tv/bean/Episode.java":"package com.fongmi.android.tv.bean; public class Episode{public String getUrl(){return \"\";} public String getName(){return \"\";} public boolean matchesName(Episode e){return true;}}",
"com/fongmi/android/tv/bean/Vod.java":"""package com.fongmi.android.tv.bean; public class Vod{public String getName(){return "Synthetic";} public String getPic(){return "";} public java.util.List<Flag> getFlags(){return java.util.List.of();}public void checkName(String old){}}""",
"com/fongmi/android/tv/setting/Setting.java":"package com.fongmi.android.tv.setting; public class Setting{public static volatile boolean off;public static boolean isIncognito(){return off;}}",
"com/fongmi/android/tv/event/RefreshEvent.java":"package com.fongmi.android.tv.event; public class RefreshEvent{public static int calls;public static void history(){calls++;}}",
"com/fongmi/android/tv/utils/SourceUrl.java":"package com.fongmi.android.tv.utils; public class SourceUrl{public static boolean isResolved(String s){return false;} public static boolean same(String a,String b){return a.equals(b);}}",
"com/github/catvod/utils/Task.java":"""package com.github.catvod.utils;
import java.util.concurrent.*;
public class Task{
public static final ConcurrentLinkedQueue<Runnable> pending=new ConcurrentLinkedQueue<>();
public static boolean reject;
public static final Executor serialExecutor=r->{if(reject)throw new RejectedExecutionException();pending.add(r);};
"""+body+"\n}",
"com/fongmi/android/tv/bean/History.java":(D/"MockHistory.java.in").read_text(),
"com/fongmi/android/tv/playback/vod/VodHistoryPolicy.java":java,
"Proof.java":(D/"Proof.java.in").read_text(),
}
with tempfile.TemporaryDirectory(prefix="tv-incognito-history-order-") as tmp:
    d=Path(tmp)
    for name,s in names.items():
        f=d/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options",
                    "-d",tmp,*map(str,d.rglob("*.java"))],check=True,timeout=25)
    replay=subprocess.run(["java","-cp",tmp,"Proof","old" if old else "new"],check=True,timeout=15,capture_output=True,text=True)
    trace=replay.stdout
print(next(x for x in trace.splitlines() if x.startswith("TV_INCOGNITO_HISTORY_ORDER")))

def pin(f,want):
    raw=f.read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==want
    return raw.decode()
schema=json.loads(pin(BASE/"app"/"schemas/com.fongmi.android.tv.db.AppDatabase/36.json","1ee24c7584726d8be24a3f86d15c859d8b6364a1"))
dao=pin(BASE/"app"/"src/main/java/com/fongmi/android/tv/db/dao/HistoryDao.java","ef213b1782b7fbdce76d9f0c53cc0ffaf1747d23")
ddl=next(x["createSql"] for x in schema["database"]["entities"] if x["tableName"]=="History").replace("${TABLE_NAME}","History")
delete=re.search(r'@Query\("(DELETE FROM History WHERE cid = :cid AND `key` = :key)"\)',dao)[1]
for name in ("stock" if old else "candidate",):
    rows=[v for v in trace.splitlines() if v.startswith("ROW_TRACE ")]
    acts=[list() for l in range(9)]
    index=-1
    for row in rows:
        hit=re.fullmatch(r"ROW_TRACE (RESET|DELETE ([12]) ([A-Z]{1,9})|UPSERT ([12]) ([A-Z]{1,9}) (-?[0-9]{1,8}))",row)
        assert hit is not None
        if hit[1]=="RESET":index+=1
        elif hit[2] is not None:acts[index].append(("delete",int(hit[2]),hit[3],None))
        else:acts[index].append(("insert",int(hit[4]),hit[5],int(hit[6])))
    assert index==8 and all(acts)
    with tempfile.TemporaryDirectory() as w:
      with sqlite3.connect(Path(w)/"normal.db") as db:
       db.execute(ddl)
       for i,seq in enumerate(acts):
        db.execute("DELETE FROM History")
        for op,cid,key,pos in seq:
         if op=="delete":db.execute(delete,{"cid":cid,"key":key})
         else: db.execute("INSERT OR REPLACE INTO History(`key`,revSort,revPlay,createTime,opening,ending,position,duration,speed,scale,cid) VALUES(?,0,0,1,0,0,?,60000,1.0,0,?)",(key,pos,cid))
        got=db.execute("SELECT cid,`key`,position FROM History ORDER BY cid,`key`").fetchall()
        expected=(
          [(1,"B",9000),(2,"OTHER",4500)] if i<4 else
          [(1,"A",27000)] if i==4 else [] if i==5 else
          [(1,"A",1200)] if i==6 else [(1,"A",12300)] if i==7 else [(1,"A",4300)])
        if name=="stock" and (i<4 or i==5):
          expected=sorted(expected+[(1,"A",-99 if i==1 else 3000 if i==5 else 12000)])
        assert got==expected,(name,i,got,expected)
    print(f"TV_INCOGNITO_REAL_SQLITE {name} 9/9 against exact Room36 DDL and DAO delete")
