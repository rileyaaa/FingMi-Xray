"""JVM regression through the exact current 593 TV chooser/result entry; no Android or network."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
TV_BLOB="1b2ad7c5157bfc743d38417270a93191ad7e0cfd"
BASE_BLOB="8980425c49f798607c542856335241257662ca01"
INTENT_BLOB="4b982136dbfe545aa842a409e936a098bd1b3482"

def source(path, blob):
    body=path.read_bytes()
    if hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()!=blob:
        raise ValueError("P10_PROJECTION_REQUIRES_EXACT_STOCK_SOURCE")
    return body.decode()

def method(body, decl):
    prefix="    "+decl
    lines=body.splitlines()
    starts=[k for k,line in enumerate(lines) if line.startswith(prefix+"(")]
    if len(starts)!=1:raise ValueError("P10_PROJECTION_DECLARATION")
    a,=starts
    ends=[k for k in range(a+1,len(lines)) if lines[k]=="    }"]
    if not ends:raise ValueError("P10_PROJECTION_DECLARATION")
    return "\n".join(lines[a:ends[0]+1])

STUBS={
"android/os/Bundle.java":'''package android.os;
public class Bundle extends java.util.HashMap<String,Object> {
    public String getString(String k,String def) {Object v=get(k);return v instanceof String s?s:def;}
    public void putString(String k,String v){put(k,v);}
}''',
"android/net/Uri.java":'''package android.net;
public record Uri(String value) {public static Uri parse(String value){return new Uri(value);}}''',
"android/content/ComponentName.java":'''package android.content; public record ComponentName(String pkg,String name) {}''',
"android/content/Intent.java":'''package android.content;
import android.net.Uri;
import android.os.Bundle;
public class Intent {
    public static final String ACTION_VIEW="android.intent.action.VIEW", ACTION_SEND="android.intent.action.SEND", EXTRA_TEXT="text", EXTRA_EXCLUDE_COMPONENTS="excluded";
    public static final int FLAG_ACTIVITY_NEW_TASK=2, FLAG_GRANT_READ_URI_PERMISSION=1;
    public final String action;public Uri uri;public String type;public Intent target;
    public final Bundle extras=new Bundle();
    public Intent(){this("");} public Intent(String action){this.action=action;}
    public Intent addFlags(int flags){return this;}
    public Intent putExtra(String key,Object value){extras.put(key,value);return this;}
    public void setType(String value){type=value;}
    public void setDataAndType(Uri d,String value){uri=d;type=value;}
    public Bundle getExtras(){return extras;}
    public static Intent createChooser(Intent raw,CharSequence title){Intent x=new Intent("chooser");x.target=raw;return x;}
}''',
"android/content/pm/ResolveInfo.java":'''package android.content.pm;
public class ResolveInfo {
    public static class ActivityInfo {public String packageName,name;}
    public final ActivityInfo activityInfo=new ActivityInfo();
    ResolveInfo(String p,String n){activityInfo.packageName=p;activityInfo.name=n;}
}''',
"android/content/pm/PackageManager.java":'''package android.content.pm;
import android.content.Intent;
public class PackageManager {
    public static final int MATCH_DEFAULT_ONLY=1;
    public java.util.List<ResolveInfo> queryIntentActivities(Intent i,int flags){
        if(flags!=MATCH_DEFAULT_ONLY||!Intent.ACTION_VIEW.equals(i.action))throw new IllegalStateException();
        return java.util.List.of(new ResolveInfo("com.fongmi.android.tv","Internal"),new ResolveInfo("org.fingmi593.p10atlas","Fixture"));
    }
}''',
"android/app/Activity.java":'''package android.app;
import android.content.Intent;
public class Activity {
    public static final int RESULT_OK=-1,RESULT_CANCELED=0;
    public int requests,request,superCalls;public Intent launched;
    public void startActivity(Intent i){throw new AssertionError("wrong entry");}
    public void startActivityForResult(Intent i,int k){requests++;launched=i;request=k;}
    protected void onActivityResult(int request,int result,Intent data){superCalls++;}
}''',
"com/fongmi/android/tv/App.java":'''package com.fongmi.android.tv;
public class App {
    public static final java.util.ArrayDeque<Runnable> tasks=new java.util.ArrayDeque<>();
    public static void post(Runnable task){tasks.add(task);}
    public static App get(){return new App();}
    public String getPackageName(){return "com.fongmi.android.tv";}
    public android.content.pm.PackageManager getPackageManager(){return new android.content.pm.PackageManager();}
}''',
"com/fongmi/android/tv/utils/FileUtil.java":'''package com.fongmi.android.tv.utils;
public class FileUtil {public static android.net.Uri getShareUri(String s){throw new AssertionError("fixture must be loopback");}}''',
}

TV_ENV='''package org.fingmi593.p10atlas;
import android.app.Activity;
import android.content.*;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.playback.PlaybackIntent;
import java.util.*;
@interface Nullable {}
class Base extends Activity {
    boolean finishing,destroyed,nativeCurrent=true,source=true,redirect;
    final PlayerManager player=new PlayerManager();final Service service=new Service();
    boolean isFinishing(){return finishing;}boolean isDestroyed(){return destroyed;}
    boolean isNativePlaybackCurrent(){return nativeCurrent;}boolean hasPlaybackSource(){return source;}
    PlayerManager player(){return player;} Service service(){return service;}
    void setRedirect(boolean v){redirect=v;} public void onChoose(){}
    static class PlayerManager {
        final List<Long> seeks=new ArrayList<>();
        boolean seekable=true;String document="episode-one";long position=16000;
        public String getUrl(){return "http://127.0.0.1:37113/atlas-ep01.mp4";}
        public Map<String,String> getHeaders(){return Map.of();}
        public boolean isVod(){return true;}
        String getDocumentId(){return document;}
        String getMediaTitle(){return Contract.TITLE;}
        long getPosition(){return position;}
        boolean canSeek(){return seekable;}
        void seekTo(long p){seeks.add(p);}
    }
    static class Service {int next;void dispatchNext(){next++;}}
    BASE_METHOD
}
class Tv extends Base {
    private String externalDocumentId;
    TV_METHODS
}
class FixturePlayer {
    boolean ready=true,focused=true,finished=false;int result;
    Intent answer;
    boolean isFinishing(){return finished;} boolean hasWindowFocus(){return focused;}
    void setResult(int r,Intent i){result=r;answer=i;} void finish(){finished=true;}
    static final int RESULT_OK=Activity.RESULT_OK;
    FIXTURE_METHOD
    Intent choose(Contract.Choice c){returnChoice(c);return answer;}
}
public class Projection {
    static int n;
    static void ok(boolean a) {if(!a)throw new AssertionError("P10 exact boundary #"+(n+1));n++;}
    static Tv open(){
        Tv t=new Tv();t.onChoose();
        if(t.launched==null||t.launched.target==null)throw new AssertionError("Missing chooser");
        return t;
    }
    static void answer(Tv t,int code,Intent i){t.onActivityResult(1001,code,i);}
    static Intent result(String by,Object p){
        Intent i=new Intent().putExtra("end_by",by);
        if(p!=null)i.putExtra("position",p);return i;
    }
    public static void main(String[] args) {
        Tv t=open(); Intent target=t.launched.target;
        ok(t.requests==1&&t.request==1001&&t.redirect&&t.launched.action.equals("chooser"));
        ok(Arrays.equals((ComponentName[])t.launched.extras.get(Intent.EXTRA_EXCLUDE_COMPONENTS),
                new ComponentName[]{new ComponentName(Contract.TV,"Internal")}));
        ok(Contract.admit(Contract.TV,target.action,target.uri.value(),target.type,
           (Boolean)target.extras.get("return_result"),(String)target.extras.get("title"),
           (String[])target.extras.get("headers"))&&target.extras.get("position").equals(16000));
        t.onChoose();ok(t.requests==1);
        t.onActivityResult(1099,Activity.RESULT_OK,result("user",8800L));
        ok(t.player.seeks.isEmpty()&&t.superCalls==1);

        answer(t,Activity.RESULT_CANCELED,result("user",0));ok(t.player.seeks.isEmpty());
        t.onChoose();ok(t.requests==2);
        var keep=new FixturePlayer();
        answer(t,Activity.RESULT_OK,keep.choose(Contract.Choice.KEEP));
        ok(keep.finished&&keep.result==Activity.RESULT_OK&&t.player.seeks.isEmpty());

        t=open();var mark=new FixturePlayer();
        answer(t,Activity.RESULT_OK,mark.choose(Contract.Choice.MARK));
        ok(mark.answer.extras.get("position") instanceof Long&&t.player.seeks.equals(List.of(6200L)));
        t=open();var zero=new FixturePlayer();
        answer(t,Activity.RESULT_OK,zero.choose(Contract.Choice.ZERO));
        ok(zero.answer.extras.get("position") instanceof Integer&&t.player.seeks.equals(List.of(0L)));
        t=open();answer(t,Activity.RESULT_OK,result("user","0"));ok(t.player.seeks.isEmpty());
        t=open();answer(t,Activity.RESULT_OK,result("user",-1));ok(t.player.seeks.isEmpty());
        t=open();t.player.seekable=false;answer(t,Activity.RESULT_OK,result("user",6200L));ok(t.player.seeks.isEmpty());
        t=open();t.player.document="episode-two";answer(t,Activity.RESULT_OK,result("user",0));
        ok(t.player.seeks.isEmpty());t.onChoose();ok(t.requests==2);
        t=open();t.nativeCurrent=false;answer(t,Activity.RESULT_OK,result("user",0));ok(t.player.seeks.isEmpty());
        t=open();t.finishing=true;answer(t,Activity.RESULT_OK,result("user",0));ok(t.player.seeks.isEmpty());
        t=open();answer(t,Activity.RESULT_OK,result("playback_completion",0));ok(t.service.next==0&&t.player.seeks.isEmpty());
        App.tasks.remove().run();ok(t.service.next==1);
        t=open();answer(t,Activity.RESULT_OK,result("playback_completion",0));t.player.document="episode-two";
        App.tasks.remove().run();ok(t.service.next==0&&t.player.seeks.isEmpty());
        t=open();answer(t,Activity.RESULT_OK,result("playback_completion",0));t.onChoose();
        App.tasks.remove().run();ok(t.service.next==0&&t.requests==2);
        t=new Tv();t.nativeCurrent=false;t.onChoose();ok(t.requests==0&&!t.redirect);
        t=new Tv();t.source=false;t.onChoose();ok(t.requests==0&&!t.redirect);
        var obscured=new FixturePlayer();obscured.focused=false;
        ok(obscured.choose(Contract.Choice.ZERO)==null&&!obscured.finished);
        System.out.println("P10 exact stock + fixture chooser entry/result projection "+n+"/24; JVM ANDROID_NOT_RUN");
    }
}
'''

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("video","playback","intent"):
        p.add_argument("--"+arg,required=True,type=Path)
    a=p.parse_args()
    tv,base,request=(source(v,sha) for v,sha in ((a.video,TV_BLOB),(a.playback,BASE_BLOB),(a.intent,INTENT_BLOB)))
    tmp=TV_ENV.replace("BASE_METHOD",method(base,"protected boolean launchExternalPlayer")).replace(
        "TV_METHODS","\n".join(method(tv,x) for x in ("public void onChoose","private boolean ownsExternalResult",
                                                       "protected void onActivityResult"))).replace(
        "FIXTURE_METHOD",method((HERE/"PlayerActivity.java").read_text(),"private void returnChoice"))
    files={**STUBS,"com/fongmi/android/tv/playback/PlaybackIntent.java":request,
           "org/fingmi593/p10atlas/Contract.java":(HERE/"Contract.java").read_text(),
           "org/fingmi593/p10atlas/Projection.java":tmp}
    with tempfile.TemporaryDirectory(prefix="p10-exact-entry-") as root:
        d=Path(root); paths=[]
        for rel,data in files.items():
            f=d/rel; f.parent.mkdir(parents=True,exist_ok=True);f.write_text(data);paths.append(f)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-proc:none","-d",str(d/"out"),*map(str,paths)],check=True,timeout=15)
        subprocess.run(["java","-cp",str(d/"out"),"org.fingmi593.p10atlas.Projection"],check=True,timeout=10)

if __name__=="__main__":main()
