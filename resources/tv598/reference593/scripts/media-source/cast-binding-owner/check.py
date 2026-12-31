"""Exact normal TV cast control, local ServiceConnection and actual CastActivity methods.
All framework/UPnP/Player/notification/storage are inert host doubles; no LAN or device."""
from pathlib import Path
import argparse,hashlib,runpy,subprocess,tempfile
D=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--expect-baseline-defect',action='store_true');p.add_argument('--expect-launch-defect',action='store_true');p.add_argument('--expect-status-defect',action='store_true');a=p.parse_args()
root=a.project.resolve()/'app/src/leanback/java/com/fongmi/android/tv'
old=a.expect_baseline_defect
launch_old=a.expect_launch_defect
assert sum((old,launch_old,a.expect_status_defect))<=1
def source(rel,pin):
 q=root/rel;b=q.read_bytes()
 if old:assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==pin
 return b.decode()
av=source('dlna/DLNAAvTransportImpl.java','6b4d81339cdbc740ec3b2cd7f717309d8bf0ebd0')
svc=source('service/DLNARendererService.java','642fec77805982e26d0eb339b0e750f4f7c2df68')
cast=source('ui/activity/CastActivity.java','e2bae2a19598f8fe65e002a41eb93da1f353c88f')
modern='private final TvCastLaunch castLaunch' in av
rich=modern or launch_old
status=modern
if a.expect_status_defect:
 assert status
 for rel,pin in [('dlna/DLNAAvTransportImpl.java','bb8ca66dae598af25c2f9b5c7242b3d1180c2efd'),
                 ('service/DLNARendererService.java','fa33b3bb95c524fb1ff835c28464a742b3d1d3a1'),
                 ('dlna/DLNARenderingControlImpl.java','d29cdc0fd82ec8de139f6489ab5cd75b72499c5d')]:
  raw=(root/rel).read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==pin,rel

