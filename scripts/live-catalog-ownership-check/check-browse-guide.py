# SPDX-License-Identifier: GPL-3.0-only
"""TV media browse: run the Java guide path with controlled worker/main/timer turns; no network."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
service = (src / "service/LiveMetadata.java").read_text(encoding="utf-8")
browse = (src / "browse/LiveBrowse.java").read_text(encoding="utf-8")
tree = (src / "browse/BrowseTree.java").read_text(encoding="utf-8")
base = (src / "api/config/BaseConfig.java").read_text(encoding="utf-8")

# Compile the production coordinator, public bridge, catalog lookup, guide read and generation check.
projection = r"""
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
public class BrowseGuide {
    @interface Nullable {}
    @interface NonNull {}
    static class LiveBrowse {
        static final String LIVE_CH="LC:", LIVE_GROUP="LG:";
""" + browse[browse.index("    @Nullable", browse.index("getFavorites()")):
             browse.index("    @NonNull\n    static ImmutableList<MediaItem> getChannels")] + \
    browse[browse.index("    @Nullable\n    private static LiveEntry findEntry"):
           browse.index("    @Nullable\n    static MediaItem navigate")] + \
    browse[browse.index("    private static Live liveHome()"):] + """
    static class BrowseTree {
        static final String LIVE_KEEP="LIVE_KEEP";
        static String artwork(String logo,int icon){return logo;}
""" + tree[tree.index("\n", tree.index("    }", tree.index("return LiveBrowse.navigate"))):
           tree.index("    @Nullable\n    public static Result getBrowseResult")] + """
    }
    static """ + service[service.index("final class LiveMetadata"):] + """
    static class Config {}
    static class LiveConfig {
        final AtomicInteger taskId=new AtomicInteger();
        final Object loadLock=new Object();
        volatile Object loadSelection=new Object();
        Config config=new Config();
        Live home=new Live();
        int load;
        static LiveConfig get(){return catalog;}
        void ensureLoaded(){load++;}
        Config getConfig(){return config;}
        Live getHome(){return home;}
""" + base[base.index("    public final BooleanSupplier currentLoad"):base.index("    public void load(Callback")] + r"""
    }
    static LiveConfig catalog;
    static class Live {
        List<Group> groups=new ArrayList<>(List.of(new Group()));
        List<Group> getGroups(){return groups;}
        List<String> getEpgXml(){return List.of("fixture");}
        int getZoneId(){return 0;}
    }
    static class Group {
        List<Channel> channels=new ArrayList<>(List.of(new Channel()));
        boolean hidden,keep;
        String name="A|B";
        boolean isKeep(){return keep;}
        String getName(){return name;}
        boolean isHidden(){return hidden;}
        List<Channel> getChannel(){return channels;}
    }
    static class Channel {
        final Epg data=new Epg();
        Epg getData(int zone){if(!Thread.holdsLock(this))unlocked++;return data;}
        String getShow(){return "same";}
        String getLogo(){return "";}
    }
    static class Epg {
        final List<EpgData> items=new ArrayList<>();
        int getInRange(){return items.isEmpty()?-1:0;}
        List<EpgData> getList(){return items;}
    }
    record EpgData(Channel owner) {}
    record MediaMetadata(EpgData data) {
        MediaMetadata buildUpon(){return this;}
        MediaMetadata setIsBrowsable(boolean v){return this;}
        MediaMetadata setIsPlayable(boolean v){return this;}
        MediaMetadata build(){return this;}
    }
    static class MediaItemFactory {
        static MediaMetadata buildLiveMetadata(String show,EpgData item,String icon){return new MediaMetadata(item);}
    }
    static class R {static class drawable {static final int ic_browse_tv=1;}}
    static class MediaItem {
        final String mediaId;
        MediaItem(String id){mediaId=id;}
    }
    static class PlayerManager {
        MediaItem item=new MediaItem("LC:A|B|0");
        MediaItem getCurrentMediaItem(){return item;}
        void setMetadata(MediaMetadata value){
            applied.add(value.data().owner());
            item=new MediaItem(item.mediaId); // replacing metadata does not mean switching channels
        }
    }
    static class BrowseLibrary {
        void notifyChildrenChanged(String id){events.add(id);}
    }
    static class Log {static void w(String k,String v,Throwable e){}}
    static class App {
        static void post(Runnable r){mainQueue.add(r);}
        static void post(Runnable r,int ms){if(ms!=30_000)throw new AssertionError();timers.add(r);}
        static void removeCallbacks(Runnable r){timers.remove(r);}
    }
    static class Task {
        static Future<?> submit(Runnable r){var f=new FutureTask<Void>(r,null);work.add(f);return f;}
    }
    static int xml,epg,unlocked;
    static Runnable onXml;
    static class LiveApi {
        static boolean parseXml(Live live){
            if(Thread.holdsLock(original))throw new AssertionError("lock across XML");
            xml++;
            onXml.run();
            return true;
        }
        static Epg getEpg(Channel c,int zone){
            if(Thread.holdsLock(c))throw new AssertionError("lock across EPG");
            epg++;
            synchronized(c){c.data.items.add(new EpgData(c));}
            return c.data;
        }
    }
    static Queue<FutureTask<Void>> work=new ArrayDeque<>();
    static Queue<Runnable> mainQueue=new ArrayDeque<>(),timers=new ArrayDeque<>();
    static List<Channel> applied=new ArrayList<>();
    static List<String> events=new ArrayList<>();
    static Channel original;
    static PlayerManager player;
    static LiveMetadata guide;
    static void reset(){
        work.clear();mainQueue.clear();timers.clear();applied.clear();events.clear();
        xml=epg=unlocked=0;onXml=()->{};
        catalog=new LiveConfig();original=catalog.home.groups.get(0).channels.get(0);
        player=new PlayerManager();guide=new LiveMetadata(player,new BrowseLibrary());
    }
    static void worker() throws Exception {
        while(!work.isEmpty()){
            var task=work.remove();
            task.run();
            if(!task.isCancelled())task.get();
        }
    }
    static void deliver(){while(!mainQueue.isEmpty())mainQueue.remove().run();}
    static void change(int which){
        Group g=catalog.home.groups.get(0);
        switch(which){
            case 0 -> catalog.home=new Live();
            case 1 -> catalog.home.groups.set(0,new Group());
            case 2 -> g.channels.set(0,new Channel());
            case 3 -> g.hidden=true;
            case 4 -> g.channels.clear();
            case 5 -> catalog.taskId.incrementAndGet();
            case 6 -> catalog.config=new Config();
            case 7 -> catalog.home.groups.clear();
            case 8 -> catalog.loadSelection=new Object();
            default -> throw new AssertionError();
        }
    }
    static boolean stale(int moment,int which) throws Exception {
        reset();
        guide.refresh();
        switch(moment){
            case 0 -> change(which);                           // queued work
            case 1 -> onXml=()->change(which);                // between fetches
            case 2 -> {worker();change(which);}               // posted result
            case 3 -> {worker();deliver();change(which);timers.remove().run();}
            default -> throw new AssertionError();
        }
        worker();deliver();
        int completed=moment==3?1:0;
        return xml==(moment==0?0:1) && epg==(moment<2?0:1) && applied.size()==completed
            && events.size()==completed*2 && timers.isEmpty() && catalog.load==0;
    }
    static boolean sameLabel(String label,boolean saved,int mode) throws Exception {
        reset();
        var groups=catalog.home.groups;
        Group station=groups.get(0);
        station.name=label;
        var favorites=new Group();
        favorites.name=label;
        favorites.keep=true;
        if(!saved)favorites.channels.clear();
        groups.add(0,favorites); // the app inserts its own synthetic row before the provider rows
        String id="LC:"+label+"|0";
        if(mode==0) {
            var chosen=LiveBrowse.findEntry(id);
            return chosen!=null && chosen.group()==station && chosen.channel()==original;
        }
        if(mode==1) {
            player.item=new MediaItem(id);
            guide.refresh();worker();deliver();
            return applied.equals(List.of(original)) && unlocked==0 && timers.size()==1;
        }
        if(mode==2) { // a group that is hidden must not win
            station.hidden=true;
            var chosen=LiveBrowse.findEntry(id);
            return saved ? chosen!=null && chosen.group()==favorites : chosen==null;
        }
        groups.remove(1); // keep LC identifiers that never had a provider collision working
        var chosen=LiveBrowse.findEntry(id);
        return saved ? chosen!=null && chosen.group()==favorites : chosen==null;
    }
    static boolean controls(int mode) throws Exception {
        reset();
        if(mode==0)return LiveBrowse.findEntry("LC:A|B|0").channel()==original && catalog.load==1;
        if(mode==1)player.item=new MediaItem("VOD:0");
        if(mode==2)player.item=null;
        if(mode==3)catalog.home.groups.clear();
        guide.refresh();
        if(mode==4)guide.cancel();
        worker();
        if(mode==5)guide.cancel();
        if(mode==6)player.item=new MediaItem("LC:A|B|1");
        deliver();
        if(mode<=6)return applied.isEmpty()&&timers.isEmpty()&&events.isEmpty()&&catalog.load==0;
        var timer=timers.remove();
        if(mode==7)guide.cancel();
        if(mode==8){change(0);guide.refresh();}
        timer.run();
        worker();deliver();
        if(mode==7)return applied.equals(List.of(original))&&epg==1&&timers.isEmpty();
        Channel second=catalog.home.groups.get(0).channels.get(0);
        return applied.equals(List.of(original,second)) && xml==(mode==8?2:1) && epg==2 && timers.size()==1
            && events.equals(List.of("LG:A|B","LIVE_KEEP","LG:A|B","LIVE_KEEP"))
            && catalog.load==0 && unlocked==0;
    }
    public static void main(String[] args) throws Exception {
        int pass=0,total=0;
        for(int m=0;m<4;m++)for(int c=0;c<9;c++){
            total++;
            if(stale(m,c))pass++;else System.out.println("FAIL turn="+m+" change="+c+" updates="+applied.size()
                    +" otherStation="+applied.stream().anyMatch(ch->ch!=original)+" events="+events.size()
                    +" timers="+timers.size()+" lazy="+catalog.load+" xml="+xml+" epg="+epg);
        }
        for(String name:List.of("收藏","Keep","A|B"))for(boolean saved:List.of(false,true))
            for(int m=0;m<4;m++){
                total++;
                if(sameLabel(name,saved,m))pass++;else System.out.println("FAIL group="+name+" saved="+saved+" mode="+m);
            }
        for(int m=0;m<10;m++){
            total++;
            if(controls(m))pass++;else System.out.println("FAIL control="+m);
        }
        System.out.println("TV_BROWSE_GUIDE "+pass+"/"+total+" JVM_ONLY");
        if(pass!=total)throw new AssertionError("wrong guide lifetime");
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    java = Path(tmp) / "BrowseGuide.java"
    java.write_text(projection, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:-options", "-proc:none", "-encoding", "UTF-8", "-d", tmp, str(java)], check=True)
    subprocess.run(["java", "-cp", tmp, "BrowseGuide"], check=True)
