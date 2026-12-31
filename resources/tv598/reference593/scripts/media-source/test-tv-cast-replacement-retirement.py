#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Ordinary TV cast interruption: real product methods on Java API doubles.

No Android, JUPnP transport, network, native player, APK, signing or media.
Run from a checkout or give the explicit isolated source projection.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else Path(__file__).resolve().parents[2]
tv = root / "app/src/leanback/java/com/fongmi/android/tv"
transport = (tv / "dlna/DLNAAvTransportImpl.java").read_text()
activity = (tv / "ui/activity/CastActivity.java").read_text()
renderer = (tv / "service/DLNARendererService.java").read_text()
launch = (tv / "dlna/TvCastLaunch.java").read_text()

def method(source, signature):
    matches = re.findall(r"(?m)^    " + re.escape(signature) + r"\s*\{[\s\S]*?^    \}", source)
    if len(matches) != 1:
        raise ValueError(signature)
    return matches[0]

def methods(source, signatures):
    return "\n".join(method(source, sig) for sig in signatures)

transport_sigs = [
    "public synchronized void setPlayerManager(PlayerManager player)",
    "public synchronized void playbackServiceDisconnected(PlayerManager expected)",
    "public synchronized void setDlnaActive(boolean active)",
    "public synchronized boolean isDlnaActive()",
    "public synchronized void reset()",
    "public synchronized boolean isCurrentURI(String uri)",
    "public synchronized boolean ownsPlayer()",
    "public synchronized void onPrepared(String uri)",
    "public synchronized void applyPendingCommands()",
    "private void postCommand(Runnable action)",
    "public synchronized void setAVTransportURI(UnsignedIntegerFourBytes instanceId, String currentURI, String currentURIMetaData) throws AVTransportException",
    "public synchronized void setNextAVTransportURI(UnsignedIntegerFourBytes instanceId, String nextURI, String nextURIMetaData) throws AVTransportException",
    "public synchronized void stop(UnsignedIntegerFourBytes instanceId)",
    "private boolean cancelUnclaimedLaunch()",
    "public synchronized boolean mayStartCast(String request, String uri)",
    "public synchronized boolean claimCastStart(String request, String uri)",
    "public synchronized boolean ownsCastRequest(String request, String uri)",
    "private void startPendingCast(String request)",
    "public synchronized void play(UnsignedIntegerFourBytes instanceId, String speed) throws AVTransportException",
    "private void onPlay()",
    "public synchronized void pause(UnsignedIntegerFourBytes instanceId)",
    "public synchronized void next(UnsignedIntegerFourBytes instanceId)",
    "private boolean canNext()",
    "private void startCastActivity(CastAction action)",
    "public boolean hasNext()",
    "public synchronized CastAction popNext()",
]
renderer_sigs = [
    "public boolean mayStartCast(String request, String uri)",
    "public boolean claimCastStart(Object owner, String request, String uri)",
    "public boolean ownsCastRequest(String request, String uri)",
    "public void activateDlna(Object owner, String uri, String request)",
    "private void setDlnaActive(boolean active)",
    "private boolean ownsCast(Object owner, String uri)",
    "public void onPrepared(Object owner, String uri)",
    "public CastAction consumeNext(Object owner, String uri)",
]
activity_sigs = [
    "protected void onNewIntent(Intent intent)",
    "private void applyPendingCast()", "private void applyCastAction()",
    "private void restorePlayback()", "private void startMedia()", "private void start(long startPositionMs)", "private void notifyPrepared()",
]
updated = "private Runnable selectedPlaybackRetirement;" in transport
if updated:
    transport_sigs += [
        "public synchronized boolean registerPlaybackRetirement(String request, String uri, Runnable retirement)",
        "private boolean retireSelectedPlayback()",
        "private boolean cancelNotStartedLaunch()",
    ]
    renderer_sigs += ["public boolean registerPlaybackRetirement(Object owner, String uri, String request, Runnable retirement)"]
    activity_sigs += ["private void start(long startPositionMs, boolean fresh)", "private boolean registerCastPlayback(String key)"]
    assert "mCastPlaybackEpoch = null;" in method(activity, "protected void onPlaybackBindingReplaced()")
    assert "mCastPlaybackEpoch = null;" in method(activity, "public void onServiceDisconnected(ComponentName name)")
    assert "mCastPlaybackEpoch = null;" in method(activity, "protected void onDestroy()")
