# SPDX-License-Identifier: GPL-3.0-only
"""Resolve an LC item on a worker, deliver it to the real selection method after a catalog change."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
service = (src / "service/PlaybackService.java").read_text(encoding="utf-8")
browse = (src / "browse/LiveBrowse.java").read_text(encoding="utf-8")
tag = (src / "browse/BrowsePlayback.java").read_text(encoding="utf-8")
tree = (src / "browse/BrowseTree.java").read_text(encoding="utf-8")
base = (src / "api/config/BaseConfig.java").read_text(encoding="utf-8")


def section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


channel = (src / "bean/Channel.java").read_text(encoding="utf-8")
request = (src / "playback/live/LivePlayRequest.java").read_text(encoding="utf-8")
code = r"""
import java.util.*;
import java.util.stream.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
public class BrowseSelection {
    @interface Nullable {}
    @interface NonNull {}
    static class BrowsePlayback {
        static final HistoryPolicy historyPolicy=new HistoryPolicy();
""" + section(tag, "    private final String mediaId;", "    @Nullable\n    public String getFolderId") + \
    section(tag, "    public void activate(", "    public boolean saveProgress(") + """
    }
    // The normal host suite has only the JDK. Keep Guava operations as ordered list doubles.
    static class ImmutableList<E> extends ArrayList<E> {
        static <V> ImmutableList<V> of(){return new ImmutableList<>();}
        static <V> Collector<V,?,ImmutableList<V>> toImmutableList(){return Collectors.toCollection(ImmutableList::new);}
        static <V> Builder<V> builder(){return new Builder<>();}
        static class Builder<V> extends ImmutableList<V>{ImmutableList<V> build(){return this;}}
    }
    static class BrowseSearch {static String key(String s){return s;}}
    static class R {static class drawable {static final int ic_browse_folder=0;}}
    static class AppDatabase {static final String SYMBOL="@@@";}
    record Keep(String getKey){static List<Keep> getLive(){return List.of(new Keep("target"));}}
    static class BrowseTree {
        static MediaItem folder(String id,String title,int icon){return new MediaItem(id,title);}
""" + section(tree, "    public interface LiveGuide", "    @Nullable\n    public static Result getBrowseResult") + \
    section(tree, "    public static Result getBrowseResult(", "    @NonNull\n    static ImmutableList<MediaItem> page(") + r"""
        static MediaItem stream(BrowsePlayback tag,String title,String subtitle,String art){
            return new MediaItem(tag.getMediaId(),tag);
        }
    }
    static """ + browse[browse.index("class LiveBrowse {"):browse.index("    private static MediaMetadata metadata(")] + """
        private static MediaMetadata metadata(Live l,Channel c){return new MediaMetadata();}
""" + browse[browse.index("    @NonNull\n    static ImmutableList<MediaItem> getChannels"):] + """
    static class PlaybackService {
        BrowsePlayback browsePlayback;
        int canceled;
        Player player=new Player();
        Binding binding;
        Session session=new Session();
        GuideRefresh liveMetadata=new GuideRefresh();
        void cancelNavigation(){canceled++;}
        void redirectPush(String url){throw new AssertionError();}
        void setNavigationCallback(Object a,Object b){}
        void resetSessionActivity(){}
""" + section(service, "    private boolean setBrowseItem(", "    private void redirectPush(") + """
    }
    static class Config {}
    static class LiveConfig {
        final AtomicInteger taskId=new AtomicInteger();
        Config config=new Config();
        Live home=new Live();
        static LiveConfig get(){return catalog;}
        int loads;
        void ensureLoaded(){loads++;}
        Config getConfig(){return config;}
        Live getHome(){return home;}
""" + section(base, "    public final BooleanSupplier currentLoad", "    public void load(Callback") + r"""
    }
    static class Live {
        String saved="";
        String getKeep(){return saved;}
        List<Group> groups=new ArrayList<>(List.of(new Group()));
        List<Group> getGroups(){return groups;}
        List<String> getEpgXml(){return List.of();}
        int getZoneId(){return 0;}
    }
    static class Group {
        List<Channel> channels=new ArrayList<>(List.of(new Channel()));
        String name="G";
        boolean keep,hidden;
        String getName(){return name;}
        boolean isHidden(){return hidden;}
        boolean isKeep(){return keep;}
        List<Channel> getChannel(){return channels;}
    }
    static class EpgData {}
    static """ + request[request.index("public final class LivePlayRequest"):] + """
    static class Channel {
        int index;
        List<String> urls=new ArrayList<>(List.of("fixture$first","fixture$other"));
        Group getGroup(){return null;}
        List<Channel> favoriteOwners;
        Object getDrm(){return null;}
        Object manualPlaybackScope(){return this;}
""" + section(channel, "    public List<String> getUrls()", "    public void setUrls(") + \
    section(channel, "    public int getIndex()", "    public void setIndex(") + \
    section(channel, "    public String getCurrent()", "    public boolean isOnly()") + r"""
        Channel getData(int zone){return this;}
        List<?> getList(){throw new AssertionError("guide fetch inside selection");}
        String name="same", number="1";
        String getNumber(){return number;}
        String getName(){return name;}
        String getShow(){return getName();}
        String getLogo(){return "";}
""" + channel[channel.index("    @Override\n    public boolean equals("):channel.rindex("}")] + r"""
    }
    static class LiveApi {
        static Result getUrl(Channel c){during.run();return new Result(c);}
        static void parseXml(Live l){throw new AssertionError();}
        static void getEpg(Channel c,int zone){throw new AssertionError();}
    }
    static class C {static final long TIME_UNSET=-1;}
    static class TextUtils {static boolean isEmpty(String value){return value==null||value.isEmpty();}}
    static class SessionError {static final int ERROR_UNKNOWN=-1; SessionError(int code,String m){}}
    static class Session {void sendError(SessionError e){throw new AssertionError();}}
    static class Source {static boolean isPush(String url){return false;}}
    static class Binding {Runnable onReplaced(){throw new AssertionError();}}
    static class GuideRefresh {int count; void refresh(){count++;}}
    static class Player {
        Result accepted;
        boolean browse(Result r,String id,MediaMetadata meta,long position){accepted=r;return true;}
    }
    static class History {
        long position;
        History copy(){History h=new History();h.position=position;return h;}
        String getKey(){return "S";}
        String getVodFlag(){return "F";}
        String getEpisodeUrl(){return "E";}
        long getPosition(){return position;}
        long getDuration(){return 4321;}
        void setPosition(long p){position=p;}
        void setDuration(long d){}
        void setCreateTime(long t){}
    }
    static class HistoryPolicy {void saveCurrent(History h,boolean save){}}
    record Result(Channel station) {
        String getRealUrl(){return "fixture";}
        boolean hasMsg(){return false;}
        String getMsg(){return "";}
        Result getUrl(){return this;}
        String v(){return getRealUrl();}
    }
    static class MediaMetadata {
        String title;
        MediaMetadata buildUpon(){return this;}
        MediaMetadata setTitle(String t){title=t;return this;}
        MediaMetadata setDisplayTitle(String t){return this;}
        MediaMetadata build(){return this;}
    }
    static class LocalConfiguration {Object tag;}
    static class MediaItem {
        static class Builder extends MediaItem {
            Builder(){super("",null);}
            Builder setMediaId(String id){mediaId=id;return this;}
        }
        String mediaId;
        MediaMetadata mediaMetadata;
        LocalConfiguration localConfiguration=new LocalConfiguration();
        MediaItem(String id,Object tag){mediaId=id;localConfiguration.tag=tag;}
        MediaItem buildUpon(){return new MediaItem(mediaId,localConfiguration.tag);}
        MediaItem setMediaMetadata(MediaMetadata md){mediaMetadata=md;return this;}
        MediaItem setTag(Object tag){localConfiguration.tag=tag;return this;}
        MediaItem build(){return this;}
    }
    static LiveConfig catalog;
    static Runnable during;
    static void change(int which){
        switch(which){
            case 0 -> catalog.home=new Live();
            case 1 -> catalog.home.groups.set(0,new Group());
            case 2 -> catalog.home.groups.get(0).channels.set(0,new Channel());
            case 3 -> catalog.taskId.incrementAndGet();
            case 4 -> catalog.config=new Config();
            case 5 -> catalog.home.groups.clear();
            case 6 -> catalog.home.groups.get(0).channels.get(0).index=1; // same address, different line
            case 7 -> catalog.home.groups.get(0).channels.get(0).urls.set(0, "other$first");
            case 8 -> catalog.home.groups.get(0).channels.get(0).urls.clear();
            default -> throw new AssertionError();
        }
    }
    static boolean check(int mode,int which) throws Exception {
        catalog=new LiveConfig();
        during=()->{};
        PlaybackService service=new PlaybackService();
        Channel old=catalog.home.groups.get(0).channels.get(0);
        if(mode==0)during=()->change(which);
        MediaItem item=LiveBrowse.resolve("LC:G|0");
        if(mode==0)return item==null;
        if(item==null || BrowseTree.getBrowseResult(item).station()!=old)return false;
        if(mode==1)change(which);
        if(mode==2)item.mediaId="LC:G|1";
        if(mode==3)item.localConfiguration.tag=null; // local tag omitted on a bundle boundary
        if(mode==4)catalog.home.groups.get(0).channels.add(new Channel());
        if(mode==8)old.urls.set(0,"fixture$new-label"); // source and index unchanged
        if(mode==9)old.urls.set(1,"other$second"); // only an unselected line changed
        if(mode==5){
            change(0);
            item=LiveBrowse.resolve("LC:G|0"); // explicit user selection of replacement
        }
        if(mode==6){
            History bookmark=new History();
            bookmark.position=1234;
            item=new MediaItem("VOD:V",new BrowsePlayback("VOD:V",new Result(null),new History(),null));
            change(0);
            item=BrowsePlayback.withBookmark(item,bookmark);
            if(BrowsePlayback.from(item).getResumePositionMs()!=1234)return false;
        }
        boolean accepted=service.setBrowseItem(item,0);
        if(mode<4 && accepted)System.out.println("STALE_ACCEPTED mode="+mode+" change="+which
                +" canceled="+service.canceled+" oldStation="+(service.player.accepted.station()==old)
                +" refreshed="+service.liveMetadata.count);
        if(mode<4)return !accepted && service.canceled==0 && service.player.accepted==null
                && service.liveMetadata.count==0 && BrowseTree.getBrowseResult(item)==null;
        return accepted && service.canceled==1 && service.liveMetadata.count==1
                && service.player.accepted.station()==(mode==6?null:catalog.home.groups.get(0).channels.get(0))
                && catalog.loads==(mode==5?2:1);
    }
    static Channel station(String id) throws Exception {
        MediaItem item=LiveBrowse.resolve(id);
        return item==null?null:BrowseTree.getBrowseResult(item).station();
    }
    static boolean[] duplicates(String label) throws Exception {
        catalog=new LiveConfig();
        during=()->{};
        Group a=new Group(),b=new Group(),c=new Group(),saved=new Group(),hidden=new Group();
        Group literal=new Group(),literal2=new Group();
        saved.keep=hidden.hidden=true;
        a.name=b.name=c.name=saved.name=hidden.name=label;
        literal.name=label+"|#3";
        literal2.name=label+"|#3|";
        catalog.home.groups=new ArrayList<>(List.of(saved,a,hidden,b,literal,c,literal2));
        Channel old=a.channels.get(0),chosen=b.channels.get(0),target=new Channel();
        chosen.urls.set(0,"line@@@ID$first");
        target.name="target";
        b.channels.add(target);
        a.channels.add(new Channel());
        var folders=LiveBrowse.getGroups();
        String f=folders.get(1).mediaId;
        var rows=LiveBrowse.getChannels(f);
        String id=rows.get(0).mediaId;
        String next=rows.get(1).mediaId;
        var search=LiveBrowse.search("target");
        var favorites=LiveBrowse.getFavorites();
        MediaItem moved=LiveBrowse.navigate(id,1);
        MediaItem back=LiveBrowse.navigate(id,-1);
        catalog.home.saved=label+"@@@same@@@line@@@ID";
        MediaItem resume=LiveBrowse.navigate("LIVE",1);
        MediaItem resolved=LiveBrowse.resolve(id);
        BrowseTree.LiveGuide guide=LiveBrowse.captureGuide(id);
        var result=new boolean[] {
            folders.size()==5 && folders.stream().map(i->i.mediaId).distinct().count()==5,
            folders.get(0).mediaId.equals("LG:"+label) && station("LC:"+label+"|0")==old,
            LiveBrowse.getItem(f).localConfiguration.tag.equals(label),
            rows.get(1).mediaMetadata.title.equals("1 target"),
            station(id)==chosen && station(next)==target,
            station(LiveBrowse.getItem(id).mediaId)==chosen,
            BrowseTree.getLiveGroupId(id).equals(f),
            search.size()==1 && station(search.get(0).mediaId)==target,
            favorites.size()==1 && station(favorites.get(0).mediaId)==target,
            moved!=null && BrowseTree.getBrowseResult(moved).station()==target,
            back!=null && BrowseTree.getBrowseResult(back).station()==target,
            resume!=null && BrowseTree.getBrowseResult(resume).station()==target,
            station("LC:"+literal.name+"|0")==literal.channels.get(0),
            station("LC:"+literal2.name+"|0")==literal2.channels.get(0),
            station(LiveBrowse.getChannels(folders.get(3).mediaId).get(0).mediaId)==c.channels.get(0),
            guide!=null && guide.current(),
            false,false,false,false,false,false
        };
        int end=result.length;
        catalog.home.saved=label+"@@@same"; // legacy bookmark
        result[end-6]=LiveBrowse.navigate("LIVE",1).mediaId.equals("LC:"+label+"|1");
        catalog.home.saved=label+"@@@same@@@line@@@ID$first";
        result[end-5]=LiveBrowse.navigate("LIVE",1).mediaId.equals(next);
        Group unrelated=new Group();
        unrelated.name="other";
        catalog.home.groups.add(0,unrelated);
        result[end-4]=guide.current() && station(id)==chosen;
        catalog.home.groups.remove(0);
        old.name=chosen.name="";
        catalog.home.saved=label+"@@@@@@line@@@ID";
        MediaItem anonymous=LiveBrowse.navigate("LIVE",1);
        result[end-3]=anonymous!=null && anonymous.mediaId.equals(next);
        old.urls.set(0,"line@@@ID$conflict");
        result[end-2]=LiveBrowse.navigate("LIVE",1)==null;
        b.hidden=true;
        result[result.length-1]=!guide.current() && BrowsePlayback.from(resolved)==null;
        return result;
    }
    static Channel row(String title,String number,String stream) {
        Channel c=new Channel();
        c.name=title;
        c.number=number;
        c.urls=new ArrayList<>(List.of(stream));
        return c;
    }
    static List<String> searchIds(String query) {
        return LiveBrowse.search(query).stream().map(item->item.mediaId).toList();
    }
    static boolean[] liveSearch() throws Exception {
        catalog=new LiveConfig();
        during=()->{};
        Group a=new Group(), b=new Group(), c=new Group(), locked=new Group(), keep=new Group();
        a.name=b.name="News";
        c.name="Other";
        locked.name="Locked";
        keep.name="Favorites";
        locked.hidden=true;
        keep.keep=true;
        Channel first=row("target","01","first$live");
        Channel alternate=row("target","01","alternate$live");
        Channel third=row("target","08","other$live");
        Channel fourth=row("target","20","later$live");
        a.channels=new ArrayList<>(List.of(first,alternate,row("weather","15","weather$live")));
        b.channels=new ArrayList<>(List.of(third));
        c.channels=new ArrayList<>(List.of(fourth));
        locked.channels=new ArrayList<>(List.of(row("target","09","locked$live")));
        keep.channels=new ArrayList<>(List.of(row("target","00","keep$live")));
        catalog.home.groups=new ArrayList<>(List.of(keep,a,b,c,locked));
        var exact=List.of("LC:News|0","LC:News|1","LC:News|#2|0","LC:Other|0");
        var found=LiveBrowse.search("target");
        var resolved=new ArrayList<Channel>();
        for (var item:found) resolved.add(BrowseTree.getBrowseResult(LiveBrowse.resolve(item.mediaId)).station());
        var faves=LiveBrowse.getFavorites();
        return new boolean[]{
            searchIds("target").equals(exact),
            resolved.size()==4 && resolved.get(0)==first && resolved.get(1)==alternate
                && resolved.get(2)==third && resolved.get(3)==fourth,
            searchIds("01").equals(List.of("LC:News|0","LC:News|1")),
            searchIds("08").equals(List.of("LC:News|#2|0")),
            searchIds("09").isEmpty() && searchIds("00").isEmpty(),
            searchIds("weather").equals(List.of("LC:News|2")) && searchIds("missing").isEmpty(),
            faves.size()==1 && faves.get(0).mediaId.equals("LC:News|0"),
        };
    }
    public static void main(String[] args) throws Exception {
        int pass=0,total=0;
        for(int mode=0;mode<10;mode++)for(int which=0;which<(mode<2?9:1);which++){
            total++;
            if(check(mode,which))pass++;else System.out.println("FAIL mode="+mode+" change="+which);
        }
        System.out.println("TV_BROWSE_SELECTION "+pass+"/"+total+" JVM_ONLY");
        if(pass!=total)throw new AssertionError("stale handoff or valid selection rejected");
        total=pass=0;
        for(String label:List.of("News", "新|聞", "收藏", "A|#2|")){
            boolean[] found=duplicates(label);
            for(int i=0;i<found.length;i++){
                total++;
                if(found[i])pass++;else System.out.println("FAIL duplicate "+label+" check="+i);
            }
        }
        System.out.println("TV_BROWSE_DUPLICATE_GROUPS "+pass+"/"+total+" JVM_ONLY");
        if(pass!=total)throw new AssertionError("wrong provider group");
        var search=liveSearch();
        pass=0;
        for(int i=0;i<search.length;i++){
            if(search[i])pass++;else System.out.println("FAIL live search case="+i);
        }
        System.out.println("TV_BROWSE_LIVE_SEARCH "+pass+"/"+search.length+" JVM_ONLY");
        if(pass!=search.length)throw new AssertionError("live search lost an addressable channel");
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    java = Path(tmp) / "BrowseSelection.java"
    java.write_text(code, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:-options", "-proc:none", "-encoding", "UTF-8", "-d", tmp, str(java)], check=True)
    subprocess.run(["java", "-cp", tmp, "BrowseSelection"], check=True)
