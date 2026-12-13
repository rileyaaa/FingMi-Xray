# SPDX-License-Identifier: GPL-3.0-only
"""Run the app's danmaku source selection against a deduplicating controller.
Host only: no custom Media3 internals, network, Android UI or actual playback.
"""
from pathlib import Path
import re
import subprocess
import tempfile

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
screen = (main / "ui/activity/PlaybackActivity.java").read_text()
spec = (main / "player/media/PlaySpec.java").read_text()
dialog = (main / "ui/dialog/DanmakuDialog.java").read_text()
rows = (main / "ui/adapter/DanmakuAdapter.java").read_text()
subs = (main / "ui/adapter/SubtitleAdapter.java").read_text()
tracks = (main / "ui/dialog/TrackDialog.java").read_text()
binding = (main / "ui/dialog/PlaybackDialog.java").read_text()
manager = (main / "player/PlayerManager.java").read_text()
live = (main / "player/LiveDanmaku.java").read_text()


def method(text, name):
    return re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}", text)[0]


def picker(src, name):
    fields = "\n".join(l for l in src.splitlines() if "private Uri pending" in l or "PlaybackDialog.DocumentTarget " in l)
    actions = "\n".join(method(src,n) for n in ["onCreate", "onSaveInstanceState", "onChoose", "set"+name, "applyPending"+name])
    listener = ""
    if name == "Danmaku":
        actions += method(src, "bindPlayer") + method(src, "onItemClick")
        listener = " implements DanmakuAdapter.OnClickListener"
    return f"""
    static class {name}Dialog extends Fragment{listener} {{
        {fields}
        {actions}
        Fragment create(){{return new {name}Dialog();}}
        void choose(){{onChoose(null);}}
        void accept(Uri uri){{set{name}(uri);}}
        void drain(){{applyPending{name}();}}
    }}
    """


