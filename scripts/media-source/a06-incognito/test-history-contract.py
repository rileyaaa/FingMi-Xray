"""Exercise the exact 593 VOD history policy against in-memory synthetic data and real SQLite."""
import hashlib,re,sqlite3,subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

D=Path(__file__).resolve().parents[3]
PIN="14831896ec3242aff89f9df4ac90469ec7d2d75f"
P="com/fongmi/android/tv/"
S={
 "android/text/TextUtils.java":'package android.text; public class TextUtils { public static boolean isEmpty(CharSequence s){return s==null || s.length()==0;} }',
 "androidx/media3/common/C.java":"package androidx.media3.common; public class C {public static final long TIME_UNSET=-9223372036854775807L;}",
 P+"api/config/VodConfig.java":"package com.fongmi.android.tv.api.config; public class VodConfig {public static int cid=7;public static int getCid(){return cid;}}",
 P+"bean/Episode.java":'''package com.fongmi.android.tv.bean;
 public record Episode(String name,String url) {public String getName(){return name;}public String getUrl(){return url;}
 public boolean matchesName(Episode other){return name.equals(other.name);} }''',
 P+"bean/Flag.java":'''package com.fongmi.android.tv.bean; import java.util.List;
 public record Flag(String getFlag,List<Episode> getEpisodes) {}''',
 P+"bean/Vod.java":'''package com.fongmi.android.tv.bean; import java.util.List;
 public record Vod(String getName,String getPic) { public void checkName(String prior) {} public List<Flag> getFlags(){return List.of();}}''',
 P+"event/RefreshEvent.java":'''package com.fongmi.android.tv.event;
 public class RefreshEvent {public static int count;public static void history(){count++;}}''',
 P+"setting/Setting.java":'''package com.fongmi.android.tv.setting;
 public class Setting {public static boolean mode; public static boolean isIncognito(){return mode;} }''',
 P+"utils/SourceUrl.java":'''package com.fongmi.android.tv.utils;
 public class SourceUrl {public static boolean isResolved(String s){return s.startsWith("http:");}
 public static boolean same(String a,String b){return a.equals(b);} }''',
 "com/github/catvod/utils/Task.java":'''package com.github.catvod.utils;
 import java.util.ArrayDeque;
 public class Task {
    public static final ArrayDeque<Runnable> WORK=new ArrayDeque<>();
    public static void executeSerial(Runnable r){WORK.add(r);}
    public static void flush(){while(!WORK.isEmpty())WORK.removeFirst().run();}
 }''',
 P+"bean/History.java":r'''
 package com.fongmi.android.tv.bean;
 import java.util.*;
 import com.fongmi.android.tv.api.config.VodConfig;
 public class History {
   private static final Map<String,History> map=new HashMap<>();
   public static int deletes,saves;
   private String key="",name="",pic="",remark="",flag="",url="";
   private int cid; private long time,pos=-1,dur=-1;
   public static History find(String k){return lookup(VodConfig.getCid(),k);}
   public static History lookup(int c,String k){var e=map.get(c+":"+k);return e==null?null:e.copy();}
   public void setKey(String k){key=k;} public String getKey(){return key;}
   public void setCid(int c){cid=c;} public void setVodRemarks(String s){remark=s;}
   public String getVodName(){return name;} public void setVodName(String s){name=s;} public void setVodPic(String s){pic=s;}
   public void findEpisode(List<Flag> ignored){}
   public History delete(){deletes++; map.remove(cid+":"+key);System.out.println("DELETE "+cid+" "+key);return this;}
   public History merge(){return this;}
   public void save(){map.put(cid+":"+key,copy());saves++;System.out.println("SAVE "+cid+" "+key+" "+pos+" "+dur);}
   public boolean canSave(){return pos>=0&&dur>0;} public boolean canScheduleSave(){return true;}
   public void markSaveScheduled(){} public void setCreateTime(long t){time=t;}
   public void setPosition(long p){pos=p;} public void setDuration(long d){dur=d;}
   public long getPosition(){return pos;}
   public void setVodFlag(String value){flag=value;} public String getVodFlag(){return flag;}
   public void setEpisodeUrl(String v){url=v;} public String getEpisodeUrl(){return url;}
   public Episode getEpisode(){return new Episode(remark,url);}
   public History copy(){
      var h=new History();h.key=key;h.name=name;h.pic=pic;h.remark=remark;
      h.flag=flag;h.url=url;h.cid=cid;h.time=time;h.pos=pos;h.dur=dur;return h;
   }
 }''',
 "IncognitoContract.java":r'''
 import com.fongmi.android.tv.api.config.VodConfig;
 import com.fongmi.android.tv.bean.*;
 import com.fongmi.android.tv.playback.vod.VodHistoryPolicy;
 import com.fongmi.android.tv.setting.Setting;
 import com.fongmi.android.tv.event.RefreshEvent;
 import com.github.catvod.utils.Task;

 public class IncognitoContract {
    static int n;
    static final VodHistoryPolicy policy=new VodHistoryPolicy();
    static void check(boolean yes,String step){n++;if(!yes)throw new AssertionError(step);}
    static History open(String key,History old){return policy.findOrCreate(key,"Episode 2",new Vod(key,"synthetic"),old);}
    static void watched(String k,long p){var h=open(k,null);policy.saveProgress(h,true,1000,p,48000);Task.flush();}
    public static void main(String[] args){
       watched("A",6000);watched("B",8000);
       check(History.find("A").getPosition()==6000&&History.find("B").getPosition()==8000,"ordinary controls");
       VodConfig.cid=9;watched("A",9000);VodConfig.cid=7;
       check(RefreshEvent.count==3&&History.deletes==0,"known clean start");
       int before=History.saves, events=RefreshEvent.count;
       Setting.mode=true;
       History a=open("A",null);
       check(History.find("A")==null,"known prior same title removed in incognito");
       check(History.find("B")!=null,"unvisited control survives");
       check(History.lookup(9,"A").getPosition()==9000,"other profile history remains");
       policy.save(a,true);policy.saveProgress(a,true,1005,7000,48000);policy.saveVisit(a,true,1006);
       policy.saveDiscVisit(a,true,1006);policy.saveCurrent(a,true);policy.updateProgress(a,1007,9000,48000);
       check(Task.WORK.isEmpty(),"incognito writes must not enqueue");
       check(History.saves==before&&RefreshEvent.count==events,"silent privacy path");
       History c=open("C",a);
       check("C".equals(c.getKey()),"reuse binds current item");
       check(History.find("C")==null&&History.deletes==2,"new C remains absent");
       policy.saveProgress(c,true,1010,8500,48000);Task.flush();
       check(History.find("C")==null&&History.find("B").getPosition()==8000,"non-visited B unmodified");
       check(History.lookup(9,"A")!=null,"other profile retained after second clip");
       Setting.mode=false;watched("C",12000);
       check(History.find("C").getPosition()==12000,"same clip becomes durable after exit incognito");
       check(History.find("A")==null&&History.find("B")!=null,"no resurrection or wide clearing");
       check(History.saves==before+1&&RefreshEvent.count==events+1,"exact subsequent write/publication");
       System.out.println("CHECKS "+n);
    }
 }'''
}
def jrun(source,folder):
    q=folder/"classes"; q.mkdir()
    files={**S,P+"playback/vod/VodHistoryPolicy.java":source}
    src=[]
    for n,v in files.items():
        p=folder/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v);src.append(str(p))
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(q),*src],check=True,timeout=25)
    return subprocess.run(["java","-cp",str(q),"IncognitoContract"],text=True,capture_output=True,timeout=10)