if launch_old:
 for rel,pin in [('dlna/DLNAAvTransportImpl.java','ae197d76f31f0e9d2453a82e6907e863aafbafbf'),
                 ('service/DLNARendererService.java','e7a412bdce00b93165dbbb9f9622c7a9bd7e6041'),
                 ('ui/activity/CastActivity.java','190869aa4770167e978b4428461597a709e8de38'),
                 ('dlna/CastAction.java','e7650a1bd8299192f3a852cb79a10fee39347706')]:
  raw=(root/rel).read_bytes()
  assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==pin,rel
 assert not modern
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
if rich:
 names.update({
 'android/content/Intent.java':"""package android.content;import java.util.*;public class Intent{
 public static final int FLAG_ACTIVITY_NEW_TASK=1,FLAG_ACTIVITY_CLEAR_TOP=2,FLAG_ACTIVITY_SINGLE_TOP=4;
 private final Map<String,Object> extras=new HashMap<>(); public Intent(Context c,Class<?> t){}
 public Intent setAction(String a){return this;} public Intent addFlags(int f){return this;}
 public Intent putExtra(String k,Object v){extras.put(k,v);return this;}
 @SuppressWarnings("unchecked") public <T> T getParcelableExtra(String k){return (T)extras.get(k);}
 public String getStringExtra(String k){return (String)extras.get(k);}
 }""",
 'android/content/Context.java':"""package android.content;public class Context{
 public static final int BIND_AUTO_CREATE=1;public boolean accept=true;public int binds,unbinds;public ServiceConnection last;
 public boolean bindService(Intent i,ServiceConnection c,int f){binds++;last=c;return accept;}
 public void unbindService(ServiceConnection c){unbinds++;}
 public void startActivity(Intent i){throw new AssertionError("only synthetic launch recorder may receive");}
 }""",
 'android/content/ActivityNotFoundException.java':'package android.content;public class ActivityNotFoundException extends RuntimeException{}',
 'android/os/SystemClock.java':'package android.os;public class SystemClock{public static long now;public static long elapsedRealtime(){return now;}}',
 'android/os/Parcelable.java':"""package android.os;public interface Parcelable{void writeToParcel(Parcel p,int flags);int describeContents();
 interface Creator<T>{T createFromParcel(Parcel p);T[] newArray(int n);}}""",
 'android/os/Bundle.java':"""package android.os;import java.util.*;public class Bundle{
 final Map<String,String> data=new HashMap<>();public void putString(String k,String v){data.put(k,v);}
 public String getString(String k){return data.get(k);}public Set<String> keySet(){return data.keySet();}
 }""",
 'android/os/Parcel.java':"""package android.os;import java.util.*;public class Parcel{
 final List<Object> data=new ArrayList<>();int pos;public void writeString(String s){data.add(s);}
 public String readString(){return (String)data.get(pos++);}public void writeBundle(Bundle b){data.add(b);}
 public Bundle readBundle(ClassLoader c){return (Bundle)data.get(pos++);}public int count(){return data.size();}
 }""",
 m+'bean/Result.java':"""package com.fongmi.android.tv.bean;import java.util.*;
 public class Result{public void setUrl(String u){}public void setHeader(Map<String,String> h){}}""",
 'androidx/lifecycle/ViewModel.java':'package androidx.lifecycle;public class ViewModel{}',
 m+'R.java':'package com.fongmi.android.tv;public class R{public static class string{public static final int content_empty=1;}}',
 m+'Constant.java':'package com.fongmi.android.tv;public class Constant{public static final long TIMEOUT_PLAY=1000;}',
 m+'dlna/ErrorCode.java':'package com.fongmi.android.tv.dlna;public enum ErrorCode{ARGUMENT_VALUE_INVALID}',
 m+'dlna/AVTransportException.java':'package com.fongmi.android.tv.dlna;public class AVTransportException extends Exception{public AVTransportException(AVTransportErrorCode c){}public AVTransportException(ErrorCode c,String m){}}',
 m+'dlna/CastAction.java':(root/'dlna/CastAction.java').read_text(),
 m+'ui/activity/BaseCast.java':"""package com.fongmi.android.tv.ui.activity;import android.content.*;import android.os.*;import com.fongmi.android.tv.player.PlayerManager;import com.fongmi.android.tv.bean.Result;
 public class BaseCast extends Context{
 public PlayerManager fakePlayer=new PlayerManager(""); public boolean bindingOwner=true,finishing;
 public PlayerManager player(){return fakePlayer;}protected Object service(){return fakePlayer;}
 public boolean isFinishing(){return finishing;}public boolean isDestroyed(){return false;}public boolean isChangingConfigurations(){return false;}
 protected void initView(Bundle b){} protected void onServiceConnected(){} protected void onNewIntent(Intent i){}
 private Intent intent;public void setIntent(Intent i){intent=i;}public Intent getIntent(){return intent;}
 protected boolean isBindingOwner(){return bindingOwner;}protected boolean isNativePlaybackCurrent(){return bindingOwner;}
 public String getString(int r){return "synthetic unavailable";}
 public int starts;protected void startPlayer(String k,Result r,boolean parse,long timeout,long pos,Object metadata){starts++;fakePlayer.key=k;}
 }""",
 })
 names[m+'player/PlayerManager.java']=names[m+'player/PlayerManager.java'].replace("public void setRepeatOne(boolean b){}","public void setRepeatOne(boolean b){}public void setSpeed(float v){}public boolean isReleased(){return false;}")
 if modern:names[m+'dlna/TvCastLaunch.java']=(root/'dlna/TvCastLaunch.java').read_text()
if status:
 names.update(runpy.run_path(str(D/'RenderingDoubles.py'))['NAMES'])
 names[m+'dlna/DLNARenderingControlImpl.java']=(root/'dlna/DLNARenderingControlImpl.java').read_text()
 names['android/content/Context.java']=names['android/content/Context.java'].replace(
  'public static final int BIND_AUTO_CREATE=1;',
  'public static final String AUDIO_SERVICE="audio";public android.media.AudioManager audio=new android.media.AudioManager();public Object getSystemService(String name){return audio;}public static final int BIND_AUTO_CREATE=1;')
 names['androidx/media3/common/Player.java']=names['androidx/media3/common/Player.java'].replace('public interface Listener{','''public static class PositionInfo{}
 public void firePosition(){for(Listener l:java.util.List.copyOf(listeners))l.onPositionDiscontinuity(new PositionInfo(),new PositionInfo(),1);}
 public void firePlaying(boolean b){for(Listener l:java.util.List.copyOf(listeners))l.onIsPlayingChanged(b);}
 public void fireState(int state){for(Listener l:java.util.List.copyOf(listeners))l.onPlaybackStateChanged(state);}
 public interface Listener{default void onPositionDiscontinuity(PositionInfo old,PositionInfo next,int reason){}
 ''')
 names[m+'App.java']=names[m+'App.java'].replace('public static void reset(){','public static void tick(){var copy=new ArrayList<>(delayed);delayed.clear();for(Runnable r:copy)r.run();}public static void reset(){')
 names[m+'player/PlayerManager.java']=names[m+'player/PlayerManager.java'].replace('seeks++;position=v;','seeks++;position=v;player.firePosition();')
 names[m+'player/PlayerManager.java']=names[m+'player/PlayerManager.java'].replace('public long getPosition(){return position;}',
 'public Runnable beforePosition;public long getPosition(){Runnable r=beforePosition;beforePosition=null;if(r!=null)r.run();return position;}')
 names[m+'dlna/PositionInfo.java']='''package com.fongmi.android.tv.dlna;public class PositionInfo{
 public final String uri,time;public PositionInfo(int track,String meta,String uri){this.uri=uri;time="";}
 public PositionInfo(int track,String dur,String meta,String uri,String rel,String abs,int relCount,int absCount){this.uri=uri;time=rel;}
 }'''
 names[m+'dlna/TransportAction.java']='package com.fongmi.android.tv.dlna;public enum TransportAction{Play,Pause,Stop,Seek,Next}'

