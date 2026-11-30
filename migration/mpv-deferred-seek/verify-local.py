#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact seven-source JVM replay with synthetic native/Android boundaries."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROWS = '9d017b9714c62e550d01fc8fb3177a4e675a4b2f'
UNTOUCHED = {
    'MpvNativePositionMapper.java': '2ad4cf2c9299ce37078f4a43e800a59d4ecab9a7',
    'MpvCommandedSeekState.java': '777f5b5ab655ebc01a0381327cd48c63ba306a73',
    'MpvSeekPositionResolver.java': '59d4ee5c8966d3b76241fa35603ce13972cd1442',
}

def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def load(root, manifest):
    raw = manifest.read_bytes()
    need(blob(raw) == ROWS, 'manifest identity')
    rows = json.loads(raw)['rows']
    old, new = {}, {}
    for row in rows:
        name = Path(row['path']).name
        value = (root/name).read_bytes()
        need(blob(value) == row['base'], 'base identity '+name)
        old[name] = value
        for a, b in row['edits']:
            a, b = a.encode(), b.encode()
            need(value.count(a) == 1, 'anchor '+name)
            value = value.replace(a, b, 1)
        need(blob(value) == row['result'], 'result identity '+name)
        new[name] = value
    for name, oid in UNTOUCHED.items():
        value = (root/name).read_bytes()
        need(blob(value) == oid, 'unchanged identity '+name)
        old[name] = new[name] = value
    return old, new


