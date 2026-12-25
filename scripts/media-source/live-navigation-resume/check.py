#!/usr/bin/env python3
"""Compile the TV-emitted ordinary channel-navigation and bookmark methods.
The Android UI, URL extraction and persistence endpoints are host doubles.
No device, external network, or protected playback is exercised.
"""
from pathlib import Path
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app/src/main/java/com/fongmi/android/tv"


def method(source, signature, optional=False):
    if signature not in source:
        if optional:
            return ""
        raise AssertionError(signature)
    start = source.index(signature)
    opening = source.index("{", start)
    level = 1
    index = opening + 1
    while level:
        char = source[index]
        level += (char == "{") - (char == "}")
        index += 1
    return source[start:index]


def project():
    raw = lambda path: (APP / path).read_text(encoding="utf-8")
    gen = runpy.run_path(str(ROOT / "scripts/media-source/tv-source.py"))
    controller = gen["live_guide_click_airing"](raw("playback/live/LivePlaybackController.java"))
    config = raw("api/config/LiveConfig.java")
    for name in ("live_config", "tv_ordinary_vod_live_sync", "tv_live_depot_restore", "tv_live_station_owner"):
        config = gen[name](config)
    if "tv_live_navigation_and_bookmarks" in gen:
        controller = gen["tv_live_navigation_and_bookmarks"](controller)
    if "tv_live_favorite_resume" in gen:
        config = gen["tv_live_favorite_resume"](config)
    group, channel, live, state = (raw(path) for path in (
        "bean/Group.java", "bean/Channel.java", "bean/Live.java", "playback/live/LivePlaybackState.java"))
    controllers = "\n".join(method(controller, signature) for signature in (
        "public void selectGroup(", "public void selectChannel(", "public void prevChannel(",
        "public void nextChannel(", "private void moveChannel(", "private int wrap("))
    controllers += "\n" + method(controller, "private void moveGroup(", True)
    controllers += "\n" + method(controller, "private boolean moveGroup(", True)
    config_methods = method(config, "public int[] findKeepPosition(") + "\n" + method(config, "private int[] findRemovedFavorite(", True)
    group_methods = "\n".join(method(group, s) for s in ("public List<Channel> getChannel(",
        "public int getPosition(", "public void setPosition(", "public boolean isKeep(",
        "public boolean isHidden(", "public boolean skip(", "public boolean isEmpty(",
        "public String getName(", "public String getPass(", "public Channel current("))
    state_methods = "\n".join(method(state, s) for s in ("Group getGroup(", "void setGroup(",
        "Channel getChannel(", "void setChannel(", "LivePlayRequest getActiveRequest("))
    return """
import java.util.*;
class TextUtils { static boolean isEmpty(String s){return s==null||s.isEmpty();} }
class AppDatabase { static final String SYMBOL="@@@"; }
class LiveSetting { static boolean across; static boolean isAcross(){return across;} }
class Channel {
    final String name;
    final List<String> urls;
    int index;
    Group group;
    Channel(String name,String... urls){this.name=name;this.urls=new ArrayList<>(List.of(urls));}
    String getName(){return name;}
    List<String> getUrls(){return urls;}
    String getCurrent(int index){return urls.get(index);}
    String getCurrent(){return getCurrent(index);}
    void setIndex(int index){this.index=index;}
    Group getGroup(){return group;}
    Channel group(Group group){this.group=group;return this;}
""" + method(channel, "public int findSavedLine(") + """
}
class Group {
    List<Channel> channel;
    String name,pass;
    boolean keep;
    int position=-1;
    Group(String name,boolean keep,Channel... rows){this.name=name;this.keep=keep;channel=new ArrayList<>(List.of(rows));}
""" + group_methods + """
}
class Live {
    String keep="";
    void setKeep(String keep){this.keep=keep;}
    String getKeep(){return keep;}
""" + method(live, "public Live keep(Channel channel)") + """
}
class LiveConfig {
    final Live home=new Live();
    Live getHome(){return home;}
""" + config_methods + """
}
class LivePlayRequest { boolean matches(Channel channel){return false;} }
class LivePlaybackState {
    Group group; Channel channel;
    LivePlayRequest pendingRequest,playingRequest;
""" + state_methods + """
}
class Host {
    final List<Group> groups;
    final List<Channel> tunes=new ArrayList<>();
    final List<Group> displayed=new ArrayList<>();
    int cursor;
    Host(Group... groups){this.groups=new ArrayList<>(List.of(groups));}
    int getGroupCount(){return groups.size();}
    int getGroupPosition(){return cursor;}
    Group getGroup(int i){return groups.get(i);}
    void renderGroupSelection(Group group){displayed.add(group);cursor=groups.indexOf(group);}
    void renderGroupChannels(Group group){}
    void renderChannelSelection(Channel channel){}
}
class Controller {
    final Host host;
    final LivePlaybackState state=new LivePlaybackState();
    Controller(Host host){this.host=host;}
    void requestLive(){host.tunes.add(state.channel);}
    boolean restorePlaybackIfNeeded(){return false;}
""" + controllers + """
}
"""


def main():
    with tempfile.TemporaryDirectory(prefix="593-live-navigation-") as directory:
        work = Path(directory)
        (work / "Product.java").write_text(project(), encoding="utf-8")
        harness = Path(__file__).with_name("NavigationHarness.java")
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-d", directory, str(work / "Product.java"), str(harness)], check=True)
        subprocess.run(["java", "-cp", directory, "NavigationHarness"], check=True)


if __name__ == "__main__":
    main()
