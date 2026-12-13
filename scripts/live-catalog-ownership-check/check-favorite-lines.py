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
    chunks = []
    for name in names:
        match = re.findall(r"(?ms)^    (?:public|private) [^\n]*?\b" + name + r"\([^\n]*\) \{.*?^    \}", java)
        if not match:
            raise ValueError((path.name, name))
        chunks.extend(match)
    return "\n".join(chunks)


def projection():
    channel = common / "bean/Channel.java"
    group = common / "bean/Group.java"
    live = common / "bean/Live.java"
    config = common / "api/config/LiveConfig.java"
    symbol = re.search(r'public static final String SYMBOL = ".*?";',
                       (common / "db/AppDatabase.java").read_text(encoding="utf-8"))[0]
    fields = re.findall(r"(?m)^    private [\w<>, .]+;$", channel.read_text(encoding="utf-8"))
    return """
import java.util.*;
import java.util.stream.Collectors;
class FavoriteLines {
    @interface Nullable {}
    static class Auth { static class Context {} }
    static class Timeshift {}
    static class Catchup {}
    static class Drm {}
    static class Epg {}
    static class TextUtils { static boolean isEmpty(String s) {return s==null || s.isEmpty();} }
    static class AppDatabase {""" + symbol + """}
    static class Channel {
""" + "\n".join(fields) + "\n" + methods(
        channel, "Channel", "create", "copy", "getName", "setName", "getNumber", "setNumber", "getUrls",
        "setUrls", "getIndex", "setIndex", "getGroup", "setGroup", "group", "equals", "hashCode", "getCurrent",
        "setSelected", "isSelected", "switchLine", "getDataList", "setDataList",
        *[prefix + field for field in ("Catchup", "Referer", "TvgName", "Header", "Origin", "Format", "Parse",
            "Click", "TvgId", "Logo", "Show", "Drm", "Epg", "Ua") for prefix in ("get", "set")]) + """
    }
    static class Group {
        String name, pass;
        List<Channel> channel;
        int position=-1;
        Group(String name) {this.name=name;}
        boolean isKeep() {return name.equals("Favorites");}
""" + methods(group, "getName", "getChannel", "getPosition", "setPosition", "current", "find", "add",
              "getPass", "isHidden") + """
    }
    record Keep(String getKey) {
        static List<Keep> entries;
        static List<Keep> getLive() {return entries;}
    }
    static class Live {
        String keep;
        void save() {disk=keep;}
""" + methods(live, "keep", "setKeep", "getKeep") + """
    }
    static class LiveConfig {
        static LiveConfig instance=new LiveConfig();
        static LiveConfig get() {return instance;}
        Live home=new Live();
        Live getHome() {return home;}
""" + methods(config, "applyKeepsToGroups", "setKeep", "findKeepPosition") + """
    }
    static class Adapter<T> {
        List<T> items=List.of();
        int getItemCount(){return items.size();}
        T get(int i){return items.get(i);}
        void addAll(List<T> rows){items=List.copyOf(rows);}
        List<T> unmodifiableList(){return items;}
    }
    static class View {
        int cursor;
        boolean hasFocus(){return true;}
        void requestFocus(){}
        int getSelectedPosition(){return cursor;}
        void setSelectedPosition(int p){cursor=p;}
    }
    static class Binding {View channel=new View(), group=new View();}
    Binding mBinding=new Binding();
    Adapter<Group> mGroupAdapter=new Adapter<>();
    Adapter<Channel> mChannelAdapter=new Adapter<>();
    Group mGroup;
    Channel mChannel;
    static String disk;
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
        var favorites=new Group("Favorites");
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
        var group=new Group("Favorites");
        var old=channel("A","line1","line2","line2");
        var row=channel("A","line1","line2","line2");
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
        group.name="Source";
        renderLineSelection(old,false);
        check(row.getIndex()==1,"non-favorites group was modified");
    }
    void savedLine() {
        var cfg=LiveConfig.get();
        var group=new Group("Favorites");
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
    public static void main(String[] args) {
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
            new FavoriteLines().savedLine();
        }
        System.out.println("FAVORITE_LINES rows="+pass+"/16 checks="+checks+" JVM_ONLY");
        if (pass!=16) throw new AssertionError("favorite line regression");
    }
}
"""


with tempfile.TemporaryDirectory() as work:
    source = Path(work) / "FavoriteLines.java"
    source.write_text(projection(), encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(source)], check=True)
