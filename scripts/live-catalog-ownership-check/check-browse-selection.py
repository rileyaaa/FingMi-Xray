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
    static class BrowseTree {
""" + section(tree, "    public interface LiveGuide", "    @Nullable\n    public static String getLiveGroupId") + \
    section(tree, "    public static Result getBrowseResult(", "    static int wrapIndex(") + r"""
        static MediaItem stream(BrowsePlayback tag,String title,String subtitle,String art){
            return new MediaItem(tag.getMediaId(),tag);
        }
    }
    static class LiveBrowse {
        static final String LIVE_CH="LC:";
        static MediaMetadata metadata(Live l,Channel c){return new MediaMetadata();}
""" + section(browse, "    static BrowseTree.LiveGuide captureGuide(", "    private static MediaMetadata metadata(") + \
    section(browse, "    static MediaItem resolve(", "    @Nullable\n    static MediaItem navigate") + \
    browse[browse.index("    private static MediaItem resolveChannel("):] + """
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
        List<Group> groups=new ArrayList<>(List.of(new Group()));
        List<Group> getGroups(){return groups;}
        List<String> getEpgXml(){return List.of();}
        int getZoneId(){return 0;}
    }
    static class Group {
        List<Channel> channels=new ArrayList<>(List.of(new Channel()));
        String getName(){return "G";}
        boolean isHidden(){return false;}
        boolean isKeep(){return false;}
        List<Channel> getChannel(){return channels;}
    }
    static class EpgData {}
    static """ + request[request.index("public final class LivePlayRequest"):] + """
    static class Channel {
        int index;
        List<String> urls=new ArrayList<>(List.of("fixture$first","fixture$other"));
        Group getGroup(){return null;}
        Object getDrm(){return null;}
""" + section(channel, "    public List<String> getUrls()", "    public void setUrls(") + \
    section(channel, "    public int getIndex()", "    public void setIndex(") + \
    section(channel, "    public String getCurrent()", "    public int findSavedLine(") + r"""
        Channel getData(int zone){return this;}
        List<?> getList(){throw new AssertionError("guide fetch inside selection");}
        String getName(){return "same";}
        String getShow(){return getName();}
        String getLogo(){return "";}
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
    static class MediaMetadata {}
    static class LocalConfiguration {Object tag;}
    static class MediaItem {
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
    public static void main(String[] args) throws Exception {
        int pass=0,total=0;
        for(int mode=0;mode<10;mode++)for(int which=0;which<(mode<2?9:1);which++){
            total++;
            if(check(mode,which))pass++;else System.out.println("FAIL mode="+mode+" change="+which);
        }
        System.out.println("TV_BROWSE_SELECTION "+pass+"/"+total+" JVM_ONLY");
        if(pass!=total)throw new AssertionError("stale handoff or valid selection rejected");
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    java = Path(tmp) / "BrowseSelection.java"
    java.write_text(code, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:-options", "-proc:none", "-encoding", "UTF-8", "-d", tmp, str(java)], check=True)
    subprocess.run(["java", "-cp", tmp, "BrowseSelection"], check=True)
