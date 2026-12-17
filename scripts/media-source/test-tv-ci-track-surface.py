"""Exercise the actual TV track selection/readback guard with synthetic UI trees."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--helper", type=Path, default=Path(__file__).parent / "media-proof-helper/WholeProof.java")
parser.add_argument("--java", default="java", help="JDK 17+ java executable")
args = parser.parse_args()
whole = args.helper.read_text(encoding="utf-8")


def method(name):
    found = re.search(r"(?m)^    (?:private )?(?:static )?[\w<>]+ " + name
                      + r"\([^\n]*\)[^{\n]*\{[^\n]*", whole)
    if not found:
        return ""
    end = found.end() if found.group().rstrip().endswith("}") else whole.index("\n    }", found.end()) + 6
    return whole[found.start():end]


# Reuse the exact helper entry(s); the old implementation has no surface enum.
fields = "\n".join(line for line in whole.splitlines()
                   if re.search(r"\b(?:TARGET|PREFIX|FRENCH|ENGLISH)\s*=", line)
                   or " enum TrackSurface " in line)
methods = [method(n) for n in ("own", "ids", "id", "knownLabel", "row", "trackSurface", "selectProof")]
assert all(m for i, m in enumerate(methods) if i != 5)
close_start = whole.index('            if("CLOSE".equals(mode)){\n')
close_end = whole.index("                long t=SystemClock.uptimeMillis();", close_start)
close_checks = whole[whole.index("                var a=foreground(ui);", close_start):close_end]

host = """
import java.util.*;
public final class TrackSurfaceHostProof {
    String mode;
    boolean subtitleTerminal;
    String mark;
    void mark(String label){must(mark==null);mark=label;}
    static void must(boolean b){if(!b)throw new AssertionError();}
    static final class AccessibilityNodeInfo {
        static final int ACTION_CLICK=16;
        final int window;
        final String id;
        String pkg=TARGET, text;
        boolean visible=true, clickable, selected, enabled=true, refreshed=true;
        int clicks;
        boolean refuseClick;
        AccessibilityNodeInfo parent;
        final List<AccessibilityNodeInfo> children=new ArrayList<>();
        AccessibilityNodeInfo(int w,String key,String value){window=w;id=key;text=value;}
        AccessibilityNodeInfo add(AccessibilityNodeInfo n){children.add(n);n.parent=this;return n;}
        List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String k){
            List<AccessibilityNodeInfo> out=new ArrayList<>();
            if(k.equals(PREFIX+id))out.add(this);
            for(var c:children)out.addAll(c.findAccessibilityNodeInfosByViewId(k));
            return out;
        }
        CharSequence getPackageName(){return pkg;}
        CharSequence getText(){return text;}
        AccessibilityNodeInfo getParent(){return parent;}
        int getWindowId(){return window;}
        boolean isVisibleToUser(){return visible;}
        boolean isClickable(){return clickable;}
        boolean isSelected(){return selected;}
        boolean isEnabled(){return enabled;}
        boolean refresh(){return refreshed;}
        boolean performAction(int a){must(a==ACTION_CLICK);clicks++;return !refuseClick;}
    }
    record Window(AccessibilityNodeInfo root, int id){}
    static final class UiAutomation {
        private final AccessibilityNodeInfo[] roots;
        private int index;
        Runnable beforeSecond=()->{};
        UiAutomation(AccessibilityNodeInfo... r){roots=r;}
    }
    static Window foreground(UiAutomation u){
        if(u.index==1)u.beforeSecond.run();
        AccessibilityNodeInfo n=u.roots[u.index++];return new Window(n,n.window);
    }
