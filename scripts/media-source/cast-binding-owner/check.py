"""Exact normal TV cast control, local ServiceConnection and actual CastActivity methods.
All framework/UPnP/Player/notification/storage are inert host doubles; no LAN or device."""
from pathlib import Path
import argparse,hashlib,subprocess,tempfile
D=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--expect-baseline-defect',action='store_true');a=p.parse_args()
root=a.project.resolve()/'app/src/leanback/java/com/fongmi/android/tv'
old=a.expect_baseline_defect
def source(rel,pin):
 q=root/rel;b=q.read_bytes()
 if old:assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==pin
 return b.decode()
av=source('dlna/DLNAAvTransportImpl.java','6b4d81339cdbc740ec3b2cd7f717309d8bf0ebd0')
svc=source('service/DLNARendererService.java','642fec77805982e26d0eb339b0e750f4f7c2df68')
cast=source('ui/activity/CastActivity.java','e2bae2a19598f8fe65e002a41eb93da1f353c88f')
def block(s,label):
 i=s.index(label);j=s.index('{',i);level=1
 while level:
  j+=1;level+=(s[j]=='{')-(s[j]=='}')
 return s[i:j+1]
def methods(s,labels):
 return '\n'.join(block(s,l) for l in labels)
m='com/fongmi/android/tv/'
names={
 'android/os/IBinder.java':'package android.os; public interface IBinder{}',
 'android/os/Binder.java':'package android.os; public class Binder implements IBinder{}',
 'android/content/ComponentName.java':'package android.content; public class ComponentName{}',
 'android/content/Intent.java':'package android.content; public class Intent{public Intent(Context c,Class<?> t){}public Intent setAction(String a){return this;}}',
 'android/content/ServiceConnection.java':'''package android.content;public interface ServiceConnection{
 void onServiceConnected(ComponentName n,android.os.IBinder b);void onServiceDisconnected(ComponentName n);
 default void onBindingDied(ComponentName n){}default void onNullBinding(ComponentName n){}}
 ''',
 'android/content/Context.java':'''package android.content;public class Context{
 public static final int BIND_AUTO_CREATE=1;public boolean accept=true;public int binds,unbinds;public ServiceConnection last;
 public boolean bindService(Intent i,ServiceConnection c,int f){binds++;last=c;return accept;}
 public void unbindService(ServiceConnection c){unbinds++;}
 }''',
 'android/os/Bundle.java':'package android.os; public class Bundle{}',
 'androidx/media3/common/C.java':'package androidx.media3.common;public class C{public static final long TIME_UNSET=-99;}',
 'androidx/media3/common/PlaybackParameters.java':'package androidx.media3.common;public class PlaybackParameters{}',
 'androidx/media3/common/Player.java':'''package androidx.media3.common; public class Player{
 public static final int STATE_IDLE=1,STATE_BUFFERING=2,STATE_READY=3,STATE_ENDED=4;
 public final java.util.List<Listener> listeners=new java.util.ArrayList<>();
 public void addListener(Listener l){listeners.add(l);}public void removeListener(Listener l){listeners.remove(l);}
 public interface Listener{default void onPlaybackStateChanged(int s){}default void onIsPlayingChanged(boolean b){}default void onPlaybackParametersChanged(PlaybackParameters p){}}
 }''',
 m+'App.java':'''package com.fongmi.android.tv;import java.util.*;public class App{
 static ArrayDeque<Runnable> todo=new ArrayDeque<>();static List<Runnable> delayed=new ArrayList<>();
 public static void post(Runnable r){todo.add(r);}public static void post(Runnable r,long d){delayed.add(r);}
 public static void removeCallbacks(Runnable r){todo.removeIf(x->x==r);delayed.removeIf(x->x==r);}
 public static void flush(){int n=0;while(!todo.isEmpty()){if(++n>50)throw new AssertionError();todo.remove().run();}}
 public static void reset(){todo.clear();delayed.clear();}
 }''',
 m+'player/PlayerManager.java':'''package com.fongmi.android.tv.player;import androidx.media3.common.Player;
 public class PlayerManager{
 public String key;public int plays,stops,pauses,seeks;public long position;public final Player player=new Player();public int state=Player.STATE_READY;public boolean playing;
 public PlayerManager(String k){key=k;}public String getKey(){return key;}public boolean isEmpty(){return key.isEmpty();}
 public Player getPlayer(){return player;}public int getPlaybackState(){return state;}public boolean isPlaying(){return playing;}
 public long getPosition(){return position;}public long getDuration(){return 80000;}public float getSpeed(){return 1;}
 public void play(){plays++;playing=true;}public void pause(){pauses++;playing=false;}public void stop(){stops++;playing=false;state=Player.STATE_IDLE;}
 public void seekTo(long v){seeks++;position=v;}public void setRepeatOne(boolean b){}
 }''',
 m+'dlna/CastAction.java':'package com.fongmi.android.tv.dlna; public record CastAction(String uri,String metadata,java.util.Map<String,String> headers){}',
 m+'dlna/RenderState.java':'package com.fongmi.android.tv.dlna; public enum RenderState{IDLE,PLAYING,PAUSED,STOPPED,PREPARING}',
 m+'dlna/PlayMode.java':'package com.fongmi.android.tv.dlna; public enum PlayMode{NORMAL,REPEAT_ONE}',
 m+'dlna/TransportState.java':'package com.fongmi.android.tv.dlna; public enum TransportState{NO_MEDIA_PRESENT,PLAYING,PAUSED_PLAYBACK,STOPPED,TRANSITIONING}',
 m+'dlna/UnsignedIntegerFourBytes.java':'package com.fongmi.android.tv.dlna; public class UnsignedIntegerFourBytes{}',
 m+'dlna/AVTransportException.java':'package com.fongmi.android.tv.dlna; public class AVTransportException extends Exception{public AVTransportException(AVTransportErrorCode c){}}',
 m+'dlna/AVTransportErrorCode.java':'package com.fongmi.android.tv.dlna; public enum AVTransportErrorCode{TRANSITION_NOT_AVAILABLE,SEEKMODE_NOT_SUPPORTED,ILLEGAL_SEEK_TARGET}',
 m+'dlna/SeekMode.java':'package com.fongmi.android.tv.dlna; public enum SeekMode{REL_TIME,ABS_TIME}',
 m+'service/PlaybackService.java':'''package com.fongmi.android.tv.service;import java.util.*;import com.fongmi.android.tv.player.PlayerManager;import androidx.media3.common.Player;
 public class PlaybackService{
 public static final String LOCAL_BIND_ACTION="ordinary-local";public final PlayerManager manager;public final List<PlayerCallback> callbacks=new ArrayList<>();
 public PlaybackService(PlayerManager p){manager=p;}public PlayerManager player(){return manager;}
 public void addPlayerCallback(PlayerCallback c){callbacks.add(c);}public void removePlayerCallback(PlayerCallback c){callbacks.remove(c);}
 public interface PlayerCallback{default void onPrepare(){}default void onPlayerRebuild(Player p){}}
 public class LocalBinder extends android.os.Binder{public PlaybackService getService(){return PlaybackService.this;}}
 }''',
 m+'service/BaseService.java':'package com.fongmi.android.tv.service; public class BaseService extends android.content.Context{public void onDestroy(){}}',
 m+'ui/activity/BaseCast.java':'''package com.fongmi.android.tv.ui.activity;public class BaseCast extends android.content.Context{
 public com.fongmi.android.tv.player.PlayerManager fakePlayer;
 public com.fongmi.android.tv.player.PlayerManager player(){return fakePlayer;}protected Object service(){return fakePlayer;}
 public boolean isFinishing(){return false;}public boolean isDestroyed(){return false;}public boolean isChangingConfigurations(){return false;}protected void initView(android.os.Bundle b){}
 }''',
}
fields=av[av.index('    private volatile PlayerManager player;'):av.index('    public DLNAAvTransportImpl(')]
avmethods=['public synchronized void setPlayerManager','public synchronized void setDlnaActive','public synchronized boolean isDlnaActive','public synchronized void reset','public synchronized void updatePositionCache','public synchronized void updateState','public synchronized boolean isCurrentURI','public synchronized boolean ownsPlayer','public synchronized void onPrepared','public synchronized void applyPendingCommands','private void postCommand','public synchronized void setAVTransportURI','public synchronized void setNextAVTransportURI','public boolean hasNext','public synchronized CastAction popNext','public synchronized void stop(','public synchronized void play(','private void onPlay','public synchronized void pause(','public synchronized void seek(','private TransportState toTransportState','private long parseTimeToMs']
if not old:avmethods.append('public synchronized void playbackServiceDisconnected')
names[m+'dlna/DLNAAvTransportImpl.java']='''package com.fongmi.android.tv.dlna;
import com.fongmi.android.tv.App;import com.fongmi.android.tv.player.PlayerManager;import androidx.media3.common.Player;import java.util.*;import java.math.*;
public class DLNAAvTransportImpl{'''+fields+'''
public int launches;public String state(){return currentState.toString();}
private void validateURI(String s){} // only fixed inert test strings, not a transport implementation
private Map<String,String> parseHeaders(String s){return Map.of();}
private void startCastActivity(CastAction a){launches++;}
public synchronized void fireStateChange(RenderState s){currentState=toTransportState(s);}
private void fireMediaChange(){}
'''+methods(av,avmethods).replace('@Override','')+'}'
fields=svc[svc.index('    private final IBinder binder'):svc.index('    public static boolean start(')]
servicemethods=['public void onDestroy','private void bindPlaybackService','private void cleanupPlaybackRefs','private void unbindPlaybackService','public void activateDlna','public void deactivateDlna','private void releaseDlna','private void setDlnaActive','public void onPrepared','public CastAction consumeNext','public void notifyError','private void notifyState','private long getDuration']
if old:servicemethods+=['public void onServiceConnected','public void onServiceDisconnected']
else:servicemethods+=['private boolean ownsCast','private final class PlaybackBinding']
names[m+'service/DLNARendererService.java']=('''package com.fongmi.android.tv.service;
import com.fongmi.android.tv.App; import com.fongmi.android.tv.dlna.*;import com.fongmi.android.tv.player.PlayerManager;import androidx.media3.common.*;import android.os.*;import android.content.*;
public class DLNARendererService extends BaseService'''+(' implements ServiceConnection' if old else '')+'{'+fields+'''
static class DLNARenderingControlImpl{}
static class EventManager<T>{void close(){}}
public DLNARendererService(){avTransportImpl=new DLNAAvTransportImpl();avTransportEvents=new EventManager<>();renderingControlEvents=new EventManager<>();}
public DLNAAvTransportImpl fixtureTransport(){return avTransportImpl;}
'''+methods(svc,servicemethods)+'\n'+
'\n'.join(block(svc,k)+';' for k in ['private final Runnable positionUpdater','private final Player.Listener listener','private final PlaybackService.PlayerCallback playerCallback'])+
block(svc,'public class LocalBinder')+'}')
castmethods=['private void bindCastPlayback','private void notifyPrepared','private void releaseRenderer']
if not old:castmethods.append('private void retireRendererBinding')
names[m+'ui/activity/CastActivity.java']='''package com.fongmi.android.tv.ui.activity;
import android.os.*;import android.content.*;import com.fongmi.android.tv.service.DLNARendererService;
public class CastActivity extends BaseCast{
 private final Object mDlnaOwner=new Object();
 private boolean bound,castBindingsStarted;
 private String mPlaybackKey;private DLNARendererService mRenderer;
 public void key(String k){mPlaybackKey=k;}public void enter(){bindCastPlayback(null);}
'''+methods(cast,castmethods)+'\n'+block(cast,'private final ServiceConnection mRendererConnection')+';}'
q=(D/'Case.java.in').read_text().replace('@PREPARE@','svc.onPrepared(uri);' if old else 'svc.onPrepared(o,uri);').replace('@NEXT@','svc.consumeNext()' if old else 'svc.consumeNext(o,u)').replace('@ERROR@','svc.notifyError();' if old else 'svc.notifyError(o,u);')
names['Case.java']=q
with tempfile.TemporaryDirectory(prefix='cast-binding-owner-') as tmp:
 d=Path(tmp)
 for path,content in names.items():
  f=d/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content)
 subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options','-d',tmp,*map(str,d.rglob('*.java'))],check=True,timeout=25)
 out=subprocess.check_output(['java','-cp',tmp,'Case'],text=True,timeout=15)
 print(out,end='')
 failed={v.split()[0] for v in out.splitlines() if v.endswith(' FAIL')}
 baseline={'TEMPORARY_DISCONNECT_RETAINS_MEDIA','SAME_PLAYER_PENDING_CONTROLS','NEW_PLAYER_NEEDS_ACTUAL_CAST_OWNER','DUPLICATE_CALLBACK_NOT_REGISTERED_TWICE','DEAD_BINDING_REPLACED_ONCE_STALE_IGNORED','REPEATED_BINDING_DEATH_STOPS','FALSE_BIND_RELEASES_TRACKING','NULL_BINDING_TERMINAL','INCOMING_REPLACEMENT_NOT_RESET','STALE_CAST_CANNOT_CONSUME_NEXT','STALE_CAST_CANNOT_PUBLISH_ERROR','WRONG_LOCAL_BINDER_STOPS','CAST_BIND_FALSE_RELEASES_TRACKING','CAST_WRONG_MEDIA_NOT_PREPARED','CAST_NULL_RELEASES'}
 assert failed==(baseline if old else set()),failed