STUBS = {
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
    'androidx/media3/common/C.java': 'package androidx.media3.common; public final class C {public static final int INDEX_UNSET=-1;public static final long TIME_UNSET=Long.MIN_VALUE+1,TIME_END_OF_SOURCE=Long.MIN_VALUE;}',
    'androidx/media3/common/MediaItem.java': 'package androidx.media3.common; public final class MediaItem {}',
    'androidx/media3/common/Tracks.java': 'package androidx.media3.common; public final class Tracks {}',
    'androidx/media3/common/PlaybackException.java': 'package androidx.media3.common; public class PlaybackException extends Exception {}',
    'androidx/media3/common/Player.java': '''package androidx.media3.common;
public interface Player {int STATE_IDLE=1,STATE_BUFFERING=2,STATE_READY=3,STATE_ENDED=4,COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM=5,COMMAND_SEEK_TO_DEFAULT_POSITION=4,DISCONTINUITY_REASON_AUTO_TRANSITION=0;
 @interface Command {} @interface State {} @interface RepeatMode {} @interface DiscontinuityReason {}}''',
    'androidx/media3/common/SimpleBasePlayer.java': '''package androidx.media3.common; public class SimpleBasePlayer {public interface PositionSupplier {static PositionSupplier getConstant(long p){return new PositionSupplier(){};}static PositionSupplier getExtrapolating(long p,float s){return getConstant(p);}}}''',
    'androidx/media3/common/util/Util.java': '''package androidx.media3.common.util; public class Util {public static long constrainValue(long v,long min,long max){return Math.max(min,Math.min(max,v));}public static long addWithOverflowDefault(long a,long b,long d){try{return Math.addExact(a,b);}catch(ArithmeticException e){return d;}}}''',
    'androidx/media3/mpvplayer/util/MpvUtil.java': '''package androidx.media3.mpvplayer.util; import androidx.media3.common.C;import androidx.media3.common.util.Util;public class MpvUtil {public static long secondsToMsOrUnset(double seconds){return Double.isFinite(seconds)?(long)(seconds*1000):C.TIME_UNSET;}public static long normalizePositionMs(long positionMs){return positionMs==C.TIME_UNSET?0:Util.constrainValue(positionMs,0,Long.MAX_VALUE);}}''',
    'com/google/common/util/concurrent/ListenableFuture.java': 'package com.google.common.util.concurrent; public interface ListenableFuture<T> {boolean isDone();}',
    'com/google/common/util/concurrent/SettableFuture.java': 'package com.google.common.util.concurrent; public final class SettableFuture<T> implements ListenableFuture<T> {private boolean done;public static <T> SettableFuture<T> create(){return new SettableFuture<>();}public boolean set(T v){if(done)return false;done=true;return true;}public boolean isDone(){return done;}}',
    'com/google/common/util/concurrent/Futures.java': 'package com.google.common.util.concurrent; public class Futures {public static ListenableFuture<Void> immediateVoidFuture(){SettableFuture<Void> f=SettableFuture.create();f.set(null);return f;}}',
    'androidx/media3/mpvplayer/nativebridge/MpvConstants.java': 'package androidx.media3.mpvplayer.nativebridge; public class MpvConstants {public static final String PROP_TIME_POS="time-pos";}',
    'androidx/media3/mpvplayer/nativebridge/MpvPropertyAccessor.java': 'package androidx.media3.mpvplayer.nativebridge; public class MpvPropertyAccessor {public Double position; public Double getDouble(String p){if(!p.equals("time-pos"))throw new AssertionError(p);return position;}}',
    'androidx/media3/mpvplayer/nativebridge/MpvCommandDispatcher.java': '''package androidx.media3.mpvplayer.nativebridge;import java.util.*; public class MpvCommandDispatcher {public interface ResultCallback{void completed(boolean success);}public final List<Long> positions=new ArrayList<>();public final List<ResultCallback> callbacks=new ArrayList<>();public boolean allow=true;public boolean seekTo(long p,ResultCallback cb){positions.add(p);if(!allow)return false;callbacks.add(cb);return true;}}''',
    'androidx/media3/mpvplayer/nativebridge/MpvEventAdapter.java': '''package androidx.media3.mpvplayer.nativebridge;import androidx.media3.common.Tracks;public class MpvEventAdapter {public interface PropertyEventHost{}public interface PlayerEventHost{void runOnPlayerLooper(Runnable r);void runOnPlayerLooperAfterRelease(Runnable r);void invalidateState();void onStartFile();void onFileLoaded(Tracks t);void onEndFile(int reason,int error,String s);void onSeek();void onPlaybackRestart(Double p);void onShutdown();}}''',
    'androidx/media3/mpvplayer/nativebridge/MpvPlaybackErrorFactory.java': 'package androidx.media3.mpvplayer.nativebridge;import androidx.media3.common.PlaybackException;public class MpvPlaybackErrorFactory{public static boolean isEndFileError(int r,int e){return e<0;}public PlaybackException createEndFileFailure(Object uri,boolean f,int e,String s){return new PlaybackException();}}',
    'androidx/media3/mpvplayer/audio/MpvAudioFocusManager.java': 'package androidx.media3.mpvplayer.audio;public class MpvAudioFocusManager{public boolean requestForPlayback(){return true;}}',
    'androidx/media3/mpvplayer/media/MpvPlaylist.java': 'package androidx.media3.mpvplayer.media;public class MpvPlaylist{public Object currentUri(){return null;}}',
    'androidx/media3/mpvplayer/media/MpvPlaybackNavigator.java': 'package androidx.media3.mpvplayer.media;import androidx.media3.mpvplayer.core.MpvPlaybackState;public class MpvPlaybackNavigator{public boolean isRepeatOneLoopSeek(int r,MpvPlaybackState s){return false;}}',
    'androidx/media3/mpvplayer/media/MpvEndFileGuard.java': 'package androidx.media3.mpvplayer.media;public class MpvEndFileGuard{public void clear(){}public boolean consumeExpected(){return false;}}',
    'androidx/media3/mpvplayer/media/MpvSubtitleController.java': 'package androidx.media3.mpvplayer.media;public class MpvSubtitleController{public void addPendingSubtitles(){}}',
    'androidx/media3/mpvplayer/video/MpvVideoState.java': 'package androidx.media3.mpvplayer.video;public class MpvVideoState{public void markRenderedFirstFrame(){}}',
    'androidx/media3/mpvplayer/video/MpvVideoTrackEnableGate.java': 'package androidx.media3.mpvplayer.video;public class MpvVideoTrackEnableGate{public void clear(){}}',
    'androidx/media3/mpvplayer/core/MpvPlaybackEventState.java': 'package androidx.media3.mpvplayer.core;public class MpvPlaybackEventState{public void setIgnoreRepeatOneBuffering(boolean b){}public boolean isPausedForCache(){return false;}}',
    'androidx/media3/mpvplayer/core/MpvPropertyEventHandler.java': '''package androidx.media3.mpvplayer.core;
import androidx.media3.common.Tracks;import androidx.media3.mpvplayer.audio.*;import androidx.media3.mpvplayer.media.*;import androidx.media3.mpvplayer.nativebridge.*;import androidx.media3.mpvplayer.seek.*;import androidx.media3.mpvplayer.trackselection.*;import androidx.media3.mpvplayer.video.*;
class MpvPropertyEventHandler implements MpvEventAdapter.PropertyEventHost{final MpvPlaybackState state;MpvPropertyEventHandler(MpvPlaybackEventState es,MpvPlaylist p,MpvPlaybackState s,MpvChapterController c,MpvEditionController e,MpvSeekController sc,MpvTrackController tc,MpvVideoState vs,MpvVideoTrackEnableGate vg,MpvPlaybackPropertyUpdater u,MpvAudioFocusManager a,MpvArtworkLoader al,MpvPlaybackEventHandler.Host h){state=s;}void onSubtitleStartFile(){}void onSubtitleEndFile(){}void refreshForFileLoaded(Tracks t){}void onPlaybackRestart(){}void updatePosition(Double p){if(p!=null)state.onPositionProperty(p);}}''',
}
for name in ('media/MpvArtworkLoader','media/MpvChapterController','media/MpvEditionController','trackselection/MpvTrackController','core/MpvPlaybackPropertyUpdater'):
    package, cls = ('androidx/media3/mpvplayer/'+name).rsplit('/',1)
    STUBS[package+'/'+cls+'.java'] = 'package '+package.replace('/','.')+';public class '+cls+' {}'

