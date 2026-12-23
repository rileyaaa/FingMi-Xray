"""Rehearse the normal MPV track-catalog loss and one same-item restore on a host JVM."""
from pathlib import Path
import runpy,hashlib,subprocess,tempfile

import sys
D=Path(__file__).resolve().parents[2]
SOURCE=D/"scripts/media-source/tv-source.py"
ROOT=D/"app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java"
OLD="1d048385d1abe7c5b7ecd27505d54f21b9177f91"
negative=sys.argv[1:]==["--expect-pinned-original"]
gen=SOURCE.read_bytes()
if sys.argv[1:] and (not negative or hashlib.sha1(b"blob "+str(len(gen)).encode()+b"\0"+gen).hexdigest()!=OLD):
    raise SystemExit("Negative control requires the original TV generator")
projection=runpy.run_path(str(SOURCE))["manager"](ROOT.read_text())
def pick(s,p):
    m=s.index(p);n=s.index("{",m);level=1
    for i in range(n+1,len(s)):
        level+=(s[i]=="{")-(s[i]=="}")
        if not level:return s[m:i+1]
    raise AssertionError("method missing")
S={
"androidx/media3/common/C.java":"""package androidx.media3.common;
public class C{public static final int TRACK_TYPE_AUDIO=1,TRACK_TYPE_TEXT=3;}""",
"androidx/media3/common/TrackSelectionOverride.java":"""package androidx.media3.common;
import java.util.*;
public record TrackSelectionOverride(Object group,int type,List<Integer> indices){
public Object mediaTrackGroup(){return group;}
public int getType(){return type;}
}""".replace("public record TrackSelectionOverride(Object group,int type,List<Integer> indices){","""public final class TrackSelectionOverride {
public final Object mediaTrackGroup;public final int type;public final List<Integer> trackIndices;
public TrackSelectionOverride(Object g,int t,List<Integer> i){mediaTrackGroup=g;type=t;trackIndices=i;}
public boolean equals(Object x){return x instanceof TrackSelectionOverride o&&mediaTrackGroup==o.mediaTrackGroup&&type==o.type&&trackIndices.equals(o.trackIndices);}
public int hashCode(){return System.identityHashCode(mediaTrackGroup)+type+trackIndices.hashCode();}
""").replace("return group;","return mediaTrackGroup;"),
"androidx/media3/common/Tracks.java":"""package androidx.media3.common;
import java.util.*;
public record Tracks(List<Group> groups){
public static final Tracks EMPTY=new Tracks(List.of());
public boolean isEmpty(){return groups.isEmpty();}
public List<Group> getGroups(){return groups;}
public record Group(Object uid,int type,String signature,boolean active){
    public Object getMediaTrackGroup(){return uid;}
    public boolean isTrackSelected(int index){return index==0&&active;}
}
}""",
"androidx/media3/common/TrackSelectionParameters.java":"""package androidx.media3.common;
import java.util.*;
public record TrackSelectionParameters(Map<Integer,TrackSelectionOverride> values) {
public Builder buildUpon(){return new Builder(values);}
public static final class Builder{
 private final Map<Integer,TrackSelectionOverride> p;
 Builder(Map<Integer,TrackSelectionOverride> before){p=new HashMap<>(before);}
 public Builder setOverrideForType(TrackSelectionOverride o){p.put(o.getType(),o);return this;}
 public Builder setTrackTypeDisabled(int t,boolean b){return this;}
 public TrackSelectionParameters build(){return new TrackSelectionParameters(Map.copyOf(p));}
}
}""",
"androidx/media3/common/MediaItem.java":"package androidx.media3.common;public final class MediaItem{public final String mediaId;public MediaItem(String key){mediaId=key;}}",
"androidx/media3/common/Player.java":"""package androidx.media3.common;
public interface Player {
 int COMMAND_SET_TRACK_SELECTION_PARAMETERS=99, STATE_BUFFERING=2,STATE_READY=3;
 MediaItem getCurrentMediaItem();
 Tracks getCurrentTracks();
 boolean isCommandAvailable(int c);
 TrackSelectionParameters getTrackSelectionParameters();
 void setTrackSelectionParameters(TrackSelectionParameters p);
 int getPlaybackState();
}""",
}

