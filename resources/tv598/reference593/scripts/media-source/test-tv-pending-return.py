"""Host-only repeated recreation with real TV state and external-result parser."""
from pathlib import Path
import subprocess, tempfile
root=Path(__file__).resolve().parents[2]/'app/src'
tv=root/'leanback/java/com/fongmi/android/tv/ui/activity'
video=(tv/'VideoActivity.java').read_text()
parser=(root/'main/java/com/fongmi/android/tv/playback/PlaybackIntent.java').read_text()
def method(s,sig):
    i=s.index(sig)
    return s[i:s.index('\n    }',i)+6]
save=method(video,'protected void onSaveInstanceState(')
save=save[save.index('saveDetailCatalog(state);')+len('saveDetailCatalog(state);'):]
restore=video[video.index('if (savedInstanceState != null',video.index("boolean retired = closeIfCatalogRetired();",video.index("protected void initView("))):video.index('super.initView(savedInstanceState);')]
keys='\n'.join(x for x in video.splitlines() if 'private static final String STATE_EXTERNAL_' in x)
src="""package com.fongmi.android.tv.ui.activity;
import java.util.*;
import java.util.function.LongConsumer;
class Recreate {
 static class Bundle extends HashMap<String,Object>{
   String getString(String k){return (String)get(k);}
   String getString(String k,String d){return (String)getOrDefault(k,d);}
   void putString(String k,String v){put(k,v);}
 }
 record Intent(Bundle getExtras){}
 static class App{static Runnable task; static void post(Runnable r){task=r;}}
 static class Parser{ @PARSER@ }
 @KEYS@
 TvExternalResultOwner externalResult=new TvExternalResultOwner();
 boolean retired;
 boolean ownsDetailCatalog(){return !retired;}
 boolean isBindingOwner(){return false;}
 boolean ownsExternalResult(String doc){throw new AssertionError("no bound service");}
 boolean isFinishing(){return false;}
 boolean isDestroyed(){return false;}
 void save(Bundle state){ @SAVE@
 void restore(Bundle savedInstanceState){ @RESTORE@ }
 Recreate rotate(){
   Bundle state=new Bundle();save(state);
   for(Object v:state.values())check(v instanceof String && !v.toString().contains("private"));
   externalResult.retireDelivery();
   Recreate r=new Recreate();r.restore(state);return r;
 }
 static String id=UUID.randomUUID().toString();
 static void check(boolean ok){if(!ok)throw new AssertionError();}
 static Recreate waiting(String end,Object position,boolean ok){
   Recreate first=new Recreate();first.externalResult.start(id);
   Recreate r=first.rotate();var o=r.externalResult;
   var q=o.consume(ok);
   Bundle data=new Bundle();data.put("end_by",end);data.put("position",position);data.put("url","private");
   if(q!=null)Parser.onExternalResult(new Intent(data),()->o.queue(q,true,-1),p->o.queue(q,false,p));
   if(App.task!=null){App.task.run();App.task=null;}
   check(o.take(false,true,null)==null);return r;
 }
 static void run(long pos){
   Recreate r=waiting(pos<0?"playback_completion":"user",pos,true).rotate().rotate();
   var o=r.externalResult;check(!o.awaiting());var got=o.take(true,false,id);
   check(got!=null&&got.next()==(pos<0)&&got.position()==pos);
   check(o.take(true,false,id)==null&&r.rotate().externalResult.take(true,false,id)==null);
 }
 public static void main(String[] args){
   int lost=0;
   for(long p:new long[]{0,4200000000L,-1})try{run(p);}catch(AssertionError e){lost++;}
   System.out.println("lost="+lost+"/3");check(lost==0);
   for(var r:List.of(waiting("user",1,false),waiting("unknown",3,true),waiting("user",-1,true),waiting("user","2",true)))
     check(r.rotate().externalResult.take(true,false,id)==null);
   var wrong=waiting("user",7,true).rotate().externalResult;
   check(wrong.take(true,false,UUID.randomUUID().toString())==null&&wrong.take(true,false,id)==null);
   var retired=waiting("user",7,true);retired.externalResult.retireDelivery();
   check(retired.rotate().externalResult.take(true,false,id)==null);
   var old=new TvExternalResultOwner();old.start(id);var q=old.consume(true);old.start(id);
   check(!old.queue(q,true,-1)&&old.consume(false)==null);
   for(String bad:new String[]{"bad",id+":-1",id+":+1",id+":9223372036854775808",id+":url",id+":01"}){
     var o=new TvExternalResultOwner();o.restorePending(bad);check(o.take(true,false,id)==null&&!o.awaiting());
   }
   System.out.println("P10 host repeated rotation 3/3, invalid/cancel/owner 7/7, malformed 6/6");
 }
}"""
for k,v in [('SAVE',save),('RESTORE',restore),('KEYS',keys),('PARSER',method(parser,'public static void onExternalResult('))]:
    src=src.replace('@'+k+'@',v)
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'Recreate.java';p.write_text(src)
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options','-d',d,str(tv/'TvExternalResultOwner.java'),str(p)],check=True)
    subprocess.run(['java','-cp',d,'com.fongmi.android.tv.ui.activity.Recreate'],check=True)
