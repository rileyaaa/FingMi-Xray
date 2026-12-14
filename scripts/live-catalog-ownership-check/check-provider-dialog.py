# SPDX-License-Identifier: GPL-3.0-only
"""Actual TV provider dialog + holder callbacks with an in-memory catalog and fake Android views."""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
tv = src / "leanback/java/com/fongmi/android/tv/ui"
base = src / "main/java/com/fongmi/android/tv"


def production(path):
    text = path.read_text(encoding="utf-8")
    return "static " + text[text.index("public class "):]


def methods(path, *names):
    text = path.read_text(encoding="utf-8")
    parts = []
    for name in names:
        matches = re.findall(r"(?ms)^    (?:public|private) (?:(?:static|final) )?[\w<>]+ "
                             + name + r"\([^\n]*\) \{.*?^    \}", text)
        if not matches:
            raise ValueError((path.name, name))
        parts.extend(matches)
    return "\n".join(parts)


projection = """
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.*;
class ProviderDialog {
    @interface NonNull {} @interface Nullable {}
    static class View {
        static final int VISIBLE=0,GONE=8;
        boolean selected,attached=true;
        Consumer<View> click;
        Predicate<View> hold;
        void setText(String s){} void setImageResource(int res){} void setVisibility(int v){}
        void setSelected(boolean value){selected=value;}
        boolean isAttachedToWindow(){return attached;}
        void setOnClickListener(Consumer<View> action){click=action;}
        void setOnLongClickListener(Predicate<View> action){hold=action;}
    }
    static class ViewGroup extends View {Object getContext(){return this;}}
    static class LayoutInflater {static Object from(Object c){return c;}}
    static class RecyclerView {
        static class ViewHolder {
            int row;
            final View itemView;
            ViewHolder(View item){itemView=item;}
            int getBindingAdapterPosition(){return row;}
        }
        abstract static class Adapter<T> {
            abstract int getItemCount();
            abstract T onCreateViewHolder(ViewGroup parent,int type);
            abstract void onBindViewHolder(T holder,int pos);
            int changes;
            void notifyItemChanged(int i){changes++;}
            void notifyItemRangeChanged(int i,int n){changes+=n;}
        }
        int scroll=-1; Runnable posted;
        void setAdapter(LiveAdapter a){} void setHasFixedSize(boolean b){} void setItemAnimator(Object o){}
        void addItemDecoration(Object d){} void post(Runnable r){posted=r;} void scrollToPosition(int i){scroll=i;}
    }
    static class AdapterLiveBinding {
        View text=new View(),boot=new View(),pass=new View(),root=new View();
        View getRoot(){return root;}
        static AdapterLiveBinding inflate(Object i,Object p,boolean b){return new AdapterLiveBinding();}
    }
    static class ViewBinding {View getRoot(){return new View();}}
    static class DialogLiveBinding extends ViewBinding {
        RecyclerView recycler = new RecyclerView();
        static DialogLiveBinding inflate(Object o){return new DialogLiveBinding();}
    }
    static class MaterialAlertDialogBuilder {
        MaterialAlertDialogBuilder setView(View v){return this;}
    }
    record SpaceItemDecoration(int a,int b){}
    interface LiveListener {void setLive(Live item);}
    static class FragmentActivity implements LiveListener {
        boolean destroyed,finishing;
        Live picked;
        boolean isFinishing(){return finishing;} boolean isDestroyed(){return destroyed;}
        Object getSupportFragmentManager(){return this;}
        public void setLive(Live item){picked=item; LiveConfig.get().setHome(item);}
    }
    abstract static class BaseAlertDialog {
        FragmentActivity host=new FragmentActivity();
        boolean saved,showing=true;
        abstract ViewBinding getBinding();
        abstract MaterialAlertDialogBuilder getBuilder();
        abstract void initView();
        MaterialAlertDialogBuilder builder(){return new MaterialAlertDialogBuilder();}
        Object getLayoutInflater(){return this;}
        FragmentActivity requireActivity(){return Objects.requireNonNull(host);}
        FragmentActivity getActivity(){return host;}
        BaseAlertDialog getDialog(){return this;}
        boolean isShowing(){return showing;}
        boolean isStateSaved(){return saved;}
        void dismiss(){showing=false;} void setWidth(float w){}
        void show(Object m,Object tag){} public void onStart(){}
    }
    static class TextUtils {static boolean isEmpty(String s){return s==null || s.isEmpty();}}
    static class Live {
        String name; boolean selected,boot,pass;
        static int saved;
        Live(){this("");} Live(String n){name=n;}
        int getBootIcon(){return 1;} int getPassIcon(){return 2;}
        List<String> groups=new ArrayList<>(List.of("group"));
        List<String> getGroups(){return groups;}
        void saveSettings(){saved++;} static void saveSettings(List<Live> list){saved+=list.size();}
""" + methods(base/"bean/Live.java", "getName","isSelected","setSelected","boot","pass",
              "isBoot","isPass","setBoot","setPass","equals") + """
    }
    static class Config {void setHome(String key){} void save(){}}
    static class ConfigEvent {static void boot(){throw new AssertionError();}}
    static class LiveSetting {static boolean isBoot(){return false;}}
    static class LiveConfig {
        static LiveConfig source;
        static LiveConfig get(){return source;}
        Config config=new Config(); Config getConfig(){return config;}
        AtomicInteger taskId=new AtomicInteger();
        List<Live> lives; Live home;
""" + methods(base/"api/config/BaseConfig.java", "currentLoad") + methods(
    base/"api/config/LiveConfig.java","getLives","getHome","setHome","getHomeIndex") + """
    }
""" + production(tv/"adapter/LiveAdapter.java") + production(tv/"dialog/LiveDialog.java") + """
    static List<Live> catalog(){return new ArrayList<>(List.of(new Live("A"),new Live("B")));}
    static boolean untouched(List<Live> rows){
        return rows.stream().allMatch(it -> !it.boot && !it.pass && it.groups.size()==1);
    }
    static boolean check(int mode,int command) {
        Live.saved=0;
        LiveConfig c=LiveConfig.source=new LiveConfig();
        List<Live> before=c.lives=catalog();
        Live target=before.get(1);
        c.setHome(before.get(0));
        LiveDialog d=LiveDialog.create();
        if(mode!=15)d.action();
        d.getBuilder(); d.initView(); d.onStart();
        FragmentActivity host=d.host;
        LiveAdapter a=d.adapter;
        var holder=a.onCreateViewHolder(new ViewGroup(),0);
        holder.row=1;
        a.onBindViewHolder(holder,1);
        switch(mode){
            case 0,15 -> {} // current list: settings panel vs playback chooser
            case 1 -> {c.lives=catalog(); c.setHome(c.lives.get(0));} // same labels, other feed
            case 2 -> c.lives=new ArrayList<>(); // clearing the feed
            case 3 -> c.taskId.incrementAndGet(); // reload pending
            case 4 -> c.config=new Config(); // configuration replaced before the rows
            case 5 -> holder.row=-1;
            case 6 -> holder.row=0;
            case 7 -> holder.itemView.attached=false;
            case 8 -> d.showing=false;
            case 9 -> host.finishing=true;
            case 10 -> host.destroyed=true;
            case 11 -> d.saved=true;
            case 12 -> d.host=null;
            case 13 -> c.lives.set(1,new Live("B"));
            case 14 -> {d.getBuilder(); d.initView(); d.onStart();} // the old holder outlives the dialog view
            default -> throw new AssertionError();
        }
        Live prior=c.home;
        var bound=holder.binding;
        try {
            switch(command) {
                case 0 -> bound.text.click.accept(bound.text);
                case 1 -> bound.boot.click.accept(bound.boot);
                case 2 -> bound.pass.click.accept(bound.pass);
                case 3 -> {if(!bound.boot.hold.test(bound.boot))return false;}
                case 4 -> {if(!bound.pass.hold.test(bound.pass))return false;}
                default -> throw new AssertionError();
            }
        } catch(NullPointerException|IllegalStateException ex){return false;}
        if(mode!=0 && !(mode==15 && command==0))return c.home==prior && host.picked==null && untouched(before) && untouched(c.lives)
                && untouched(List.of(target)) && Live.saved==0 && a.changes==0;
        if(command==0)return c.home==target && host.picked==target && !d.showing && Live.saved==0;
        boolean all=command>=3,boot=command%2==1;
        for(Live it:before) {
            boolean changed=it==target || all;
            if(it.boot!=(changed && boot) || it.pass!=(changed && !boot) || it.groups.isEmpty()!=it.pass)return false;
        }
        return c.home==prior && host.picked==null && Live.saved==(all?2:1) && a.changes==Live.saved;
    }
    static boolean preview(int mode) {
        LiveConfig c=LiveConfig.source=new LiveConfig();
        c.lives=catalog();
        if(mode==1)c.lives.set(1,new Live("A"));
        c.setHome(c.lives.get(1));
        LiveDialog d=LiveDialog.create();
        d.getBuilder(); d.initView(); d.onStart();
        RecyclerView old=d.binding.recycler;
        LiveAdapter a=d.adapter;
        var holder=a.onCreateViewHolder(new ViewGroup(),0);
        holder.row=0;
        a.onBindViewHolder(holder,0);
        if(holder.binding.text.selected)return false;
        holder.row=1;
        a.onBindViewHolder(holder,1);
        if(!holder.binding.text.selected)return false;
        switch(mode){
            case 0,1 -> {} // second row, including two equal labels
            case 2 -> {c.lives=catalog(); c.setHome(c.lives.get(0));}
            case 3 -> c.taskId.incrementAndGet();
            case 4 -> {d.getBuilder(); d.initView(); d.onStart();}
            case 5 -> d.showing=false;
            case 6 -> c.home=new Live("B");
            case 7 -> d.host=null;
            case 8 -> d.host.finishing=true;
            case 9 -> d.saved=true;
            default -> throw new AssertionError();
        }
        old.posted.run();
        if(mode>=2)return old.scroll==-1 && d.binding.recycler.scroll==-1;
        holder.binding.text.click.accept(holder.binding.text);
        return old.scroll==1 && d.host.picked==c.lives.get(1) && !d.showing;
    }
    public static void main(String[] args){
        int pass=0,total=0;
        for(int mode=0;mode<16;mode++)for(int cmd=0;cmd<5;cmd++){
            total++;
            if(check(mode,cmd))pass++; else System.out.println("FAIL context="+mode+" command="+cmd);
        }
        for(int mode=0;mode<10;mode++){
            total++;
            if(preview(mode))pass++; else System.out.println("FAIL scroll="+mode);
        }
        System.out.println("TV_PROVIDER_DIALOG "+pass+"/"+total+" JVM_ONLY");
        if(pass!=total)throw new AssertionError("stale provider or setting dispatch");
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    java = Path(tmp) / "ProviderDialog.java"
    java.write_text(projection, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17", "-Xlint:-options", "-proc:none",
                    "-encoding", "UTF-8", "-d", tmp, str(java)], check=True)
    subprocess.run(["java", "-cp", tmp, "ProviderDialog"], check=True)
