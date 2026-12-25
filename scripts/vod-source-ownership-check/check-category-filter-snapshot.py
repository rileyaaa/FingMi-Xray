# SPDX-License-Identifier: GPL-3.0-only
"""Replay TV category filter ownership and saved-screen delivery without network."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def method(path, name, signature=None, optional=False):
    text = path.read_text()
    marks = list(re.finditer(rf"(?m)^    (?:(?:public|private|protected) )?(?:static )?[\w<>, ?\[\].]+? {name}"
                             + (signature or r"\([^\n]*\)") + r" \{", text))
    if optional and not marks:
        return ""
    mark, = marks
    depth = 0
    for at in range(mark.end() - 1, len(text)):
        depth += (text[at] == "{") - (text[at] == "}")
        if depth == 0:
            return text[mark.start():at + 1]
    raise AssertionError(name)


STUBS = {
    "android/os/Parcelable": """public interface Parcelable {
        void writeToParcel(Parcel dest,int flags); int describeContents();
        interface Creator<T>{T createFromParcel(Parcel src); T[] newArray(int size);}
    }""",
    "android/os/Parcel": """public class Parcel {
        final java.util.List<Object> data=new java.util.ArrayList<>(); int pos;
        public void writeString(String s){data.add(s);} public String readString(){return (String)data.get(pos++);}
        public void writeByte(byte b){data.add(b);} public byte readByte(){return (Byte)data.get(pos++);}
        public void writeValue(Object v){data.add(v);} public Object readValue(ClassLoader loader){return data.get(pos++);}
        public void writeList(java.util.List<?> items){
            var all=new java.util.ArrayList<Parcel>();
            for(var item:items){var p=new Parcel();((Parcelable)item).writeToParcel(p,0);all.add(p);}
            data.add(all);
        }
        @SuppressWarnings("unchecked")
        public void readList(java.util.List dest,ClassLoader loader){
            for(var p:(java.util.List<Parcel>)data.get(pos++)) dest.add(com.fongmi.android.tv.bean.Value.CREATOR.createFromParcel(p));
        }
    }""",
    "android/os/Bundle": """public class Bundle {
        final java.util.Map<String,java.util.ArrayList<com.fongmi.android.tv.bean.Filter>> map = new java.util.HashMap<>();
        public void putParcelableArrayList(String k,java.util.ArrayList<com.fongmi.android.tv.bean.Filter> v){map.put(k,v);}
        public java.util.ArrayList<com.fongmi.android.tv.bean.Filter> getParcelableArrayList(String k){return map.get(k);}
        public void setClassLoader(ClassLoader loader){}
        public Bundle cross(){
            var next=new Bundle();
            for(var entry:map.entrySet()){
                var list=new java.util.ArrayList<com.fongmi.android.tv.bean.Filter>();
                for(var filter:entry.getValue()){
                    var p=new Parcel(); filter.writeToParcel(p,0);
                    list.add(com.fongmi.android.tv.bean.Filter.CREATOR.createFromParcel(p));
                }
                next.map.put(entry.getKey(),list);
            }
            return next;
        }
    }""",
    "android/text/TextUtils": "public class TextUtils { public static boolean isEmpty(String s){return s==null||s.isEmpty();} }",
    "androidx/annotation/Nullable": "public @interface Nullable {}",
    "com/fongmi/android/tv/App": "public class App { public static com.google.gson.Gson gson(){return new com.google.gson.Gson();} }",
    "com/fongmi/android/tv/impl/Diffable": "public interface Diffable<T> { boolean isSameItem(T o); boolean isSameContent(T o); }",
    "com/github/catvod/utils/Trans": "public class Trans { public static boolean pass(){return true;} public static String s2t(String input){return input;} }",
    "com/fongmi/android/tv/bean/Style": "public class Style { public static Style get(int land,int circle,float ratio){return new Style();} }",
    "com/fongmi/android/tv/bean/Result": """public record Result(java.util.List<Class> getTypes) {
        public Result cross() {
            var types=new java.util.ArrayList<Class>();
            // The product Result parcels only its list of Class values.
            for(var type:getTypes){
                var parcel=new android.os.Parcel();
                type.writeToParcel(parcel,0);
                types.add(Class.CREATOR.createFromParcel(parcel));
            }
            return new Result(types);
        }
    }""",
}

PROBE = """
import android.os.Bundle;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.bean.Class;
import java.util.*;