fields=av[av.index('    private volatile PlayerManager player;'):av.index('    public DLNAAvTransportImpl(')]
retirement='private Runnable selectedPlaybackRetirement;' in av
avmethods=['public synchronized void setPlayerManager','public synchronized void setDlnaActive','public synchronized boolean isDlnaActive','public synchronized void reset',('public synchronized boolean updatePositionCache' if 'public synchronized boolean updatePositionCache' in av else 'public synchronized void updatePositionCache'),'public synchronized void updateState','public synchronized boolean isCurrentURI','public synchronized boolean ownsPlayer','public synchronized void onPrepared','public synchronized void applyPendingCommands','private void postCommand','public synchronized void setAVTransportURI','public synchronized void setNextAVTransportURI','public boolean hasNext','public synchronized CastAction popNext','public synchronized void stop(','public synchronized void play(','private void onPlay','public synchronized void pause(','public synchronized void seek(','private TransportState toTransportState','private long parseTimeToMs']
if retirement:avmethods+=['private boolean cancelNotStartedLaunch','private boolean retireSelectedPlayback','public synchronized boolean registerPlaybackRetirement']
if not old:avmethods.append('public synchronized void playbackServiceDisconnected')
if rich:avmethods+=['private void validateURI','private void startCastActivity','public synchronized void next(','private boolean canNext']
if modern:avmethods+=['private boolean cancelUnclaimedLaunch','public synchronized boolean mayStartCast','public synchronized boolean claimCastStart','public synchronized boolean ownsCastRequest','private void startPendingCast']
if status and 'public synchronized long playerObservation' in av:avmethods+=['public synchronized long playerObservation']
if status:avmethods+=['public synchronized PositionInfo getPositionInfo','private String formatMs','public synchronized void previous(',('protected synchronized TransportAction[] getCurrentTransportActions' if 'protected synchronized TransportAction[] getCurrentTransportActions' in av else 'protected TransportAction[] getCurrentTransportActions'),'private TransportAction[] withNext']


names[m+'dlna/DLNAAvTransportImpl.java']='''package com.fongmi.android.tv.dlna;
import com.fongmi.android.tv.App;import com.fongmi.android.tv.player.PlayerManager;import com.fongmi.android.tv.ui.activity.CastActivity;import androidx.media3.common.Player;import java.util.*;import java.math.*;import java.net.URI;import android.content.*;
public class DLNAAvTransportImpl{'''+fields+'''
public int launches;public String state(){return currentState.toString();}
private Map<String,String> parseHeaders(String s){return Map.of();}
public synchronized void fireStateChange(RenderState s){currentState=toTransportState(s);}
private void fireMediaChange(){}
'''+('''
public final List<Intent> intents=new ArrayList<>(); public boolean rejectLaunch;
private final Context context=new Context(){@Override public void startActivity(Intent i){
 if(rejectLaunch)throw new ActivityNotFoundException(); launches++;intents.add(i);
}};
''' if rich else '''
private void validateURI(String s){} // only fixed inert test strings
private void startCastActivity(CastAction a){launches++;}
''')+methods(av,avmethods).replace('@Override','')+('public TransportAction[] fixtureActions(){return getCurrentTransportActions(null);}' if status else '')+'}'
fields=svc[svc.index('    private final IBinder binder'):svc.index('    public static boolean start(')]
servicemethods=['public void onDestroy','private void bindPlaybackService','private void cleanupPlaybackRefs','private void unbindPlaybackService','public void activateDlna','public void deactivateDlna','private void releaseDlna','private void setDlnaActive','public void onPrepared','public CastAction consumeNext','public void notifyError','private void notifyState','private long getDuration']
if retirement:servicemethods+=['public boolean registerPlaybackRetirement']
if old:servicemethods+=['public void onServiceConnected','public void onServiceDisconnected']
else:servicemethods+=['private boolean ownsCast','private final class PlaybackBinding']
if modern:servicemethods+=['public boolean mayStartCast','public boolean claimCastStart','public boolean ownsCastRequest','public void activateDlna(Object owner, String uri, String request)']
if status and 'private boolean publishPosition()' in svc:servicemethods+=['private boolean publishPosition']