def sql(receipt):
    c=sqlite3.connect(":memory:")
    c.execute("CREATE TABLE History (cid INTEGER NOT NULL, key TEXT NOT NULL, position INTEGER, duration INTEGER, PRIMARY KEY(cid,key))")
    for row in receipt.splitlines():
        if m:=re.fullmatch(r"SAVE ([0-9]+) ([A-C]) ([0-9]+) ([0-9]+)",row):
            cid,key,pos,dur=m.groups()
            c.execute('INSERT OR REPLACE INTO History VALUES (?,?,?,?)',(int(cid),key,int(pos),int(dur)))
        elif m:=re.fullmatch(r"DELETE ([0-9]+) ([A-C])",row):
            cid,key=m.groups()
            c.execute('DELETE FROM History WHERE cid = :cid AND `key` = :key',{"cid":int(cid),"key":key})
        elif row!="CHECKS 14":
            raise AssertionError("unexpected synthetic assertion line")
    assert c.execute("SELECT cid,key,position,duration FROM History ORDER BY cid,key").fetchall()==[(7,"B",8000,48000),(7,"C",12000,48000),(9,"A",9000,48000)]
def main():
    q=(D/"app/src/main/java/com/fongmi/android/tv/playback/vod/VodHistoryPolicy.java").read_bytes()
    assert hashlib.sha1(f"blob {len(q)}\0".encode()+q).hexdigest()==PIN
    s=q.decode()
    variants={"stock":s,
              "failed-to-remove-visited-row":s.replace("if (Setting.isIncognito()) history.delete();",""),
              "accidental-save":s.replace("if (history == null || !history.canSave() || Setting.isIncognito()) return;",
                                         "if (history == null || !history.canSave()) return;")}
    with TemporaryDirectory(prefix="a06-synthetic-incognito-") as w:
        for name,src in variants.items():
            home=Path(w)/name;home.mkdir()
            p=jrun(src,home)
            if name=="stock":
                if p.returncode:raise AssertionError(p.stderr)
                sql(p.stdout)
                print("A06_INCOGNITO_EXACT_593_HOST 14/14; exact source, JVM doubles and synthetic real SQLite final set")
            else:
                expected="known prior same title removed in incognito" if name.startswith("failed") else "incognito writes must not enqueue"
                assert p.returncode!=0 and expected in p.stderr
                print("A06_INCOGNITO_NEGATIVE_REFUSED",name)
if __name__=="__main__":main()