CONTRACT = '''package androidx.media3.mpvplayer.core;
import java.util.*;
import androidx.media3.common.*;
import androidx.media3.mpvplayer.audio.*;
import androidx.media3.mpvplayer.media.*;
import androidx.media3.mpvplayer.nativebridge.*;
import androidx.media3.mpvplayer.seek.*;
import androidx.media3.mpvplayer.trackselection.*;
import androidx.media3.mpvplayer.video.*;
public class DeferredSeekContract {
 static int checks;
 static void check(String name,boolean ok){if(!ok)throw new AssertionError(name);checks++;}
 static final int SEEK=Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM;
 static class F implements MpvSeekController.Host,MpvPlaybackEventHandler.Host {
  final MpvPlaybackState s=new MpvPlaybackState(); final MpvCommandDispatcher d=new MpvCommandDispatcher(); final MpvPropertyAccessor p=new MpvPropertyAccessor();
  final MpvSeekController c=new MpvSeekController(s,d,p,this); final MediaItem item=new MediaItem();
  final MpvPlaybackEventHandler events=new MpvPlaybackEventHandler(new MpvPlaybackEventState(),new MpvPlaylist(),new MpvPlaybackNavigator(),s,new MpvEndFileGuard(),new MpvChapterController(),new MpvEditionController(),new MpvSubtitleController(),c,new MpvTrackController(),new MpvVideoState(),new MpvVideoTrackEnableGate(),new MpvPlaybackPropertyUpdater(),new MpvAudioFocusManager(),new MpvPlaybackErrorFactory(),new MpvArtworkLoader(),this);
  boolean init=true,active=true,playing=false,released=false; int stops,loads,updates,focus,offsets; long lastLoad;
  void load(long start,long clipStart,long clipEnd){c.reset();s.startLoading(start,clipStart,clipEnd);if(start>0)s.clearPendingSeek();active=true;events.onStartFile();}
  void seek(long pos){c.seekToPositionMs(c.resolvePositionMs(0,0,pos),SEEK);}
  void loaded(){events.onFileLoaded(new Tracks());}
  void nativePos(double pos){p.position=pos;s.onPositionProperty(pos);}
  void commands(String name,Long... values){check(name,d.positions.equals(Arrays.asList(values)));}
  public boolean isInitialized(){return init;}public boolean hasActiveMpvFile(){return active;}public boolean isReleased(){return released;}public boolean isPausedForCache(){return false;}public boolean shouldPlay(){return playing;}public MediaItem currentMediaItem(){return item;}
  public void loadCurrent(MediaItem i,long start){loads++;lastLoad=start;load(start,0,C.TIME_END_OF_SOURCE);}
  public boolean stopActiveFile(){stops++;active=false;s.stopActiveFile();c.reset();c.clearTransitionFlags();return true;}
  public boolean maybeLoadNextAfterEnd(){return false;}public void releaseAudioFocus(){focus++;}public void updatePosition(){updates++;if(p.position!=null)s.onPositionProperty(p.position);}public void setPauseProperty(){}public void invalidatePlayerState(){}
  public void runOnPlayerLooper(Runnable r){r.run();}public void runOnPlayerLooperAfterRelease(Runnable r){r.run();}public int getRepeatMode(){return 0;}public boolean isPlayWhenReady(){return playing;}public void setPlayWhenReadyFromNative(boolean v){playing=v;}public void setVolumeProperty(){}public void applySubtitleOffsets(){offsets++;}public void setPendingDiscontinuity(int reason,long pos){}public void onNativeShutdown(){}public void fail(PlaybackException e){throw new AssertionError(e);}
 }
 public static void main(String[] args){
  // Run one named case to isolate pre-change and mutation regressions.
  String test=args.length==0?"all":args[0];
  if(test.equals("all")||test.equals("dispatch")){
   F f=new F();f.load(0,0,C.TIME_END_OF_SOURCE);f.s.onDurationProperty(120);f.seek(40000);f.commands("before load no native seek");check("optimistic position",f.s.getPositionMs()==40000);f.loaded();f.commands("deferred native dispatch",40000L);check("pending seek state",f.c.isCommandedSeekPending()&&f.s.isSeeking());check("old offset hook preserved",f.offsets==1);f.loaded();f.commands("consumed once",40000L);
  }
  if(test.equals("all")||test.equals("clock")){
   F f=new F();f.load(0,0,C.TIME_END_OF_SOURCE);f.s.onDurationProperty(120);f.seek(40000);f.nativePos(0);f.nativePos(2);check("masked UI not native clock",f.s.getPositionMs()==40000);check("raw coordinate preserved",f.s.getMpvPositionMs(40000)==40000);f.loaded();f.commands("deferred after time-pos",40000L);
  }
  if(test.equals("all")||test.equals("clip")){
   F f=new F();f.load(5000,10000,90000);f.nativePos(15);f.seek(22000);f.nativePos(16);f.seek(0);check("latest zero retained",f.s.getPositionMs()==0);f.loaded();f.commands("zero target includes clip start",10000L);
  }
  if(test.equals("all")||test.equals("live")){
   F f=new F();f.load(0,0,C.TIME_END_OF_SOURCE);f.s.setLiveState(MpvPlaybackState.LiveState.LIVE);f.nativePos(1000);f.nativePos(1005);f.s.onCacheDurationProperty(60);f.seek(20000);f.nativePos(1008);check("live mapping still tracks prior anchor",f.s.getMpvPositionMs(20000)==1020000);check("live masked display",f.s.getPositionMs()==20000);f.loaded();f.commands("live native coordinate",1020000L);
  }
  if(test.equals("all")||test.equals("end")){
   F f=new F();f.load(0,10000,50000);f.s.onPausedForCache(false);f.seek(40000);check("no premature ended before file loaded",f.s.getState()!=Player.STATE_ENDED&&f.stops==0);f.loaded();f.commands("end is stop not time-pos");check("deferred end stop",f.stops==1&&f.s.getState()==Player.STATE_ENDED&&f.s.getPositionMs()==40000);check("end releases focus",f.focus==1);
   F g=new F();g.load(0,0,C.TIME_END_OF_SOURCE);g.seek(80000);g.s.onDurationProperty(60);g.loaded();check("duration learned before seek",g.stops==1&&g.s.getState()==Player.STATE_ENDED&&g.s.getPositionMs()==60000);g.commands("new duration avoids out-of-range seek");
  }
  if(test.equals("all")||test.equals("switch")){
   F f=new F();f.load(0,0,C.TIME_END_OF_SOURCE);f.seek(45000);f.nativePos(0);f.stopActiveFile();f.load(0,0,C.TIME_END_OF_SOURCE);f.loaded();f.commands("replaced same item cancels old pending");check("new source position",f.s.getPositionMs()==0);f.seek(20000);f.commands("ordinary current seek",20000L);MpvCommandDispatcher.ResultCallback old=f.d.callbacks.get(0);f.stopActiveFile();f.load(0,0,C.TIME_END_OF_SOURCE);f.seek(30000);f.loaded();f.commands("new accepted load target",20000L,30000L);old.completed(false);check("late old failure ignored",f.updates==0&&f.c.isCommandedSeekPending()&&f.s.getPositionMs()==30000);
  }
  if(test.equals("all")||test.equals("reset")){
   F f=new F();f.load(0,0,C.TIME_END_OF_SOURCE);f.seek(30000);f.nativePos(1);f.s.fail();check("failure clears pending",f.s.consumePendingSeekMs()==C.TIME_UNSET);f.load(7000,0,C.TIME_END_OF_SOURCE);f.loaded();f.commands("initial start not dispatched twice");check("start position",f.s.getPositionMs()==7000);
   F g=new F();g.load(0,0,C.TIME_END_OF_SOURCE);g.seek(6000);g.s.resetCurrentMedia(0);check("reset clears deferred pending",g.s.consumePendingSeekMs()==C.TIME_UNSET);
  }
  if(test.equals("all")||test.equals("normal")){
   F f=new F();f.load(5000,0,C.TIME_END_OF_SOURCE);f.loaded();f.nativePos(5);f.seek(5000);f.commands("ordinary equal no-op");f.seek(10000);f.commands("ordinary different seek",10000L);f.seek(20000);f.seek(25000);f.commands("queue coalesces",10000L);check("queued restart",f.c.onPlaybackRestart()==MpvSeekController.PlaybackRestartAction.QUEUED_SEEK_DISPATCHED);f.commands("latest queued seek",10000L,25000L);f.p.position=25.0;check("paused restart",f.c.onPlaybackRestart()==MpvSeekController.PlaybackRestartAction.WAITING_FOR_READY&&f.s.isReady());
   F g=new F();g.load(0,0,C.TIME_END_OF_SOURCE);g.seek(12000);g.d.allow=false;g.loaded();check("rejected command not stuck",!g.c.isCommandedSeekPending()&&g.s.isReady()&&g.updates==1);
  }
  System.out.println("PASS_DEFERRED_SEEK "+test+" checks="+checks);
 }
}'''