public final class CategoryFilterReplay {
    static int good,total;
    static void test(String name,boolean ok){if(ok)good++;else System.out.println("FAIL "+name);total++;}
    static final class R {static final class drawable {static final int ic_vod_filter_off=1,ic_vod_filter_on=2;}}
    record Config(int getId) {}
    record Site(String getKey) {}
    static final class VodConfig {
        static final VodConfig active=new VodConfig();
        Config profile=new Config(1);
        Site home=new Site("provider-a");
        static VodConfig get(){return active;}
        Config getSelectedConfig(){return profile;}
        Site getHome(){return home;}
    }
    static final class RefreshEvent {
        record HomeContentLoaded(Config profile, Site site, Result result){
            String siteKey(){return site.getKey();}
        }
    }
    static final class Activity {Intent opened; void startActivity(Intent intent){opened=intent.cross();}}
    static final class Intent {
        final Map<String,Object> extras=new HashMap<>();
        Intent(Activity host,java.lang.Class<?> klass){}
        void putExtra(String name,Object value){extras.put(name,value);}
        Bundle getBundleExtra(String name){return (Bundle)extras.get(name);}
        Result getParcelableExtra(String name){return (Result)extras.get(name);}
        String getStringExtra(String name){return (String)extras.get(name);}
        boolean getBooleanExtra(String name,boolean fallback){return extras.get(name) instanceof Boolean b?b:fallback;}
        int getIntExtra(String name,int fallback){return extras.get(name) instanceof Integer n?n:fallback;}
        boolean hasExtra(String name){return extras.containsKey(name);}
        Intent cross(){
            var out=new Intent(null,null);
            extras.forEach((key,value)->out.extras.put(key,value instanceof Result r?r.cross():value instanceof Bundle b?b.cross():value));
            return out;
        }
    }
    static final class Adapter {
        List<Class> items=List.of();
        void addAll(List<Class> values){items=new ArrayList<>(values);}
        int getItemCount(){return items.size();}
        Class get(int position){return items.get(position);}
        [ICON]
    }
    static final class ViewModel {boolean hasCurrentHomeResult(){return true;}}
    static final class Home {
        final ViewModel mViewModel=new ViewModel();
        Result mResult;
        RecommendationSource mRecommendationSource;
        record RecommendationSource(Config profile,Site site){}
        boolean isFinishing(){return false;}
        boolean isDestroyed(){return false;}
        void clearRecommendations(){}
        void addVideo(Result r){}
        [HOME]
    }
    static final class VodActivity {
        Intent content;
        final Adapter mAdapter=new Adapter();
        final Binding mBinding=new Binding();
        private Config mHomeProfile;
        private Site mHomeSite;
        private RefreshEvent.HomeContentLoaded mPendingHomeContent;
        private boolean mReadyForHomeUpdate=true;
        private final Runnable mApplyHomeUpdate=[OWNER_RUN];
        static final class Binding {final Pager pager=new Pager();final Recycler recycler=new Recycler();}
        static final class Pager {
            int page;
            PageAdapter getAdapter(){return new PageAdapter();}
            int getCurrentItem(){return page;}
            void setCurrentItem(int position,boolean smooth){page=position;}
        }
        static final class Recycler {
            boolean hasFocus(){return false;}
            int getSelectedPosition(){return 0;}
            // Existing schema tests model the active window. The separate
            // category-home-refresh regression controls pause/post/resume.
            void removeCallbacks(Runnable run){}
            boolean post(Runnable run){run.run();return true;}
        }
        static final class Manager {boolean isStateSaved(){return false;}}
        Manager getSupportFragmentManager(){return new Manager();}
        static final class PageAdapter {void clearPages(Pager pager){}}
        boolean hasCategories(){return !mAdapter.items.isEmpty();}
        void selectCategory(int p){}
        void clearCategorySelection(){}
        void setPager(){}
        boolean finished;
        boolean isFinishing(){return finished;}
        boolean isDestroyed(){return false;}
        final Intent getIntent(){return content;}
        VodActivity(Intent intent){content=intent;setTypes();[REMEMBER_HOME]}
        [CONTENT]
        Folder root(){return new Folder(this,mAdapter.items.getFirst());}
    }
    static final class Folder {
        final VodActivity parent;
        final Class mType;
        Folder(VodActivity parent,Class type){this.parent=parent;mType=type;}
        VodActivity getParent(){return parent;}
        Class getType(){return mType;}
        [FOLDER]
        Type type(String id){return new Type(this,id);}
    }
    record Type(Folder getParent,String getTypeId) {
        [TYPE]
    }
    static void clearCacheIfPresent() throws Exception {
        try {java.lang.Class.forName("com.fongmi.android.tv.bean.Cache").getMethod("clear").invoke(null);}
        catch(ClassNotFoundException noGlobalCache){}
    }
    static Filter filter(String key,String defaultValue){
        return App.gson().fromJson("{\\"key\\":\\""+key+"\\",\\"name\\":\\""+key+"\\",\\"init\\":\\""+defaultValue
                +"\\",\\"value\\":[{\\"n\\":\\"default\\",\\"v\\":\\""+defaultValue+"\\"}]}",Filter.class);
    }
    static Class type(String id,Filter... values){var c=new Class();c.setTypeId(id);c.setFilters(List.of(values));return c;}
    static VodActivity open(String key,Result result){return open(key,result,false);}
    static VodActivity open(String key,Result result,boolean home){
        var caller=new Activity();VodActivity.start(caller,key,result,home);
        return new VodActivity(caller.opened);
    }
    static List<String> keys(Folder folder,String id){return folder.type(id).getFilter().stream().map(Filter::getKey).toList();}
    public static void main(String[] args) throws Exception {
        var a=new Result(List.of(type("movie",filter("year","2026")),type("nested",filter("style","classics")),type("empty")));
        var b=new Result(List.of(type("movie",filter("region","north")),type("nested",filter("rating","family")),type("empty",filter("genre","short"))));
        new Home().onResult(a);
        var first=open("provider-a",a);
        test("first open sends default from its own categories",first.root().getExtend().equals(Map.of("year","2026")));
        test("first open shows filter icon",first.mAdapter.getIcon(first.root().mType)!=0);
        test("known child category uses its own definitions",keys(first.root(),"nested").equals(List.of("style")));
        test("unknown child category inherits root filters",keys(first.root(),"new-folder").equals(List.of("year")));
        test("known filterless child must not inherit root filters",keys(first.root(),"empty").isEmpty());

        new Home().onResult(b);
        var second=open("provider-b",b);
        test("same type id can have distinct definitions on another screen",second.root().getExtend().equals(Map.of("region","north")));
        test("other screen cannot replace existing root defaults",first.root().getExtend().equals(Map.of("year","2026")));
        test("other screen cannot replace known child definitions",keys(first.root(),"nested").equals(List.of("style")));
        test("other screen cannot supply a filter for an explicitly empty category",keys(first.root(),"empty").isEmpty());
        var separate=first.root().type("movie").getFilter();
        separate.getFirst().getValue().getFirst().setSelected(true);
        test("click selection cannot change saved metadata for another view",!first.root().type("movie").getFilter().getFirst().getValue().getFirst().isSelected());

        clearCacheIfPresent();
        var cold=new VodActivity(first.content.cross());
        test("actual Class parcel still lacks filters; screen snapshot restores defaults",cold.root().getExtend().equals(Map.of("year","2026")));
        test("recreated activity retains filter icon and child definitions",cold.mAdapter.getIcon(cold.root().mType)!=0&&keys(cold.root(),"nested").equals(List.of("style")));

        var isolated=open("folder-provider",new Result(List.of(type("movie",filter("label","single")))));
        test("direct folder/deep link requires no previous homepage cache",isolated.root().getExtend().equals(Map.of("label","single")));

        first.applyHomeContent(new Result(List.of(type("movie",filter("edition","modern")),type("empty"))));
        test("refresh replaces only this screen's definitions",first.root().getExtend().equals(Map.of("edition","modern")));
        test("refresh does not replace an independently opened provider",second.root().getExtend().equals(Map.of("region","north")));
        test("refresh continues to respect an explicitly empty category",keys(first.root(),"empty").isEmpty());
        var config=VodConfig.get();
        Config oldOwner=new Config(100);Site oldSite=new Site("same-source");
        config.profile=oldOwner;config.home=oldSite;
        var one=open("same-source",a,true);
        var twin=open("same-source",a,true);
        var byEvent=new Result(List.of(type("movie",filter("language","en"))));
        var update=new RefreshEvent.HomeContentLoaded(oldOwner,oldSite,byEvent);
        one.onHomeContentLoaded(update);twin.onHomeContentLoaded(update);
        test("current home event still updates each open category screen",
                one.root().getExtend().equals(Map.of("language","en"))&&twin.root().getExtend().equals(Map.of("language","en")));
        one.root().mType.setFilter(true);
        one.root().mType.setSelected(true);
        test("same delivered result does not alias Class selection or menu on two screens",
                !twin.root().mType.getFilter()&&!twin.root().mType.isSelected()
                && !byEvent.getTypes().getFirst().getFilter()&&!byEvent.getTypes().getFirst().isSelected());
        var oldActivity=new VodActivity(one.content.cross());
        var newOwner=new Config(200);var newSite=new Site("same-source");
        config.profile=newOwner;config.home=newSite;
        var unrelated=new RefreshEvent.HomeContentLoaded(newOwner,newSite,b);
        oldActivity.onHomeContentLoaded(unrelated);twin.onHomeContentLoaded(unrelated);
        test("same site key in new profile cannot rewrite either old category screen",
                oldActivity.root().getExtend().equals(Map.of("language","en"))&&twin.root().getExtend().equals(Map.of("language","en")));
        var current=open("same-source",b,true);
        current.onHomeContentLoaded(update);
        test("retired same-key event cannot write new profile's categories",
                current.root().getExtend().equals(Map.of("region","north")));
        current.finished=true;
        current.onHomeContentLoaded(new RefreshEvent.HomeContentLoaded(newOwner,newSite,byEvent));
        test("closing screen does not receive a delayed update",current.root().getExtend().equals(Map.of("region","north")));

        var sparse=Class.objectFrom([SPARSE_JSON]);
        boolean healthy=false;
        try {
            var good=open("inline-sparse",new Result(List.of(type("movie",filter("good","yes")),sparse)));
            var list=good.root().type("sparse").getFilter();
            healthy=good.root().getExtend().equals(Map.of("good","yes"))&&list.size()==1&&list.getFirst().getValue().size()==1;
        } catch(NullPointerException ignored){}
        test("sparse secondary category does not suppress valid homepage or option",healthy);

        var legacyIntent=new Intent(null,null);legacyIntent.putExtra("result",a);
        var legacy=new VodActivity(legacyIntent);
        test("older in-memory Intent without extra retains its own exact definitions",
                legacy.root().getExtend().equals(Map.of("year","2026")));
        System.out.printf("TV_CATEGORY_FILTER_SNAPSHOT %d/%d%n",good,total);
        if(good!=total)System.exit(1);
    }
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--classpath", required=True, help="Verified local Gson, Guava and Simple XML jars.")
    args = parser.parse_args()
    tv = args.root / "app/src/leanback/java/com/fongmi/android/tv"
    main_bean = args.root / "app/src/main/java/com/fongmi/android/tv/bean"
    activity = tv / "ui/activity/VodActivity.java"
    folder = tv / "ui/fragment/FolderFragment.java"
    owner_methods = ("rememberHomeCatalog", "sameHomeCatalog", "sameFilterDefinitions", "sameCategoryLayout",
                     "categoryIndex", "currentCategoryId", "currentHomeEvent", "scheduleHomeUpdate", "applyPendingHomeContent")
    content = "\n".join([method(activity, "start", r"\(Activity activity, String key, Result result, boolean home\)")]
                        + [method(activity, n, optional=n in ("setContent", "copyFilters", "hasCurrentCategoryProfile", "getCategoryFilters"))
                           for n in ("setTypes", "getResult", "getKey", "applyHomeContent", "setContent", "copyFilters",
                                     "hasCurrentCategoryProfile", "getCategoryFilters", "onHomeContentLoaded")]
                        + [method(activity, n, optional=True) for n in owner_methods])
    consts = re.findall(r'(?m)^    private static final String CATEGORY_(?:FILTERS|PROFILE) = "[^"]+";',
                        activity.read_text())
    content += "\n" + "\n".join(consts)
    evidence = {
        "ICON": method(tv / "ui/adapter/TypeAdapter.java", "getIcon"),
        "HOME": method(tv / "ui/activity/HomeActivity.java", "onResult"),
        "CONTENT": content,
        "FOLDER": "\n".join([method(folder,"getExtend"), method(folder,"getCategoryFilters",optional=True)]),
        "TYPE": method(tv / "ui/fragment/TypeFragment.java", "getFilter"),
    }
    sparse = json.dumps('{"type_id":"sparse","filters":[null,{"key":"year","init":"2026","value":[null,{"n":"2026","v":"2026"}]}]}')
    has_home_owner = "private void rememberHomeCatalog()" in content
    source = PROBE.replace("[SPARSE_JSON]", sparse)
    source = source.replace("[OWNER_RUN]", "this::applyPendingHomeContent" if has_home_owner else "() -> {}")
    source = source.replace("[REMEMBER_HOME]", "rememberHomeCatalog();" if has_home_owner else "")
    for name, value in evidence.items():
        source = source.replace("[" + name + "]", value)
    with TemporaryDirectory(prefix="category-filter-snapshot-") as tmp:
        d = Path(tmp)
        files = [main_bean / (name + ".java") for name in ("Class", "Filter", "Value")]
        cache = tv / "bean/Cache.java"
        if cache.is_file():
            files.append(cache)
        for name, body in STUBS.items():
            file = d / (name + ".java")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("package " + name.rsplit("/", 1)[0].replace("/", ".") + "; " + body)
            files.append(file)
        runner = d / "CategoryFilterReplay.java"
        runner.write_text(source)
        subprocess.run(["javac", "-encoding", "UTF-8", "-cp", args.classpath, "-d", d, *files, runner], check=True)
        return subprocess.run(["java", "-cp", str(d) + ":" + args.classpath, "CategoryFilterReplay"]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