names[m+'service/DLNARendererService.java']=('''package com.fongmi.android.tv.service;
import com.fongmi.android.tv.App; import com.fongmi.android.tv.dlna.*;import com.fongmi.android.tv.player.PlayerManager;import androidx.media3.common.*;import android.os.*;import android.content.*;
public class DLNARendererService extends BaseService'''+(' implements ServiceConnection' if old else '')+'{'+fields+'''
static class EventManager<T>{void close(){}}
'''+('''public int fixtureRenderingEvents;
public DLNARendererService(){avTransportImpl=new DLNAAvTransportImpl();avTransportEvents=new EventManager<>();renderingControlEvents=new EventManager<>();renderingControlImpl=new DLNARenderingControlImpl(this,()->fixtureRenderingEvents++);}
public DLNARenderingControlImpl fixtureRendering(){return renderingControlImpl;}
''' if status else '''static class DLNARenderingControlImpl{}
public DLNARendererService(){avTransportImpl=new DLNAAvTransportImpl();avTransportEvents=new EventManager<>();renderingControlEvents=new EventManager<>();}
''')+'''public DLNAAvTransportImpl fixtureTransport(){return avTransportImpl;}
'''+methods(svc,servicemethods)+'\n'+
'\n'.join(block(svc,k)+';' for k in ['private final Runnable positionUpdater','private final Player.Listener listener','private final PlaybackService.PlayerCallback playerCallback'])+
block(svc,'public class LocalBinder')+'}')
castmethods=['private void bindCastPlayback','private void notifyPrepared','private void releaseRenderer']
if not old:castmethods.append('private void retireRendererBinding')
if rich:castmethods+=['protected void onServiceConnected','protected void onNewIntent','private void applyPendingCast','private void applyCastAction','private void restorePlayback','private void startMedia','private void start(long startPositionMs)','private void checkEnded']
if retirement:castmethods+=['private boolean registerCastPlayback','private void start(long startPositionMs, boolean fresh)']
if modern:castmethods+=['private void rendererUnavailable']