def compile_case(root, name, sources):
    folder = root/name
    folder.mkdir()
    inputs = []
    for n, value in sources.items():
        p = folder/'product'/n
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(value)
        inputs.append(str(p))
    for n, value in {**STUBS, 'androidx/media3/mpvplayer/core/DeferredSeekContract.java': CONTRACT}.items():
        p = folder/'fixture'/n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value+'\n',encoding='utf-8')
        inputs.append(str(p))
    out = folder/'out'
    subprocess.run(['javac','--release','8','-Xlint:-options','-encoding','UTF-8','-d',str(out),*inputs],check=True,timeout=30)
    return out


def execute(out, test, failure=None):
    result = subprocess.run(['java','-cp',str(out),'androidx.media3.mpvplayer.core.DeferredSeekContract',test],capture_output=True,text=True,timeout=15)
    if failure is None:
        need(result.returncode==0 and result.stdout.startswith('PASS_DEFERRED_SEEK '),result.stdout+result.stderr)
        print(result.stdout.strip(),flush=True)
    else:
        need(result.returncode!=0 and 'java.lang.AssertionError: '+failure+'\n' in result.stderr,result.stdout+result.stderr)
        print('PASS_DEFERRED_SEEK_REJECT',test,failure,flush=True)


def main():
    old,new=load(Path(sys.argv[1]),Path(sys.argv[2]))
    with tempfile.TemporaryDirectory(prefix='fingmi-deferred-seek-') as tmp:
        root=Path(tmp)
        oldout=compile_case(root,'old',old)
        for test, failure in [('dispatch','deferred native dispatch'),('clock','masked UI not native clock'),('end','no premature ended before file loaded')]:
            execute(oldout,test,failure)
        newout=compile_case(root,'new',new)
        execute(newout,'all')
        mutants = (
            ('skip-deferred','MpvSeekController.java','if (!deferred && isNoOpSeek(positionMs))','if (isNoOpSeek(positionMs))','dispatch','deferred native dispatch'),
            ('wrong-clock','MpvPlaybackState.java','deferredSeekClockMs, getMediaPositionMs(sourcePositionMs)','positionMs, getMediaPositionMs(sourcePositionMs)','clock','raw coordinate preserved'),
            ('no-early-end','MpvEndedSeekHandler.java','if (!playbackState.isCurrentFileLoaded() && playbackState.hasActiveFile(host.isInitialized()))','if (false)','end','no premature ended before file loaded'),
            ('no-failure-clear','MpvPlaybackState.java','public void fail() {\n    if (deferredSeekClockMs != C.TIME_UNSET) clearPendingSeek();','public void fail() {','reset','failure clears pending'),
        )
        # Keep only mutants that have an independently meaningful, exact rejection.
        for name,path,a,b,test,expected in mutants:
            mutated=dict(new);raw=mutated[path];a,b=a.encode(),b.encode()
            need(raw.count(a)==1,'mutant anchor '+name)
            mutated[path]=raw.replace(a,b,1)
            out=compile_case(root,name,mutated)
            execute(out,test,expected)
        print('PASS_DEFERRED_SEEK_MUTANTS',len(mutants),flush=True)

if __name__=='__main__':
    main()
