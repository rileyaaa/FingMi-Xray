# SPDX-License-Identifier: GPL-3.0-only
"""Run with Python 3 and JDK 17+. Use actual row, line and bookmark methods.
Adapters, views and storage are in memory; no network, Android runtime or Room.
"""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2] / "app/src"
common = root / "main/java/com/fongmi/android/tv"
ui = root / "leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java"


def methods(path, *names):
    java = path.read_text(encoding="utf-8")
    if "onKeep" in names:
        cb = java.split("private final PlaybackService.NavigationCallback mNavigationCallback = ", 1)[1].split("\n    };", 1)[0]
        java += "\n" + "\n".join(line[4:] for line in cb.splitlines())
    chunks = []
    for name in names:
        match = re.findall(r"(?ms)^    (?:public|private) [^\n]*?\b" + name + r"\([^\n]*\)(?: throws Exception)? \{.*?^    \}", java)
        if not match:
            raise ValueError((path.name, name))
        chunks.extend(match)
    return "\n".join(chunks)


def projection():
    catchup = (common / "bean/Catchup.java").read_text(encoding="utf-8")
    channel = common / "bean/Channel.java"
    pipe = root / "leanback/java/com/fingmi593/tv/TvPlaybackPipe.java"
    group = common / "bean/Group.java"
    live = common / "bean/Live.java"
    controller = common / "playback/live/LivePlaybackController.java"
    groups = ui.parents[1] / "adapter/GroupAdapter.java"
    channels = ui.parents[1] / "adapter/ChannelAdapter.java"
    config = common / "api/config/LiveConfig.java"
    symbol = re.search(r'public static final String SYMBOL = ".*?";',
                       (common / "db/AppDatabase.java").read_text(encoding="utf-8"))[0]
    parser = common / "api/parser/LiveParser.java"
    patterns = re.findall(r"(?m)^    private static final Pattern .+;$", parser.read_text(encoding="utf-8"))
    fields = re.findall(r"(?m)^    private [\w<>, .]+;$", channel.read_text(encoding="utf-8"))
    return """
import java.util.*;
import java.net.URI;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.stream.Collectors;
import java.util.concurrent.CancellationException;
import java.util.function.Consumer;
import java.util.regex.*;
class FavoriteLines {
    @interface Nullable {}
    static class Source { static boolean isPush(String s){return false;} }
    static class LiveSourceAdmission {static class Ticket {}}
    static class BaseLoader {
        static BaseLoader get(){return new BaseLoader();}
        void requireProxy(String s){if (!s.startsWith("https://tv.invalid/"))throw new AssertionError();}
    }
    record Address(String v){}
    static class Result {
        String finish, url;
        Map<String,String> headers;
        String getRealUrl(){return url;}
        void setUrl(String s){url=s;}
        Address getUrl(){return new Address(url);}
        void setDrm(Drm d){} void setClick(String s){} void setFormat(String s){} void setParse(Integer i){} void setTimeshift(Timeshift t){}
        Map<String,String> getHeader(){return headers;}
        void setHeader(Map<String,String> h){headers=h;}
    }
    // No calls or credentials: change the line exactly between extracting an address
    // and applying catch-up fields and the final station marker.
    static Runnable onResolve;
    static Result resolveUrl(Channel source, LiveSourceAdmission.Ticket ticket, boolean catchup) {
        Result value=source.result();
        onResolve.run();
        return value;
    }
""" + methods(common / "api/LiveApi.java","getUrl") + """

    static class Auth { static class Context {} }
    static class Timeshift {}
    @interface SerializedName { String value(); }
    record EpgData(long getStartTime,long getEndTime){String getRange(){throw new AssertionError();}}
    static """ + catchup[catchup.index("public class Catchup {"):] + """
    static class Drm {
        static Drm create(String key,String type,Map<String,String> headers,boolean forceKey){throw new AssertionError();}
    }
    static class Json {
        static Object parse(String value){throw new AssertionError();}
        static Map<String,String> toMap(Object value){throw new AssertionError();}
    }
    static class ClearKey {
        static Object objectFrom(String value){throw new AssertionError();}
        static Object get(String value){throw new AssertionError();}
    }
    static class MimeTypes {static final String APPLICATION_MPD="dash",APPLICATION_M3U8="hls";}
    static class HttpHeaders {static final String USER_AGENT="User-Agent", ORIGIN="Origin", REFERER="Referer";}
    static class Epg {
        final String getDate, key;
        Epg(){this("","");}
        Epg(String date,String id){getDate=date;key=id;}
        boolean equal(String day){return getDate.equals(day);}
        String getDate(){return getDate;}
        List<?> getList(){return List.of(0);}
    }
    record ProgrammeResult(Map<String,Map<String,Epg>> epgMap, Map<String,String> srcMap){}
""" + methods(common / "api/parser/EpgParser.java", "bindEpg", "bindChannel", "bindGuide") + """

    static class TextUtils { static boolean isEmpty(String s) {return s==null || s.isEmpty();} }
    static class AppDatabase {""" + symbol + """}
    // Controlled worker interruptions at actual parser call sites, without a timer.
    static String stop="";
    static int remaining;
    static void checkpoint(String where) {
        if (where.equals(stop) && --remaining==0) Thread.currentThread().interrupt();
    }
    static class Channel {
        Channel trans() {checkpoint("apply");return this;}
        void applyAuth(Result result){result.finish=getTvgId();} // station marker, no credentials
        void live(Live source, Live guide) {}
""" + "\n".join(fields) + "\n" + methods(
        channel, "result", "isRtsp", "bindFavoriteGuides", "setData", "hasEpgOverride", "appendFavorite", "copyMetadata", "playbackSource",
        "Channel", "create", "copy", "getName", "setName", "getNumber", "setNumber", "getUrls",
        "setUrls", "getIndex", "setIndex", "getGroup", "setGroup", "group", "equals", "hashCode", "getCurrent", "getLine",
        *(["findSavedLine"] if "findSavedLine(" in channel.read_text(encoding="utf-8") else []),
        "setSelected", "isSelected", "switchLine", "getDataList", "setDataList", "getHeaders",
        *(["manualPlaybackScope"] if "manualPlaybackScope(" in channel.read_text(encoding="utf-8") else []),
        *(["favoriteCopy", "favoritePlaybackScope"] if "favoriteCopy(" in channel.read_text(encoding="utf-8") else []),
        *(["findPlaybackScopeLine", "linePlaybackScope"] if "findPlaybackScopeLine(" in channel.read_text(encoding="utf-8") else []),
        *[prefix + field for field in ("Catchup", "Referer", "TvgName", "Header", "Origin", "Format", "Parse",
            "Click", "TvgId", "Logo", "Show", "Drm", "Epg", "Ua") for prefix in ("get", "set")]) + """
    }
    @interface StringRes {}
    static class ResUtil {
        static String favorite="Favorites";
        static String getString(int id,int n){return id==R.string.live_line?"Line "+n:"Unknown";}
        static String getString(int id){return id==R.string.keep?favorite:"Source";}
    }
    static class RouteChoice {
        private Object overrideOwner;
        private Boolean overrideEnabled;
        private void stop(){}
""" + methods(pipe, "clearManualSelection", "prefers", "toggle") + "\n" + methods(ui, "fingmiIdentity") + """
        boolean decide(Channel channel,boolean automatic){
            return prefers(fingmiIdentity(channel,channel.getGroup().getName()),automatic);
        }
        void press(Channel channel,boolean automatic){
            toggle(fingmiIdentity(channel,channel.getGroup().getName()),automatic);
        }
    }
    static class Group {
        { checkpoint("row"); }
        Group trans() {return this;}
""" + "\n".join(re.findall(r"(?m)^    private [\w<>, .]+;$", group.read_text(encoding="utf-8"))) + "\n" + methods(
        group, "Group", "create", "parse", "setPass", "setName", "isKeep", "getName", "getChannel",
        "getPosition", "setPosition", "current", "find", "add", "getPass", "isHidden", "equals", "isEmpty", "skip") + """
    }
    record Keep(String getKey) {
        static List<Keep> entries;
        static int changes;
        static String saved;
        static boolean kept=true;
        static boolean exist(String key) {return kept;}
        static void delete(String key) {saved=key;changes++;}
        static List<Keep> getLive() {return entries;}
    }
    static class Live {
        String keep,epg="",raw;
        Live recent(){return this;}
        String getEpg(){return epg;} void setEpg(String value){epg=value;}
        List<Group> groups=new ArrayList<>();
        List<Group> getGroups(){return groups;}
        boolean pass;
        boolean isPass(){return pass;}
        void setPass(boolean value){pass=value;}
        void save() {disk=keep;}
""" + methods(live, r"find(?=\(Group )", "keep", "setKeep", "getKeep") + """
    }
""" + "\n".join(patterns) + "\n" + methods(parser,"txt","apply","text","requireActive","pendingRows",r"m3u(?:Station)?","extract","extractName","attributeName",
        "skipSpaces","endsQuotedValue","parseCatchup") + "\n" + re.search(
        r"(?ms)^    private static class Setting \{.*?^    \}",
        parser.read_text(encoding="utf-8"))[0] + """
    static class LiveParser {
        static void start(Live item){text(item,item.raw);}
    }
""" + methods(common / "api/LiveApi.java", "parse") + """
    static class LiveConfig {
        static LiveConfig instance=new LiveConfig();
        static LiveConfig get() {return instance;}
        Live home=new Live();
        Live getHome() {return home;}
""" + methods(config, "applyKeepsToGroups", "setKeep", "findKeepPosition","findByChannelNumber") + """
    }
    static class Adapter {
        final List<Channel> mItems=new ArrayList<>();
        void notifyDataSetChanged(){}
        void notifyItemChanged(int i,Boolean payload){}
""" + methods(channels, "addAll","getItemCount","get","setSelected","updateSelection") + """
    }
    static class LiveSetting {
        static boolean across;
        static boolean isAcross(){return across;}
    }
    static class View {
        static final int GONE=8;
        void setVisibility(int v){}
        int cursor;
        boolean hasFocus(){return true;}
        void requestFocus(){}
        int getSelectedPosition(){return cursor;}
        void setSelectedPosition(int p){cursor=p;}
    }
    static class Binding {final Binding widget=this; View channel=new View(), group=new View(), digital=new View();}
    boolean isBindingOwner(){return true;}
    Binding mBinding=new Binding();
    @interface NonNull {}
    static class ViewHolder {
        final ViewHolder binding=this,name=this;
        java.util.function.Consumer<Object> click;
        ViewHolder getRoot(){return this;}
        void setText(String name){}
        void setOnClickListener(java.util.function.Consumer<Object> c){click=c;}
    }
    class Groups {
        final FavoriteLines mListener=FavoriteLines.this;
        final List<Group> mItems=new ArrayList<>();
        void notifyDataSetChanged(){}
""" + methods(groups, "onBindViewHolder", "getItemCount", "get", "addAll", "clear",
              "indexOf", "unmodifiableList") + """
    }
    Groups mGroupAdapter=new Groups();
    Adapter mChannelAdapter=new Adapter();
    Group mGroup;
    Channel mChannel;
    static String disk;
    static class Notify { static void show(int message){} }
    static class R { static class string { static int keep=1, live_line=2, keep_add, keep_del, setting_live; } }
    static class RefreshEvent { static void keep(){} }
    FavoriteLines mLive=this;
    Channel picked,epg;
    void selectChannel(Channel item){picked=item; LiveConfig.get().setKeep(item);}
    void hideUI(){}
    void addKeep(Channel item){Keep.saved=item.getName();Keep.changes++;}
    boolean finishing,destroyed;
    boolean isFinishing(){return finishing;}
    boolean isDestroyed(){return destroyed;}
    final FavoriteLines host=this,state=this;
    Group active;
    void setGroup(Group g){active=g;}
    Group getGroup(){return active;}
    Group setWidth(Group g){return g;}
    static class PassDialog {
        static int opened;
        static PassDialog create(){return new PassDialog();}
        void show(Object owner){opened++;}
    }
    final List<Group> mHides=List.of(new Group("user-hidden"));
    int count;
    Runnable mR4;
    static class App {static void removeCallbacks(Runnable r){}}
""" + methods(controller,"selectGroup","prevChannel","nextChannel","moveChannel","moveGroup","wrap") + methods(ui,r"onItemClick(?=\(Group )",
              "getGroupCount","getGroupPosition","getGroup","setSelected",
              "renderGroupSelection","renderGroupChannels","resetPass","onFind","setPosition",
              *[n for n in ("isPlayingChannelRow",) if n+"(" in ui.read_text()]) + """
    Epg schedule(Channel item){return new Epg();}
    void showEpg(Channel item){epg=item;}
""" + methods(ui,r"onItemClick(?=\(Channel )","onLongClick","isKept","onKeep",
              *[n for n in ("currentChannelRow", "toggleKeep") if n+"(" in ui.read_text()]) + """

    String mArtworkLogo;
    void setArtwork(){mArtworkLogo=mChannel.getLogo();}
    void showInfo(){}
    void setInfo(){}
""" + methods(ui, "getKeep", "setChannelPosition", "renderLineSelection", "refreshKeeps") + (
        methods(ui, "syncKeepLine") if "void syncKeepLine(" in ui.read_text(encoding="utf-8") else "") + """
    static int checks;
    static void check(boolean condition,String detail){
        if (!condition) throw new AssertionError(detail);
        ++checks;
    }
    static Channel channel(String name, String... lines){
        var row=new Channel(name);
        row.setUrls(List.of(lines));
        return row;
    }
    void exercise(boolean merged, boolean browse, boolean changeLine, boolean reorder) {
        var favorites=Group.create(R.string.keep);
        var one=new Group("A");
        var two=new Group("B");
        var groups=List.of(favorites,one,two);
        var source=channel("News","one$A","two$B","three$C");
        one.getChannel().addAll(List.of(channel("Drop","old"),source,channel("Other","other")));
        if (merged) two.getChannel().add(channel("News","four$D"));
        var cfg=LiveConfig.get();
        Keep.entries=List.of(new Keep("Drop"),new Keep("News"),new Keep("Other"));
        cfg.applyKeepsToGroups(groups);
        mGroupAdapter.addAll(groups);
        mGroup=browse?one:favorites;
        mChannelAdapter.addAll(mGroup.getChannel());
        favorites.setPosition(1);
        mChannel=favorites.current();
        mChannel.setIndex(merged?3:1);
        cfg.setKeep(mChannel);
        String original=disk;
        mBinding.channel.cursor=1;
        Keep.entries=List.of(new Keep("News"),new Keep("Other"));
        if (reorder) source.setUrls(merged?List.of("one$A","three$C"):List.of("two$B","one$A","three$C"));
        refreshKeeps();
        check(original.equals(disk),"editing favorites must not write playback state");
        check(favorites.getPosition()==0 && favorites.current().isSelected(),"selected row moved to first");
        check(favorites.current()!=mChannel && mChannel.getGroup()==favorites,"preserve playback owner");
        if (changeLine) {
            mChannel.switchLine(false);
            renderLineSelection(mChannel,false);
            cfg.setKeep(mChannel);
        }
        String expected=disk;
        check(source.getIndex()==0,"source line changed");
        favorites.setPosition(1);
        cfg.setKeep(favorites.current());
        favorites.setPosition(0);
        cfg.setKeep(favorites.current());
        check(expected.equals(disk),"line overwritten on return: expected "+expected+", got "+disk);
        favorites.getChannel().clear();
        cfg.applyKeepsToGroups(groups);
        cfg.home=new Live();
        cfg.home.setKeep(disk);
        int[] pos=cfg.findKeepPosition(groups);
        check(pos[0]==0 && pos[1]==0,"saved row did not reopen");
        favorites.setPosition(pos[1]);
        check(favorites.current().getCurrent().equals(mChannel.getCurrent()),"reopened line changed");
    }
    void controls() {
        var group=Group.create(R.string.keep);
        var providerRow=channel("A","line1","line2","line2");
        var old=Channel.favoriteCopy(providerRow);
        var row=Channel.favoriteCopy(providerRow);
        group.getChannel().add(row);
        group.setPosition(0);
        mChannel=old.group(group);
        old.setIndex(2);
        renderLineSelection(old,true);
        check(row.getIndex()==2,"stable duplicate moved to first match");
        row.setUrls(List.of("line2","line1"));
        renderLineSelection(old,true);
        check(row.getIndex()==0,"shortened list did not follow moved line");
        row.setUrls(List.of("gone","different"));
        row.setIndex(1);
        renderLineSelection(old,true);
        check(row.getIndex()==1,"missing line overrode selection");
        old.setIndex(5);
        renderLineSelection(old,false);
        check(row.getIndex()==1,"stale index");
        old.setIndex(0);
        old.setUrls(Arrays.asList((String)null));
        renderLineSelection(old,true);
        check(row.getIndex()==1,"empty line changed selection");
        old.setUrls(List.of("gone"));
        group.setPosition(-1);
        renderLineSelection(old,true);
        group.setPosition(1);
        renderLineSelection(old,false);
        check(row.getIndex()==1,"out-of-range cursor affected another row");
        group.setPosition(0);
        row.setName("Not A");
        renderLineSelection(old,true);
        check(row.getIndex()==1,"removed favorite changed another channel");
        row.setName("A");
        mChannel=row;
        renderLineSelection(old,true);
        check(row.getIndex()==1,"retired playback owner changed the line");
        mChannel=null;
        renderLineSelection(null,false);
        mChannel=old;
        ResUtil.favorite="收藏";
        renderLineSelection(old,false);
        check(row.getIndex()==0,"a locale change detached the generated favorites group");
        ResUtil.favorite="Favorites";
        var provider=new Group("Source");
        provider.getChannel().add(row);
        provider.setPosition(0);
        old.group(provider);
        row.setIndex(1);
        renderLineSelection(old,false);
        check(row.getIndex()==1,"non-favorites group was modified");
    }
    void txtDirectives() {
        var source=new Live();
        txt(source,String.join("\\n",
            "A,#genre#",
            "ua=Fixture",
            "#KODIPROP:inputstream.adaptive.common_headers=X-List=local,https://tv.invalid/catalog",
            "origin local,https://tv.invalid/01",
            "ua Plus,https://tv.invalid/02?ua=label",
            "origin UHD=1,https://tv.invalid/04",
            "News,https://tv.invalid/03"));
        var channels=source.getGroups().get(0).getChannel();
        int passed=0;
        if(channels.size()==4) passed++;
        for(String name:List.of("origin local","ua Plus","origin UHD=1","News")){
            var channel=channels.stream().filter(item->item.getName().equals(name)).findFirst().orElse(null);
            if(channel!=null && channel.getHeaders().equals(Map.of("User-Agent","Fixture","X-List","local,https://tv.invalid/catalog"))) passed++;
        }
        System.out.println("TV_TXT_DIRECTIVES "+passed+"/5 JVM_ONLY");
        check(passed==5,"parsed a setting as a station or a station as a setting");
    }
    void txtHeaders() {
        String config="#KODIPROP:inputstream.adaptive.stream_headers=";
        var source=new Live();
        txt(source,String.join("\\n",
            "A,#genre#",
            "ua=Fixture",
            config+"X-Base=one&X-Variant=default",
            "A1,https://tv.invalid/01|X-Variant=red&X-Only=first#https://tv.invalid/02",
            "A2,https://tv.invalid/03",
            "A3,https://tv.invalid/04|X-Variant=blue",
            config+"X-Base=two",
            "A4,https://tv.invalid/05",
            "B,#genre#",
            "B1,https://tv.invalid/06|X-Variant=green",
            "B2,https://tv.invalid/07"));
        var a=source.getGroups().get(0).getChannel();
        var b=source.getGroups().get(1).getChannel();
        check(a.size()==4 && b.size()==2,"changed TXT row count");
        check(a.get(0).getUrls().size()==2,"lost backup");
        var actual=List.of(a.get(0),a.get(1),a.get(2),a.get(3),b.get(0),b.get(1));
        var expected=List.of(
            Map.of("User-Agent","Fixture","X-Base","one","X-Variant","red","X-Only","first"),
            Map.of("User-Agent","Fixture","X-Base","one","X-Variant","default"),
            Map.of("User-Agent","Fixture","X-Base","one","X-Variant","blue"),
            Map.of("User-Agent","Fixture","X-Base","two","X-Variant","default"),
            Map.of("X-Variant","green"),
            Map.of());
        int valid=0;
        for(int i=0;i<actual.size();i++){
            if(actual.get(i).getHeaders().equals(expected.get(i)))valid++;
            else System.out.println("FAIL TXT headers: "+actual.get(i).getName()+" "+actual.get(i).getHeaders());
        }
        System.out.println("TV_TXT_ROW_HEADERS "+valid+"/6 JVM_ONLY");
        check(valid==6,"misassigned row metadata");
    }
    boolean providerGroup(boolean m3u,boolean kept,String label,int mode) throws Exception {
        ResUtil.favorite=label;
        String section=mode==3?"News":label;
        var feed=LiveConfig.get().home=new Live();
        String url="https://tv.invalid/one", other="https://tv.invalid/two";
        String one=m3u?"#EXTINF:-1 group-title=\\""+section+"\\",One\\n"+url:section+",#genre#\\nOne,"+url;
        String two=m3u?"#EXTINF:-1 group-title=\\"Other\\",Two\\n"+other:"Other,#genre#\\nTwo,"+other;
        feed.raw=(m3u?"#EXTM3U\\n":"")+(mode==2?two+"\\n":"")+one+(mode==1?"\\n"+two:"");
        Keep.entries=kept?List.of(new Keep("One")):List.of();
        parse(feed);
        var groups=feed.getGroups();
        int size=mode==1||mode==2?3:2;
        if(groups.size()!=size || !groups.get(0).isKeep())return false;
        int index=mode==2?2:1;
        var provider=groups.get(index);
        if(provider.isKeep() || !provider.getName().equals(section) || provider.skip())return false;
        var source=provider.getChannel().get(0);
        parse(feed); // retained feed, including an empty generated group
        if(groups.size()!=size || groups.get(index)!=provider || !groups.get(0).isKeep())return false;
        if(groups.get(0).getChannel().size()!=(kept?1:0))return false;
        mGroupAdapter.addAll(groups);
        setPosition(LiveConfig.get().findKeepPosition(groups));
        if(picked!=groups.get(1).getChannel().get(0))return false;
        mChannel=picked;
        Keep.entries=kept?List.of():List.of(new Keep("One"));
        refreshKeeps();
        var favorites=groups.get(0).getChannel();
        return favorites.size()==(kept?0:1) && (kept || favorites.get(0)!=source && favorites.get(0).getCurrent().equals(url))
              && provider.getChannel().size()==1 && provider.getChannel().get(0)==source && source.getCurrent().equals(url);
    }
    void cancelledImport() throws Exception {
        int clean=0, reopened=0, total=0;
        var cfg=LiveConfig.get();
        for(boolean m3u:List.of(false,true)) for(boolean preset:List.of(false,true))
        for(String where:List.of("before","row","apply")) for(int step:List.of(1,2,3)) {
            if(where.equals("before") && step!=1)continue;
            String url="https://tv.invalid/", old=url+"old.xml", guide=url+"new.xml";
            var feed=cfg.home=new Live();
            Keep.entries=List.of(new Keep("TVBS"));
            String original=preset?"configured":"";
            feed.setEpg(original);
            String target="Final"+AppDatabase.SYMBOL+"TVBS"+AppDatabase.SYMBOL+url+"new-three";
            feed.setKeep(target);
            String list=m3u?String.join("\\n","#EXTM3U url-tvg=\\""+guide+"\\"",
                    "#EXTINF:-1 group-title=\\"First\\",News",url+"new-one",
                    "#EXTINF:-1 group-title=\\"Second\\",Weather",url+"new-two",
                    "#EXTINF:-1 group-title=\\"Final\\",TVBS",url+"new-three")
                    :String.join("\\n","First,#genre#","News,"+url+"new-one","Second,#genre#",
                            "Weather,"+url+"new-two","Final,#genre#","TVBS,"+url+"new-three");
            feed.raw=list.replace("new-", "old-").replace(guide,old);
            String prior=disk;
            stop=where;
            remaining=step;
            if(where.equals("before"))Thread.currentThread().interrupt();
            boolean cancelled=false;
            try { parse(feed); }
            catch (java.util.concurrent.CancellationException expected) {cancelled=true;}
            finally {stop="";}
            boolean preserved=Thread.interrupted();
            if(cancelled && preserved && feed.getGroups().isEmpty() && feed.getEpg().equals(original)
                    && feed.getKeep().equals(target) && Objects.equals(prior,disk))clean++;
            feed.raw=list;
            parse(feed);
            var items=feed.getGroups();
            if(items.size()==4 && items.get(0).isKeep() && items.get(0).getChannel().size()==1) {
                mGroupAdapter.clear();mGroupAdapter.addAll(items);picked=null;
                setPosition(cfg.findKeepPosition(items));
                if(picked==items.get(3).getChannel().get(0) && picked.getCurrent().equals(url+"new-three")
                        && items.get(0).getChannel().get(0).getCurrent().equals(url+"new-three")
                        && feed.getEpg().equals(m3u&&!preset?guide:original)
                        && target.equals(disk)) reopened++;
            }
            total++;
        }
        System.out.println("TV_IMPORT_INTERRUPTED clean="+clean+"/"+total+" reopen="+reopened+"/"+total+" JVM_ONLY");
        check(clean==total && reopened==total,"retired parse affected the next catalog");
    }
    void catalogSeparators() throws Exception {
        String one="https://tv.invalid/one", two="https://tv.invalid/two";
        int passed=0,total=0;
        for(boolean m3u:List.of(true,false))for(String separator:List.of("\\n","\\r\\n","\\r","mixed")){
            var feed=LiveConfig.get().home=new Live();
            Keep.entries=List.of();
            String stanza="#EXTINF:-1 group-title=\\"News\\",";
            var lines=m3u ? List.of("#EXTM3U",stanza+"One",one,stanza+"Two",two)
                          : List.of("News,#genre#","One,"+one,"Two,"+two);
            StringBuilder raw=new StringBuilder();
            for(int i=0;i<lines.size();i++)
                raw.append(lines.get(i)).append(separator.equals("mixed")?List.of("\\r\\n","\\r","\\n").get(i%3):separator);
            feed.raw=raw.toString();
            parse(feed);
            total++;
            var groups=feed.getGroups();
            if(groups.size()!=2 || groups.get(1).getChannel().size()!=2)continue;
            mGroupAdapter.clear();mGroupAdapter.addAll(groups);
            picked=null;
            setPosition(LiveConfig.get().findKeepPosition(groups));
            if(picked==null || !one.equals(picked.getCurrent()))continue;
            picked=null;
            onFind("2");
            if(picked!=null && two.equals(picked.getCurrent())
                    && disk.equals("News"+AppDatabase.SYMBOL+"Two"+AppDatabase.SYMBOL+two))passed++;
        }
        System.out.println("TV_CATALOG_SEPARATORS "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"line break merged adjacent channel records");
    }
    void txtEmptyAlternatives() throws Exception {
        String one="https://tv.invalid/one", two="https://tv.invalid/two", label="|X-Label=https://tv.invalid/art";
        int passed=0,total=0;
        for(String mode:List.of("leading","middle","spaces","trailing","pipe","header","orphan","empty","good","mixed")){
            Live feed=LiveConfig.get().home=new Live();
            Keep.entries=List.of(new Keep("NoStream"));
            String row=switch(mode){
                case "leading" -> "#"+one+"#"+two;
                case "middle" -> one+"###"+two;
                case "spaces" -> "  #"+one+"# \\t #"+two;
                case "trailing" -> one+"#"+two+"##";
                case "pipe" -> label+"#"+one+"#"+two;
                case "header" -> one+"#"+two+label;
                case "mixed" -> one+"#local";
                default -> one+"#"+two;
            };
            feed.raw="News,#genre#\\n";
            if(mode.equals("orphan")||mode.equals("empty"))feed.raw+="NoStream,"+label+"\\n";
            if(!mode.equals("empty"))feed.raw+="One,"+row;
            parse(feed);
            var groups=feed.getGroups();
            total++;
            if(mode.equals("empty")){
                if(groups.isEmpty())passed++;
                continue;
            }
            mGroupAdapter.clear();
            mGroupAdapter.addAll(groups);
            picked=null;
            setPosition(LiveConfig.get().findKeepPosition(groups));
            if(picked!=null && picked.getCurrent().equals(one)
                    && disk.equals("News"+AppDatabase.SYMBOL+"One"+AppDatabase.SYMBOL+one)
                    && groups.get(0).getChannel().isEmpty() && groups.get(1).getChannel().size()==1
                    && picked.getUrls().equals(List.of(one,mode.equals("mixed")?"local":two))
                    && picked.getHeaders().equals(mode.equals("header")?Map.of("X-Label","https://tv.invalid/art"):Map.of()))passed++;
            else System.out.println("FAIL TXT alternative "+mode);
        }
        System.out.println("TV_TXT_EMPTY_ALTERNATIVES "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"missing source became selectable");
    }
    void mixedTxtLines() {
        var cfg=LiveConfig.get();
        String marker=AppDatabase.SYMBOL, base="https://tv.invalid/live";
        int valid=0;
        for (String broken:List.of("$","$","$$","$label")) {
            var source=cfg.home=new Live();
            txt(source,"News,"+broken+"#"+base+"$backup#"+base+"2$other$extra");
            var group=source.getGroups().get(0);
            group.setPosition(0);
            var row=group.current();
            check(row.getUrls().size()==3,"lost TXT alternatives");
            var groups=List.of(Group.create(R.string.keep),group);
            String prefix="Source"+marker+"News"+marker;
            source.setKeep(prefix+base);
            try {
                check(Arrays.equals(cfg.findKeepPosition(groups),new int[]{1,0}),"wrong group");
                check(row.getIndex()==1 && row.getCurrent().equals(base),"lost backup selection");
                cfg.setKeep(group.current());
                check((prefix+base).equals(disk),"backup bookmark changed");
                valid++;
            } catch(IndexOutOfBoundsException ex){System.out.println("FAIL TXT restore: "+ex);}
            row.setIndex(0);
            try {
                check(row.getCurrent().isEmpty(),"label without URL is not playable");
                cfg.setKeep(group.current());
                check(prefix.equals(disk),"malformed source has nonempty bookmark");
                valid++;
            } catch(IndexOutOfBoundsException ex){System.out.println("FAIL TXT select: "+ex);}
            row.getUrls().set(0,base+"0");
            row.setIndex(base+"2");
            check(row.getIndex()==2 && row.getCurrent().equals(base+"2"),"multiple labels");
            row.setDrm(new Drm());
            check(row.getCurrent().equals(base+"2$other$extra"),"modified DRM input");
            row.setIndex(base+"$backup");
            check(row.getIndex()==1,"full line mismatch");
        }
        System.out.println("TV_MIXED_TXT_LINES "+valid+"/8 JVM_ONLY");
        if(valid!=8) throw new AssertionError("TXT label-only alternatives");
    }
    // Different groups can intentionally publish stations with the same title.
    void m3uIdentity() throws Exception {
        int valid=0,total=0;
        for (String quote:List.of("\\"","'")) for(String sep:List.of("="," = ","\\t=\\t"))
                for(String variant:List.of("normal","suffix","similar","description","quoted","doubled","adjacent","empty","relabel","renumber")){
            Live feed=LiveConfig.get().home=new Live();
            Keep.entries=List.of();
            String group="East, News";
            if(variant.equals("quoted") || variant.equals("doubled")) group="East, "+quote+"TV"+quote;
            if(variant.equals("adjacent")) group="East, "+quote+quote+"TV";
            String raw=group.replace(quote,(variant.equals("doubled")?quote:"\\\\")+quote);
            String title="News, Local";
            if(variant.equals("suffix")) title+=" group-title=\\"Wrong\\" tvg-id=\\"wrong\\" tvg-chno=\\"5\\"";
            String prefix="#EXTINF:-1 group-title"+sep+quote+raw+quote;
            String info=" tvg-name"+sep+quote+"News, Station"+quote+" tvg-id"+sep+quote+"east.id"+quote
                    +" tvg-logo"+sep+quote+"east.jpg"+quote+" tvg-chno"+sep+quote+"0072"+quote;
            if(variant.equals("similar")) info+=" alt-group-title=\\"Wrong\\" alt-tvg-id=\\"wrong\\" alt-tvg-chno=\\"5\\"";
            if(variant.equals("description")) info+=" summary='For another group-title=\\"Wrong\\" tvg-id=\\"wrong\\" tvg-chno=\\"5\\"'";
            String extra=switch(variant){
                case "empty" -> " tvg-name"+sep+quote+quote+" tvg-logo"+sep+quote+quote;
                case "relabel" -> " tvg-name"+sep+quote+"New"+quote;
                case "renumber" -> " tvg-chno"+sep+quote+"0031"+quote;
                default -> "";
            };
            String one="https://fixture.invalid/one",two="https://fixture.invalid/two",other="https://fixture.invalid/other";
            feed.raw=String.join("\\n","#EXTM3U",prefix+info+","+title,one,prefix+extra+","+title,two,
                    "#EXTINF:-1 group-title"+sep+quote+"West"+quote+","+title,other);
            parse(feed);
            List<Group> groups=feed.getGroups();
            String wanted=variant.equals("renumber")?"0031":"0072";
            String expected=variant.equals("empty")?title:variant.equals("relabel")?"New":"News, Station";
            Group section=groups.get(1);
            Channel station=section.getChannel().get(0);
            mGroupAdapter.clear();
            mGroupAdapter.addAll(groups);
            picked=null;
            onFind(Integer.toString(Integer.parseInt(wanted)));
            station.setIndex(1);
            LiveConfig.get().setKeep(station.group(section));
            String saved=disk;
            station.setIndex(0);
            int[] restored=LiveConfig.get().findKeepPosition(groups);
            Keep.entries=List.of(new Keep(title));
            LiveConfig.get().applyKeepsToGroups(groups);
            boolean[] checks={
                groups.size()==3 && section.getName().equals(group) && groups.get(2).getName().equals("West"),
                station.getName().equals(title) && station.getUrls().equals(List.of(one,two)),
                station.getNumber().equals(wanted) && station.getTvgId().equals("east.id"),
                station.getTvgName().equals(expected) && station.getLogo().equals(variant.equals("empty")?"":"east.jpg"),
                station==picked && active==section,
                saved.equals(group+"@@@"+title+"@@@"+two) && Arrays.equals(restored,new int[]{1,0}) && station.getCurrent().equals(two),
                groups.get(0).getChannel().size()==1 && groups.get(0).getChannel().get(0).getUrls().equals(List.of(one,two,other))
                    && station.getUrls().size()==2
            };
            for(boolean ok:checks){total++;if(ok)valid++;}
        }
        System.out.println("TV_M3U_IDENTITY "+valid+"/"+total+" JVM_ONLY");
        check(valid==total,"group identity lost to a quote, descriptive text or same-name station");
    }
    void m3uPlaybackFields() {
        String source="https://tv.invalid/archive?start={utc:}&end={utcend:}";
        String guide="https://tv.invalid/one.xml,https://tv.invalid/two.xml";
        String stream="https://tv.invalid/live";
        String note="catchup-source=\\"other\\" catchup=\\"append\\" catchup-replace=\\"W,X\\" http-user-agent=\\"Wrong\\"";
        String fakeGuide="tvg-url=\\"other.xml\\"";
        int passed=0,total=0;
        for(String marker:List.of("tvg-url","url-tvg","x-tvg-url","X-url-tvg"))
        for(String q:List.of("\\"","'"))for(String eq:List.of("="," = "))
        for(String mode:List.of("normal","suffix","description","similar","unrelated","shared","station","opt","plain")){
            String header="#EXTM3U "+marker+eq+q+guide+q;
            String fields=" catchup"+eq+q+"default"+q+" catchup-source"+eq+q+source+q
                +" catchup-replace"+eq+q+"a,b"+q;
            String ua=" http-user-agent"+eq+q+"News, West"+q;
            String title="Station, One", opts="";
            String row="#EXTINF:-1 group-title=\\"G\\"";
            if(mode.equals("plain"))header="#EXTM3U:"+marker+"="+guide;
            if(mode.equals("shared"))header+=fields;
            else if(!mode.equals("unrelated"))row+=fields;
            if(!mode.equals("unrelated"))row+=ua;
            switch(mode){
                case "suffix" -> title+=" "+note;
                case "description","unrelated" -> {
                    header+=" summary='Title "+fakeGuide+" "+note+"'";
                    row+=" note='Words "+note+"'";
                }
                case "similar" -> {
                    header+=" fake-"+fakeGuide;
                    row+=" alt-"+note.replace(" "," alt-");
                }
                case "station" -> header+=" catchup=\\"append\\" catchup-source=\\"?at={utc:}\\"";
                case "opt" -> opts="#EXTVLCOPT:http-user-agent=Override\\n";
            }
            Live feed=new Live();
            text(feed,String.join("\\n",header,row+","+title,opts+stream));
            Channel station=feed.getGroups().get(0).getChannel().get(0);
            Catchup replay=station.getCatchup();
            boolean none=mode.equals("unrelated");
            boolean fieldsOk=none?replay.isEmpty():replay.getType().equals("default")
                    && replay.getSource().equals(source) && replay.getReplace().equals("a,b")
                    && replay.format(stream,new EpgData(1_000_000,1_500_000)).equals("https://tv.invalid/archive?start=1000&end=1500");
            String expectedUa=none?"":mode.equals("opt")?"Override":"News, West";
            if(fieldsOk && station.getName().equals(title) && station.getUa().equals(expectedUa)
                    && feed.getEpg().equals(guide) && station.getUrls().equals(List.of(stream)))passed++;
            else if (total-passed<3)
                System.out.println("FAIL "+marker+" "+mode+" catchup="+fieldsOk+" ua="+station.getUa().equals(expectedUa)+" guide="+feed.getEpg().equals(guide));
            total++;
        }
        for (String prefix:List.of("#EXTM3U ","#EXTM3U:","#EXTM3U,")) {
            String raw="https://tv.invalid/one.xml?k=a&v=b,https://tv.invalid/two.xml";
            for (String key:List.of("url-tvg","X-tvg-url")) {
                for(String mode:List.of("raw","configured","fallback","broken","unrelated")){
                    String header=prefix+switch(mode){
                        case "fallback" -> "tvg-url=\\"\\" url-tvg=\\""+raw+"\\"";
                        case "broken" -> "summary='unclosed "+key+"=\\"other\\"";
                        case "unrelated" -> "suffix-"+key+"="+raw;
                        default -> key+"="+raw;
                    };
                    Live feed=new Live();
                    if(mode.equals("configured"))feed.setEpg("configured");
                    text(feed,String.join("\\n",header,"#EXTINF:-1,Station",stream));
                    String expected=switch(mode) {
                        case "configured" -> "configured";
                        case "broken","unrelated" -> "";
                        default -> raw;
                    };
                    if(feed.getEpg().equals(expected))passed++;
                    total++;
                }
            }
        }
        System.out.println("TV_M3U_PLAYBACK_FIELDS "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"misattributed catch-up, user agent or guide");
    }
    void m3uBackups() {
        String quoted=" tvg-chno=\\"0072\\" tvg-id=\\"fixture.guide\\" tvg-name=\\"Station, East\\" tvg-logo=\\"icon-one\\"";
        String replacement=" tvg-chno=\\"0035\\" tvg-id=\\"new.guide\\" tvg-name=\\"Station B\\" tvg-logo=\\"icon-two\\"";
        String group="#EXTINF:-1 group-title=\\"A\\"";
        String both="https://tv.invalid/";
        int passed=0,total=0;
        for (String mode:List.of("absent","partial","empty","replace","firstMissing","repeated")) {
            String second=switch(mode){
                case "partial" -> " tvg-logo=\\"icon-two\\"";
                case "empty" -> " tvg-chno=\\"\\" tvg-id=\\"\\" tvg-name=\\"\\" tvg-logo=\\"\\"";
                case "replace" -> replacement;
                case "firstMissing" -> quoted;
                default -> "";
            };
            var feed=LiveConfig.get().home=new Live();
            String more=mode.equals("repeated")?"\\n"+group+",News\\n"+both+"third":"";
            text(feed,String.join("\\n","#EXTM3U",
                 group+(mode.equals("firstMissing")?"":quoted)+",News",both+"primary",
                 group+second+",News",both+"backup"+more,
                 group+",Next",both+"other"));
            var rows=feed.getGroups().get(0).getChannel();
            var news=rows.get(0);
            check(rows.size()==2 && news.getUrls().equals(mode.equals("repeated")
                ? List.of(both+"primary",both+"backup",both+"third")
                : List.of(both+"primary",both+"backup")),"merged backup sequence");
            boolean empty=mode.equals("empty"), changed=mode.equals("replace");
            String no=empty?"001":changed?"0035":"0072";
            var actual=List.of(news.getNumber(),news.getTvgId(),news.getTvgName(),news.getLogo());
            var expected=List.of(no,empty?"News":changed?"new.guide":"fixture.guide",
                    empty?"News":changed?"Station B":"Station, East",
                    empty?"":changed||mode.equals("partial")?"icon-two":"icon-one");
            for(int i=0;i<actual.size();i++){
                total++;
                if(expected.get(i).equals(actual.get(i))) passed++;
                else System.out.println("FAIL backup "+mode+" "+i+" got="+actual.get(i));
            }
            feed.getGroups().add(0,Group.create(R.string.keep));
            mGroupAdapter.clear();
            mGroupAdapter.addAll(feed.getGroups());
            picked=null;
            onFind(Integer.toString(Integer.parseInt(no)));
            if(picked==news) passed++;
            total++;
            check(rows.get(1).getTvgId().equals("Next") && rows.get(1).getLogo().isEmpty(),"metadata leaked");
        }
        System.out.println("TV_M3U_BACKUP_FIELDS "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"backup row cleared existing station data");
    }
    void m3uIndented() throws Exception {
        String guide="https://tv.invalid/guide.xml",one="https://tv.invalid/one",two="https://tv.invalid/two";
        int total=0,passed=0;
        for(String indent:List.of(""," ","\\t"," \\t  ")) for(String part:List.of("header","station","note","options","all")){
            var feed=LiveConfig.get().home=new Live();
            Keep.entries=List.of();
            boolean all=part.equals("all");
            feed.raw=String.join("\\n",
                    "\\uFEFF"+(all || part.equals("header")?indent:"")+"#EXTM3U url-tvg=\\""+guide+"\\"",
                    "#EXTINF:-1 group-title=\\"News\\",One",
                    (all || part.equals("note")?indent:"")+"# see https://tv.invalid/info",
                    one,
                    (all || part.equals("station")?indent:"")+"#EXTINF:-1 group-title=\\"News\\" tvg-logo=\\"https://tv.invalid/icon\\",Two",
                    (all || part.equals("options")?indent:"")+"#EXTVLCOPT:http-user-agent=Second",
                    two);
            parse(feed);
            mGroupAdapter.clear();
            mGroupAdapter.addAll(feed.getGroups());
            picked=null;
            setPosition(LiveConfig.get().findKeepPosition(feed.getGroups()));
            boolean started=picked!=null && picked.getUrls().equals(List.of(one)) && picked.getCurrent().equals(one)
                    && picked.getUa().isEmpty() && disk.equals("News"+AppDatabase.SYMBOL+"One"+AppDatabase.SYMBOL+one);
            picked=null;
            onFind("2");
            total++;
            if(started && feed.getEpg().equals(guide) && picked!=null && picked.getName().equals("Two")
                    && picked.getUrls().equals(List.of(two)) && picked.getUa().equals("Second")
                    && picked.getLogo().equals("https://tv.invalid/icon"))passed++;
            else System.out.println("FAIL indented "+part+" indent="+indent.length());
        }
        System.out.println("TV_M3U_DIRECTIVE_BOUNDARY "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"indented comment or directive became a stream");
    }
    void m3uIncomplete() throws Exception {
        String prefix="#EXTINF:-1 group-title=\\"News\\"";
        String lost=prefix+" tvg-chno=\\"1\\",Unfinished";
        String other="#EXTINF:-1 group-title=\\"Missing\\",Unfinished";
        String option="#EXTVLCOPT:http-user-agent=Unfinished";
        String primary=prefix+" tvg-id=\\"guide.one\\",One";
        String next=prefix+",Two";
        String one="https://tv.invalid/one", two="https://tv.invalid/two", backup="https://tv.invalid/backup";
        int passed=0,total=0;
        for(String mode:List.of("first","other","last","duplicate","options","pipe","comments","backup","multiple","empty")){
            var feed=LiveConfig.get().home=new Live();
            Keep.entries=List.of(new Keep("Unfinished"));
            var lines=new ArrayList<>(List.of("#EXTM3U"));
            if(mode.equals("first")) lines.add(lost);
            if(mode.equals("other")) lines.add(other);
            if(mode.equals("pipe")) lines.addAll(List.of(lost,"|X-Label=https://tv.invalid/label"));
            if(!mode.equals("empty")){
                lines.add(primary);
                if(mode.equals("comments")) lines.addAll(List.of("", "# note", "#EXTVLCOPT:http-user-agent=Valid"));
                lines.add(one);
                if(mode.equals("duplicate")) lines.add(prefix+" tvg-id=\\"wrong\\" tvg-chno=\\"8\\",One");
                if(mode.equals("options")) lines.addAll(List.of(lost,option,"# comment"));
                if(mode.equals("backup")) lines.addAll(List.of(prefix+",One",backup));
                if(mode.equals("multiple")) lines.add(backup);
                lines.addAll(List.of(next,two));
            }
            if(mode.equals("last") || mode.equals("empty")) lines.addAll(List.of(lost,option));
            feed.raw=String.join("\\n",lines);
            parse(feed);
            var groups=feed.getGroups();
            total++;
            if(mode.equals("empty")){
                if(groups.isEmpty())passed++;
                else System.out.println("FAIL incomplete "+mode+" groups="+groups.size());
                continue;
            }
            mGroupAdapter.clear();
            mGroupAdapter.addAll(groups);
            picked=null;
            setPosition(LiveConfig.get().findKeepPosition(groups));
            boolean started=picked!=null && picked.getCurrent().equals(one)
                    && disk.equals("News"+AppDatabase.SYMBOL+"One"+AppDatabase.SYMBOL+one);
            picked=null;
            onFind("1");
            boolean direct=picked!=null && picked.getCurrent().equals(one);
            var rows=groups.get(groups.size()-1).getChannel();
            var a=rows.get(0);
            var b=rows.get(rows.size()-1);
            boolean combined=mode.equals("backup") || mode.equals("multiple");
            if(started && direct && groups.size()==2 && groups.get(0).isEmpty() && rows.size()==2
                    && a.getTvgId().equals("guide.one") && a.getUrls().equals(combined?List.of(one,backup):List.of(one))
                    && a.getUa().equals(mode.equals("comments")?"Valid":"")
                    && b.getCurrent().equals(two) && b.getNumber().equals("002") && b.getHeaders().isEmpty()) passed++;
            else System.out.println("FAIL incomplete "+mode+" started="+started+" direct="+direct
                    +" rows="+rows.size()+" guide="+a.getTvgId()+" nextUA="+b.getUa());
        }
        System.out.println("TV_M3U_ADMISSION "+passed+"/"+total+" JVM_ONLY");
        check(passed==total,"incomplete M3U station reached TV catalog");
    }
    void numericCatalog() {
        int pass=0, total=0, reachable=0;
        for (String assigned:List.of("1","0001","+1","2","099","","0","7.2","4294967297")) {
            int n;
            try {n=Integer.parseInt(assigned);} catch(NumberFormatException ignored){n=-1;}
            for (boolean first:List.of(false,true)) for (boolean split:List.of(false,true)) {
                String fixed="#EXTINF:-1 group-title=\\""+(split?"B":"A")+"\\""
                        +(assigned.isEmpty() ? "" : " tvg-chno=\\""+assigned+"\\"")
                        +",Fixed\\nhttps://tv.invalid/fixed";
                String auto="#EXTINF:-1 group-title=\\"A\\",Alpha\\nhttps://tv.invalid/alpha\\n"
                        +"#EXTINF:-1 group-title=\\"A\\",Beta\\nhttps://tv.invalid/beta";
                var catalog=LiveConfig.get().home=new Live();
                text(catalog,String.join("\\n","#EXTM3U",first?fixed:auto,first?auto:fixed));
                catalog.getGroups().add(0,Group.create(R.string.keep));
                mGroupAdapter.clear();
                mGroupAdapter.addAll(catalog.getGroups());
                int expected=0;
                for(var section:catalog.getGroups())for(var row:section.getChannel()){
                    boolean explicit=row.getName().equals("Fixed")&&!assigned.isEmpty();
                    if(explicit && n<0) {
                        check(row.getNumber().equals(assigned),"non-numeric labels must stay verbatim");
                        continue;
                    }
                    if(!explicit && ++expected==n) expected++;
                    int number=explicit?n:expected;
                    String display=explicit?assigned:String.format(Locale.getDefault(),"%03d",number);
                    picked=null;
                    onFind(Integer.toString(Integer.parseInt(row.getNumber())));
                    if(picked==row && active==section) reachable++;
                    picked=null;
                    onFind(Integer.toString(number));
                    if(picked==row && row.getNumber().equals(display) && active==section) pass++;
                    total++;
                }
            }
        }
        System.out.println("TV_LIVE_NUMERIC_CATALOG "+pass+"/"+total+" reachable="+reachable+"/"+total+" JVM_ONLY");
        check(pass==total && reachable==total,"an auto-assigned number shadowed another station");
    }

    static void catchupQueryPlacement() throws Exception {
        String[][] cases = {
            {"no-query", "/live", "?at={utc:}", "append", "/live?at=1000"},
            {"existing-query", "/live?station=1", "?at={utc:}", "append", "/live?station=1&at=1000"},
            {"empty-query", "/live?", "?at={utc:}", "append", "/live?at=1000"},
            {"trailing-separator", "/live?station=1&", "?at={utc:}", "append", "/live?station=1&at=1000"},
            {"question-in-value", "/live?station=1", "?next=live?slot=2&at={utc:}", "append", "/live?station=1&next=live?slot=2&at=1000"},
            {"nested-value-without-query", "/live", "?next=live?slot=2&at={utc:}", "append", "/live?next=live?slot=2&at=1000"},
            {"raw-encoding", "/live%2fitem?old=x%2By", "?tag=a%2fb%3F&at={utc:}", "append", "/live%2fitem?old=x%2By&tag=a%2fb%3F&at=1000"},
            {"original-fragment", "/live#player", "?at={utc:}", "append", "/live?at=1000#player"},
            {"query-and-fragment", "/live?station=1#player", "?at={utc:}", "append", "/live?station=1&at=1000#player"},
            {"question-in-fragment", "/live#player?section=2", "?at={utc:}", "append", "/live?at=1000#player?section=2"},
            {"explicit-replay-fragment", "/live?station=1#player", "?at={utc:}#replay", "append", "/live?station=1&at=1000#replay"},
            {"explicit-empty-fragment", "/live#player", "?at={utc:}#", "append", "/live?at=1000#"},
            {"legacy-ampersand", "/live?station=1", "&at={utc:}", "append", "/live?station=1&at=1000"},
            {"legacy-path", "/live", "/{utc:}", "append", "/live/1000"},
            {"provider-replace", "/PLTV/media?station=1", "?at={utc:}", "append", "/TVOD/media?station=1&at=1000"},
            {"default", "/live?station=1#player", "https://tv.invalid/archive?at={utc:}", "default", "/archive?at=1000"},
        };
        int passed = 0;
        for (String[] item : cases) {
            var channel = channel("Synthetic", "https://tv.invalid" + item[1]);
            channel.setTvgId("case");
            channel.setUa("fixture");
            Catchup catchup = Catchup.create();
            catchup.setType(item[3]);
            catchup.setSource(item[2]);
            if (item[0].equals("provider-replace")) catchup.setReplace("/PLTV/,/TVOD/");
            channel.setCatchup(catchup);
            onResolve = () -> {};
            Result result = getUrl(channel, new EpgData(1_000_000, 1_100_000));
            if (("https://tv.invalid" + item[4]).equals(result.getRealUrl())
                    && "case".equals(result.finish) && result.getHeader().equals(Map.of("User-Agent", "fixture"))) passed++;
            else System.out.println("FAIL replay-query " + item[0]);
        }
        System.out.println("TV_CATCHUP_QUERY " + passed + "/" + cases.length + " JVM_ONLY");
        check(passed == cases.length, "replay query changed meaning or missed the request");
    }

    static void interleavedSwitch() throws Exception {
        int passed=0,total=0;
        for(boolean reverse:List.of(false,true))for(boolean delayed:List.of(false,true))
        for(boolean replay:List.of(false,true))for(boolean append:List.of(false,true))for(boolean query:List.of(false,true)){
            Group group=Group.create(R.string.keep);
            for(String id:List.of("A","B")){
                var c=channel("News","https://tv.invalid/"+id+(query?"?day=2":"")+"$HD");
                c.setTvgId(id);
                c.setUa("ua:"+id);
                Catchup cu=Catchup.create();
                cu.setType(append?"append":"default");
                cu.setSource((append?"":"https://tv.invalid/replay/"+id)+"?from={utc:}&station="+id);
                c.setCatchup(cu);
                group.add(c);
            }
            group.setPosition(0);
            Channel original=group.current();
            original.setIndex(reverse?1:0);
            String id=reverse?"B":"A";
            String expected="https://tv.invalid/"+id+(query?"?day=2":"");
            if(replay)expected=(append?expected+(query?"&":"?"):"https://tv.invalid/replay/"+id+"?")+"from=1000&station="+id;
            onResolve=()->{if(delayed)original.switchLine(true);};
            Result r=replay?getUrl(original,new EpgData(1000000,1100000)):getUrl(original);
            if(id.equals(r.finish)&&expected.equals(r.getRealUrl())&&r.getHeader().equals(Map.of("User-Agent","ua:"+id))
                    && original.getIndex()==((reverse^delayed)?1:0))passed++;
            total++;
        }
        onResolve=null;
        System.out.println("TV_KEEP_LIVE_API_SWITCH "+passed+"/"+total+" JVM_ONLY");
        if(passed!=total)throw new AssertionError("torn line");
    }

    void lateFavoriteGuides() {
        int ok=0,total=0;
        for(int before:List.of(0,1,2))for(boolean local:List.of(true,false)){
            var keep=Group.create(R.string.keep);
            var a=channel("News","one","alt"); a.setTvgId("A");
            var b=channel("News","two"); b.setTvgId("B");
            if(local){b.setEpg("https://tv.invalid/custom");b.setLogo("custom-icon");}
            keep.add(a);keep.add(b);keep.setPosition(0);
            var row=keep.current();
            row.setIndex(before);
            var xml=new ProgrammeResult(Map.of("A",Map.of("1",new Epg("1","A")),"B",Map.of("1",new Epg("1","B"))),
                    Map.of("A","icon-A","B","icon-B"));
            for(var item:List.of(row,a,b))bindChannel(item,xml);
            var seen=new HashSet<String>();
            for(int line:List.of(0,2,1,2,0)){
                String key=line==2?"B":"A";
                boolean override=line==2&&local;
                row.setIndex(line);
                var days=row.getDataList();
                String icon=override?"custom-icon":"icon-"+key;
                if(row.getTvgId().equals(key)&&row.getLogo().equals(icon)
                        && days.size()==(override?0:1)+(seen.contains(key)?1:0)
                        && days.stream().allMatch(day->day.key.equals(key)))ok++;
                total++;
                if(seen.add(key))row.setData(new Epg("2",key));
            }
            check(a.getDataList().size()==1 && b.getDataList().size()==(local?0:1),"favorite guide wrote to providers");
        }
        System.out.println("TV_KEEP_LATE_GUIDES "+ok+"/"+total+" JVM_ONLY");
        check(ok==total,"late XML or a cached day was lost on line change");
    }
    void mergedLineOwner() {
        int ok=0,total=0;
        for(boolean wholeA:List.of(false,true)) for(boolean wholeB:List.of(false,true)){
            var first=channel("News","one$S1","other$S2");
            var second=channel("News","two$S3");
            if(wholeA)first.setDrm(new Drm());
            if(wholeB)second.setDrm(new Drm());
            var keep=Group.create(R.string.keep);
            for(var source:List.of(first,second)){
                String id=source==first?"A":"B";
                source.setUa(id);
                source.setHeader(Map.of("X-Station",id));
                source.setTvgId("guide-"+id);
                source.setEpg("guide-"+id);
                source.setNumber(source==first?"11":"22");
                var replay=Catchup.create();
                replay.setSource("archive-"+id);
                source.setCatchup(replay);
                keep.add(source);
            }
            keep.setPosition(0);
            var row=keep.current();
            check(keep.getChannel().size()==1 && row.getUrls().equals(List.of("one$S1","other$S2","two$S3")),"merged lines");
            for(int i:List.of(0,1,2,0,2,1)){
                var src=i==2?second:first;
                String expected=i==2?(wholeB?"two$S3":"two"):i==1?(wholeA?"other$S2":"other"):(wholeA?"one$S1":"one");
                var held=row.playbackSource();
                String prior=row.getCurrent();
                Map<String,String> header=row.getHeaders();
                int found=row.findSavedLine(expected);
                row.setIndex(i);
                check(held.getCurrent().equals(prior) && held.getHeaders().equals(header) && held.getUrls().size()==1,"changed in-flight line");
                if(found==i && row.getCurrent().equals(expected) && row.getGroup()==keep
                        && row.getHeaders().equals(src.getHeaders()) && row.getDrm()==src.getDrm()
                        && row.getTvgId().equals(src.getTvgId()) && row.getEpg().equals(src.getEpg())
                        && row.getNumber().equals(src.getNumber()) && row.getCatchup()==src.getCatchup()
                        && first.getIndex()==0 && second.getIndex()==0)ok++;
                total++;
            }
            keep.getChannel().clear();
            keep.add(first);
            var rebuilt=keep.current();
            rebuilt.setIndex("two$S3");
            check(rebuilt.getHeaders().equals(first.getHeaders()) && rebuilt.findSavedLine("two$S3")==-1,"retired source");
        }
        System.out.println("TV_KEEP_MERGED_LINES "+ok+"/"+total+" JVM_ONLY");
        check(ok==total,"line metadata inherited from another provider");
    }
    void favoriteBookmarkOwner() throws Exception {
        var cfg=LiveConfig.get();
        String url="https://tv.invalid/", target=url+"b@@@west";
        int ok=0,total=0;
        for(boolean reverse:List.of(false,true))for(String label:List.of("收藏","Keep","Live|#2"))for(boolean collides:List.of(false,true))
        for(String mode:List.of("source","stale","legacy","favorite","removed","anon","ambiguous","second")){
            ResUtil.favorite=label;
            String heading=collides?label:"Group";
            String name=mode.equals("anon")||mode.equals("ambiguous")?"":"News";
            String entry="#EXTINF:-1 group-title=\\""+heading+"\\" tvg-id=\\"guideB\\" http-user-agent=\\"source-B\\","+name;
            String lists=String.join("\\n","#EXTM3U",
                "#EXTINF:-1 group-title=\\"Other\\" tvg-id=\\"guideA\\" http-user-agent=\\"source-A\\",News",url+"a",
                entry,url+"b",entry,target+"$HD");
            Keep.entries=List.of(new Keep("News"),new Keep(""));
            var initial=cfg.home=new Live();
            initial.raw=lists;
            parse(initial);
            boolean favorite=mode.equals("favorite")||mode.equals("removed");
            var owner=initial.getGroups().get(favorite?0:2);
            owner.setPosition(name.isEmpty()?1:0);
            var previous=owner.current();
            if(!favorite&&!name.isEmpty())previous.setIndex(1);
            cfg.setKeep(previous);
            String saved=disk;
            if(mode.equals("legacy"))saved+="$HD";
            var fresh=cfg.home=new Live();
            fresh.raw=mode.equals("removed")?lists.replace(heading+"\\" tvg-id","Renamed\\" tvg-id"):lists;
            if(mode.equals("stale"))fresh.raw=lists.replace(target,url+"new");
            if(reverse){
                int first=fresh.raw.indexOf("#EXTINF:"), second=fresh.raw.indexOf("#EXTINF:",first+1);
                fresh.raw=fresh.raw.substring(0,first)+fresh.raw.substring(second)+"\\n"+fresh.raw.substring(first,second);
            }
            fresh.setKeep(saved);
            parse(fresh);
            var groups=fresh.getGroups();
            if(mode.equals("second")||mode.equals("ambiguous")){
                var earlier=new Group(heading);
                earlier.getChannel().add(channel(name,url+"c",name.isEmpty()?target:url+"d"));
                groups.add(reverse?1:2,earlier);
            }
            int[] pos=cfg.findKeepPosition(groups);
            mGroupAdapter.clear();
            mGroupAdapter.addAll(groups);
            picked=null;
            setPosition(pos);
            var dest=groups.get(pos[0]).getChannel().get(pos[1]);
            boolean fallback=mode.equals("ambiguous");
            int group=fallback?1:favorite?0:(reverse?1:2)+(mode.equals("second")?1:0);
            if(fallback&&reverse){
                if(pos[0]==1 && pos[1]==0 && picked==dest && dest.getCurrent().equals(url+"c"))ok++;
                total++;
                continue;
            }
            boolean a=favorite||fallback;
            boolean pass=pos[0]==group && pos[1]==(mode.equals("anon")?1:0)
                    && picked==dest && picked.getGroup()==groups.get(group) && mBinding.group.getSelectedPosition()==group
                    && picked.getHeaders().equals(Map.of("User-Agent",a?"source-A":"source-B"))
                    && dest.getUa().equals(a?"source-A":"source-B") && dest.getTvgId().equals(a?"guideA":"guideB")
                    && dest.getCurrent().equals(a?url+"a":mode.equals("stale")?url+"b":target);
            for(var g:groups)for(var c:g.getChannel())if(c!=dest && c.getIndex()!=0)pass=false;
            if(pass) ok++;
            else if(label.equals("收藏")) System.out.println("FAIL bookmark "+mode+" reverse="+reverse+" collision="+collides+" group/row="
                    +Arrays.toString(pos)+" owner="+dest.getUa());
            total++;
        }
        ResUtil.favorite="Favorites";
        System.out.println("TV_BOOKMARK_OWNER "+ok+"/"+total+" JVM_ONLY");
        check(ok==total,"station bookmark lost its provider");
    }
    void catalogRestore() {
        var cfg=LiveConfig.get();
        String first="https://tv.invalid/first", main="https://tv.invalid/main";
        String target="https://tv.invalid/alt"+AppDatabase.SYMBOL+"news";
        int valid=0, total=0;
        for (String name:List.of("", "News")) for (boolean drm:List.of(false,true))
            for (String mode:List.of("same","reorder","duplicateGroup","changedLabel","missing","ambiguous","renamed")){
                total++;
                var home=cfg.home=new Live();
                String row=name+","+main+"#"+target+"$HD";
                String other=name.isEmpty() ? ","+first : "Other,"+first;
                text(home,String.join("\\n","A,#genre#",other,row));
                var original=home.getGroups().get(0);
                original.setPosition(1);
                var active=original.current();
                if(drm)active.setDrm(new Drm());
                active.setIndex(1);
                cfg.setKeep(active);
                String saved=disk;
                check(saved.equals("A"+AppDatabase.SYMBOL+name+AppDatabase.SYMBOL+target+(drm?"$HD":"")),"bookmark encoding");
                var reopened=cfg.home=new Live();
                reopened.setKeep(saved);
                String current=switch(mode){
                    case "changedLabel" -> row.replace("$HD","$UHD");
                    case "missing" -> name+","+main;
                    case "renamed" -> "OtherStation,"+main+"#"+target+"$HD";
                    default -> row;
                };
                boolean repeat=mode.equals("duplicateGroup")||mode.equals("ambiguous");
                String prefix=repeat ? "A,#genre#\\n"+(mode.equals("ambiguous")?row:name+","+first)+"\\n" : "";
                String extra=mode.equals("reorder") ? "Inserted,"+first+"0\\n" : "";
                text(reopened,prefix+"A,#genre#\\n"+extra+other+"\\n"+current);
                var groups=reopened.getGroups();
                groups.add(0,Group.create(R.string.keep));
                if(drm) for (var group:groups) for (var c:group.getChannel()) c.setDrm(new Drm());
                int[] pos=cfg.findKeepPosition(groups);
                boolean gone=mode.equals("missing")||mode.equals("changedLabel")&&drm;
                boolean ambiguous=mode.equals("ambiguous");
                boolean fallback=mode.equals("renamed")||name.isEmpty()&&(ambiguous||gone);
                int i=repeat&&!ambiguous?2:1;
                int j=fallback||ambiguous?0:mode.equals("reorder")?2:1;
                int k=fallback||gone?0:1;
                var dest=groups.get(i).getChannel().get(j);
                boolean ok=Arrays.equals(pos,new int[]{i,j}) && dest.getIndex()==k;
                for (var group:groups) for (var c:group.getChannel()) if (c!=dest && c.getIndex()!=0) ok=false;
                if(ok && !fallback && !gone) {
                    groups.get(i).setPosition(j);
                    cfg.setKeep(groups.get(i).current());
                    ok=saved.equals(disk);
                }
                if(ok) valid++;
                else System.out.println("FAIL catalog "+name+" drm="+drm+" "+mode+" got="+Arrays.toString(pos)+" line="+dest.getIndex());
            }
        System.out.println("TV_LIVE_CATALOG_RESTORE "+valid+"/"+total+" JVM_ONLY");
        check(valid==total,"wrong channel after reopening catalog");
    }
    void legacyAndStaleLines() {
        int pass=0,total=0;
        var cfg=LiveConfig.get();
        String alt="https://tv.invalid/a"+AppDatabase.SYMBOL+"b", raw=alt+"$HD";
        for(String name:List.of("News",""))for(boolean drm:List.of(false,true))
            for(String saved:List.of(raw,alt))for(boolean duplicate:List.of(false,true)) {
                total++;
                var a=new Group("A");
                var b=new Group("A");
                var decoy=channel(name,"other");
                var active=channel(name,"main",raw);
                if (drm) active.setDrm(new Drm());
                if (duplicate) a.getChannel().add(decoy);
                a.getChannel().add(channel("Other","first"));
                b.getChannel().add(active);
                cfg.home=new Live();
                cfg.home.setKeep("A"+AppDatabase.SYMBOL+name+AppDatabase.SYMBOL+saved);
                var pos=cfg.findKeepPosition(List.of(Group.create(R.string.keep),a,b));
                // A DRM suffix belongs to the URL. Never recover a different DRM URL by its prefix.
                boolean missing=drm && saved.equals(alt);
                int group=missing && (name.isEmpty()||duplicate)?1:2;
                int line=missing?0:1;
                if(Arrays.equals(pos,new int[]{group,0}) && active.getIndex()==line && decoy.getIndex()==0)pass++;
                else System.out.println("FAIL legacy nameless="+name.isEmpty()+" drm="+drm+" raw="+saved.equals(raw)
                        +" duplicate="+duplicate+" pos="+Arrays.toString(pos)+" selected="+active.getIndex());
            }
        for(int index:new int[]{-1,0,1,2,3,99}) {
            total++;
            var active=channel("News","old");
            active.setUrls(Arrays.asList(null,raw,"plain"));
            active.index=index; // hot-reloaded list can be shorter than the previous selection
            String label=index==1?"HD":index==2?"Line 3":"";
            try {
                if(active.getLine().equals(label) && active.getIndex()==index)pass++;
            } catch(RuntimeException error){System.out.println("FAIL stale index="+index+" "+error);}
        }
        for(String saved:List.of(raw,alt,"gone")){
            total++;
            var a=new Group("A");
            var active=channel("News","old");
            active.setUrls(Arrays.asList(null,raw,"plain"));
            active.setIndex(2);
            a.getChannel().add(active);
            cfg.home=new Live();
            cfg.home.setKeep("A"+AppDatabase.SYMBOL+"News"+AppDatabase.SYMBOL+saved);
            try {
                var pos=cfg.findKeepPosition(List.of(Group.create(R.string.keep),a));
                if(Arrays.equals(pos,new int[]{1,0}) && active.getIndex()==(saved.equals("gone")?2:1))pass++;
            } catch(RuntimeException error){System.out.println("FAIL null alternative "+error);}
        }
        for(boolean drm:List.of(false,true))for(String saved:Arrays.asList(raw,alt,null,"","gone")){
            total++;
            var active=channel("News","old");
            active.setUrls(Arrays.asList(null,raw,"plain"));
            active.setIndex(2);
            if(drm)active.setDrm(new Drm());
            boolean match=raw.equals(saved)||(!drm&&alt.equals(saved));
            try{
                active.setIndex(saved);
                if(active.getIndex()==(match?1:2))pass++;
            } catch(RuntimeException error){System.out.println("FAIL direct line restore "+error);}
        }
        System.out.println("TV_LIVE_LEGACY_LINES "+pass+"/"+total+" JVM_ONLY");
        check(pass==total,"legacy or stale line");
    }
    void savedLine() {
        var cfg=LiveConfig.get();
        var group=Group.create(R.string.keep);
        var groups=List.of(group,new Group("Source"));
        String base="https://tv.invalid/video?line=2";
        String marker=AppDatabase.SYMBOL;
        for (String extra:List.of(marker+"west",marker,marker+"west"+marker+"again","&n=1")) {
            String url=base+extra;
            var row=channel("News",base,url+"$backup");
            group.getChannel().clear();
            group.getChannel().add(row);
            group.setPosition(0);
            row.setIndex(1);
            cfg.setKeep(group.current());
            String saved=disk;
            row.setIndex(0);
            cfg.home=new Live();
            cfg.home.setKeep(saved);
            int[] pos=cfg.findKeepPosition(groups);
            check(pos[0]==0 && pos[1]==0,"lost favorite row");
            check(row.getIndex()==1,"truncated saved line: expected "+url+", got "+row.getCurrent());
            cfg.setKeep(group.current());
            check(saved.equals(disk),"round trip changed the stored key");
        }
        for (String broken:List.of("","Favorites","Favorites"+marker+"News","Favorites"+marker+"News"+marker)) {
            cfg.home.setKeep(broken);
            check(Arrays.equals(cfg.findKeepPosition(groups),new int[]{1,0}),"incomplete bookmark must fall back");
        }
    }
    void clicks(int cursor, int mode) {
        var group=new Group("A");
        var old=channel("B","prior");
        var active=channel("B","new");
        group.getChannel().addAll(List.of(channel("A","first"),active,channel("C","last")));
        group.setPosition(0);
        mGroup=group;
        mBinding.channel.cursor=cursor;
        mChannelAdapter.addAll(group.getChannel());
        Keep.changes=0;
        disk="unchanged";
        if(mode==0){
            onItemClick(active);
            check(picked==active && group.getPosition()==1 && group.current()==active,
                  "playback, cursor and bookmark disagree");
            check(disk.endsWith(AppDatabase.SYMBOL+"new"),"wrong line saved");
            active.setSelected(true);mChannel=active;picked=null;
            onItemClick(active);
            check(epg==active && picked==null,"active EPG click");
            check(onLongClick(active) && Keep.changes==1,"valid long click lost");
        }else if(mode==1){
            onItemClick(old);
            check("unchanged".equals(disk) && picked==null && group.getPosition()==0,"detached row played");
            check(!onLongClick(old) && Keep.changes==0,"detached row removed a favorite");
        }else if(mode==2){
            mGroup=new Group("replacement");
            mGroup.getChannel().add(old);
            onItemClick(active);
            check(picked==null && "unchanged".equals(disk),"stale adapter played into a new group");
            check(!onLongClick(active) && Keep.changes==0,"stale group wrote favorite");
        }else if(mode==3){
            mChannel=old.group(group);
            check(onKeep() && Keep.changes==1,"service Keep event must use the playing channel");
        }else if(mode==4){
            group.getChannel().set(1,old);
            onItemClick(old);
            check("unchanged".equals(disk) && picked==null,"model replaced before view update");
        }else if(mode==5){
            var other=new Group("A");
            other.getChannel().addAll(List.of(channel("A","oldA"),old,channel("C","oldC")));
            mChannel=old.group(other);
            active.setSelected(true);
            onItemClick(active);
            check(picked==active && epg==null,"same section label opened the other guide");
        }else if(mode==6){
            var keep=Group.create(R.string.keep);
            var provider=channel("B","first","backup");
            keep.add(provider);
            mChannel=keep.getChannel().get(0).group(keep);
            mChannel.setIndex(1);
            keep.getChannel().clear();
            keep.add(provider);
            var rebuilt=keep.getChannel().get(0).group(keep);
            rebuilt.setIndex(1);
            mGroup=keep;
            mChannelAdapter.addAll(keep.getChannel());
            setSelected();
            check(rebuilt!=mChannel && rebuilt.isSelected(),"same-provider rebuilt favorite lost selection");
            onItemClick(rebuilt);
            check(picked==null && epg==rebuilt,"refreshed favorite should keep its guide");
        }else if(mode==7 || mode==8){
            // JSON rows may share the same visible name/number and still be distinct channels.
            old.setNumber("51");active.setNumber("51");
            group.getChannel().set(0,old);
            mChannel=old.group(group);
            mChannelAdapter.addAll(group.getChannel());
            setSelected();
            if(mode==7){
                active.setSelected(true); // A Row holder may still display the previous marker.
                onItemClick(active);
                check(picked==active && epg==null && group.getPosition()==1,"same-title row opened the previous guide instead of tuning");
            }else{
                check(old.isSelected() && !active.isSelected(),"a second same-title row was highlighted as current");
            }
        }
    }
    boolean leaveBrowse(boolean forward,boolean across,boolean stale,int mode) {
        var playing=new Group("Local");
        var keep=Group.create(R.string.keep);
        var browsing=mode==0 ? playing : mode==1 ? keep : new Group(mode==2 ? "News" : "Local");
        for(int i=0;i<3;i++){
            playing.getChannel().add(channel("Station"+i,"main"+i));
            if(mode>1)browsing.getChannel().add(channel("Station"+i,"other"+i));
        }
        playing.setPosition(1);
        if(mode>1)browsing.setPosition(1);
        mGroupAdapter.addAll(mode>1?List.of(keep,playing,browsing):List.of(keep,playing));
        LiveConfig.get().home=new Live();
        LiveSetting.across=across;
        mChannel=playing.current();
        onItemClick(playing);
        onItemClick(browsing);
        if(stale)mBinding.group.cursor=1;
        // Back/timeout restores focus; no follow-up Leanback callback before the next remote press.
        setPosition();
        var shown=mChannelAdapter.getItemCount()==3 && mChannelAdapter.get(1)==mChannel;
        if(forward)nextChannel();else prevChannel();
        int index=forward?2:0;
        var expected=playing.getChannel().get(index);
        return shown && active==playing && mGroup==playing && picked==expected
                && playing.getPosition()==index && (mode<=1 || browsing.getPosition()==1)
                && disk.equals("Local"+AppDatabase.SYMBOL+expected.getName()+AppDatabase.SYMBOL+expected.getCurrent());
    }
    boolean border(boolean forward,boolean single,boolean keepPopulated,int cursor){
        var keep=Group.create(R.string.keep);
        if(keepPopulated)keep.getChannel().add(channel("Saved","kept"));
        var source=new Group("Local");
        var left=new Group("Local");
        var right=new Group("Local");
        for(int i=0;i<3;i++){
            source.getChannel().add(channel("Station"+i,"first"+i));
            left.getChannel().add(channel("Station"+i,"left"+i));
            right.getChannel().add(channel("Station"+i,"right"+i));
        }
        int start=forward?2:0, end=forward?0:2;
        source.setPosition(start);
        mGroupAdapter.addAll(single?List.of(keep,source):List.of(keep,left,source,right));
        LiveSetting.across=true;
        LiveConfig.get().home=new Live();
        onItemClick(source);
        // Leanback can still report NO_POSITION or the previous category.
        if(cursor!=-2)mBinding.group.cursor=cursor;
        if(forward)nextChannel();else prevChannel();
        var target=single?source:forward?right:left;
        var expected=target.getChannel().get(end);
        return picked==expected && active==target && target.getPosition()==end
                && (single || source.getPosition()==start)
                && disk.equals("Local"+AppDatabase.SYMBOL+expected.getName()+AppDatabase.SYMBOL+expected.getCurrent());
    }
    boolean crossGroup(boolean duplicate,boolean forward,boolean across,boolean detour,int size){
        var source=new Group("Local");
        var target=new Group(duplicate?"Local":"World");
        var skip=Group.create(R.string.keep);
        skip.getChannel().add(channel("Ignored","ignore"));
        for(int i=0;i<size;i++) {
            source.getChannel().add(channel("Station"+i,"first"+i));
            target.getChannel().add(channel("Station"+i,"other"+i));
        }
        int start=forward?size-1:0, end=forward?0:size-1;
        source.setPosition(start);
        target.setPosition(start);
        var sections=detour ? List.of(skip,forward?target:source,new Group("Empty"),forward?source:target)
                            : List.of(skip,forward?source:target,forward?target:source);
        mGroupAdapter.addAll(sections);
        LiveSetting.across=across;
        onItemClick(source);
        if(forward)nextChannel(); else prevChannel();
        var destination=across?target:source;
        return picked==destination.getChannel().get(end) && active==destination && mGroup==destination
                && getGroup(getGroupPosition())==destination && destination.getPosition()==end
                && (!across || mBinding.channel.cursor==end && mChannelAdapter.get(end)==picked);
    }
    boolean highlight(boolean delayed,boolean same,boolean previouslySelected,boolean rebuilt){
        // The TV rebuilds Favorites from existing providers; a normal catalog reload clears playback.
        var source=rebuilt?Group.create(R.string.keep):new Group("Local");
        var target=same?source:new Group(source.getName());
        var row=channel("Station","first");
        if(rebuilt)source.add(row);
        else source.getChannel().add(row);
        source.setPosition(0);
        mChannel=source.current();
        if(rebuilt){
            source.getChannel().clear();
            source.add(row);
        }
        if(!same)target.getChannel().add(channel("Station","second"));
        var visible=target.getChannel().get(0);
        visible.setSelected(previouslySelected);
        mGroupAdapter.addAll(same?List.of(source):List.of(source,target));
        onItemClick(target);
        if(delayed)setSelected(); // queued activity callback can run after focus changes
        if(mChannelAdapter.get(0)!=visible || visible.isSelected()!=same) return false;
        if(!same){
            setPosition(); // reopening the drawer returns focus to the playing section
            return mChannelAdapter.get(0)==source.getChannel().get(0) && mChannelAdapter.get(0).isSelected();
        }
        return true;
    }
    void browseFavorite(boolean playingHidden,boolean browsingHidden,boolean kept) {
        Group playing=new Group("Sports"), browsing=new Group("Sports");
        if(playingHidden)playing.pass="fixture";
        if(browsingHidden)browsing.pass="fixture";
        playing.getChannel().add(channel("Running","one"));
        browsing.getChannel().add(channel("Focused","two"));
        playing.setPosition(0);
        mChannel=playing.current();
        mGroupAdapter.addAll(List.of(playing,browsing));
        onItemClick(browsing);
        check(mGroup==browsing && mChannel.getGroup()==playing,"focused group did not change");
        Keep.changes=0;Keep.saved=null;Keep.kept=kept;
        boolean visible=Objects.equals(isKept(),playingHidden?null:Boolean.valueOf(kept));
        boolean toggled=onKeep();
        boolean changed=Keep.changes==(playingHidden?0:1) && Objects.equals(Keep.saved,playingHidden?null:"Running");
        Keep.changes=0;Keep.saved=null;
        boolean row=onLongClick(browsing.getChannel().get(0));
        check(row!=browsingHidden && Keep.changes==(browsingHidden?0:1)
                && Objects.equals(Keep.saved,browsingHidden?null:"Focused"),"row favorite follows focused group");
        check(visible && toggled!=playingHidden && changed,"media command followed focused group");
    }
    boolean refreshedFavoriteMarker(boolean retained) {
        var keep=Group.create(R.string.keep);
        var provider=new Group("Source");
        var old=channel("Station","old","backup");
        var namesake=channel("Station","other");
        provider.getChannel().add(retained?old:namesake);
        keep.add(old);
        keep.setPosition(0);
        mChannel=keep.current();
        mChannel.setIndex(1);
        mGroup=keep;
        mGroupAdapter.addAll(List.of(keep,provider));
        mChannelAdapter.addAll(keep.getChannel());
        Keep.entries=List.of(new Keep("Station"));
        refreshKeeps();
        Channel displayed=mChannelAdapter.get(0);
        return displayed!=mChannel && displayed.getCurrent().equals(retained?"backup":"other") &&
                displayed.isSelected()==retained && mChannel.getCurrent().equals("backup");
    }
    boolean favoriteLineIdentity(String mode) {
        Group keep=Group.create(R.string.keep);
        Group source=new Group("Source");
        Channel first=channel("Station","shared");
        Channel second=channel("Station","shared");
        source.getChannel().addAll(mode.equals("reorder")?List.of(second,first):List.of(first));
        keep.add(first);
        keep.add(second);
        keep.setPosition(0);
        mChannel=keep.current();
        mChannel.setIndex(mode.equals("switch-removed")?0:1);
        mGroup=keep;
        mGroupAdapter.addAll(List.of(keep,source));
        mChannelAdapter.addAll(keep.getChannel());
        Keep.entries=List.of(new Keep("Station"));
        refreshKeeps();
        Channel rebuilt=mChannelAdapter.get(0);
        if(mode.equals("reorder")) return rebuilt.getIndex()==0 && rebuilt.isSelected() &&
                rebuilt.manualPlaybackScope()==mChannel.manualPlaybackScope();
        if(mode.equals("switch-removed")){
            if(!rebuilt.isSelected())return false;
            mChannel.setIndex(1);
            renderLineSelection(mChannel,false);
        }
        return !rebuilt.isSelected() && rebuilt.manualPlaybackScope()!=mChannel.manualPlaybackScope();
    }
    void groupClick(int mode) {
        var prior=new Group("Sports");
        var current=new Group("Sports");
        prior.getChannel().add(channel("News","old"));
        current.getChannel().add(channel("News","current"));
        mGroupAdapter.addAll(List.of(prior));
        var previous=new ViewHolder();
        mGroupAdapter.onBindViewHolder(previous,0);
        mGroupAdapter.clear();
        if(mode==0){
            previous.click.accept(null);
            check(active==null && mChannelAdapter.getItemCount()==0,"old group after reset");
            return;
        }
        mGroupAdapter.addAll(List.of(mode==1?prior:new Group("other"), current));
        var now=new ViewHolder();
        mGroupAdapter.onBindViewHolder(now,1);
        if(mode==1 || mode==2) {
            now.click.accept(null);
            check(active==current && mBinding.group.cursor==1,"duplicate group stole focus");
            if(mode==2)previous.click.accept(null);
            check(active==current && mChannelAdapter.get(0)==current.getChannel().get(0),"old group restored");
        } else if(mode==3 || mode==4){
            finishing=mode==3;destroyed=mode==4;
            now.click.accept(null);
            check(active==null,"retired activity opened a group");
        } else {
            var favorites=Group.create(R.string.keep);
            mGroupAdapter.addAll(List.of(favorites));
            mGroupAdapter.onBindViewHolder(now,0);
            PassDialog.opened=0;
            if(mode==5)mGroupAdapter.addAll(List.of(Group.create(R.string.keep)));
            for (int i=0;i<5;i++)now.click.accept(null);
            check(PassDialog.opened==(mode==5?0:1),"favorite press count");
        }
    }
    boolean manualFavoriteScope(boolean automatic,String caseName) {
        Group keep=Group.create(R.string.keep);
        Channel a=channel("News","first","second");
        Channel b=channel("News","third","fourth");
        keep.add(a);
        keep.add(b);
        Channel station=keep.getChannel().get(0).group(keep);
        station.setIndex(0);
        RouteChoice choice=new RouteChoice();
        choice.press(station,automatic);
        switch(caseName) {
            case "same" -> {return choice.decide(station,automatic)!=automatic;}
            case "line-in-provider" -> {station.setIndex(1);return choice.decide(station,automatic)!=automatic;}
            case "different-provider" -> {station.setIndex(2);return choice.decide(station,automatic)==automatic;}
            case "return-after-provider-change" -> {
                station.setIndex(2);choice.decide(station,automatic);
                station.setIndex(0);return choice.decide(station,automatic)==automatic;
            }
            case "favorite-rebuild" -> {
                keep.getChannel().clear();
                keep.add(a);
                keep.add(b);
                Channel rebuilt=keep.getChannel().get(0).group(keep);
                rebuilt.setIndex(1);
                return rebuilt!=station&&choice.decide(rebuilt,automatic)!=automatic;
            }
            case "new-catalog-provider" -> {
                keep.getChannel().clear();
                keep.add(Channel.create(a));
                keep.add(Channel.create(b));
                Channel rebuilt=keep.getChannel().get(0).group(keep);
                return choice.decide(rebuilt,automatic)==automatic;
            }
            case "ordinary-group-same-caption" -> {
                Group ordinary=new Group(keep.getName());
                return choice.decide(a.group(ordinary),automatic)==automatic;
            }
            default -> throw new AssertionError(caseName);
        }
    }

    public static void main(String[] args) throws Exception {
        int pass=0;
        for (int mask=0;mask<16;mask++) {
            try {
                new FavoriteLines().exercise((mask&1)!=0,(mask&2)!=0,(mask&4)!=0,(mask&8)!=0);
                ++pass;
            } catch (AssertionError ex) {
                System.out.println("FAIL case="+mask+" "+ex.getMessage());
            }
        }
        if (pass==16) {
            new FavoriteLines().controls();
            new FavoriteLines().legacyAndStaleLines();
            new FavoriteLines().savedLine();
            new FavoriteLines().catalogRestore();
            new FavoriteLines().favoriteBookmarkOwner();
            new FavoriteLines().mergedLineOwner();
            new FavoriteLines().lateFavoriteGuides();
            interleavedSwitch();
            catchupQueryPlacement();
            new FavoriteLines().numericCatalog();
            new FavoriteLines().m3uBackups();
            new FavoriteLines().m3uIdentity();
            new FavoriteLines().m3uPlaybackFields();
            new FavoriteLines().m3uIncomplete();
            new FavoriteLines().m3uIndented();
            new FavoriteLines().mixedTxtLines();
            new FavoriteLines().txtHeaders();
            new FavoriteLines().txtDirectives();
            new FavoriteLines().txtEmptyAlternatives();
            new FavoriteLines().catalogSeparators();
            new FavoriteLines().cancelledImport();
        }
        System.out.println("FAVORITE_LINES rows="+pass+"/16 checks="+checks+" JVM_ONLY");
        if (pass!=16) throw new AssertionError("favorite line regression");
        int ownership=0;
        for(String label:List.of("收藏","Keep"))for(boolean m3u:List.of(true,false))
            for(boolean kept:List.of(true,false))for(int mode=0;mode<4;mode++)
                if(new FavoriteLines().providerGroup(m3u,kept,label,mode))ownership++;
        ResUtil.favorite="Favorites";
        System.out.println("TV_FAVORITES_ORIGIN "+ownership+"/32 JVM_ONLY");
        if(ownership!=32)throw new AssertionError("provider group mistaken for local favorites");
        int scenarios=0;
        for (int cursor : new int[]{-1,0,1,2,9}) for(int mode=0;mode<9;mode++) {
            try {new FavoriteLines().clicks(cursor,mode);scenarios++;}
            catch(AssertionError e){System.out.println("FAIL cursor="+cursor+" case="+mode+" "+e.getMessage());}
        }
        System.out.println("TV_LIVE_CHANNEL_CLICKS "+scenarios+"/45 JVM_ONLY");
        int actions=0;
        for(boolean a:List.of(false,true))for(boolean b:List.of(false,true))for(boolean kept:List.of(false,true)){
            try{new FavoriteLines().browseFavorite(a,b,kept);actions++;}
            catch(AssertionError error){System.out.println("FAIL playing="+a+" browsing="+b+" kept="+kept+" "+error.getMessage());}
        }
        Keep.kept=true;
        System.out.println("TV_LIVE_KEEP_ACTIONS "+actions+"/8 JVM_ONLY");
        int borders=0,totalBorders=0;
        for(boolean forward:List.of(true,false))for(boolean single:List.of(true,false))
            for(boolean kept:List.of(true,false))for(int cursor:new int[]{-2,-1,0,1,2,3,5}){
                if(new FavoriteLines().border(forward,single,kept,cursor))borders++;
                totalBorders++;
            }
        System.out.println("TV_LIVE_BORDER "+borders+"/"+totalBorders+" JVM_ONLY");
        if(borders!=totalBorders)throw new AssertionError("end of group stopped or jumped");
        int restored=0;
        for(boolean forward:List.of(true,false))for(boolean across:List.of(true,false))
            for(boolean stale:List.of(true,false))for(int mode=0;mode<4;mode++){
                if(new FavoriteLines().leaveBrowse(forward,across,stale,mode))restored++;
            }
        System.out.println("TV_LIVE_AFTER_BROWSE "+restored+"/32 JVM_ONLY");
        if(restored!=32)throw new AssertionError("drawer and channel navigation disagree");
        int crossing=0,marked=0;
        for(boolean a:List.of(true,false))for(boolean b:List.of(true,false))
            for(boolean c:List.of(true,false))for(boolean d:List.of(true,false)){
                for(int size:List.of(1,3))if(new FavoriteLines().crossGroup(a,b,c,d,size))crossing++;
                if(new FavoriteLines().highlight(a,b,c,d))marked++;
            }
        System.out.println("TV_LIVE_GROUP_TRANSITION "+crossing+"/32 markers="+marked+"/16 JVM_ONLY");

        int passed=0;
        for (int mode=0;mode<7;mode++) {
            try {new FavoriteLines().groupClick(mode);passed++;}
            catch(AssertionError e){System.out.println("FAIL group "+mode+" "+e.getMessage());}
        }
        System.out.println("TV_LIVE_GROUP_CLICKS "+passed+"/7 JVM_ONLY");
        if (passed!=7) throw new AssertionError("group click regression");
        int routePassed=0, routeTotal=0;
        for(boolean automatic:List.of(true,false)) for(String mode:List.of("same","line-in-provider","different-provider","return-after-provider-change",
                "favorite-rebuild","new-catalog-provider","ordinary-group-same-caption")) {
            routeTotal++;
            if(new FavoriteLines().manualFavoriteScope(automatic,mode))routePassed++;
            else System.out.println("FAIL manual favorite "+mode+" automatic="+automatic);
        }
        System.out.println("TV_MANUAL_FAVORITE_PROVIDER "+routePassed+"/"+routeTotal+" JVM_ONLY");
        if(routePassed!=routeTotal)throw new AssertionError("manual route followed a different provider");
        int refreshed=0;
        for(boolean retained:List.of(true,false)) if(new FavoriteLines().refreshedFavoriteMarker(retained))refreshed++;
        System.out.println("TV_REBUILT_FAVORITE_MARKER "+refreshed+"/2 JVM_ONLY");
        int lines=0;
        for(String mode:List.of("reorder","removed","switch-removed")) {
            if(new FavoriteLines().favoriteLineIdentity(mode))lines++;
            else System.out.println("FAIL shared raw favorite line "+mode);
        }
        System.out.println("TV_REBUILT_FAVORITE_LINE_OWNER "+lines+"/3 JVM_ONLY");
        if(refreshed!=2||lines!=3||scenarios!=45||actions!=8||crossing!=32||marked!=16)
            throw new AssertionError("channel selection regression");
    }
}
"""


with tempfile.TemporaryDirectory() as work:
    source = Path(work) / "FavoriteLines.java"
    source.write_text(projection(), encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(source)], check=True)
