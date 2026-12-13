# SPDX-License-Identifier: GPL-3.0-only
"""Lease a history row to its visible configuration; dispatch Down during layout.
Compiles actual Leanback listener, Home handlers and History.delete. The views,
adapter and database are local recording doubles, not a device or a Room test.
Replays restoration, permission decisions and late external file callbacks too.
"""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
tv = src / "leanback/java/com/fongmi/android/tv/ui"
base = src / "main/java/com/fongmi/android/tv"
home = (tv / "activity/HomeActivity.java").read_text(encoding="utf-8")
presenter = (tv / "presenter/HistoryPresenter.java").read_text(encoding="utf-8")
history = (base / "bean/History.java").read_text(encoding="utf-8")
keys = (base / "utils/KeyUtil.java").read_text(encoding="utf-8")


def methods(source, *patterns):
    result = []
    for pattern in patterns:
        matches = re.findall(r"(?ms)^    (?:public|private|protected) (?:static )?\w+ " +
                             pattern + r" \{.*?^    \}", source)
        if len(matches) != 1:
            raise ValueError((pattern, len(matches)))
        result.append(matches[0])
    return "\n".join(result)


def project():
    guards = [r"isCurrentHistory\((?:HistoryPresenter source, )?History item\)"] if "boolean isCurrentHistory(" in home else []
    interface = presenter[presenter.index("    public interface OnClickListener"):].split("\n    }", 1)[0]
    return """
import java.util.*;
import java.util.function.*;
class HomeControls {
    static class KeyEvent {
        static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_MENU=82,KEYCODE_DPAD_UP=19,
            KEYCODE_DPAD_DOWN=20,KEYCODE_CHANNEL_DOWN=167,KEYCODE_PAGE_DOWN=93,KEYCODE_MEDIA_NEXT=87;
        int code,action;
        KeyEvent(int c,int a){code=c;action=a;}
        int getAction(){return action;}
        int getKeyCode(){return code;}
    }
    static class KeyUtil {
""" + methods(keys, *(name + r"\(KeyEvent event\)" for name in
                     ("isActionDown", "isActionUp", "isMenuKey", "isDownKey"))) + """
    }
    static class View {
        View first;
        int calls;
        boolean accepts;
        Predicate<View> hold;
        Consumer<View> click;
        void setOnLongClickListener(Predicate<View> listener){hold=listener;}
        void setOnClickListener(Consumer<View> listener){click=listener;}
        View getChildAt(int index){expect(index==0);return first;}
        boolean requestFocus(){calls++;return accepts;}
    }
    static class Binding {
        final View title=new View(),recycler=new View();
    }
    static class Base {
        int fallback;
        boolean handled;
        boolean dispatchKeyEvent(KeyEvent event){fallback++;return handled;}
    }
    static class R {static class string {static final int home_history=1,home_recommend=2;}}
    static class FuncPresenter {FuncPresenter(Home h){}}
    static class BaseDiffCallback<T>{}
    static class ListRow {ListRow(ArrayObjectAdapter a){}}
    static class ArrayObjectAdapter extends ArrayList<Object> {
        ArrayObjectAdapter(Object presenter){}
        void removeItems(int index,int n){subList(index,index+n).clear();}
        void setItems(List<History> items,BaseDiffCallback<History> cb){clear();addAll(items);}
        void notifyArrayItemRangeChanged(int start,int size){}
    }
    static class HistoryPresenter {
        final OnClickListener listener;
        boolean delete;
        HistoryPresenter(OnClickListener l){listener=l;}
""" + interface + "\n    }\n" + methods(presenter, r"isDelete\(\)", r"setDelete\(boolean delete\)",
                                         r"setClickListener\(View root, History item\)") + """
    }
    static class VodConfig {static int cid;static int getCid(){return cid;}}
    static class AppDatabase {
        static final AppDatabase db=new AppDatabase();
        static AppDatabase get(){return db;}
        AppDatabase getHistoryDao(){return this;}
        AppDatabase getTrackDao(){return this;}
        final List<String> calls=new ArrayList<>();
        void delete(int cid,String key){calls.add("record:"+cid+":"+key);}
        void delete(String key){calls.add("track:"+key);}
        void delete(int cid){calls.add("clear:"+cid);}
    }
    static class Task {static void executeSerial(Runnable r){r.run();}}
    static class History {
        static List<History> rows;
        static List<History> get(){return rows;}
        int cid;
        String key;
        History(int id,String k){cid=id;key=k+":"+id;}
        String getSiteKey(){return "site";}
        String getVodId(){return key;}
        String getVodName(){return "title";}
        String getVodPic(){return "pic";}
""" + methods(history, r"getCid\(\)", r"getKey\(\)", r"delete\(\)", r"clear\(int cid\)",
              r"delete\(int cid\)", r"equals\(@Nullable Object obj\)").replace("@Nullable ", "") + """
    }
    static class VideoActivity {
        static void start(Home h,String site,String id,String name,String pic){h.opened=id;}
    }
    static class Home extends Base implements HistoryPresenter.OnClickListener {
        Binding mBinding=new Binding();
        View focus;
        View getCurrentFocus(){return focus;}
        int menus;
        void showDialog(){menus++;}
        String opened;
        ArrayObjectAdapter mAdapter=new ArrayObjectAdapter(null),mHistoryAdapter,mFuncAdapter;
        HistoryPresenter mPresenter;
        Home(){setAdapter();}
        View bind(History item){
            View v=new View();mPresenter.setClickListener(v,item);return v;
        }
""" + methods(home, r"setAdapter\(\)", r"getHistory\(boolean renew\)", r"setHistoryDelete\(boolean delete\)",
              r"getHistoryIndex\(\)", r"getRecommendIndex\(\)", r"clearHistory\((?:int cid)?\)",
              r"onItemClick\(History item\)", r"onItemDelete\(History item\)", r"onLongClick\((?:History item)?\)",
              r"dispatchKeyEvent\(KeyEvent event\)", *guards) + """
    }
    static int total,pass;
    static final List<String> writes=AppDatabase.db.calls;
    static void expect(boolean result){if(!result)throw new AssertionError();}
    static void test(String name,Runnable r){
        total++;writes.clear();
        try{r.run();pass++;}
        catch(AssertionError|RuntimeException e){System.out.println("FAIL "+name+" "+e);}
    }
    public static void main(String[] args){
        for(boolean title:List.of(false,true))for(int code:List.of(20,167,93,87,82,19))
        for(int action:List.of(0,1))for(int state:List.of(-1,0,1))for(boolean handled:List.of(false,true))
            test("title="+title+" key="+code+"/"+action+" row="+state+" fallback="+handled,()->{
                Home h=new Home();
                h.handled=handled;h.focus=title?h.mBinding.title:h.mBinding.recycler;
                View row=new View();row.accepts=state==1;
                if(state>=0)h.mBinding.recycler.first=row;
                boolean targeted=title && action==0 && code!=82 && code!=19 && state>=0;
                expect(h.dispatchKeyEvent(new KeyEvent(code,action))==(targeted?row.accepts:handled));
                expect(row.calls==(targeted?1:0) && h.fallback==(targeted?0:1));
                expect(h.menus==((code==82 && action==1)?1:0));
            });
        for(boolean from:List.of(false,true))for(boolean to:List.of(false,true))
        for(boolean resize:List.of(false,true))for(boolean switched:List.of(false,true))
            test("rows "+from+"->"+to+" resize="+resize+" switch="+switched,()->{
                Home h=new Home();VodConfig.cid=1;
                History initial=new History(1,"a");
                History.rows=from?List.of(initial):List.of();h.getHistory(false);
                if(from)expect(h.bind(initial).hold.test(null));
                if(switched)VodConfig.cid=2;
                History.rows=to?List.of(new History(VodConfig.cid,"a")):List.of();h.getHistory(resize);
                expect(h.mHistoryAdapter.size()==(to?1:0) && h.mAdapter.size()==(to?4:3));
                expect(h.getRecommendIndex()==h.mAdapter.size() && h.getHistoryIndex()==2);
                expect(h.mPresenter.isDelete()==(from && to && !resize && !switched));
                expect(writes.isEmpty());
            });
        for(String step:List.of("current","pending","replaced","expired","cleared","renewed"))
        for(String action:List.of("open","delete","clear","enter"))
            test(step+" "+action,()->{
                Home h=new Home();VodConfig.cid=1;
                History item=new History(1,"a");
                History.rows=List.of(item);h.getHistory(false);
                View v=h.bind(item);
                if(action.equals("delete")||action.equals("clear"))expect(v.hold.test(v));
                switch(step){
                    case "pending" -> VodConfig.cid=2;
                    case "renewed" -> h.getHistory(true);
                    case "replaced" -> {VodConfig.cid=2;History.rows=List.of(new History(2,"a"));h.getHistory(false);}
                    case "expired" -> {History.rows=List.of();h.getHistory(false);}
                    case "cleared" -> {History.rows=List.of(new History(1,"b"));h.getHistory(false);}
                }
                boolean current=step.equals("current"),before=h.mPresenter.isDelete();
                if(action.equals("clear")||action.equals("enter"))expect(v.hold.test(v));else v.click.accept(v);
                if(!current){
                    expect(h.opened==null && writes.isEmpty() && before==h.mPresenter.isDelete());
                    expect(h.getRecommendIndex()==h.mAdapter.size());
                }else switch(action){
                    case "delete" -> expect(writes.equals(List.of("record:1:a:1","track:a:1")) && h.mAdapter.size()==3);
                    case "clear" -> expect(writes.equals(List.of("clear:1")) && h.mAdapter.size()==3);
                    case "open" -> expect(writes.isEmpty() && "a:1".equals(h.opened));
                    case "enter" -> expect(writes.isEmpty() && h.mPresenter.isDelete());
                }
            });
        System.out.println("TV_HOME_CONTROLS "+pass+"/"+total+" host only");
        if(pass!=total)System.exit(1);
    }
}
"""



