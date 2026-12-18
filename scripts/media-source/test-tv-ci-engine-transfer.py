"""Exercise the actual clean-TV transfer source with a simulated AndroidX Player owner.

This checks control values and owner retirement, not an Android decoder, audio output, or TV UI.
"""
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
COMMON=ROOT/"open-media"/"src/main/java/androidx/media3/common"
STUBS={
    "androidx/media3/common/PlaybackParameters.java": '''
        package androidx.media3.common;
        public record PlaybackParameters(float rate,float pitch) {}
    ''',
    "androidx/media3/common/MediaItem.java": '''
        package androidx.media3.common;
        public final class MediaItem {}
    ''',
    "androidx/media3/common/text/SubtitleOffsets.java": '''
        package androidx.media3.common.text;
        public record SubtitleOffsets(long primary,long secondary) {}
    ''',
    "androidx/media3/common/Player.java": '''
        package androidx.media3.common;
        public interface Player {
            int COMMAND_GET_VOLUME=1, COMMAND_GET_CURRENT_MEDIA_ITEM=2, COMMAND_SET_SPEED_AND_PITCH=3,
                COMMAND_SET_REPEAT_MODE=4, COMMAND_SET_SHUFFLE_MODE=5, COMMAND_SET_VOLUME=6, COMMAND_PLAY_PAUSE=7,
                STATE_IDLE=1, STATE_BUFFERING=2, STATE_READY=3, STATE_ENDED=4, EVENT_MEDIA_ITEM_TRANSITION=42;
            record Events(int event) {public boolean contains(int value){return event==value;}}
            interface Listener {void onEvents(Player player, Events events);}
            boolean isCommandAvailable(int c);
            int getPlaybackState();Object getPlayerError();MediaItem getCurrentMediaItem();
            PlaybackParameters getPlaybackParameters();boolean getPlayWhenReady();boolean getShuffleModeEnabled();
            int getRepeatMode();float getVolume();
            void setPlaybackParameters(PlaybackParameters speed);void setPlayWhenReady(boolean playing);
            void setShuffleModeEnabled(boolean enabled);void setRepeatMode(int mode);void setVolume(float volume);
            void addListener(Listener listener);void removeListener(Listener listener);
        }
    ''',
    "androidx/media3/common/TransferFixture.java": '''
        package androidx.media3.common;
        import androidx.media3.common.text.SubtitleOffsets;
        import java.util.*;
        final class TransferFixture {
            static final int GV=Player.COMMAND_GET_VOLUME, GI=Player.COMMAND_GET_CURRENT_MEDIA_ITEM,
                SS=Player.COMMAND_SET_SPEED_AND_PITCH, RP=Player.COMMAND_SET_REPEAT_MODE,
                SH=Player.COMMAND_SET_SHUFFLE_MODE,V=Player.COMMAND_SET_VOLUME,PL=Player.COMMAND_PLAY_PAUSE;
            static class Local implements Player {
                final Set<Integer> commands=new HashSet<>();
                final List<String> writes=new ArrayList<>();
                final List<Listener> listeners=new ArrayList<>();
                MediaItem item=new MediaItem(); PlaybackParameters speed=new PlaybackParameters(1,1);
                int repeat, state=STATE_BUFFERING; boolean playing=true, shuffle; float volume=1f; Object error;
                public boolean isCommandAvailable(int c){return commands.contains(c);}
                public int getPlaybackState(){return state;} public Object getPlayerError(){return error;}
                public MediaItem getCurrentMediaItem(){return item;}
                public PlaybackParameters getPlaybackParameters(){return speed;}
                public boolean getPlayWhenReady(){return playing;}
                public boolean getShuffleModeEnabled(){return shuffle;}
                public int getRepeatMode(){return repeat;} public float getVolume(){return volume;}
                void write(String key,int command){need(commands.contains(command),"unsupported control");writes.add(key);}
                public void setPlaybackParameters(PlaybackParameters p){write("speed",SS);speed=p;}
                public void setPlayWhenReady(boolean p){write("playing",PL);playing=p;}
                public void setShuffleModeEnabled(boolean p){write("shuffle",SH);shuffle=p;}
                public void setRepeatMode(int p){write("repeat",RP);repeat=p;}
                public void setVolume(float p){write("volume",V);volume=p;}
                public void addListener(Listener l){need(!listeners.contains(l),"double add");listeners.add(l);}
                public void removeListener(Listener l){need(listeners.remove(l),"stale remove");}
                void event(int id){List.copyOf(listeners).forEach(l->l.onEvents(this,new Events(id)));}
            }
            static void need(boolean value,String label){if(!value)throw new AssertionError(label);}
            static Local old(float gain,boolean play,boolean readable){
                Local p=new Local();p.speed=new PlaybackParameters(1.25f,0.96f);
                p.repeat=2;p.playing=play;p.shuffle=true;p.volume=gain;
                if(readable)p.commands.add(GV);
                return p;
            }
            static Local newer(Integer... access) {
                Local p=new Local();p.commands.add(GI);p.commands.addAll(List.of(access));return p;
            }
            static void compare(Local before,Local after, float expectedVol, boolean play){
                need(after.speed.equals(before.speed)&&after.repeat==before.repeat&&after.shuffle==before.shuffle
                    &&after.playing==play&&after.volume==expectedVol,"controls differ");
                need(after.writes.size()==new HashSet<>(after.writes).size(),"duplicate control");
            }
            static void cut(Local whose,Local target){
                TvPlayerTransferState.PlaybackSettings.fromPlayer(whose,null).applyTo(target,null);
            }
            public static void main(String[] argv){
                Local before=old(0.24f,true,true), target=newer(SS,RP,SH,V,PL);
                cut(before,target);compare(before,target,.24f,true);
                need(target.writes.size()==5&&target.listeners.isEmpty(),"immediate owner");

                before=old(0f,false,true);target=newer(RP,SH,V);
                var restored=new ArrayList<SubtitleOffsets>();
                var offsets=new SubtitleOffsets(202,-110);
                TvPlayerTransferState.PlaybackSettings.fromPlayer(before,offsets).applyTo(target,restored::add);
                need(target.writes.equals(List.of("repeat","shuffle","volume"))&&target.listeners.size()==1&&target.volume==0f,
                        "first deferred controls");
                target.commands.addAll(List.of(SS,PL));target.state=Player.STATE_READY;
                target.event(0);target.event(0);compare(before,target,0f,false);
                need(restored.equals(List.of(offsets))&&target.listeners.isEmpty(),"pause and offset only once");

                before=old(0.9f,false,false);target=newer(SS,RP,SH,V,PL);
                cut(before,target);compare(before,target,1f,false);
                need(!target.writes.contains("volume"),"write with unknown source volume");

                Local swapped=newer(RP);cut(before,swapped);swapped.item=new MediaItem();
                swapped.commands.addAll(List.of(SS,PL,V,SH));swapped.event(0);
                need(swapped.writes.equals(List.of("repeat"))&&swapped.listeners.isEmpty(),"replaced item accepted late writes");

                Local unobserved=newer(SS);unobserved.commands.remove(GI);cut(before,unobserved);
                unobserved.commands.addAll(List.of(PL,V,RP,SH));unobserved.event(Player.EVENT_MEDIA_ITEM_TRANSITION);
                need(unobserved.writes.equals(List.of("speed"))&&unobserved.listeners.isEmpty(),"unobserved replacement accepted late writes");

                Local terminal=newer(PL);cut(before,terminal);terminal.error=new Object();
                terminal.commands.addAll(List.of(SS,RP,SH,V));terminal.event(0);
                need(terminal.writes.equals(List.of("playing"))&&terminal.listeners.isEmpty(),"terminal error allowed late writes");

                Local ended=newer(SH);cut(before,ended);ended.state=Player.STATE_ENDED;
                ended.commands.addAll(List.of(SS,RP,V,PL));ended.event(0);
                need(ended.writes.equals(List.of("shuffle"))&&ended.listeners.isEmpty(),"ended owner accepted late writes");

                System.out.println("TV_ENGINE_TRANSFER_REAL_SOURCE 7/7 host-simulated controls, mute, play intent and old-owner rejection; Android not run");
            }
        }
    ''',
}

with tempfile.TemporaryDirectory(prefix="tv-engine-transfer-") as tmp:
    dst=Path(tmp)
    args=[COMMON/"HandoffWindow.java",COMMON/"TvPlayerTransferState.java"]
    for file,source in STUBS.items():
        p=dst/file
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(source)
        args.append(p)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                    "-Xlint:all,-options","-Werror","-d",tmp,*map(str,args)],check=True,timeout=25)
    subprocess.run(["java","-cp",tmp,"androidx.media3.common.TransferFixture"],check=True,timeout=12)