src = r'''
import java.util.*;
class CastReplacementTest {
    static class App {
        static final ArrayDeque<Runnable> jobs = new ArrayDeque<>();
        static void post(Runnable r){jobs.add(r);}
        static void drain(){int count=0;while(!jobs.isEmpty()){
            if(++count>60)throw new AssertionError("unexpected command loop");
            jobs.remove().run();
        }}
    }
    static class android {
        static class os {static class SystemClock {static long elapsedRealtime(){return 1000;}}}
        static class content {static class ActivityNotFoundException extends RuntimeException {}}
    }
    static class UnsignedIntegerFourBytes {}
    static class AVTransportException extends Exception {AVTransportException(Object reason){}}
    enum AVTransportErrorCode {TRANSITION_NOT_AVAILABLE}
    enum PlayMode {NORMAL,REPEAT_ONE}
    enum TransportState {NO_MEDIA_PRESENT,TRANSITIONING,PLAYING,PAUSED_PLAYBACK,STOPPED}
    enum RenderState {IDLE,PREPARING,PLAYING,PAUSED,STOPPED}
    static class Player {static final int STATE_IDLE=1,STATE_BUFFERING=2,STATE_READY=3,STATE_ENDED=4;}
    static class C {static final long TIME_UNSET=Long.MIN_VALUE+1;}
    static class Constant {static final long TIMEOUT_PLAY=42000;}
    static final class R {static final class string {static final int content_empty=1;}}
    static final class CastAction {
        static final String KEY_EXTRA="fixture.action", KEY_TRANSPORT_REQUEST="fixture.request";
        final String uri,metadata,request;
        CastAction(String uri,String metadata,Map<String,String> header,String request){this.uri=uri;this.metadata=metadata;this.request=request;}
        String getCurrentURI(){return uri;} String getTransportRequest(){return request;} String result(){return uri;}
    }
    static class Intent {
        static final int FLAG_ACTIVITY_NEW_TASK=1, FLAG_ACTIVITY_CLEAR_TOP=2, FLAG_ACTIVITY_SINGLE_TOP=4;
        CastAction action;
        String request;
        Intent(Context c,Class<?> target){}
        void putExtra(String tag, Object value){if(value instanceof CastAction a)action=a;else if(value instanceof String v)request=v;}
        CastAction getParcelableExtra(String tag){return action;}
        String getStringExtra(String tag){return request;}
        void addFlags(int flags){}
    }
    static class Context {
        final List<CastAction> launches=new ArrayList<>();
        boolean refuse;
        void startActivity(Intent i){
            if(refuse)throw new android.content.ActivityNotFoundException();
            if(i.action==null)throw new AssertionError("no action");
            launches.add(i.action);
        }
    }
    static class PlayerManager {
        String key="";
        boolean released,empty=true,repeat;
        int state=Player.STATE_IDLE,stops,starts,settingWrites;
        boolean playing;
        String getKey(){return key;}
        boolean isEmpty(){return empty;}
        boolean isReleased(){return released;}
        int getPlaybackState(){return state;}
        void setSpeed(float s){settingWrites++;}
        void setRepeatOne(boolean enabled){repeat=enabled;settingWrites++;}
        void start(String key){this.key=key;state=Player.STATE_READY;playing=true;empty=false;starts++;}
        void play(){playing=true;}
        void pause(){playing=false;}
        void stop(){stops++;state=Player.STATE_IDLE;playing=false;}
        void seekTo(long ms){}
    }
    static class PlaybackService {final PlayerManager engine;PlaybackService(PlayerManager p){engine=p;}}
''' + "\nstatic " + launch[launch.index("final class TvCastLaunch"):].replace("UUID.randomUUID()", "java.util.UUID.randomUUID()") + r'''
    static class DLNAAvTransportImpl {
        final Context context = new Context();
        PlayerManager player;
        PlayMode currentPlayMode=PlayMode.NORMAL;
        TransportState currentState=TransportState.NO_MEDIA_PRESENT,pendingState;
        String currentURI="",nextURI="",currentMetaData="",nextMetaData="",cachedSpeed="1";
        boolean dlnaActive,launching,playerPrepared;
        long pendingSeekMs=-1,cachedPosition=-1,cachedDuration=-1,generation;
        final TvCastLaunch castLaunch=new TvCastLaunch();
        private record Suspended(java.lang.ref.WeakReference<PlayerManager> player,long generation){}
        private Suspended suspended;
        Map<String,String> parseHeaders(String metadata){return Map.of();}
        void validateURI(String value){if(value!=null)java.net.URI.create(value);}
        void fireMediaChange(){}
        void fireStateChange(RenderState state){currentState=switch(state){
            case IDLE -> TransportState.NO_MEDIA_PRESENT;
            case PREPARING -> TransportState.TRANSITIONING;
            case PLAYING -> TransportState.PLAYING;
            case PAUSED -> TransportState.PAUSED_PLAYBACK;
            case STOPPED -> TransportState.STOPPED;
        };}
''' + ("    private Runnable selectedPlaybackRetirement;\n" if updated else "") + methods(transport, transport_sigs) + r'''
    }
    static class DLNARendererService {
        final DLNAAvTransportImpl avTransportImpl=new DLNAAvTransportImpl();
        boolean destroying,rebindAvailable,isDlnaActive;
        Object dlnaOwner;
        String dlnaUri,dlnaRequest;
        void bindPlaybackService(){}
        void notifyState(){}
''' + methods(renderer,renderer_sigs) + r'''
    }
    static class Binding {final Widget widget=new Widget();}
    static class Widget {final Title title=new Title();}
    static class Title {void setText(String text){}void setSelected(boolean b){}}
    static class CastBase {protected void onNewIntent(Intent intent){}}
    static class CastActivity extends CastBase {
        final Object mDlnaOwner=new Object();
        DLNARendererService mRenderer;
        final CastState mCastState;
        Intent currentIntent;
        int rendererRequests,controlCancels;
        final Binding mBinding=new Binding();
        PlaybackService bound;
        boolean playbackReady=true,castPending,owner=true,ending,dead;
        int restored,error,hidden;
        Runnable beforePrepare;
        String mPlaybackKey,mAppliedTransportRequest;
        CastAction mAction;
        CastActivity(DLNARendererService renderer,PlaybackService service){this(renderer,service,new CastState());}
        CastActivity(DLNARendererService renderer,PlaybackService service,CastState state){mRenderer=renderer;bound=service;mCastState=state;}
        void setIntent(Intent next){currentIntent=next;}
        void bindCastPlayback(Object state){rendererRequests++;}
        void receive(CastAction action){
            Intent intent=new Intent(new Context(),CastActivity.class);
            intent.putExtra(CastAction.KEY_EXTRA,action);
            intent.putExtra(CastAction.KEY_TRANSPORT_REQUEST,action.request);
            onNewIntent(intent);
        }
        PlaybackService service(){return bound;}
        PlayerManager player(){return bound.engine;}
        boolean isBindingOwner(){return owner;}
        boolean isNativePlaybackCurrent(){return owner&&bound!=null&&Objects.equals(mPlaybackKey,player().key);}
        boolean isFinishing(){return ending;}
        boolean isDestroyed(){return dead;}
        void cancelCastControls(){controlCancels++;}
        void hideError(){}
        void hideControl(){}
        void hideProgress(){hidden++;}
        void setPlaybackMode(){restored++;}
        void setTrackVisible(){}
        String getName(){return mAction.metadata;}
        String getString(int ignored){return "fixture";}
        void showError(String msg){error++;}
        Object buildMetadata(){return null;}
        void startPlayer(String key,String result,boolean parse,long timeout,long pos,Object metadata){
            player().start(key);if(beforePrepare!=null){Runnable hook=beforePrepare;beforePrepare=null;hook.run();}notifyPrepared();
        }
        void select(CastAction action,boolean start){
            mCastState.replace(action,action.request);castPending=true;
            if(start)applyPendingCast();
        }
''' + ("    private Object mCastPlaybackEpoch;\n" if updated else "") + method(activity,"public static final class CastState extends ViewModel").replace(" extends ViewModel","") + methods(activity,activity_sigs) + r'''
    }
    static final String a="http://127.0.0.1/a.mp4", b="http://127.0.0.1/b.mp4", c="http://127.0.0.1/c.mp4";
    static class Journey {
        final PlayerManager p = new PlayerManager();
        final PlaybackService service = new PlaybackService(p);
        final DLNARendererService r = new DLNARendererService();
        final DLNAAvTransportImpl t = r.avTransportImpl;
        final CastActivity ui = new CastActivity(r,service);
        Journey(){App.jobs.clear();t.setPlayerManager(p);}
        void choose(String key){try{t.setAVTransportURI(null,key,"synthetic");}catch(Exception e){throw new AssertionError(e);}}
        CastAction take(){check(t.context.launches.size()==1,"one normal launch");return t.context.launches.remove(0);}
        void deliver(){ui.select(take(),true);}
        void playFirst(){choose(a);App.drain();deliver();check(p.playing&&p.starts==1&&t.ownsPlayer(),"first cast");}
        void restart(){ui.start(0);}
        void next(){try{t.setNextAVTransportURI(null,b,"next");t.next(null);}catch(Exception e){throw new AssertionError(e);}}
    }
    static int pass,total;
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);}
    static void test(String label,Runnable run){total++;try{run.run();pass++;}catch(Throwable e){System.out.println("FAIL "+label+": "+e.getMessage());}}
    public static void main(String[] args) {
        test("first normal cast does not retire itself",()->{var j=new Journey();j.playFirst();App.drain();check(j.p.stops==0&&j.p.playing,"first is playing");});
        test("normal delayed replacement retires old playback before launch is delivered",()->{
            var j=new Journey();j.playFirst();j.choose(b);App.drain();check(j.p.stops==1&&!j.p.playing,"A still playing");j.deliver();check(j.p.starts==2&&j.p.key.equals(b)&&j.p.playing,"B not started");});
        test("cancel selected B before deliver stops old A",()->{
            var j=new Journey();j.playFirst();j.choose(b);j.t.stop(null);App.drain();check(j.p.stops==1&&!j.p.playing&&j.t.context.launches.isEmpty(),"old A not interrupted");});
        test("ordinary failed B launch stops A without claiming success",()->{
            var j=new Journey();j.playFirst();j.t.context.refuse=true;j.choose(b);App.drain();check(j.p.stops==1&&!j.p.playing&&j.t.currentState==TransportState.STOPPED&&j.t.context.launches.isEmpty(),"A escaped failed launch");});
        test("rapid B then C retires A once; no stale B",()->{
            var j=new Journey();j.playFirst();j.choose(b);j.choose(c);App.drain();check(j.p.stops==1&&j.t.context.launches.size()==1,"rapid switch lost retirement or launched stale B");j.deliver();check(j.p.key.equals(c)&&j.p.playing,"C not started");});
        test("remote Next retires current selection while next waits",()->{
            var j=new Journey();j.playFirst();j.next();App.drain();check(j.p.stops==1&&!j.p.playing,"Next left A");j.deliver();check(j.p.key.equals(b)&&j.p.playing,"next not delivered");});
        test("normal end consumes Next synchronously, old job cannot stop new item",()->{
            var j=new Journey();j.playFirst();j.p.state=Player.STATE_ENDED;
            try{j.t.setNextAVTransportURI(null,b,"next");}catch(Exception e){throw new AssertionError(e);}
            CastAction next=j.r.consumeNext(j.ui.mDlnaOwner,a);j.ui.select(next,true);App.drain();
            check(j.p.starts==2&&j.p.key.equals(b)&&j.p.playing&&j.p.stops==0,"stopped new item");});
        test("explicit same-URI replay is a distinct start",()->{
            var j=new Journey();j.playFirst();j.choose(a);App.drain();check(j.p.stops==1&&!j.p.playing,"old same URI left");j.deliver();check(j.p.starts==2&&j.p.playing,"replay broken");});
        test("empty selection must not stop another screen playing same URI",()->{
            var j=new Journey();j.playFirst();j.choose("");j.ui.owner=false;j.p.start(a);App.drain();check(j.p.stops==0&&j.p.playing,"stopped other owner");});
        test("empty selection stops current owned item",()->{
            var j=new Journey();j.playFirst();j.choose("");App.drain();check(j.p.stops==1&&!j.p.playing,"clear did not stop");});
        test("stale claimed start refused before changing settings or starting",()->{
            var j=new Journey();j.choose(a);App.drain();var action=j.take();check(j.r.claimCastStart(j.ui.mDlnaOwner,action.request,a),"claim");
            j.ui.mAction=action;j.ui.mAppliedTransportRequest=action.request;
            j.choose(b);j.ui.startMedia();check(j.p.starts==0&&j.p.settingWrites==0,"stale claimed cast started");
            App.drain();j.deliver();check(j.p.key.equals(b)&&j.p.starts==1,"replacement missing");});
        test("rejected reset cannot cancel already queued retirement",()->{
            var j=new Journey();j.playFirst();j.choose(b);j.restart();App.drain();check(j.p.stops==1&&j.p.starts==1,"stale reset invalidated retirement");});
        test("a fresh same Activity local choice is not retired by old job",()->{
            var j=new Journey();j.playFirst();j.choose(b);
            j.ui.mAction=new CastAction(a,"local",Map.of(),null);j.ui.mAppliedTransportRequest=null;j.ui.start(0);
            App.drain();check(j.p.stops==0&&j.p.starts==2&&j.p.playing,"retired newer local choice");});
        test("previous binding no longer owns playback",()->{
            var j=new Journey();j.playFirst();j.choose(b);j.ui.owner=false;
            App.drain();check(j.p.stops==0&&j.p.playing,"interrupted new binding");});
        test("new service instance never stopped by previous registered action",()->{
            var j=new Journey();j.playFirst();j.choose(b);var newPlayer=new PlayerManager();newPlayer.start(a);
            j.ui.bound=new PlaybackService(newPlayer);App.drain();check(newPlayer.stops==0&&newPlayer.playing,"interrupted new service");});
        test("destroyed activity cannot stop another player",()->{
            var j=new Journey();j.playFirst();j.choose(b);j.ui.dead=true;
            App.drain();check(j.p.stops==0&&j.p.playing,"stale destroyed Activity stopped player");});
        test("current remote pause/Play unchanged",()->{
            var j=new Journey();j.playFirst();j.t.pause(null);App.drain();check(!j.p.playing&&j.p.stops==0,"pause not held");
            try{j.t.play(null,"1");}catch(Exception e){throw new AssertionError(e);}
            App.drain();check(j.p.playing&&j.p.starts==1,"ordinary resume changed");});
        test("current remote Stop still stops current playback",()->{
            var j=new Journey();j.playFirst();j.t.stop(null);App.drain();check(j.p.stops==1&&!j.p.playing,"normal Stop changed");});
        test("replacement between actual player start and prepared callback retires this unprepared cast",()->{
            var j=new Journey();j.choose(a);App.drain();j.ui.beforePrepare=()->j.choose(b);j.deliver();
            App.drain();check(j.p.stops==1&&!j.p.playing,"unprepared A escaped retirement");
            j.deliver();check(j.p.playing&&j.p.key.equals(b)&&j.p.starts==2,"replacement did not start");});
        test("recreated activity replaces the retirement action for the same claimed cast",()->{
            var j=new Journey();j.playFirst();
            var old=j.ui;var again=new CastActivity(j.r,j.service);old.owner=false;
            again.mAction=old.mAction;again.mAppliedTransportRequest=old.mAppliedTransportRequest;
            again.restorePlayback();
            j.choose(b);App.drain();check(j.p.stops==1&&!j.p.playing&&again.hidden==1&&old.hidden==0,"wrong activity retired");});
        test("already-dispatched stale B cannot retire or prepare replacement C",()->{
            var j=new Journey();j.playFirst();j.choose(b);App.drain();var stale=j.take();
            j.choose(c);j.ui.select(stale,true);App.drain();check(j.p.starts==1,"stale B started");check(j.p.stops==1,"A was not retired");
            j.deliver();check(j.p.starts==2&&j.p.key.equals(c)&&j.p.playing,"C broken");});
        test("Stop after claim and before actual start does not start, explicit Play can retry",()->{
            var j=new Journey();j.choose(a);App.drain();var action=j.take();check(j.r.claimCastStart(j.ui.mDlnaOwner,action.request,a),"claim");
            j.ui.mAction=action;j.ui.mAppliedTransportRequest=action.request;
            j.t.stop(null);j.ui.startMedia();App.drain();
            check(j.p.starts==0&&j.p.settingWrites==0,"Stop allowed a claimed-but-unstarted cast");
            try{j.t.play(null,"1");}catch(Exception e){throw new AssertionError(e);}
            App.drain();j.deliver();check(j.p.starts==1&&j.p.playing,"explicit Play stranded");});
        test("Pause after claim holds selected URI, later explicit Play starts once",()->{
            var j=new Journey();j.choose(a);App.drain();var action=j.take();check(j.r.claimCastStart(j.ui.mDlnaOwner,action.request,a),"claim");
            j.ui.mAction=action;j.ui.mAppliedTransportRequest=action.request;
            j.t.pause(null);j.ui.startMedia();App.drain();
            check(j.p.starts==0&&j.t.currentState==TransportState.PAUSED_PLAYBACK,"claimed-but-unstarted Pause began media");
            try{j.t.play(null,"1");}catch(Exception e){throw new AssertionError(e);}
            App.drain();j.deliver();check(j.p.starts==1&&j.p.playing,"held selection not resumed");});
        test("ordinary direct local cast with no remote request still starts",()->{
            var j=new Journey();j.ui.mAction=new CastAction(a,"local",Map.of(),null);j.ui.startMedia();
            check(j.p.playing&&j.p.starts==1&&j.p.key.equals(a),"direct cast changed");});
        test("same selected cast restore stays same playback position",()->{
            var j=new Journey();j.playFirst();j.ui.restorePlayback();App.drain();check(j.p.starts==1&&j.p.stops==0&&j.ui.restored==1&&j.p.playing,"restore restarted");});
        test("latest valid delivery survives older Android intent before renderer bind",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();
            j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(newest);j.ui.receive(older);check(j.p.starts==0,"remote started without renderer");
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==1&&j.p.key.equals(b)&&j.p.playing&&j.t.ownsPlayer(),"current B lost to older A");});
        test("ordered pending Android deliveries still start only selected B",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(older);j.ui.receive(newest);j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==1&&j.p.key.equals(b)&&j.p.playing,"ordered B lost");});
        test("remote pending delivery survives ordinary Activity recreation before binder",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(newest);j.ui.receive(older);j.ui.dead=true;
            var again=new CastActivity(j.r,j.service,j.ui.mCastState);again.castPending=true;again.applyPendingCast();
            check(j.p.starts==1&&j.p.key.equals(b)&&j.p.playing,"retained state lost current B");});
        test("pending Android deliveries are not authorization after ordinary Stop",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(newest);j.ui.receive(older);j.t.stop(null);App.drain();j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==0&&j.p.settingWrites==0,"Stop allowed old delivery");});
        test("duplicate current delivery before binder claims one start only",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var action=j.take();j.ui.receive(action);j.ui.receive(action);
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();j.ui.applyPendingCast();check(j.p.starts==1&&j.p.playing,"duplicate start");});
        test("unverified remote delivery cannot retire normal direct control while renderer is missing",()->{
            var j=new Journey();j.ui.mRenderer=null;var local=new CastAction(a,"local",Map.of(),null);j.ui.receive(local);check(j.p.starts==1&&j.p.playing,"local start");
            int before=j.ui.controlCancels;j.choose(b);App.drain();var queued=j.take();j.ui.receive(queued);
            check(j.ui.controlCancels==before&&j.ui.currentIntent.getParcelableExtra(CastAction.KEY_EXTRA)==local,"unverified delivery took UI control");
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==2&&j.p.key.equals(b)&&j.p.playing,"valid deferred B did not start");});
        test("new ordinary direct cast retires unverified earlier delivery",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(b);App.drain();var pending=j.take();j.ui.receive(pending);
            var local=new CastAction(a,"local",Map.of(),null);j.ui.receive(local);check(j.p.starts==1&&j.p.key.equals(a),"direct did not start");
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==1&&j.p.key.equals(a),"superseded pending request started");});
        test("delayed stale delivery after renderer is available is refused",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(newest);j.ui.mRenderer=j.r;j.ui.receive(older);j.ui.applyPendingCast();
            check(j.p.starts==1&&j.p.key.equals(b)&&j.p.playing,"stale bound delivery replaced current B");});
        test("same URI replay retains exact new transport token before bind",()->{
            var j=new Journey();j.ui.mRenderer=null;j.choose(a);App.drain();var older=j.take();j.choose(a);App.drain();var newRequest=j.take();
            check(!older.request.equals(newRequest.request),"test did not allocate new request");j.ui.receive(newRequest);j.ui.receive(older);
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==1&&j.t.ownsCastRequest(newRequest.request,a),"same URI selected stale token");});
        test("renderer can reconnect first without starting until playback binding is ready",()->{
            var j=new Journey();j.ui.mRenderer=null;j.ui.playbackReady=false;j.choose(a);App.drain();var older=j.take();j.choose(b);App.drain();var newest=j.take();
            j.ui.receive(newest);j.ui.receive(older);j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==0,"started before player binding");
            j.choose(c);App.drain();j.ui.receive(j.take());j.ui.playbackReady=true;j.ui.applyPendingCast();check(j.p.starts==1&&j.p.key.equals(c)&&j.p.playing,"new bound request did not win");});
        test("cancelled deferred remote selection cannot reapply ordinary direct media",()->{
            var j=new Journey();j.ui.mRenderer=null;j.ui.receive(new CastAction(a,"local",Map.of(),null));j.choose(b);App.drain();j.ui.receive(j.take());
            j.t.stop(null);App.drain();j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(j.p.starts==1&&j.p.key.equals(a)&&j.p.playing,"direct media was changed by retired remote delivery");});
        test("normal rapid deliveries retain a bounded set and start the current one",()->{
            var j=new Journey();j.ui.mRenderer=null;String target="";
            for(int i=0;i<20;i++){target="http://127.0.0.1/media-"+i+".mp4";j.choose(target);App.drain();j.ui.receive(j.take());}
            int size=-1;try{var field=j.ui.mCastState.getClass().getDeclaredField("deferred");field.setAccessible(true);size=((Map<?,?>)field.get(j.ui.mCastState)).size();}catch(ReflectiveOperationException absent){}
            j.ui.mRenderer=j.r;j.ui.applyPendingCast();check(size==16&&j.p.starts==1&&j.p.key.equals(target)&&j.p.playing,"new bounded pending set not witnessed");});
        System.out.println("TV_CAST_REPLACEMENT_INTERRUPTION "+pass+"/"+total);
        if(pass!=total)System.exit(1);
    }
}
'''
with tempfile.TemporaryDirectory(prefix="tv-cast-replacement-") as td:
    file = Path(td) / "CastReplacementTest.java"
    file.write_text(src,encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-encoding","UTF-8", "-d",td,str(file)],check=True)
    subprocess.run(["java","-cp",td,"CastReplacementTest"],check=True)