def action_project():
    external = (base / "playback/ExternalPlayback.java").read_text(encoding="utf-8")
    def emit(source, names):
        return methods(source, *(name + r"\([^\n]*\)" for name in names))
    ownership = emit(external, ["ownsRequest"]) if "boolean ownsRequest(" in external else ""
    return """
import java.util.*;
import java.util.function.*;
class HomeActions {
    @interface NonNull {}
    static class Intent {
        static final String ACTION_SEND="SEND",ACTION_SEARCH="SEARCH",ACTION_VIEW="VIEW";
        final String action;
        final boolean forward;
        final Uri uri;
        Intent(String a,boolean f,Uri u){action=a;forward=f;uri=u;}
        Intent(Intent src){this(src.action,src.forward,src.uri);}
        Intent(Activity a,Class<?> cls){this("launch",false,null);}
        String getAction(){return action;}
        String getType(){return "";}
        String getStringExtra(String key){return "query";}
        boolean getBooleanExtra(String key,boolean fallback){return forward;}
        Intent putExtra(String key,boolean b){return this;}
        Intent setDataAndType(Uri u,String t){return this;}
    }
    record Uri(String getScheme,boolean playlist){}
    static class Bundle {
        boolean handled;
        void putBoolean(String key,boolean v){handled=v;}
        boolean getBoolean(String key){return handled;}
    }
    static class Activity {
        boolean finishing,destroyed;
        Intent current;
        int finishes,launches,forwards,searches,results;
        protected void onNewIntent(Intent intent){}
        protected void onSaveInstanceState(Bundle out){}
        protected void onActivityResult(int req,int result,Intent data){}
        void setResult(int result,Intent data){results++;}
        void setIntent(Intent value){current=value;}
        Intent getIntent(){return current;}
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
        void finish(){finishes++;finishing=true;}
        void startActivity(Intent player){launches++;}
        void startActivityForResult(Intent i,int code){if(code!=1002)throw new AssertionError();forwards++;}
    }
    static class FragmentActivity extends Activity {}
    static class Util {static boolean isLeanback(){return true;}}
    static class SearchManager {static final String QUERY="q";}
    static class TextUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
    static class SearchActivity {static void start(Activity a,String keyword){a.searches++;}}
    static class LiveActivity {static void start(Activity a){a.launches++;}}
    static class Notify {static void show(String s){notices++;}}
    static class PermissionUtil {
        static void requestFile(Activity a,Consumer<Boolean> f){permission=f;}
    }
    static class ContentResolver {static final String SCHEME_FILE="file";}
    static class FileChooser {
        static boolean isFileSource(Uri u){return true;}
        static boolean isLiveSource(Intent i){return i.uri.playlist();}
        static boolean persistReadPermission(Intent i,Uri u){persists++;return true;}
        static void getFileUri(Uri u,Consumer<Uri> f,Runnable fail){file=f;failure=fail;reads++;}
    }
    static class FileUtil {static String getDisplayName(Uri u){return "fixture";}}
    static class UrlUtil {static String toLocalUrl(Uri u){return "local";}}
    static class SiteApi {static final String LOCAL="test";}
    static class ExternalPlayback {
        static final String FORWARD_RESULT="forward";
        static final int REQUEST_CODE=1002;
        static Uri getSourceUri(Intent i){opens++;return i.uri;}
        static void openSharedText(Activity a,Intent i){throw new AssertionError();}
        static void openText(Activity a,String s,Intent i){throw new AssertionError();}
        static void start(Activity a,String k,String id,String name,Intent source){
            launch(a,new Intent(source),source.getBooleanExtra(FORWARD_RESULT,false));
        }
""" + emit(external, ["open","openFile","startFile","finishForwarded","launch"]) + ownership + """
    }
    static class Config {static Config find(String s,int t){finds++;return new Config();}}
    static class Callback {public void success(){}public void error(String s){}}
    static class LiveConfig {
        static void load(Config c, Callback done){loads++;callback=done;}
        static boolean isEmpty(){return false;}
    }
    static class HomeActivity extends FragmentActivity {
        static final String STATE_ACTION_HANDLED="handled";
        Intent pendingAction;
        boolean actionReady;
        Activity getActivity(){return this;}
        void showContent(){}
        void restore(Bundle savedInstanceState){
""" + next(s for s in home.splitlines() if "STATE_ACTION_HANDLED" in s and "pendingAction = getIntent()" in s) + """
        }
""" + emit(home, ["onNewIntent","onSaveInstanceState","onActivityResult","checkAction",
                  "onConfigReady","consumeAction","loadLive"]) + """
    }
    static Consumer<Boolean> permission;
    static Consumer<Uri> file;
    static Runnable failure;
    static Callback callback;
    static int persists,opens,reads,finds,loads,notices,total,passed;
    static void check(boolean b){if(!b)throw new AssertionError();}
    static void scenario(String action,boolean forward,String when,String retire,boolean ok){
        permission=null;file=null;failure=null;callback=null;persists=opens=reads=finds=loads=notices=0;
        boolean playlist=!when.equals("video");
        Uri u=new Uri(when.equals("grant")||!playlist?"file":"content",playlist);
        Intent source=new Intent(action,forward,u);
        HomeActivity a=new HomeActivity();a.setIntent(source);a.restore(null);
        Bundle before=new Bundle();a.onSaveInstanceState(before);check(!before.handled);
        HomeActivity b=new HomeActivity();b.setIntent(source);b.restore(before);
        b.onConfigReady();b.consumeAction();
        if(when.equals("config"))file.accept(u);
        var oldGrant=permission;var oldFile=file;var oldFailure=failure;var oldLoad=callback;
        switch(retire){
            case "search" -> b.onNewIntent(new Intent(Intent.ACTION_SEARCH,false,null));
            case "same" -> b.onNewIntent(new Intent(source));
            case "finish" -> b.finishing=true;
            case "destroy" -> b.destroyed=true;
        }
        boolean active=retire.equals("current");
        switch(when){
            case "grant","video" -> oldGrant.accept(ok);
            case "resolve" -> {if(ok)oldFile.accept(u);else oldFailure.run();}
            case "config" -> {if(ok)oldLoad.success();else oldLoad.error("fixture");}
        }
        check(b.searches==(retire.equals("search")?1:0));
        check(reads==(u.getScheme().equals("content")?(retire.equals("same")?2:1):active&&when.equals("grant")&&ok?1:0));
        check(finds==loads && loads==(when.equals("config")||active&&when.equals("resolve")&&ok?1:0));
        check(persists==(!playlist&&active&&ok?1:0));
        check(b.launches==(active&&ok&&(!playlist||when.equals("config"))&&!forward?1:0));
        check(b.forwards==(active&&ok&&(!playlist||when.equals("config"))&&forward?1:0));
        check(b.finishes==(active&&!ok&&forward?1:0));
        check(notices==(active&&!ok&&when.equals("config")?1:0));
        Bundle after=new Bundle();b.onSaveInstanceState(after);check(after.handled);
        HomeActivity c=new HomeActivity();c.setIntent(source);c.restore(after);c.onConfigReady();
        check(opens==(retire.equals("same")?2:1));
        check(c.pendingAction==null&&c.launches==0&&c.forwards==0&&c.searches==0);
        if(b.forwards==1){
            b.onActivityResult(101,1,source);check(b.results==0&&b.finishes==0);
            b.onActivityResult(1002,1,source);check(b.results==1&&b.finishes==1);
        }
    }
    public static void main(String[] args){
        for(String action:List.of(Intent.ACTION_SEND,Intent.ACTION_VIEW))
        for(boolean forward:List.of(false,true))
        for(String when:List.of("video","grant","resolve","config"))
        for(String retire:List.of("current","search","same","finish","destroy"))
        for(boolean ok:List.of(false,true)){
            total++;
            try{scenario(action,forward,when,retire,ok);passed++;}
            catch(AssertionError | RuntimeException e){
                System.out.println("FAIL "+action+"/"+forward+"/"+when+"/"+retire+"/"+ok+" "+e.getStackTrace()[1]);
            }
        }
        System.out.println("TV_HOME_EXTERNAL "+passed+"/"+total+" host only");
        if(passed!=total)System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    source = work / "HomeControls.java"
    source.write_text(project(), encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-d", str(work), str(source)], check=True)
    subprocess.run(["java", "-cp", str(work), "HomeControls"], check=True)
    source = work / "HomeActions.java"
    source.write_text(action_project(), encoding="utf-8")
    subprocess.run(["java", str(source)], check=True)