""" + fields + "\n" + "\n".join(methods) + """
    static boolean close(UiAutomation ui){
        try {
""" + close_checks + """
            return true;
        } catch(AssertionError rejected) {return false;}
    }
    record Dialog(AccessibilityNodeInfo root, AccessibilityNodeInfo title, AccessibilityNodeInfo list,
                  AccessibilityNodeInfo en, AccessibilityNodeInfo fr){}
    static AccessibilityNodeInfo track(AccessibilityNodeInfo list,String text,boolean selected){
        var row=list.add(new AccessibilityNodeInfo(9,"row",null));
        row.add(new AccessibilityNodeInfo(9,"text",text));
        row.clickable=true;row.selected=selected;
        return row;
    }
    static Dialog dialog(String title,boolean en,Boolean fr){
        var root=new AccessibilityNodeInfo(9,"root",null);
        var heading=root.add(new AccessibilityNodeInfo(9,"title",title));
        var list=root.add(new AccessibilityNodeInfo(9,"recycler",null));
        return new Dialog(root,heading,list,track(list,"English, stereo",en),
                          fr==null?null:track(list,"French, stereo",fr));
    }
    static int pass,total;
    static void record(String id,boolean expected,boolean actual,int calls,int wantCalls){
        total++;
        boolean ok=expected==actual&&calls==wantCalls;
        if(ok)pass++;
        System.out.printf("%s %s accepted=%s clicks=%d%n",ok?"PASS":"FAIL",id,actual,calls);
    }
    static void selection(String id,String action,Dialog d,boolean accept,int clicks){
        var p=new TrackSurfaceHostProof();p.mode=action;
        boolean verdict=p.selectProof(d.root());
        record(id,accept,verdict,d.en().clicks+(d.fr()==null?0:d.fr().clicks),clicks);
    }
    static void subtitles(String id,String action,Dialog d,boolean accept,int clicks,String mark,boolean terminal){
        var p=new TrackSurfaceHostProof();p.mode=action;
        boolean verdict=p.selectProof(d.root());
        record(id,accept,verdict,d.en().clicks+(d.fr()==null?0:d.fr().clicks),clicks);
        record(id+"_MARK_OR_STOP",true,Objects.equals(mark,p.mark)&&p.subtitleTerminal==terminal,0,0);
    }
    static void closing(String id,Dialog first,Dialog second,boolean expected){
        record(id,expected,close(new UiAutomation(first.root(),second.root())),0,0);
    }
    public static void main(String[] args){
        String audio="Select audio track", sub="Select subtitle track";
        selection("AUDIO_SELECT","ASELECT",dialog(audio,true,false),true,1);
        selection("AUDIO_READBACK","ACHECK",dialog(audio,false,true),true,0);
        selection("SUBTITLE_SELECT","TSELECT",dialog(sub,false,null),true,1);
        selection("SUBTITLE_READBACK","TCHECK",dialog(sub,true,null),true,0);
        // Simulate a broken Text command that opens audio, after French was selected.
        // The old TSELECT clicks English audio and its subsequent TCHECK reports a subtitle.
        selection("TEXT_OPENED_AUDIO_SELECT","TSELECT",dialog(audio,false,true),false,0);
        selection("TEXT_OPENED_AUDIO_READBACK","TCHECK",dialog(audio,true,false),false,0);
        selection("AUDIO_OPENED_SUBTITLE_SELECT","ASELECT",dialog(sub,true,false),false,0);
        selection("AUDIO_OPENED_SUBTITLE_READBACK","ACHECK",dialog(sub,false,true),false,0);
        selection("UNKNOWN_LOCALIZED_TITLE","TSELECT",dialog("Unrelated list",false,null),false,0);
        selection("NO_HEADING_TEXT","TSELECT",dialog(null,false,null),false,0);
        var hidden=dialog(sub,false,null);
        hidden.title().visible=false;
        selection("HIDDEN_HEADING","TSELECT",hidden,false,0);
        var foreign=dialog(sub,false,null);
        foreign.title().pkg="other.fixture.app";
        selection("FOREIGN_HEADING","TSELECT",foreign,false,0);
        var duplicate=dialog(sub,false,null);
        duplicate.root().add(new AccessibilityNodeInfo(9,"title",sub));
        selection("DUPLICATE_HEADING","TSELECT",duplicate,false,0);
        var another=dialog(null,false,null);
        another.title().visible=false;
        another.root().add(new AccessibilityNodeInfo(8,"title",sub));
        selection("HEADING_IN_OTHER_WINDOW","TSELECT",another,false,0);
        selection("TRADITIONAL_AUDIO","ACHECK",dialog("選擇音軌",false,true),true,0);
        selection("SIMPLIFIED_TEXT","TCHECK",dialog("选择字幕",true,null),true,0);
        selection("TEXT_STILL_OFF","TCHECK",dialog(sub,false,null),false,0);
        selection("AUDIO_BOTH_SELECTED","ACHECK",dialog(audio,true,true),false,0);
        var detached=dialog(sub,false,null);
        detached.en().refreshed=false;
        selection("ROW_DETACHED","TSELECT",detached,false,0);
        var blocked=dialog(sub,true,null);blocked.en().refuseClick=true;
        subtitles("PRESELECTED_IS_READ_ONLY","TARM",dialog(sub,true,null),false,0,"TRACK_SUBTITLE_PRESELECTED",true);
        subtitles("UNSELECTED_TARM","TARM",dialog(sub,false,null),true,1,null,true);
        subtitles("TOFF_READBACK","TOFF",dialog(sub,false,null),true,0,null,false);
        subtitles("TOFF_REFUSES_STILL_ON","TOFF",dialog(sub,true,null),false,0,null,false);
        subtitles("RESET_SELECTED","TRESET",dialog(sub,true,null),true,1,null,true);
        subtitles("RESET_REFUSES_OFF","TRESET",dialog(sub,false,null),false,0,null,false);
        subtitles("RESET_REFUSAL_TERMINATES_POLL","TRESET",blocked,false,1,null,true);
        subtitles("RESET_WRONG_SURFACE","TRESET",dialog(audio,true,false),false,0,null,false);
        subtitles("TARM_LEAVES_BROAD_BEHAVIOR","TSELECT",dialog(sub,true,null),false,0,null,false);
        var repeated=dialog(sub,true,null);
        track(repeated.list(),"English",true);
        subtitles("RESET_AMBIGUOUS","TRESET",repeated,false,0,null,false);
        var visible=dialog(audio,false,true);
        closing("CLOSE_AUDIO",visible,visible,true);
        visible=dialog(sub,true,null);
        closing("CLOSE_SUBTITLE",visible,visible,true);
        visible=dialog("Unrelated list",false,true);
        closing("CLOSE_UNRELATED",visible,visible,false);
        visible=dialog(audio,true,false);
        closing("CLOSE_DISTINCT_WINDOW_INSTANCE",visible,dialog(sub,true,null),false);
        var changed=dialog(audio,true,false);
        var sameView=new UiAutomation(changed.root(),changed.root());
        sameView.beforeSecond=()->changed.title().text=sub;
        record("CLOSE_SAME_HANDLE_CHANGED_TYPE",false,close(sameView),0,0);
        System.out.printf("TRACK_SURFACE %d/%d; no Android or screenshots%n",pass,total);
        if(pass!=total)System.exit(3);
    }
}
"""

with tempfile.TemporaryDirectory(prefix="tv-track-surface-") as temp:
    output = Path(temp)
    source = output / "TrackSurfaceHostProof.java"
    source.write_text(host, encoding="utf-8")
    subprocess.run([args.java, "-m", "jdk.compiler/com.sun.tools.javac.Main", "-encoding", "UTF-8",
                    "-d", temp, str(source)], check=True)
    subprocess.run([args.java, "-cp", temp, "TrackSurfaceHostProof"], check=True)