JAVA="""import java.util.*;
import androidx.media3.common.*;
import androidx.media3.common.util.TrackSelectionRestorer;
@interface NonNull {}
class PlayerEngine {
    enum Type{MPV,EXO}
    Type type=Type.MPV;
    Type getType(){return type;}
    TrackSelectionOverride secondary;
    void restoreSecondarySubtitleSelection(TrackSelectionOverride choice){secondary=choice;}
    void onTrackRestoreRequested(){}
}
record Choice(int type,boolean secondary,String name){
     TrackSelectionRestorer.Selection row(){
         return new TrackSelectionRestorer.Selection(type,secondary,true,tracks->tracks.getGroups().stream()
             .filter(g->g.type()==type&&g.signature().equals(name)).findFirst()
             .map(g->new TrackSelectionOverride(g.uid(),type,List.of(0))).orElse(null));
     }
}
class Track{
    final Choice c;
    Track(Choice c){this.c=c;}
    static List<Track> saved=List.of();
    static List<Track> find(String key){return saved;}
}
class TrackUtil{
    static TrackSelectionRestorer.Selection toTrackRestoration(Track tr){return tr.c.row();}
}
class PlaySpec{Object route;String key="item-A";Object getScopedCalls(){return route;}String getKey(){return key;}}
class DemoPlayer implements Player {
    MediaItem item=new MediaItem("item-A");
    Tracks tracks;
    TrackSelectionParameters p=new TrackSelectionParameters(Map.of());
    int state=STATE_READY,calls;
    boolean command=true;
    public MediaItem getCurrentMediaItem(){return item;}
    public Tracks getCurrentTracks(){return tracks;}
    public boolean isCommandAvailable(int c){return command;}
    public TrackSelectionParameters getTrackSelectionParameters(){return p;}
    public int getPlaybackState(){return state;}
    public void setTrackSelectionParameters(TrackSelectionParameters p){
       this.p=p;calls++;
       var next=new ArrayList<Tracks.Group>();
       for(var g:tracks.groups()){
         var selected=p.values().get(g.type());
         next.add(new Tracks.Group(g.uid(),g.type(),g.signature(),selected==null?g.active():selected.mediaTrackGroup==g.uid()));
       }
       tracks=new Tracks(next);
    }
}
class Manager {
    final PlayerEngine engine=new PlayerEngine();
    final DemoPlayer player=new DemoPlayer();
    final TrackSelectionRestorer trackSelectionRestorer=new TrackSelectionRestorer();
    final PlaySpec spec=new PlaySpec();
    boolean initTrack;
    String getKey(){return "ordinary-tv-fixture";}
    void onAudioTranslationTrackChanged(){}
    final Manager callback=this;
    void onTracksChanged(){}
    @RESTORE@
    class Listener{@LISTENER@}
    final Listener listener=new Listener();
    void event(Tracks t){listener.onTracksChanged(t);}
}
public class Check {
    static List<Track> saved=List.of(new Track(new Choice(C.TRACK_TYPE_AUDIO,false,"Commentary")),
            new Track(new Choice(C.TRACK_TYPE_TEXT,false,"Primary")),
            new Track(new Choice(C.TRACK_TYPE_TEXT,true,"Secondary")));
    static Tracks pre(){
        return new Tracks(List.of(new Tracks.Group(new Object(),1,"Default",true),
            new Tracks.Group(new Object(),1,"Commentary",false),new Tracks.Group(new Object(),3,"Primary",true),
            new Tracks.Group(new Object(),3,"Secondary",false)));
    }
    static void check(boolean b,String why){if(!b)throw new AssertionError(why);}
    static void rebuilt(boolean old,PlayerEngine.Type type,int state,boolean actualEmpty,boolean owned,boolean direct,boolean hasSaved,boolean rightKey){
        var m=new Manager();Track.saved=saved;m.engine.type=type;
        m.player.tracks=pre();m.event(m.player.tracks);
        // Real restorer will wait for primary acknowledgement before selecting the secondary.
        m.event(m.player.tracks);
        check(m.player.calls==1&&m.engine.secondary!=null,"initial track restoration applies");
        var original=m.player.p.values().get(1);
        var scope=m.player.item;
        Track.saved=hasSaved?saved:List.of();
        m.engine.secondary=null;
        m.spec.route=direct?null:new Object();if(!rightKey)m.spec.key="other-item";
        m.player.state=state;
        if(!owned)m.player.item=null;
        if(actualEmpty)m.player.tracks=Tracks.EMPTY;
        m.event(Tracks.EMPTY);
        m.player.state=Player.STATE_READY;m.player.item=scope;
        m.player.p=new TrackSelectionParameters(Map.of());
        m.player.tracks=pre();m.event(m.player.tracks);m.event(m.player.tracks);
        boolean mustApply=!old&&type==PlayerEngine.Type.MPV&&state==Player.STATE_BUFFERING&&actualEmpty&&owned&&direct&&hasSaved&&rightKey;
        if(mustApply){
            var a=m.player.p.values().get(1);
            check(a!=null&&a.mediaTrackGroup!=original.mediaTrackGroup&&m.engine.secondary!=null,
                "same item needs fresh audio and subtitle track groups, not old IDs");
        }else check(m.player.p.values().isEmpty()&&m.engine.secondary==null,"must not carry old tracks");
        check(m.player.calls==(mustApply?2:1),"one new set only for replaced same-item catalog");
    }
    public static void main(String[] x){
        boolean old=x[0].equals("old");
        rebuilt(old,PlayerEngine.Type.MPV,2,true,true,true,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,2,false,true,true,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,3,true,true,true,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,2,true,false,true,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,2,true,true,false,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,2,true,true,true,false,true);
        rebuilt(old,PlayerEngine.Type.EXO,2,true,true,true,true,true);
        rebuilt(old,PlayerEngine.Type.MPV,2,true,true,true,true,false);
        System.out.println("TV_MPV_SURFACE_TRACK_CATALOG "+x[0]+" 8/8, exact PlayerManager/TrackSelectionRestorer/TrackRestoreQueue, no Android or native");
    }
}
"""
n="old" if negative else "new"
with tempfile.TemporaryDirectory(prefix="tv-mpv-owned-track-") as t:
    t=Path(t); refs=dict(S)
    refs["Check.java"]=JAVA.replace("@RESTORE@",pick(projection,"private void restoreTrackSelection()")).replace(
        "@LISTENER@",pick(projection,"public void onTracksChanged(@NonNull Tracks tracks)"))
    for cls in ("TrackSelectionRestorer","TrackRestoreQueue"):
        key="androidx/media3/common/util/"+cls+".java"
        refs[key]=(D/"open-media/src/main/java"/key).read_text()
    for p,v in refs.items():
        f=t/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(v)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(t),*map(str,t.rglob("*.java"))],check=True)
    subprocess.run(["java","-cp",str(t),"Check",n],check=True)
