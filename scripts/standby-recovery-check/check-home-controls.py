# SPDX-License-Identifier: GPL-3.0-only
"""Lease a history row to its visible configuration; dispatch Down during layout.
Compiles actual Leanback listener, Home handlers and History.delete. The views,
adapter and database are local recording doubles, not a device or a Room test.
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
        matches = re.findall(r"(?ms)^    (?:public|private) (?:static )?\w+ " +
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


with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    source = work / "HomeControls.java"
    source.write_text(project(), encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-d", str(work), str(source)], check=True)
    subprocess.run(["java", "-cp", str(work), "HomeControls"], check=True)