source = """
import java.util.*;
class Sidecar {
    @interface Nullable {}
    record Uri(String scheme) {String getScheme(){return scheme;}}
    static class okhttp3 {
        interface Call {interface Factory {}}
        static class OkHttpClient implements Call.Factory {}
    }
    static class OkHttp {
        static final okhttp3.OkHttpClient normal=new okhttp3.OkHttpClient();
        static okhttp3.OkHttpClient player(){return normal;}
    }
    static class PlayerView {
        Object player=new Object();
        Object getPlayer(){return player;}
        void setPlayer(Object p){player=p;}
    }
    static class LiveDanmaku {
        Uri value;
        int starts;
        void setDataSource(Uri uri){value=uri;if(uri!=null)starts++;}
""" + method(live,"isLive") + """
    }
    static class Controller {
        Uri uri;
        int requests;
        okhttp3.OkHttpClient next=OkHttp.player(),running;
        void setOkHttpClient(okhttp3.OkHttpClient value){
            if(uri!=null)throw new AssertionError("old source still attached at client handoff");
            next=value;
        }
        void setDataSource(Uri value){
            if(Objects.equals(uri,value))return;
            uri=value;
            running=value==null?null:next;
            if(value!=null)requests++;
        }
    }
    record Danmaku(String url) {
        static Danmaku from(String name,String url){return new Danmaku(url);}
        static Danmaku chosen;
        void setSelected(boolean enabled){if(enabled)chosen=this;else if(chosen==this)chosen=null;}
        boolean isEmpty(){return url.isEmpty();}
        boolean isSelected(){return chosen==this;}
        String getName(){return url;}
    }
    static class PlaySpec {
        final List<Danmaku> danmakus=new ArrayList<>();
        final okhttp3.Call.Factory scope;
        PlaySpec(okhttp3.Call.Factory scope){this.scope=scope;}
        okhttp3.Call.Factory getScopedCalls(){return scope;}
""" + "\n".join(l for l in spec.splitlines() if "Set<Uri> pickedDanmaku =" in l or "String documentId;" in l) + "\n" + \
    (method(spec,"getDocumentId") if "getDocumentId(" in spec else "") + \
    "\n".join(method(spec,n) for n in ["selectPickedDanmaku","selectDanmaku","isPickedDanmaku","getDanmakus","toggleDanmaku","getSelectedDanmaku","clearDanmaku"]) + """
    }
    static class FileUtil { static String getDisplayName(Uri uri){return "chosen";} }
    @interface NonNull {}
    static class View {
        static final int GONE=8,VISIBLE=0;
        interface OnClickListener{void onClick(View view);}
        void setOnClickListener(OnClickListener l){}
        void setVisibility(int n){}
        void setSelected(boolean x){}
        void setText(String x){}
        View getResources(){return this;}
        String getString(int label){return "provider";}
        Object getContext(){return null;}
    }
    static class ViewGroup extends View{}
    static class LayoutInflater{static Object from(Object ctx){return null;}}
    static class RecyclerView extends View {
        static final int NO_POSITION=-1;
        static abstract class Adapter<T>{
            void notifyItemRangeChanged(int index,int n){}
            int start,size;
            void notifyItemRangeInserted(int index,int n){start=index;size=n;}
            void notifyItemRangeRemoved(int index,int n){}
            abstract int getItemCount();
            abstract T onCreateViewHolder(ViewGroup parent,int t);
            abstract void onBindViewHolder(T holder,int index);
        }
        static class ViewHolder{
            final View itemView;int bound,layout;
            ViewHolder(View v){itemView=v;}
            int getBindingAdapterPosition(){return bound;}
            int getLayoutPosition(){return layout;}
        }
        DanmakuAdapter adapter;
        void setAdapter(DanmakuAdapter a){adapter=a;}
        void scrollToPosition(int n){}
    }
    static class AdapterDanmakuBinding {
        static AdapterDanmakuBinding inflate(Object i,Object p,boolean a){return new AdapterDanmakuBinding();}
        View text=new View();
        View getRoot(){return text;}
    }
    static class AdapterSubtitleBinding extends AdapterDanmakuBinding {
        static AdapterSubtitleBinding inflate(Object i,Object p,boolean a){return new AdapterSubtitleBinding();}
    }
    enum Service {ASSRT;int label;}
    record SubtitleSearchItem(String name){
        Service getService(){return Service.ASSRT;}
        String getText(){return name;}
    }
    static """ + subs[subs.index("public class SubtitleAdapter "):] + """
    static class TextUtils {static boolean isEmpty(String s){return false;}}
    static class DanmakuSetting {static String getEffectiveApiUrl(){return "";}}
    static """ + rows[rows.index("public class DanmakuAdapter "):] + """
    static class Binding {RecyclerView recycler=new RecyclerView();View search=new View();}
    static class Util {static boolean tv;static boolean isLeanback(){return tv;}}
    static class FileChooser {
        int launches;
        static FileChooser from(FileChooser f){return f;}
        void show(String[] mimeTypes){launches++;}
    }
    static class MimeTypes {static String APPLICATION_SUBRIP="",TEXT_SSA="",TEXT_VTT="",APPLICATION_TTML="";}
    static class Bundle extends HashMap<String,Object> {
        int getInt(String key){return 1;}
        void putParcelable(String key, Uri uri){put(key,uri);}
        Uri getParcelable(String key){return (Uri)get(key);}
        void putString(String key,String s){put(key,s);}
        String getString(String key){return (String)get(key);}
    }
    static class PlaybackActivity {
        PlayerManager current;
        PlaybackActivity getPlaybackPlayerState(){return this;}
        PlayerManager getValue(){return current;}
    }
    abstract static class Fragment {
        final PlaybackActivity host=new PlaybackActivity();
        Binding binding=new Binding();
        FileChooser launcher=new FileChooser();
        int type;boolean dismissed;
        PlayerManager player;
        PlaybackActivity requireActivity(){return host;}
        boolean isAdded(){return true;}
        void bind(PlayerManager p){host.current=player=p;}
        Bundle requireArguments(){return new Bundle();}
        public void onCreate(Bundle b){}
        public void onSaveInstanceState(Bundle b){}
        void dismiss(){dismissed=true;}
        abstract Fragment create();
        abstract void choose();
        abstract void accept(Uri uri);
        abstract void drain();
    }
    static class PlaybackDialog {
""" + re.search(r"(?ms)^    static boolean isCurrentPlayer\(.*?^    \}",binding)[0] + \
    (re.search(r"(?ms)^    static final class DocumentTarget \{.*?^    \}",binding)[0] if "class DocumentTarget" in binding else "") + \
    "\n    }\n" + picker(dialog,"Danmaku") + picker(tracks,"Subtitle") + """
    static class Sub {static Sub from(String name,String url){return new Sub();}}
    static class PlayerManager {
        PlaySpec spec;
        Object player=new Object();
        Object getMetadata(){return null;}
        void pause(){}
        void setSub(Sub value){notifications++;}
        Uri selected;
        Uri getSelectedDanmakuUri(){return selected;}
        void unbindPlayerView(PlayerView v){}
        int notifications;
        void notifyDanmakuSourceChanged(){notifications++;}
""" + (method(manager,"getDocumentId") if "getDocumentId(" in manager else "") + \
    "\n".join(method(manager,n) for n in ["isReleased","getScopedPlaybackCalls","isPickedDanmaku","setPickedDanmaku","getDanmakus","toggleDanmaku"]) + """
    }
    static class ComponentName {}
    boolean initialized=true;
    Object pendingResume,mService=new Object();
    final Sidecar playbackPlayerState=this;
    final PlayerView view=new PlayerView();
    final LiveDanmaku liveDanmaku=new LiveDanmaku();
    final Controller danmakuController=new Controller();
    final PlayerManager player=new PlayerManager();
    boolean owner=true;
    boolean isOwner(){return owner;}
    PlayerManager player(){return player;}
    PlayerView getPlayerView(){return view;}
    void releaseController(){} void setValue(Object value){}
""" + "\n".join(l for l in screen.splitlines() if l.startswith("    ") and l.strip().endswith(" danmakuScope;")) + "\n" + \
    "\n".join(method(screen,n) for n in ["syncDanmakuSource","setDanmakuSource","detachPlayerView","onServiceDisconnected"]) + \
    (method(screen,"clearDanmakuSource") if "void clearDanmakuSource(" in screen else "") + """
    boolean choose(okhttp3.Call.Factory scope,Uri uri) {
        player.spec=new PlaySpec(scope);
        player.selected=uri;
        syncDanmakuSource();
        if(scope!=null){
            if(liveDanmaku.value!=null)return false;
            if(!(scope instanceof okhttp3.OkHttpClient)||uri==null||
               !Set.of("http","https","HTTPS").contains(uri.scheme()))return danmakuController.uri==null;
            return uri.equals(danmakuController.uri)&&danmakuController.running==scope;
        }
        if(LiveDanmaku.isLive(uri))return uri.equals(liveDanmaku.value)&&danmakuController.uri==null;
        return liveDanmaku.value==null && Objects.equals(danmakuController.uri,uri)
                && (uri==null||danmakuController.running==OkHttp.player());
    }
    static boolean exercise(Fragment sheet,boolean tv,boolean scoped,String step) {
        Util.tv=tv;
        var m=new PlayerManager();
        var calls=scoped?new okhttp3.OkHttpClient():null;
        m.spec=new PlaySpec(calls);
        if(step.equals("empty"))m.spec=null;
        if(step.equals("released"))m.player=null;
        sheet.bind(m);
        sheet.onCreate(null);
        sheet.choose();
        if(Set.of("empty","released").contains(step))return sheet.launcher.launches==(tv?0:1);
        if(sheet.launcher.launches!=1)return false;
        if(step.equals("cancel"))return m.notifications==0;
        var uri=new Uri("content");
        boolean queued=step.startsWith("queued");
        if(queued){sheet.bind(null);sheet.accept(uri);}
        if(step.contains("save")){
            var out=new Bundle();sheet.onSaveInstanceState(out);
            sheet=sheet.create();sheet.onCreate(out);
        }
        boolean changed=step.contains("new");
        if(changed)m.spec=new PlaySpec(calls);
        if(step.contains("gone"))m.player=null;
        if(step.contains("service")){
            m=new PlayerManager();m.spec=new PlaySpec(calls);
        }
        sheet.bind(m);
        if(!queued)sheet.accept(uri);
        sheet.drain();
        sheet.drain();
        boolean allow=!tv||!(changed||step.contains("gone")||step.contains("service"));
        return sheet.dismissed==allow&&m.notifications==(allow?1:0);
    }
    static boolean toggle(boolean scoped,String step){
        Util.tv=true;
        var x=new DanmakuDialog();
        var m=new PlayerManager();
        var calls=scoped?new okhttp3.OkHttpClient():null;
        Danmaku.chosen=null;
        var item=new Danmaku("old");
        m.spec=new PlaySpec(calls);
        m.spec.danmakus.add(item);
        x.bind(m);x.bindPlayer(m);
        var adapter=x.binding.recycler.adapter;
        var holder=adapter.onCreateViewHolder(new ViewGroup(),0);
        adapter.onBindViewHolder(holder,0);
        switch(step){
            case "rebuilt" -> {
                m.spec=new PlaySpec(calls);m.spec.danmakus.add(item);x.bindPlayer(m);
            }
            case "switch","shared","equal" -> {
                m.spec=new PlaySpec(calls);
                if(step.equals("shared"))m.spec.danmakus.add(item);
                if(step.equals("equal"))m.spec.danmakus.add(new Danmaku("old"));
            }
            case "dead" -> m.player=null;
            case "unbound" -> x.bind(null);
            case "invalid" -> holder.bound=-1;
            case "cleared" -> adapter.clear();
            case "newRows" -> {adapter.clear();adapter.addAll(List.of(new Danmaku("old")));}
            case "rebind" -> {
                var next=new Danmaku("new");
                m.spec.danmakus.add(next);adapter.addAll(List.of(next));
                if(adapter.start!=1||adapter.size!=1)return false;
                adapter.onBindViewHolder(holder,1);holder.bound=1;
            }
        }
        try{holder.onClick(holder.itemView);}catch(IndexOutOfBoundsException e){return false;}
        if(step.equals("rebind"))return m.notifications==1&&m.spec.getSelectedDanmaku()==m.spec.danmakus.get(1);
        return step.equals("same")?m.notifications==1&&Danmaku.chosen==item:m.notifications==0;
    }
    static boolean subtitleRow(boolean showSource,String mode){
        var clicked=new ArrayList<SubtitleSearchItem>();
        var adapter=new SubtitleAdapter(clicked::add);
        var original=new SubtitleSearchItem("title");
        var replacement=new SubtitleSearchItem("title");
        adapter.setShowSource(showSource);
        adapter.setItems(List.of(original));
        var holder=adapter.onCreateViewHolder(new ViewGroup(),0);
        adapter.onBindViewHolder(holder,0);
        switch(mode){
            case "valid" -> {}
            case "append" -> adapter.addAll(List.of(replacement));
            case "swapped" -> adapter.setItems(List.of(replacement));
            case "empty" -> adapter.clear();
            case "detached" -> holder.bound=-1;
            case "end" -> holder.bound=1;
            case "moved" -> {adapter.addAll(List.of(replacement));holder.bound=1;}
            case "rebound" -> {adapter.setItems(List.of(replacement));adapter.onBindViewHolder(holder,0);}
            default -> throw new AssertionError(mode);
        }
        holder.onClick(null);
        return switch(mode){
            case "valid","append" -> clicked.size()==1&&clicked.get(0)==original;
            case "rebound" -> clicked.size()==1&&clicked.get(0)==replacement;
            default -> clicked.isEmpty();
        };
    }
    public static void main(String[] args) {
        var a=new okhttp3.OkHttpClient();
        var b=new okhttp3.OkHttpClient();
        var unsupported=new okhttp3.Call.Factory(){};
        var clients=new okhttp3.Call.Factory[]{null,a,b,unsupported};
        int ok=0,total=0;
        for(String scheme:new String[]{"http","https","HTTPS","spider","file","content","none"})
            for(var prior:clients)for(var next:clients) {
                var x=new Sidecar();
                Uri uri=scheme.equals("none")?null:new Uri(scheme);
                boolean valid=x.choose(prior,uri);
                valid &= x.choose(next,uri);
                int count=x.danmakuController.requests;
                valid &= x.choose(next,uri);
                valid &= x.danmakuController.requests==count;
                x.owner=false;
                x.player.selected=new Uri("spider");
                x.syncDanmakuSource();
                valid &= x.danmakuController.requests==count;
                x.owner=true;
                valid &= x.choose(prior,uri);
                total++;if(valid)ok++;
            }
        for(String scheme:List.of("content","file","spider")){
            var x=new Sidecar();var uri=new Uri(scheme);
            boolean valid=x.choose(a,uri);
            Util.tv=true;
            var picker=new DanmakuDialog();picker.bind(x.player);picker.choose();picker.accept(uri);
            x.syncDanmakuSource();
            boolean file=!scheme.equals("spider");
            valid &= x.player.notifications==1 && x.liveDanmaku.starts==0;
            valid &= (x.danmakuController.running==a)==file;
            valid &= x.choose(b,uri);
            total++;if(valid)ok++;
        }
        for(boolean lost:List.of(false,true)){
            var x=new Sidecar();
            boolean valid=x.choose(a,new Uri("https"));
            if(lost)x.onServiceDisconnected(new ComponentName());else x.detachPlayerView();
            valid &= x.danmakuController.uri==null&&x.danmakuController.running==null;
            x.mService=new Object();x.view.setPlayer(new Object());
            valid &= x.choose(null,new Uri("https"));
            total++;if(valid)ok++;
        }
        System.out.printf("TV_DANMAKU_SCOPE %d/%d host; client selection, handoff and retirement; no HTTP%n",ok,total);
        int good=0,n=0;
        for(boolean tv:List.of(false,true))for(boolean scope:List.of(false,true))
            for(boolean subtitle:List.of(false,true))
                for(String step:List.of("current","new","gone","service","save","save-new","save-service","queued",
                    "queued-new","queued-save","queued-save-new","queued-save-service","cancel","empty","released")){
                    n++;
                    if(exercise(subtitle?new SubtitleDialog():new DanmakuDialog(),tv,scope,step))good++;
                }
        System.out.printf("TV_LOCAL_DOCUMENT %d/%d JVM chooser, unbound, rebind, restore and replacement%n",good,n);
        int rows=0;
        for(boolean scoped:List.of(false,true))
            for(String step:List.of("rebuilt","switch","shared","equal","same","dead","unbound","invalid","cleared","newRows","rebind"))
                if(toggle(scoped,step))rows++;
        System.out.printf("TV_COMMENT_ROWS %d/22 JVM real adapter and dialog; no Android RecyclerView%n",rows);
        int captions=0;
        for(boolean source:List.of(false,true))
            for(String mode:List.of("valid","append","swapped","empty","detached","end","moved","rebound")){
                try{if(subtitleRow(source,mode))captions++;}
                catch(IndexOutOfBoundsException ex){System.err.println("FAIL old subtitle row "+mode);}
            }
        System.out.printf("TV_SUBTITLE_ROWS %d/16 JVM real adapter; no Android RecyclerView%n",captions);
        if(ok!=total||good!=n||rows!=22||captions!=16)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Sidecar.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Sidecar"], check=True)
