# SPDX-License-Identifier: GPL-3.0-only
"""Run the TV binding handoff and terminal stop methods with two isolated owners.
Stub Android service, UI and media operations. No sockets, credentials or device.
"""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
base = root / "app/src/main/java/com/fongmi/android/tv"
lean = root / "app/src/leanback/java"
ui = lean / "com/fongmi/android/tv/ui/activity"
activity = (base / "ui/activity/PlaybackActivity.java").read_text()
service = (base / "service/PlaybackService.java").read_text()
live = (ui / "LiveActivity.java").read_text()
video = (ui / "VideoActivity.java").read_text()
pipe = (lean / "com/fingmi593/tv/TvPlaybackPipe.java").read_text()
owner = root / "tv-extension/src/main/java/com/fingmi593/policy/PlaybackOwnership.java"


def nested(path):
    text = path.read_text()
    return "static " + text[text.index("public final class "):]


def methods(source, *names):
    result = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:public |private |protected |static )*[\w<>]+ "
                           + re.escape(name) + r"\([^\n]*?\) \{.*?^    \}", source)
        if not found:
            raise ValueError(name)
        result.extend(found)
    return "\n".join(result)


source = """
import java.util.*;
public class Retire {
""" + nested(owner) + nested(base/"playback/PlaybackReset.java") + """
    static class Pipe {
        Object overrideOwner;
        Boolean overrideEnabled;
        final PlaybackOwnership policy = new PlaybackOwnership();
        long pointerGeneration;
        Pointer pendingPointer;
        Start active;
        Runnable parked;
        static class Pointer {int cancels;void cancel(){cancels++;}}
        class Start {
            final PlaybackOwnership.Ticket ticket=policy.begin(PlaybackOwnership.Route.XRAY,false);
            int closes;
            void close(){closes++;}
        }
""" + methods(pipe, "stop", "cancelHeldPointer", "discardUncommittedPointer",
              "clearManualSelection", "toggle", "prefers") + """
    }
    interface NavigationCallback {}
    record ActivityBinding(NavigationCallback owner, Runnable onReplaced) {}
    static class Service {
        ActivityBinding binding;
        Service liveMetadata=this;
        void cancel(){} void cancelNavigation(){} void saveProgress(){}
""" + methods(service, "ownsBinding", "claimBinding") + """
    }
    static class ComponentName {}
    static class Track {static void delete(String key){}}
    static class PlayerManager {
        int stops;
        String getKey(){return "fixture";}
        void clear(){} void resetTrack(){} void reset(){} void stop(){stops++;}
        void prepareForReplacement(){}
    }
    static abstract class Screen implements NavigationCallback {
        final Screen mClock=this,mInput=this,playbackPlayerState=this;
        final Pipe fingmiPipe=new Pipe();
        final PlayerManager player=new PlayerManager();
        Object pendingResume;
        boolean playbackReplaced;
        int errors;
        Service mService;
        void bind(Service s){mService=s;s.claimBinding(this,this::onPlaybackReplaced);}
        NavigationCallback getNavigationCallback(){return this;}
        PlayerManager player(){return player;}
        void cancelSeek(){} void cancelControls(){} void setCallback(Object cb){} void setValue(Object value){}
        void detachPlayerView(){} Screen getSeekView(){return this;} void setPlayer(Object value){}
        boolean isInPictureInPictureMode(){return false;} void finish(){}
        void showError(String msg){errors++;}
        void onServiceDisconnected(ComponentName n){mService=null;}
        boolean isWebPlaybackActive(){return false;}
        void stopWebPlayback(){} void pauseWebPlaybackForResume(){}
        void onPlaybackBindingReplaced(){}
        void stopPlaybackForRefresh(boolean transition){player().stop();}
        abstract void stopPlaybackForRefresh();
        abstract void resetPlaybackForError(String msg);
""" + methods(activity, "onPlaybackReplaced", "isBindingOwner") + """
    }
    static class Live extends Screen {
        final Live liveSources=this;
        void retire(){} void cancelLiveInput(){} void hideGuide(){}
""" + methods(live, "onServiceDisconnected", "onPlaybackBindingReplaced", "retireLiveSource",
              "preparePlaybackForRefresh", "stopPlaybackForRefresh", "stopPlayer",
              "resetPlaybackForError") + """
    }
    static class Video extends Screen {
""" + methods(video, "onServiceDisconnected", "onPlaybackBindingReplaced", "stopPlaybackForRefresh",
              "stopPlaybackForEpisodeTransition", "stopVideoPlayback", "resetPlaybackForError") + """
    }
    static boolean check(boolean tvLive,boolean ready,String event,boolean held){
        Screen old=tvLive?new Live():new Video(), next=tvLive?new Video():new Live();
        Service service=new Service();
        old.bind(service);
        Object identity=new Object();
        Pipe a=old.fingmiPipe,b=next.fingmiPipe;
        a.toggle(identity,false);
        Pipe.Start prior=a.active=a.new Start(), after=b.active=b.new Start();
        if(ready)a.policy.acknowledgeProxy(prior.ticket,true);
        Pipe.Pointer pending=held?(a.pendingPointer=new Pipe.Pointer()):null;
        boolean terminal=true;
        switch(event) {
            case "handoff" -> {next.bind(service);next.bind(service);}
            case "loss" -> old.onServiceDisconnected(new ComponentName());
            case "failure" -> old.resetPlaybackForError("fixture");
            case "stop" -> old.stopPlaybackForRefresh();
            case "episode" -> ((Video)old).stopPlaybackForEpisodeTransition();
            case "rebind" -> {old.bind(service); terminal=false;}
            case "prepare" -> {((Live)old).preparePlaybackForRefresh();terminal=false;}
            case "notOwner" -> {old.mService=new Service();old.stopPlaybackForRefresh();terminal=false;}
            default -> throw new AssertionError();
        }
        boolean owner=a.policy.owns(prior.ticket);
        boolean valid=(terminal ? a.active==null : a.active==prior) && owner!=terminal
                && a.policy.acknowledgeProxy(prior.ticket,true)==owner
                && prior.closes==(terminal?1:0)
                && (!held || pending.cancels==(terminal?1:0))
                && b.active==after && b.policy.owns(after.ticket) && after.closes==0
                && a.prefers(identity,false) && !a.prefers(new Object(),false)
                && old.errors==(event.equals("failure")?1:0)
                && old.player.stops==(Set.of("failure","episode","stop").contains(event)?1:0);
        a.stop();
        return valid && prior.closes==1 && (!held || pending.cancels==1);
    }
    public static void main(String[] args){
        int ok=0,total=0;
        for(boolean live:List.of(false,true)){
            List<String> events=new ArrayList<>(List.of("handoff","loss","failure","stop","rebind"));
            events.addAll(live ? List.of("prepare") : List.of("episode","notOwner"));
            for(String event:events)for(boolean ready:List.of(false,true))for(boolean held:List.of(false,true)){
                if(held && (!live||!ready))continue;
                total++;
                if(check(live,ready,event,held))ok++;
                else System.out.printf("failed: %s %s ready=%s held=%s%n",live?"live":"vod",event,ready,held);
            }
        }
        System.out.printf("TV_MEDIA_OWNER_RETIRE %d/%d%n",ok,total);
        if(ok!=total)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Retire.java"
    path.write_text(source)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Retire"], check=True)
