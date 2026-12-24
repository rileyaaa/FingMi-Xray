"""Typed host stand-ins; no platform audio, real decoding, or native code."""
def types():
 p='androidx/media3/common/'
 m='com/fingmi593/tv/'
 g='com/google/common/util/concurrent/'
 out={
 'android/content/Context.java':'''package android.content; public class Context{
 public final android.media.AudioManager audio=new android.media.AudioManager();
 public Context getApplicationContext(){return this;}
 public <T>T getSystemService(Class<T> c){return c.cast(audio);}
 }''',
 'android/os/Build.java':'package android.os; public class Build {public static class VERSION{public static int SDK_INT=30;}}',
 'android/os/Looper.java':'package android.os; public class Looper{public static Looper myLooper(){return new Looper();}}',
 'android/os/Handler.java':'''package android.os; import java.util.*; public class Handler{
 static final ArrayDeque<Runnable> posted=new ArrayDeque<>(),delayed=new ArrayDeque<>();
 public Handler(Looper l){}
 public boolean post(Runnable r){posted.add(r);return true;}
 public boolean postDelayed(Runnable r,long ms){delayed.add(r);return true;}
 public void removeCallbacks(Runnable r){posted.removeIf(x->x==r);delayed.removeIf(x->x==r);}
 public static void flush(){int n=0;while(!posted.isEmpty()){if(++n>50)throw new AssertionError();posted.remove().run();}}
 public static void step(){if(!delayed.isEmpty())delayed.remove().run();flush();}
 public static void clear(){posted.clear();delayed.clear();}
 }''',
 'android/media/AudioAttributes.java':'''package android.media; public class AudioAttributes{
 public static final int USAGE_MEDIA=1,CONTENT_TYPE_MOVIE=3;
 public int usage,content;public static class Builder{AudioAttributes a=new AudioAttributes();
 public Builder setUsage(int v){a.usage=v;return this;}public Builder setContentType(int v){a.content=v;return this;}
 public AudioAttributes build(){return a;}}
 }''',
 'android/media/AudioFocusRequest.java':'''package android.media; public class AudioFocusRequest{
 public AudioManager.OnAudioFocusChangeListener listener; public boolean delayed,pauses;public AudioAttributes attrs;public int gain;
 public static class Builder{AudioFocusRequest r=new AudioFocusRequest();public Builder(int g){r.gain=g;}
 public Builder setAudioAttributes(AudioAttributes a){r.attrs=a;return this;}
 public Builder setAcceptsDelayedFocusGain(boolean v){r.delayed=v;return this;}
 public Builder setWillPauseWhenDucked(boolean v){r.pauses=v;return this;}
 public Builder setOnAudioFocusChangeListener(AudioManager.OnAudioFocusChangeListener l,android.os.Handler h){r.listener=l;return this;}
 public AudioFocusRequest build(){return r;}}
 }''',
 'android/media/AudioManager.java':'''package android.media; public class AudioManager{
 public static final int AUDIOFOCUS_GAIN=1,AUDIOFOCUS_LOSS=-1,AUDIOFOCUS_LOSS_TRANSIENT=-2,AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK=-3;
 public static final int AUDIOFOCUS_REQUEST_FAILED=0,AUDIOFOCUS_REQUEST_GRANTED=1,AUDIOFOCUS_REQUEST_DELAYED=2,STREAM_MUSIC=3;
 public interface OnAudioFocusChangeListener{void onAudioFocusChange(int n);}
 public int next=1,requests,abandons,legacy;public boolean throwRequest;public OnAudioFocusChangeListener listener,last;
 public int requestAudioFocus(AudioFocusRequest r){
 if(!r.delayed||!r.pauses||r.attrs.usage!=AudioAttributes.USAGE_MEDIA||r.attrs.content!=AudioAttributes.CONTENT_TYPE_MOVIE||r.gain!=1)throw new AssertionError("focus contract");return request(r.listener);}
 public int requestAudioFocus(OnAudioFocusChangeListener l,int stream,int gain){if(stream!=3||gain!=1)throw new AssertionError();legacy++;return request(l);}
 private int request(OnAudioFocusChangeListener l){requests++;last=l;if(throwRequest)throw new IllegalStateException("test");listener=next==0?null:l;return next;}
 public int abandonAudioFocusRequest(AudioFocusRequest r){return abandonAudioFocus(r.listener);}
 public int abandonAudioFocus(OnAudioFocusChangeListener l){abandons++;if(listener==l)listener=null;return 1;}
 public void event(int e){if(listener!=null)listener.onAudioFocusChange(e);}
 }''',
 'android/view/Surface.java':'package android.view; public class Surface{public boolean valid=true;public boolean isValid(){return valid;}}',
 'android/net/Uri.java':'package android.net; public class Uri{public String toString(){return "synthetic:clip";}}',
 p+'C.java':'package androidx.media3.common; public class C{public static final long TIME_UNSET=-99L;public static final int INDEX_UNSET=-1,TRACK_TYPE_AUDIO=1;}',
 p+'Player.java':'''package androidx.media3.common; public interface Player{
 int STATE_IDLE=1,STATE_BUFFERING=2,STATE_READY=3,STATE_ENDED=4;int REPEAT_MODE_OFF=0,REPEAT_MODE_ONE=1,REPEAT_MODE_ALL=2;
 int PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST=1,PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS=2,PLAYBACK_SUPPRESSION_REASON_NONE=0,PLAYBACK_SUPPRESSION_REASON_TRANSIENT_AUDIO_FOCUS_LOSS=1;
 int COMMAND_SET_MEDIA_ITEM=1,COMMAND_PLAY_PAUSE=2,COMMAND_GET_TIMELINE=3,COMMAND_GET_CURRENT_MEDIA_ITEM=4,COMMAND_GET_METADATA=5,COMMAND_SET_VIDEO_SURFACE=6,COMMAND_PREPARE=7,COMMAND_STOP=8,COMMAND_RELEASE=9,COMMAND_SET_SPEED_AND_PITCH=10,COMMAND_SET_TRACK_SELECTION_PARAMETERS=11,COMMAND_GET_VOLUME=12,COMMAND_SET_VOLUME=13,COMMAND_SET_REPEAT_MODE=14;
 class Commands{public static class Builder{public Builder addAll(int... c){return this;}public Builder addAll(Commands c){return this;}public Commands build(){return new Commands();}}}
 }''',
 p+'SimpleBasePlayer.java':'''package androidx.media3.common; import android.os.Looper;import java.util.*;import com.google.common.util.concurrent.*;
 public abstract class SimpleBasePlayer implements Player{
 private final Looper looper;protected SimpleBasePlayer(Looper l){looper=l;}
 public Looper getApplicationLooper(){return looper;}protected void verifyApplicationThread(){}protected void invalidateState(){}
 public static final class VideoSize{public int width=128,height=72;}
 public static class State{public int playbackState=STATE_READY,reason=1,suppression=0;public boolean playWhenReady;
 public float volume=1;public PlaybackException playerError;public VideoSize videoSize=new VideoSize();public Commands availableCommands=new Commands();
 public Builder buildUpon(){return new Builder().setPlaybackState(playbackState).setPlayWhenReady(playWhenReady,reason).setPlaybackSuppressionReason(suppression).setVolume(volume).setPlayerError(playerError);}
 public static class Builder{State st=new State();public Builder setAvailableCommands(Commands v){st.availableCommands=v;return this;}public Builder setNewlyRenderedFirstFrame(boolean v){return this;}
 public Builder setVolume(float v){st.volume=v;return this;}public Builder setUnmuteVolume(float v){return this;}public Builder setRepeatMode(int v){return this;}
 public Builder setPlayWhenReady(boolean v,int r){st.playWhenReady=v;st.reason=r;return this;}public Builder setPlaybackSuppressionReason(int r){st.suppression=r;return this;}
 public Builder setPlaybackState(int v){st.playbackState=v;return this;}public Builder setIsLoading(boolean v){return this;}public Builder setPlaybackParameters(PlaybackParameters p){return this;}
 public Builder setTrackSelectionParameters(TrackSelectionParameters p){return this;}public Builder setPlayerError(PlaybackException e){st.playerError=e;return this;}
 public Builder setPlaylist(List<MediaItemData> l){return this;}public Builder setCurrentMediaItemIndex(int n){return this;}public Builder setContentPositionMs(long n){return this;}public State build(){return st;}}}
 public static class MediaItemData{public static class Builder{public Builder(Object o){}public Builder setMediaItem(MediaItem m){return this;}public MediaItemData build(){return new MediaItemData();}}}
 protected abstract State getState();
 protected abstract ListenableFuture<?> handleSetMediaItems(List<MediaItem> i,int n,long t);
 protected abstract ListenableFuture<?> handlePrepare();protected abstract ListenableFuture<?> handleStop();protected abstract ListenableFuture<?> handleRelease();
 protected abstract ListenableFuture<?> handleSetVideoOutput(Object o);protected abstract ListenableFuture<?> handleClearVideoOutput(Object o);
 protected abstract ListenableFuture<?> handleSetPlayWhenReady(boolean b);protected abstract ListenableFuture<?> handleSetRepeatMode(int n);
 protected abstract ListenableFuture<?> handleSetVolume(float v,int op);protected abstract ListenableFuture<?> handleSetPlaybackParameters(PlaybackParameters p);
 protected abstract ListenableFuture<?> handleSetTrackSelectionParameters(TrackSelectionParameters p);protected abstract ListenableFuture<?> handleSeek(int n,long t,int c);
 }''',
 p+'MediaItem.java':'package androidx.media3.common; public class MediaItem{public Local localConfiguration=new Local();public static class Local{public android.net.Uri uri=new android.net.Uri();}public static class SubtitleConfiguration{}}',
 p+'PlaybackException.java':'package androidx.media3.common; public class PlaybackException extends RuntimeException{public static final int ERROR_CODE_IO_UNSPECIFIED=2000;public PlaybackException(String m,Throwable t,int c){super(m,t);}}',
 p+'PlaybackParameters.java':'package androidx.media3.common; public class PlaybackParameters{public static final PlaybackParameters DEFAULT=new PlaybackParameters();}',
 p+'TrackSelectionParameters.java':'package androidx.media3.common; public class TrackSelectionParameters{public static final TrackSelectionParameters DEFAULT=new TrackSelectionParameters();public final java.util.Map<Object,Object> overrides=java.util.Map.of();}',
 p+'TrackSelectionOverride.java':'package androidx.media3.common; public class TrackSelectionOverride{public int getType(){return 1;}}',
 p+'MediaChapter.java':'package androidx.media3.common; public class MediaChapter{public interface Provider{java.util.List<MediaChapter> getCurrentMediaChapters();boolean selectChapter(MediaChapter c);}}',
 p+'Format.java':'package androidx.media3.common; public class Format{}',
 p+'audio/PlaybackPcmCapture.java':'package androidx.media3.common.audio; public class PlaybackPcmCapture{}',
 p+'text/CueGroup.java':'package androidx.media3.common.text; public class CueGroup{}',
 p+'text/SubtitleOffsets.java':'package androidx.media3.common.text; public class SubtitleOffsets{public static final SubtitleOffsets ZERO=new SubtitleOffsets();}',
 p+'text/SubtitleContent.java':'package androidx.media3.common.text; public class SubtitleContent{public static final SubtitleContent UNSUPPORTED=new SubtitleContent();}',
 p+'text/SubtitleSelectionState.java':'package androidx.media3.common.text; public class SubtitleSelectionState{public static final SubtitleSelectionState EMPTY=new SubtitleSelectionState();public Object activeSecondarySelection;}',
 'androidx/media3/datasource/DataSource.java':'package androidx.media3.datasource; public interface DataSource{interface Factory{}}',
 'androidx/media3/exoplayer/iso/IsoNavigationPlayerController.java':'package androidx.media3.exoplayer.iso; public class IsoNavigationPlayerController{public IsoNavigationPlayerController(Object p){}public androidx.media3.datasource.DataSource.Factory prepareInput(androidx.media3.common.MediaItem i,androidx.media3.datasource.DataSource.Factory f){return f;}public void close(){}}',
 'androidx/media3/exoplayer/text/SubtitleTrackInfo.java':'package androidx.media3.exoplayer.text; public class SubtitleTrackInfo{public enum LiveOutput{NONE}public LiveOutput liveOutput;public android.net.Uri externalUri;}',
 'androidx/media3/mpvplayer/MpvAndroidOptions.java':'package androidx.media3.mpvplayer; public class MpvAndroidOptions{}',
 'androidx/media3/mpvplayer/MpvDecoderMode.java':'package androidx.media3.mpvplayer; public enum MpvDecoderMode{AUTO}',
 'androidx/media3/mpvplayer/MpvSubtitleOptions.java':'package androidx.media3.mpvplayer; public class MpvSubtitleOptions{}',
 'androidx/media3/mpvplayer/MpvSubtitleContentLoader.java':'package androidx.media3.mpvplayer; public interface MpvSubtitleContentLoader{}',
 'androidx/media3/mpvplayer/video/MpvVideoEqualizer.java':'package androidx.media3.mpvplayer.video; public class MpvVideoEqualizer{public static final MpvVideoEqualizer DEFAULT=new MpvVideoEqualizer();}',
 g+'ListenableFuture.java':'package com.google.common.util.concurrent; public interface ListenableFuture<T> extends java.util.concurrent.Future<T>{void addListener(Runnable r,java.util.concurrent.Executor e);}',
 g+'Futures.java':'''package com.google.common.util.concurrent; public class Futures{
 public static ListenableFuture<Void> immediateVoidFuture(){var f=ListenableFutureTask.create(()->(Void)null);f.run();return f;}
 public static <T> ListenableFuture<T> immediateCancelledFuture(){var f=ListenableFutureTask.<T>create(()->null);f.cancel(false);return f;}
 }''',
 g+'ListenableFutureTask.java':'''package com.google.common.util.concurrent; public class ListenableFutureTask<T> extends java.util.concurrent.FutureTask<T> implements ListenableFuture<T>{
 private ListenableFutureTask(java.util.concurrent.Callable<T> c){super(c);}
 public static <T> ListenableFutureTask<T> create(java.util.concurrent.Callable<T> c){return new ListenableFutureTask<T>(c);}
 public void addListener(Runnable r,java.util.concurrent.Executor e){if(!isDone())throw new AssertionError("host only finished native command");e.execute(r);}
 }''',
 m+'MpvTvInput.java':'package com.fingmi593.tv; public class MpvTvInput{MpvTvInput(Object o){}}',
 m+'MpvPlaybackWorker.java':'''package com.fingmi593.tv; public class MpvPlaybackWorker{
 static MpvPlaybackWorker latest;boolean playing;int state=3;float gain=1;static boolean refusePause,refuseTune;
 MpvPlaybackWorker(){latest=this;}
 public void ending(long n){}public void visibility(boolean a,boolean b){}
 public static boolean validOffsets(androidx.media3.common.text.SubtitleOffsets o){return o!=null;}
 }''',
 m+'MpvPlaybackSlot.java':'''package com.fingmi593.tv; public class MpvPlaybackSlot{
 MpvPlaybackWorker worker;void tune(Object s,String u,MpvTvInput i,long p,boolean play,Object d,Object o){if(MpvPlaybackWorker.refuseTune){MpvPlaybackWorker.refuseTune=false;throw new IllegalStateException("fixture input");}worker=new MpvPlaybackWorker();worker.playing=play;}
 void retire(){if(worker!=null)worker.playing=false;worker=null;}
 MpvPlaybackWorker poll()throws java.io.IOException{return worker;} boolean draining(){return false;}void close(){retire();}
 androidx.media3.common.audio.PlaybackPcmCapture capture(){return new androidx.media3.common.audio.PlaybackPcmCapture();}
 }''',
 m+'MpvTvOutput.java':'''package com.fingmi593.tv; import android.view.Surface;import java.util.function.Consumer;
 public class MpvTvOutput{Consumer<Surface> changed;MpvTvOutput(MpvPlaybackSlot p,Consumer<Surface> c,Consumer<Surface> f){changed=c;}
 void attach(Object s){changed.accept((Surface)s);}void clear(Object s){changed.accept(null);}boolean drain(){return true;}
 static class FirstFrame<T>{void discard(){}void item(Object o){}void surface(T t){}boolean take(Object o,boolean b){return false;}boolean frame(T t,Object o){return false;}}
 }''',
 m+'MpvItemPlayer.java':'''package com.fingmi593.tv; import androidx.media3.common.*;import androidx.media3.common.text.*;import androidx.media3.mpvplayer.*;import androidx.media3.mpvplayer.video.*;import com.google.common.util.concurrent.*;import java.util.*;
 public class MpvItemPlayer{
 final MpvPlaybackWorker worker;
 MpvItemPlayer(MpvPlaybackWorker w){worker=w;}
 static MpvItemPlayer attach(MediaItem m,Object o,boolean play,MpvPlaybackWorker w){return new MpvItemPlayer(w);}
 SimpleBasePlayer.State getState(){return new SimpleBasePlayer.State.Builder().setPlaybackState(worker.state).setPlayWhenReady(worker.playing,1).build();}
 ListenableFuture<?> handleSetPlayWhenReady(boolean p){if(!p&&MpvPlaybackWorker.refusePause){MpvPlaybackWorker.refusePause=false;return Futures.immediateCancelledFuture();}worker.playing=p;return Futures.immediateVoidFuture();}
 ListenableFuture<?> handleSetPlaybackParameters(PlaybackParameters p){return Futures.immediateVoidFuture();}
 ListenableFuture<?> handleSetTrackSelectionParameters(TrackSelectionParameters p){return Futures.immediateVoidFuture();}
 ListenableFuture<?> handleSeek(int n,long t,int c){return Futures.immediateVoidFuture();}
 ListenableFuture<Void> setGain(float x){worker.gain=x;return Futures.immediateVoidFuture();}ListenableFuture<?> setRepeat(boolean b){return Futures.immediateVoidFuture();}
 void restorePreferences(TrackSelectionParameters p){}MpvTvCaptions startCaptions(){return new MpvTvCaptions();}
 void setSubtitleOptions(MpvSubtitleOptions x){}void setVideoEqualizer(MpvVideoEqualizer x){}long getAudioOffsetMs(){return 0;}
 void setAudioOffsetMs(long v,Runnable r){r.run();}SubtitleOffsets getSubtitleOffsets(){return SubtitleOffsets.ZERO;}SubtitleOffsets confirmedSubtitleOffsets(){return SubtitleOffsets.ZERO;}
 void setSubtitleOffsets(SubtitleOffsets v,Runnable r){r.run();}long resumePositionMs(){return 6200;}
 long replayFromEnd(int n,long t){return C.TIME_UNSET;}void release(){worker.playing=false;}List<MediaChapter> getCurrentMediaChapters(){return List.of();}boolean selectChapter(MediaChapter c){return false;}
 ListenableFuture<Void> filter(boolean a,int[] x){return Futures.immediateVoidFuture();}void visibility(boolean a,boolean b){}void ending(long n){}boolean hasTrim(){return false;}long originalDurationMs(){return 80000;}
 SubtitleSelectionState getSubtitleSelectionState(){return SubtitleSelectionState.EMPTY;}ListenableFuture<?> setSecondaryTextTrackSelectionOverride(TrackSelectionOverride x){return Futures.immediateVoidFuture();}
 static class Track{int id;}Track selectedTrack(TrackSelectionOverride v){return null;}int origin(int n){return 0;}
 }''',
 m+'MpvTvCaptions.java':'''package com.fingmi593.tv; import androidx.media3.common.*;import androidx.media3.common.text.*;import androidx.media3.mpvplayer.*;import androidx.media3.exoplayer.text.*;import java.util.*;import java.util.function.*;
 public class MpvTvCaptions{
 void start(MpvSubtitleContentLoader l,boolean a,boolean b,Predicate<MediaItem.SubtitleConfiguration> p,TrackSelectionParameters s,List<MediaItem.SubtitleConfiguration> t){}
 void pulse(){}void bind(MpvSubtitleContentLoader l){}void history(boolean x){}void automatic(boolean x){}
 SubtitleContent content(TrackSelectionOverride v){return SubtitleContent.UNSUPPORTED;}boolean canRetry(Format f){return false;}void retry(Format f){}
 SubtitleTrackInfo info(TrackSelectionOverride v){return null;}Runnable observe(TrackSelectionOverride v,Consumer<String> c){return ()->{};}
 Runnable observeImages(TrackSelectionOverride v,Consumer<CueGroup> c){return ()->{};}boolean canAdd(){return false;}
 boolean submit(MediaItem.SubtitleConfiguration v,boolean a,Consumer<TrackSelectionOverride> d){return false;}
 }''',
 }
 return out