names[m+'ui/activity/CastActivity.java']='''package com.fongmi.android.tv.ui.activity;
import android.os.*;import android.content.*;import com.fongmi.android.tv.service.DLNARendererService;'''+('''
import com.fongmi.android.tv.dlna.*;import com.fongmi.android.tv.*;import androidx.lifecycle.ViewModel;import androidx.media3.common.*;
''' if rich else '')+'''
public class CastActivity extends BaseCast{
 private final Object mDlnaOwner=new Object();
 private boolean bound,castBindingsStarted;
 private Object mCastPlaybackEpoch;
 private String mPlaybackKey;private DLNARendererService mRenderer;
 public void key(String k){mPlaybackKey=k;}public void enter(){bindCastPlayback(null);}
'''+(block(cast,'public static final class CastState')+'\n'+'''
 private CastState mCastState=new CastState();private CastAction mAction;
 private boolean playbackReady,castPending;
 static class Text{void setText(String s){}void setSelected(boolean b){}}
 static class Widget{Text title=new Text();}static class Progress{Object getRoot(){return new Object();}}
 static class Binding{Widget widget=new Widget();Progress progress=new Progress();}
 private final Binding mBinding=new Binding();
 public int errors;public void deliver(Intent i){onNewIntent(i);}public void ready(){onServiceConnected();}
 public void end(){checkEnded();}
 private String getName(){return mAction.getCurrentURI();}
 private void cancelCastControls(){}private void hideError(){}private void hideControl(){}
 private void showError(String e){errors++;}
 private Object buildMetadata(){return null;}
 private void setPlaybackMode(){}private void setTrackVisible(){}
 private void startTrafficUpdates(){}private boolean isVisible(Object o){return false;}private void hideProgress(){}
 private boolean ownsCastPlayback(){return playbackReady&&!castPending&&mAction!=null&&isNativePlaybackCurrent()&&mPlaybackKey!=null;}
''' + ('private String mAppliedTransportRequest;private RendererConnection mRendererConnection;' if modern else '') if rich else '')+methods(cast,castmethods)+'\n'+(block(cast,'private final class RendererConnection') if modern else block(cast,'private final ServiceConnection mRendererConnection')+';')+'}'
q=(D/'Case.java.in').read_text().replace('@PREPARE@','svc.onPrepared(uri);' if old else 'svc.onPrepared(o,uri);').replace('@NEXT@','svc.consumeNext()' if old else 'svc.consumeNext(o,u)').replace('@ERROR@','svc.notifyError();' if old else 'svc.notifyError(o,u);')
names['Case.java']=q
if rich:names['LaunchControls.java']=(D/'LaunchControls.java.in').read_text()
if status:names['StatusControls.java']=(D/'StatusControls.java.in').read_text()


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
 if rich:
  out=subprocess.check_output(['java','-cp',tmp,'LaunchControls'],text=True,timeout=15)
  print(out,end='')
  failed={v.split()[0] for v in out.splitlines() if v.endswith(' FAIL')}
  if launch_old:
   assert failed=={'STOP_DISCARDS_PENDING_SEEK', 'A_TO_B_BEFORE_OLD_BINDING', 'RENDERER_PLAYBACK_BIND_REFUSAL_NEVER_STARTS', 'DUPLICATE_ORDINARY_INTENT_NO_SECOND_START', 'STOP_AFTER_DISPATCH_BEFORE_BOTH_BINDINGS', 'STOP_CANCELS_QUEUED_NEXT_THEN_PLAY', 'PAUSE_THEN_EXPLICIT_PLAY_ONCE', 'EXPLICIT_UNCLAIMED_RETRY_ONLY_AFTER_BOUNDED_WAIT', 'SAME_URI_OLD_INTENT_CANNOT_REPLACE_NEW', 'INTERNAL_ORDINARY_REQUEST_IS_SEPARATE', 'PLAYBACK_FIRST_WAITS_RENDERER', 'CONSUMED_REQUEST_CANNOT_RESTART_LOST_ITEM', 'EXPLICIT_PLAY_REBINDS_AFTER_RENDERER_REFUSAL', 'PAUSE_AFTER_DISPATCH_BEFORE_BOTH_BINDINGS', 'CLEAR_DOES_NOT_STOP_UNRELATED_SAME_URI', 'STOP_RENDERER_FIRST_BEFORE_PLAYER_READY', 'PLATFORM_REFUSAL_REMAINS_RETRYABLE', 'STOP_BEFORE_UI_LAUNCH'},failed
  else:
   assert not failed,failed

 if status:
  out=subprocess.check_output(['java','-cp',tmp,'StatusControls'],text=True,timeout=15)
  print(out,end='')
  failed={v.split()[0] for v in out.splitlines() if v.endswith(' FAIL')}
  baseline_status={'EMPTY_TRANSPORT_STAYS_NO_MEDIA','EMPTY_TRANSPORT_SEEK_REFUSED',
      'SELECTED_PREPARING_ADVERTISES_REAL_CONTROLS','PAUSED_REMOTE_SEEK_ACTUAL_POSITION_REPORTED',
      'PAUSED_LOCAL_POSITION_POLL_READS_REAL_VALUE','NEXT_NEW_SELECTION_TRANSITION_NOT_OLD_PLAYING',
      'ACTIVE_CAST_INITIAL_ACTUAL_VOLUME_AND_MUTE_PUBLISHED','PHYSICAL_TV_CHANGE_PUBLISHED_TO_CONTROLLER',
      'SET_VOLUME_PUBLISHES_ACTUAL_CORRESPONDING_MUTE','SET_MUTE_PUBLISHES_ACTUAL_CORRESPONDING_VOLUME',
      'UNMUTE_READBACK_REFLECTS_ACTUAL_RESTORED_INDEX','SAME_URI_REPLACEMENT_REFUSES_OLD_POLL','SAME_URI_REPLACEMENT_REFUSES_OLD_STATE'}
  assert failed==(baseline_status if a.expect_status_defect else set()),failed
