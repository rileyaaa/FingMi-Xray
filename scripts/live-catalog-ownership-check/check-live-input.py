# SPDX-License-Identifier: GPL-3.0-only
"""Leanback Live and VOD key-up -> delayed callbacks -> service, page or channel change.
Input code, timer values and Activity transitions are production source. The
Handler, views, player, service and controller are deterministic host doubles.
"""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
tv = src / "leanback/java/com/fongmi/android/tv/ui"
base = src / "main/java/com/fongmi/android/tv"
live = tv / "activity/LiveActivity.java"
channels = tv / "adapter/ChannelAdapter.java"
navigation = base / "playback/live/LivePlaybackController.java"
pipe = src / "leanback/java/com/fingmi593/tv/TvPlaybackPipe.java"
playback = base / "ui/activity/PlaybackActivity.java"
browser = base / "ui/custom/BrowserWebView.java"
video = tv / "activity/VideoActivity.java"


def methods(path, *names):
    java = path.read_text(encoding="utf-8")
    chunks = []
    for name in names:
        hits = re.findall(r"(?ms)^    (?:public |protected |private )?(?:static |final )?[\w<>]+ "
                          + name + r"\([^\n]*\) \{.*?^    \}", java)
        if not hits:
            raise ValueError((path.name, name))
        chunks.extend(hits)
    return "\n".join(chunks)


def nested(path):
    java = path.read_text(encoding="utf-8")
    return "static " + java[java.index("public "):]


def projection():
    action = base / "playback/PlaybackAction.java"
    speed_step = next(line for line in action.read_text(encoding="utf-8").splitlines()
                      if " float SPEED_ADJUSTMENT =" in line)
    keys = nested(base / 'utils/KeyUtil.java')
    codes = sorted(set(re.findall(r"KeyEvent\.(KEYCODE_\w+)", keys)) -
                   {"KEYCODE_0", "KEYCODE_9", "KEYCODE_NUMPAD_0", "KEYCODE_NUMPAD_9"})
    events = "\n".join(f"static final int {name}={i};" for i, name in enumerate(codes, 50))
    optional = [name for name in ("onServiceDisconnected", "cancelLiveInput", "canSeekSource")
                if re.search(r"\b(?:void|boolean) " + name + r"\(",live.read_text(encoding="utf-8"))]
    web_seek = ["seekWebPlaybackBy"] if " seekWebPlaybackBy(" in playback.read_text(encoding="utf-8") else []
    video_seek = ["onMediaSeek"] if "boolean onMediaSeek(" in video.read_text(encoding="utf-8") else []
    browser_seek = ["seekVideoBy"] if "void seekVideoBy(" in browser.read_text(encoding="utf-8") else []
    if "void rememberPausedSeek(" in browser.read_text(encoding="utf-8"):
        browser_seek.extend(("rememberPausedSeek","isCurrentPageLoad","isCurrentLoad","seekVideo","resumeVideo"))
    mock_web_controls = "" if "seekVideo" in browser_seek else """
        void seekVideo(long position){if(!playbackActive)throw new AssertionError(); webSeek=position;}
        void resumeVideo(){if(!playbackActive)throw new AssertionError(); webPlays++;}
    """
    pipe_methods = ["toggle", "prefers"]
    if "void clearManualSelection(" in pipe.read_text(encoding="utf-8"):
        pipe_methods.append("clearManualSelection")
    return """
import java.util.*;
import java.util.concurrent.TimeUnit;
class LiveTimer {
    static class KeyEvent {
        static final int KEYCODE_UNKNOWN=0, KEYCODE_0=7, KEYCODE_9=16, KEYCODE_MEDIA_TOP_MENU=300, KEYCODE_TV_CONTENTS_MENU=301,
            KEYCODE_NUMPAD_0=144,KEYCODE_NUMPAD_9=153,ACTION_DOWN=0,ACTION_UP=1;
        int code,action;
        KeyEvent(int c,int a){code=c;action=a;}
        int getAction(){return action;} int getKeyCode(){return code;}
        int device=2; int getRepeatCount(){return held?1:0;} int getDeviceId(){return device;}
        long time=42;
        boolean held;
        long getDownTime(){return time;} boolean isLongPress(){return held;}
        boolean canceled;
        boolean isCanceled(){return canceled;}
""" + events + "\n}" + nested(base/"Constant.java") + keys + """
    static class Context {}
    static class MotionEvent {}
    static class BaseInput<T> {
        interface Listener {}
        final T listener;
        long seekTime;
        BaseInput(Context c,T l){listener=l;}
        boolean speedPressActive;
        public boolean onTouchEvent(MotionEvent e){return false;}
""" + methods(base/"ui/custom/BaseInput.java","offsetSeekTime","consumeSeekTime","resetSeekTime",
       "beginSpeedPress","finishSpeedPress","isSpeedPressActive","onSpeedPressBegin","onSpeedPressFinish") + """
    }
    static class App {
        static final App app = new App(); static App get(){return app;}
        final Handler handler=new Handler();
        static class Handler {
            void post(Runnable r){postDelayed(r,0);}
            void postDelayed(Runnable r,long delay){queue.put(r,delay);}
            void removeCallbacks(Runnable r){queue.remove(r);}
        }
        static final Map<Runnable,Long> queue=new LinkedHashMap<>();
        static void advance(long ms){
            for (Runnable r: new ArrayList<>(queue.keySet())) {
                if (queue.get(r)<=ms) {queue.remove(r);r.run();}
            }
        }
""" + methods(base/"App.java","post","removeCallbacks") + """
    }
""" + nested(tv/"custom/SeekInput.java") + nested(tv/"custom/LiveInput.java") + nested(tv/"custom/VodInput.java") + """
    static class ComponentName {}
    static class View {
        static final int VISIBLE=0,INVISIBLE=4,GONE=8;
        final View player=this, decoder=this, speed=this, scale=this, text=this, audio=this, video=this;
        final View reset=this,replay=this,repeat=this,danmaku=this,edition=this,chapter=this,opening=this,ending=this;
        View top=this,recycler=this,panel=this;
        View getRoot(){return panel;}
        void requestFocus(){}
        void setPlayer(PlaybackService ignored){}
        final View widget=this,message=this,digital=this,control=this,action=this,line=this,title=this,subtitle=this,channel=this;
        boolean selected;
        void setSelected(boolean value){selected=value;}
        void setSelectedPosition(int p){}
        void clear(){}
        int visibility=GONE;
        void setText(String n) {}
        void setVisibility(int v){visibility=v;}
    }
    static class DanmakuSetting {static boolean isLoad(){return true;}}
    static class ViewGroup {void removeView(Playback ignored){}}
    static class PlaybackService {
        int nativeControls, next, nativeBack, nativeForward;
        void dispatchNext(){next++;}
        void seekBack(){nativeBack++;}
        void seekForward(){nativeForward++;}
        String documentId="A";
        String getDocumentId(){return hasSpec ? documentId : null;}
        boolean bound=true,seekable=true;
        boolean ownsBinding(Object callback){return bound;}
        boolean canSeek(){return seekable;}
        boolean isCommandAvailable(int command){return seekable;}
        boolean hasSpec=true,repeating;
        long replayed=-1;
        int subs,comments;
        boolean hasPlaySpec(){return hasSpec;}
        boolean isEmpty(){return !hasSpec;}
        String getKey(){return hasSpec?"live":null;}
        void setRepeatOne(boolean value){repeating=value;}
        boolean isRepeatOne(){return repeating;}
        boolean canSetOpening(long position,long duration){return true;}
        boolean canSetEnding(long position,long duration){return true;}
        void replay(long position){replayed=position;}
        void setSub(Sub sub){subs++;}
        void setDanmaku(Danmaku dan){comments++;}
        PlaybackService player(){return this;}
        long getPosition(){return 60000;} long getDuration(){return 90000;}
        void seekTo(long position){lastSeek=position;}
        int resets,clears,stops,prepared,pauses,plays;
        float speed=1.0f;
        float getSpeed(){return speed;}
        float speedBeforePress=Float.NaN;
        boolean applySpeed(float value){speed=value;return true;}
""" + methods(base/"player/PlayerManager.java","startSpeedPress","endSpeedPress","clearSpeedPressState") + """
        float setSpeed(float value){return speed=value;}
        float toggleSpeed(){return speed=2.0f;}
        boolean playing;
        boolean isPlaying(){return playing;}
        void pause(){pauses++;}
        void play(){plays++;} void reset(){resets++;} void clear(){clears++;} void stop(){stops++;}
        void prepareForReplacement(){prepared++;}
        long lastSeek;
    }
    record Intent(String end,Object pos) {
        Intent getExtras(){return this;}
        String getString(String key,String fallback){return "end_by".equals(key)?end:fallback;}
        int getInt(String key,int fallback){return "position".equals(key)&&pos instanceof Integer ms?ms:fallback;}
        Object get(String key){return "position".equals(key)?pos:null;}
    }
    static class PlaybackIntent {
""" + methods(base/"playback/PlaybackIntent.java","onExternalResult").replace("LongConsumer","java.util.function.LongConsumer") + """
    }
    static class Playback {
        static final int RESULT_OK=-1;
        int launches;
        public void onChoose(){launchExternalPlayer();}
        protected boolean launchExternalPlayer(){if(!hasPlaybackSource())return false;launches++;return true;}
        protected void onActivityResult(int code,int result,Intent data){}
        PlaybackService mService=new PlaybackService();
        PlaybackService mController=mService;
        String mPlaybackKey="live";
        boolean playbackReplaced;
        boolean playbackActive, webPlaying, resumeWebPlaybackOnResume;
        boolean released, playbackPaused, awaitingPlaybackStart, failureReported;
        static class BrowserScripts {
            static final String SEEK_BY="relative:%s",SEEK="absolute:%s",PLAY="play";
        }
        final class PlaybackState {
            boolean isSeekable(){return webDuration>0;}
            long durationMs(){return webDuration;}
            PlaybackState withPosition(long position){webPosition=position;return this;}
        }
        PlaybackState playbackState=new PlaybackState();
        String previousPlaybackUrl, requestedPlaybackUrl, lastUrl;
        static final String BLANK="about:blank";
        static class Player {static final int STATE_IDLE=1,COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM=2;}
        int loadGeneration,pageGeneration,relativeSeekGeneration,webPlaybackState;
        void hideCustomView(){} void setVisibility(int visibility){}
        void reportChallenge(boolean on){} void resetPlaybackState(){webPlaying=false;}
        void stopLoading(){} void loadUrl(String url){lastUrl=url;}
        View getSeekView(){return new View();}
        void onWebPlaybackChanged(boolean active){}
        int webPauses, webPlays;
""" + methods(browser,"isPlaybackActive","stopPlayback","clearPlaybackRequest",*browser_seek) + """
        boolean isVideoPlaying(){return webPlaying;}
        void pauseVideo(){webPauses++;}
        Object getNavigationCallback(){return this;}
        boolean dispatchKeyEvent(KeyEvent e){return false;}
        void onPause(){} void onStop(){} void onDestroy(){} void onPlaybackBindingReplaced(){}
        boolean initialized=true;
        boolean scrubbing;
        java.util.function.LongConsumer scrubCommit;
""" + methods(playback,"clearScrub","setScrubbing","onScrubbingChanged") + """
        Object pendingResume;
        Playback playbackPlayerState=this;
        void clearDanmakuSource(){} void releaseController(){mController=null;} void setValue(Object value){}
        void hideWebChallenge(Playback page){} void release(){released=true;} Object getParent(){return null;}
        Playback webView=this;
        long webPosition=42000,webDuration=92000,webSeek=-1,domPosition=42000;
        boolean deferSeekReadback;
        final List<Runnable> seekReplies=new ArrayList<>();
        void cancelPlaybackTasks(){}
        void requestTargetScan(){}
        void evaluateJavascript(String script,java.util.function.Consumer<String> callback){
            if(script.equals("play")){webPlays++;return;}
            int separator=script.indexOf(':');
            long operand=Math.round(Double.parseDouble(script.substring(separator+1))*1000);
            String value="null";
            if(domPosition>=0&&webDuration>0){
                long target=script.startsWith("relative:")?domPosition+operand:operand;
                domPosition=Math.max(0,Math.min(webDuration,target));
                webSeek=domPosition;
                value=Double.toString(domPosition/1000.0);
            }
            if(callback==null)return;
            String result=value;
            if(deferSeekReadback)seekReplies.add(()->callback.accept(result));else callback.accept(result);
        }
        long getVideoPosition(){return webPosition;}
        long getVideoDuration(){return webDuration;}
""" + mock_web_controls + methods(live,"getPlaybackKey") + methods(playback,"controller","service","player","isOwner",
        "isBindingOwner","isPlaybackCurrent","isNativePlaybackCurrent","hasPlaybackSource","isWebPlaybackPlaying",
        "getActivePlaybackPosition","getActivePlaybackDuration","canTrackActivePlaybackProgress",
        "isWebPlaybackActive","pauseWebPlayback","resumeWebPlayback","replayWebPlayback","stopWebPlayback","syncSeekPlayer","seekTo",
        "releaseWebView","onServiceDisconnected",*web_seek).replace("BrowserWebView current", "Playback current").replace("PlayerManager ","PlaybackService ").replace("MediaController ","PlaybackService ") + """
    }
    static class SpeedSetting {static float getLongPress(){return 2f;}}
    static class TvNetworkRecovery {
        static void ordinaryBack(Playback a){} static void paused(Playback a){}
        static void ownerReady(Playback a){throw new AssertionError("no pending catalogue");}
    }
    static class PlaybackAction {
        static void setSpeedHint(View v,float speed){v.visibility=View.VISIBLE;}
        static void hideSpeedHint(View v){v.visibility=View.GONE;}
        static void showSpeedHint(View v,float f){}
        static void setWebPlaybackMode(boolean active,View... views){}
        static void setPlaybackMode(PlaybackService s,View v){expect(s.bound);s.nativeControls++;}
        static void setTracks(PlaybackService s,View... views){expect(s.bound);s.nativeControls++;}
        static void setMediaOptions(PlaybackService s,View... views){expect(s.bound);s.nativeControls++;}
""" + speed_step + "\n" + methods(action,"adjustSpeed","toggleSpeed","startSpeedPress","endSpeedPress").replace(
        "PlayerManager ", "PlaybackService ").replace("TextView ","View ") + """
    }
    static class LiveSpeed extends Playback {
        final View mBinding=new View();
""" + methods(live,"onSpeedAdd","onSpeedSub","onSpeedLong") + """
    }
    static class VideoSpeed extends Playback {
        final View mBinding=new View();
""" + methods(live.with_name("VideoActivity.java"),"onSpeedAdd","onSpeedSub","onSpeedLong") + """
    }

    static class RefreshEvent {
        enum Type {DETAIL,PLAYER,KEEP,SUBTITLE,DANMAKU}
        final Type type;
        RefreshEvent(Type type){this.type=type;}
        Type getType(){return type;}
        String getPath(){return "local";}
    }
    static class Sub {static Sub from(String name){return new Sub();}}
    static class Danmaku {static Danmaku from(String name){return new Danmaku();}}
    static class VideoButtons extends Playback {
        final View mBinding=new View();
        long opening=-1,ending=-1;
        int reloads,details,keeps;
        boolean finishing,destroyed;
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
        private String externalDocumentId;
""" + methods(live.with_name("VideoActivity.java"),"onChoose","ownsExternalResult","onActivityResult") + """
        void switchOwner(String step){
            switch(step){
                case "finishing" -> finishing=true;
                case "destroyed" -> destroyed=true;
                case "disconnect" -> onServiceDisconnected(new ComponentName());
                case "pendingController" -> mController=null;
                case "replaced" -> playbackReplaced=true;
                case "otherBinding" -> mService.bound=false;
                case "otherTitle" -> mPlaybackKey="next-title";
                case "newEpisode" -> mService.documentId="B";
                case "cleared" -> mService.hasSpec=false;
                case "web" -> playbackActive=true;
                case "unseekable" -> mService.seekable=false;
            }
        }
        boolean redirected;
        boolean isRedirect(){return redirected;}
        void checkKeepImg(){keeps++;}
        void setOpening(long position){opening=position;}
        void setEnding(long position){ending=position;}
        String getHistoryKey(){return mPlaybackKey;}
        final Control mVod=new Control();
        class Control {
            final VideoButtons host=VideoButtons.this;
            static class State {State getHistory(){return this;}void setPosition(long value){}}
            State state=new State();
            void requestDetail(){details++;}
            void refresh(){reloads++;}
            boolean isResolvedPlayback(){return false;}
            boolean isPlaybackResolutionFailed(){return false;}
            void reloadPlayback(){throw new AssertionError();}
            long startPositionMs(){return 1300;}
""" + methods(base/"playback/vod/VodPlaybackController.java","replay") + """
        }
""" + methods(live.with_name("VideoActivity.java"),"getPlaybackKey","onOpening","onEnding","onRepeat",
              "onRepeatModeChanged","onReplay","isPlayerEmpty","replay","onRefreshEvent") + """
    }
    static class VideoWeb extends Playback implements VodInput.Listener {
        final View mBinding=new View();
        final Pipe fingmiPipe=new Pipe();
        final VodInput mInput=VodInput.create(new Context(),this);
        int panels,centers;
        boolean gone;
        public void onKeyUp(){panels++;} public void onKeyDown(){panels++;} public void onKeyCenter(){centers++;}
        boolean isFinishing(){return gone;}
        boolean isDestroyed(){return gone;}
        void showProgress(){}
        void press(int code,int action,boolean held,long time){
            KeyEvent key=new KeyEvent(code,action);key.held=held;key.time=time;
            expect(mInput.onKeyEvent(key));
        }
        static class VodPlayRequest {}
        final VideoWeb mVod=this;
        void onPreloadTransition(VodPlayRequest request,long was,long duration){transitions++;}
        int transitions;
        void updateDiscMenuVisibility(){} void setR1Callback(){}
        View mFocus2;
        boolean isFullscreen(){return true;}
        boolean isVisible(View v){return v.visibility==View.VISIBLE;}
        boolean isGone(View v){return v.visibility==View.GONE;}
        boolean dispatchDiscMenuKey(KeyEvent e){return e.getKeyCode()==KeyEvent.KEYCODE_MEDIA_TOP_MENU;}
        View getCurrentFocus(){return mBinding;}
        void onToggle(){if(isGone(mBinding.panel))showControl(mBinding);else hideControl();}
        Runnable mR1;
        {mBinding.panel=new View();}
        void remote(int code,int action,int device,long time,boolean repeat,boolean cancel){
            KeyEvent e=new KeyEvent(code,action);
            e.device=device;e.time=time;e.held=repeat;e.canceled=cancel;
            expect(mInput.onKeyEvent(e));
        }
        void hold(long ms){
            press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_DOWN,false,ms);
            press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_DOWN,true,ms);
        }
        void change(String event) {
            switch(event){
                case "lost" -> onServiceDisconnected(new ComponentName());
                case "replaced" -> {onPlaybackBindingReplaced();mService.bound=false;playbackReplaced=true;}
                case "pause" -> onPause();
                case "windowed" -> mInput.setFullscreen(false);
                case "controls" -> showControl(mBinding);
                case "preload" -> {onPreloadTransition((Object)new VodPlayRequest(),25,30);expect(transitions==1);}
                case "next" -> onPlaybackRequested();
                case "web" -> {playbackActive=true;onWebPlaybackChanged(true);}
                default -> throw new AssertionError();
            }
        }
        public void onSeeking(long delta){} void hideCenter(){}
""" + methods(live.with_name("VideoActivity.java"),"onWebPlaybackChanged","setPlaybackMode","setTrackVisible",
              "setMediaOptionVisible","onServiceDisconnected","canSeek","onSeekEnd","onSeekCancel",
              "onSpeedPressStart","onSpeedPressEnd","onPlaybackBindingReplaced","onPause","onPlaybackRequested",
              "showControl","hideControl","onPreloadTransition","dispatchKeyEvent",
              "hasNativeController","onSeekForward","onSeekBack",*video_seek) + """
    }
    static class Live {
        final List<Group> groups=new ArrayList<>(List.of(new Group()));
        List<Group> getGroups(){return groups;}
        boolean isSelected(){return true;}
        boolean isEmpty(){return false;}
        // Live.equals uses only the display name. Both feeds have the same name.
        @Override public boolean equals(Object o){return o instanceof Live;}
        @Override public int hashCode(){return 1;}
    }
    static class Pipe {
        Object overrideOwner;
        Boolean overrideEnabled;
        int stops;
        void stop(){stops++;}
""" + methods(pipe,*pipe_methods) + """
    }
    static class LiveConfig {
        static Live latest;
        void setHome(Live item){latest=item;}
        static LiveConfig get(){return new LiveConfig();}
        String findByChannelNumber(String n, Object list){return n;}
        void setKeep(Channel c){}
    }
    static class LiveSetting {
        static boolean isInvert(){return false;} static boolean isAcross(){return false;}
    }
    static class Channel {
        int id;
        boolean selected;
        Group group;
        Channel(int index){id=index;}
        Group getGroup(){return group;}
        Object manualPlaybackScope(){return this;}
        int index(){return id;}
        boolean isSelected(){return selected;}
        void setSelected(boolean v){selected=v;}
    }
    static class ChannelAdapter {
        final List<Channel> mItems = new ArrayList<>();
        void notifyDataSetChanged(){}
        void notifyItemChanged(int i, boolean changed){}
""" + methods(channels,"addAll","clear","get","getItemCount","setSelected","updateSelection") + """
    }
    static class Group {
        List<Channel> rows=List.of(new Channel(0),new Channel(1));
        int index;
        int getPosition(){return index;}
        void setPosition(int i){index=i;}
        List<Channel> getChannel(){return rows;}
        boolean isEmpty(){return rows.isEmpty();}
        boolean isKeep(){return false;}
        Channel current(){Channel c=rows.get(index);c.group=this;return c;}
    }
    @interface Nullable {}
    static class MediaMetadata {}
""" + nested(navigation.with_name("LivePlaybackState.java")) + """
    record LivePlayRequest(Channel owner) {
        boolean matches(Channel c){return c==owner;} boolean isCatchup(){return false;}
        static LivePlayRequest live(Channel c,long unused){return new LivePlayRequest(c);}
        static LivePlayRequest catchup(Channel c,Object data,long time){throw new AssertionError();}
        Object getCatchupData(){return null;} long getPosition(){return 0;}
    }
    static class C {static long TIME_UNSET=-1;}
    static class Navigation {
        final Activity host;
        final LivePlaybackState state=new LivePlaybackState();
        Navigation(Activity host){this.host=host;state.setChannel(host.mChannel);}
        void moveGroup(int delta){throw new AssertionError();}
        final Navigation dataSource=this;
        int requests;
        void getUrl(LivePlayRequest request){requests++;}
        boolean ownsPendingUrl(LivePlayRequest request){return true;}
        boolean requestCatchup(Object data,long position){throw new AssertionError();}
        void cancelUrl(){}
""" + methods(navigation,"moveChannel","prevChannel","nextChannel","selectChannel","wrap","requestLive","requestPlayback",
             "reset","refresh","onPlaybackServiceReady","restorePlaybackIfNeeded","syncPlaybackMetadata") + """
    }
    static class Source {static Source get(){return new Source();} void exit(){}}
    static class PlayerSetting {static boolean isBackgroundOff(){return true;}}
    static class Activity extends Playback implements LiveInput.Listener {
        final LiveInput mInput=LiveInput.create(new Context(),this);
        final Pipe fingmiPipe=new Pipe();
        final Activity mClock=this,mGroupAdapter=this,mViewModel=this;
        Live mRouteCatalog,mParsedGuide;
        java.util.function.BooleanSupplier pendingLiveCatalog;
        final Object station=List.of("group","station");
        boolean automatic,selected;
        Live getHome(){return LiveConfig.latest;}
        void parseXml(Live feed){}
        void setGroup(Live feed){selected=fingmiPipe.prefers(station,automatic);}
        void setWidth(Live feed){}
        final View mBinding=new View();
        Runnable mR0=this::setSelected,mR1,mR2,mR3,mR4;
        Group mGroup=new Group();
        Channel mChannel=mGroup.current();
        final Navigation mLive=new Navigation(this);
        final ChannelAdapter mChannelAdapter=new ChannelAdapter();
        Group setWidth(Group g){return g;}
        final View mEpgDataAdapter=new View(),mHides=new View();
        int loaded;
        boolean finishing,destroyed;
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
        boolean activeWhenLoading;
        void getLive(){activeWhenLoading=isWebPlaybackActive();loaded++;}
        void hideControl(){}
        void restorePlaybackKey(String key){expect(key==null);}
        void renderPlaybackMetadata(MediaMetadata data){throw new AssertionError();}
        boolean hasPlaybackSession(){return false;}
        long getPlayerPosition(){return 0;}
        void onCatchupRequested(){} void showProgress(){}
        void showInfo(){} void setArtwork(){} void clearArtwork(){} void clear(){}
        void stop(){} void retireLiveSource(){} void hideCenter(){} void parkBackgroundPipe(){}
        List<?> unmodifiableList(){return List.of();}
        String number="";
        void setPosition(String n){number=n;}
        int line;
        void prevLine(){line--;} void nextLine(boolean force){line++;}
        {mBinding.panel=new View();mBinding.recycler=new View();mBinding.top=new View();}
        boolean isVisible(View view){return view.visibility==View.VISIBLE;}
        boolean isGone(View view){return view.visibility==View.GONE;}
        void hideEpg(){} void hideInfo(){} void setUITimer(){} void setR1Callback(){}
        int getItemCount(){return 2;}
        View getFocus2(){return mBinding;}
        void setPosition(){}
        public void onSeeking(long dt){}
        void raw(int key,int action,int device,long when,boolean canceled){
            KeyEvent e=new KeyEvent(key,action);
            e.time=when;e.device=device;e.canceled=canceled;
            mInput.onKeyEvent(e);
        }
""" + methods(live,"onPause","canHandleKeyEvent","onKeyCenter","onMenu","showControl","showUI") + """
""" + methods(live,"onAction","checkPlay","onPlay","onPaused",
              "onKeyUp","onKeyDown","prevChannel","nextChannel","renderChannelSelection","resetAdapter","preparePlaybackForRefresh",
              "renderGroupChannels","setChannelPosition","setSelected","isPlayingChannelRow","onLiveParsed","initialCatalogDelivered","setLive","isPlaybackServiceReady","onReclaim",
              "onWebPlaybackChanged","setPlaybackMode","setTrackVisible") + """
""" + methods(live,"onKeyLeft","onKeyRight","canSeek","onSeekEnd","onSeekCancel","onShow",
             "onFind","onPlaybackBindingReplaced","onStop","onDestroy",*optional) + """
        void key(int code){
            mInput.onKeyEvent(new KeyEvent(code,0));
            mInput.onKeyEvent(new KeyEvent(code,1));
        }
        void transition(String event){
            switch(event) {
                case "lost" -> onServiceDisconnected(new ComponentName());
                case "pause" -> onPause();
                case "rebound" -> { onServiceDisconnected(new ComponentName()); mService=mController=new PlaybackService(); }
                case "replaced" -> {onPlaybackBindingReplaced(); playbackReplaced=true;mService.bound=false;}
                case "restored" -> {onPlaybackBindingReplaced(); playbackReplaced=false;}
                case "stop" -> onStop();
                case "destroy" -> onDestroy();
                case "normal" -> {}
                default -> throw new AssertionError(event);
            }
        }
    }
    static int count,pass;
    static void check(String name,Runnable test){
        count++;
        App.queue.clear();
        try{test.run();pass++;}catch(AssertionError|NullPointerException e){
            System.out.println("FAIL "+name+" "+e.getClass().getSimpleName());
        }
    }
    static void expect(boolean b){if(!b)throw new AssertionError();}
    public static void main(String[] args){
        for(int code:List.of(KeyEvent.KEYCODE_0+3,KeyEvent.KEYCODE_NUMPAD_0+3,KeyEvent.KEYCODE_DPAD_CENTER)){
            boolean enter=code==KeyEvent.KEYCODE_DPAD_CENTER;
            for(String step:List.of("normal","pause","rebound","restored","stop","canceled","differentDevice","wrongDownTime")){
                check("Live key release "+step+" "+code,()->{
                    Activity a=new Activity();
                    a.raw(code,0,2,32,false);
                    if(step.equals("differentDevice")||step.equals("wrongDownTime")){
                        a.raw(code,1,step.equals("differentDevice")?3:2,step.equals("wrongDownTime")?31:32,false);
                        expect(a.mBinding.recycler.visibility==View.GONE&&a.mBinding.visibility==View.GONE);
                    } else if(!step.equals("canceled"))a.transition(step);
                    a.raw(code,1,2,32,step.equals("canceled"));
                    App.advance(2000);
                    boolean valid=step.equals("normal")||step.equals("differentDevice")||step.equals("wrongDownTime");
                    expect(a.number.equals(!enter&&valid?"3":""));
                    expect(a.mBinding.recycler.visibility==(enter&&valid?View.VISIBLE:View.GONE));
                    if(!valid){
                        a.raw(code,0,2,71,false);
                        a.raw(code,1,2,32,false);
                        a.raw(code,1,2,71,false);
                        App.advance(2000);
                        expect(enter?a.mBinding.recycler.visibility==View.VISIBLE:a.number.equals("3"));
                    }
                });
            }
        }
        for(String step:List.of("pause","panel","drawer","normal")){
            check("Live digit deadline "+step,()->{
                Activity a=new Activity();a.key(KeyEvent.KEYCODE_0+1);App.advance(1999);
                switch(step){
                    case "pause" -> a.onPause();
                    case "drawer" -> a.key(KeyEvent.KEYCODE_DPAD_CENTER);
                    case "panel" -> a.key(KeyEvent.KEYCODE_MENU);
                }
                App.advance(2000);
                expect(a.number.equals(step.equals("normal")?"1":"")&&a.mBinding.visibility==View.GONE);
            });
        }
        check("Live held center opens controls only",()->{
            Activity a=new Activity();int key=KeyEvent.KEYCODE_DPAD_CENTER;
            a.raw(key,0,2,51,false);
            KeyEvent press=new KeyEvent(key,0);press.held=true;press.time=51;
            a.mInput.onKeyEvent(press);expect(a.mBinding.panel.visibility==View.VISIBLE);
            a.mBinding.panel.visibility=View.GONE;
            a.raw(key,1,2,51,false);expect(a.mBinding.recycler.visibility==View.GONE);
        });
        check("Live overlapping digits",()->{
            Activity a=new Activity();int d=KeyEvent.KEYCODE_0;
            a.raw(d+4,0,2,12,false);a.raw(d+8,0,2,13,false);
            a.raw(d+4,1,2,12,false);a.raw(d+8,1,2,13,false);
            App.advance(2000);expect(a.number.equals("48"));
        });
        for(String mode:List.of("panel","disc","replaced","normal"))check("VOD dispatch "+mode,()->{
            VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);a.mService.playing=true;
            a.mService.bound=!mode.equals("replaced");
            int up=KeyEvent.KEYCODE_DPAD_UP;
            a.dispatchKeyEvent(new KeyEvent(up,0));
            KeyEvent held=new KeyEvent(up,0);held.held=true;a.dispatchKeyEvent(held);
            if(mode.equals("replaced")){
                a.mService.bound=true;
            }else{
                expect(a.mService.speed==2f);
                if(mode.equals("panel"))a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MENU,1));
                if(mode.equals("disc"))a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_TOP_MENU,0));
                if(!mode.equals("normal"))expect(a.mService.speed==1f&&!a.mInput.isSpeedPressActive());
            }
            a.dispatchKeyEvent(new KeyEvent(up,1));
            expect(a.mService.speed==1f&&!a.mInput.isSpeedPressActive()&&a.panels==0);
        });
        // The first long-press repeat can arrive *after* an episode or screen changed.
        for(String event:List.of("lost","replaced","pause","windowed","next","web","preload","controls")){
            for(int code:List.of(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.KEYCODE_DPAD_DOWN,KeyEvent.KEYCODE_ENTER)){
                for(boolean repeat:List.of(false,true))check("VOD early "+event+" key="+code+" repeat="+repeat,()->{
                    VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);a.mService.playing=true;
                    a.press(code,KeyEvent.ACTION_DOWN,false,12);
                    a.change(event);
                    if(a.mService==null||!a.mService.bound)a.mService=a.mController=new PlaybackService();
                    a.mService.playing=true;
                    a.playbackReplaced=false;a.playbackActive=false;a.mInput.setFullscreen(true);
                    if(repeat)a.press(code,KeyEvent.ACTION_DOWN,true,12);
                    expect(a.mService.speed==1f&&!a.mInput.isSpeedPressActive());
                    a.press(code,KeyEvent.ACTION_UP,false,12);
                    expect(a.panels==0&&a.centers==0);
                    a.press(code,KeyEvent.ACTION_DOWN,false,43);
                    a.press(code,KeyEvent.ACTION_UP,false,43);
                    expect(a.panels+a.centers==1);
                });
            }
        }
        for(int code:List.of(KeyEvent.KEYCODE_PAGE_UP,KeyEvent.KEYCODE_CHANNEL_DOWN,KeyEvent.KEYCODE_NUMPAD_ENTER)){
            for(String mode:List.of("cancel","otherDevice","duplicate","otherPress","stray"))check("VOD "+mode+" "+code,()->{
                VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);a.mService.playing=true;
                if(!mode.equals("stray"))a.remote(code,0,1,125,false,false);
                if(mode.equals("otherDevice"))a.remote(code,1,2,125,false,false);
                if(mode.equals("otherPress"))a.remote(code,1,1,124,false,false);
                expect(a.panels+a.centers==0);
                a.remote(code,1,1,125,false,mode.equals("cancel"));
                if(mode.equals("duplicate"))a.remote(code,1,1,125,false,false);
                expect(a.panels+a.centers==(mode.equals("cancel")||mode.equals("stray")?0:1));
            });
        }
        for(String mode:List.of("otherDevice","cancel","controls","replacement"))check("VOD running boost "+mode,()->{
            VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);a.mService.playing=true;
            a.hold(87);expect(a.mInput.isSpeedPressActive()&&a.mService.speed==2f);
            int up=KeyEvent.KEYCODE_DPAD_UP;
            switch(mode){
                case "otherDevice" -> {
                    a.remote(up,1,3,87,false,false);
                    expect(a.mService.speed==2f);
                    a.remote(up,1,2,87,false,false);
                }
                case "cancel" -> a.remote(up,1,2,87,false,true);
                case "controls" -> a.change("controls"); // panel now consumes the release
                case "replacement" -> a.remote(up,0,2,119,false,false);
            }
            expect(!a.mInput.isSpeedPressActive()&&a.mService.speed==1f&&a.panels==0);
        });
        for(String event:List.of("lost","replaced","pause","windowed","next","web")){
            check("VOD held speed "+event,()->{
                VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);
                PlaybackService first=a.mService;first.playing=true;first.speed=1.25f;
                a.hold(12);expect(first.speed==2f&&a.mInput.isSpeedPressActive());
                a.change(event);
                expect(!a.mInput.isSpeedPressActive()&&a.mBinding.visibility==View.GONE);
                if(!event.equals("lost")&&!event.equals("web"))expect(first.speed==1.25f);
                a.mService=a.mController=new PlaybackService();a.mService.playing=true;
                a.playbackReplaced=false;a.playbackActive=false;a.mInput.setFullscreen(true);
                a.press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_UP,false,12);
                expect(a.panels==0&&a.mService.speed==1f);
                a.hold(35);expect(a.mService.speed==2f);
                a.press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_UP,false,12);
                expect(a.mService.speed==2f&&a.mInput.isSpeedPressActive());
                a.press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_UP,false,35);
                expect(a.panels==0&&a.mService.speed==1f);
                a.press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_DOWN,false,44);
                a.press(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.ACTION_UP,false,44);
                expect(a.panels==1);
            });
            check("VOD center "+event,()->{
                VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);
                a.press(KeyEvent.KEYCODE_DPAD_CENTER,KeyEvent.ACTION_DOWN,false,12);
                a.change(event);a.mInput.setFullscreen(true);
                a.press(KeyEvent.KEYCODE_DPAD_CENTER,KeyEvent.ACTION_UP,false,12);
                expect(a.centers==0);
                a.press(KeyEvent.KEYCODE_DPAD_CENTER,KeyEvent.ACTION_DOWN,false,35);
                a.press(KeyEvent.KEYCODE_DPAD_CENTER,KeyEvent.ACTION_UP,false,12);
                a.press(KeyEvent.KEYCODE_DPAD_CENTER,KeyEvent.ACTION_UP,false,35);
                expect(a.centers==1);
            });
        }
        for(String event:List.of("lost","replaced","wrongKey","web","paused"))check("VOD refuses speed "+event,()->{
            VideoWeb a=new VideoWeb();a.mInput.setFullscreen(true);
            PlaybackService first=a.mService;first.playing=!event.equals("paused");
            if(event.equals("wrongKey"))a.mPlaybackKey="other";
            else if(!event.equals("paused"))a.change(event);
            a.hold(12);expect(!a.mInput.isSpeedPressActive()&&first.speed==1f);
        });
        for(String event:List.of("normal","pending","lost","replaced","wrongKey","reclaim","web","empty")){
            for(String operation:List.of("opening","ending","repeat","repeatMode","replay","subtitle","danmaku")){
                check("VOD "+operation+" "+event,()->{
                    VideoButtons a=new VideoButtons(); PlaybackService service=a.mService;
                    switch(event){
                        case "lost" -> a.onServiceDisconnected(new ComponentName());
                        case "pending" -> a.mController=null;
                        case "replaced" -> service.bound=false;
                        case "wrongKey" -> a.mPlaybackKey="other";
                        case "reclaim" -> a.playbackReplaced=true;
                        case "web" -> a.playbackActive=true;
                        case "empty" -> service.hasSpec=false;
                    }
                    boolean nativeCurrent=event.equals("normal")||event.equals("pending");
                    switch(operation){
                        case "opening" -> {a.onOpening();expect(a.opening==(nativeCurrent?60000:-1));}
                        case "ending" -> {a.onEnding();expect(a.ending==(nativeCurrent?30000:-1));}
                        case "repeat" -> {a.onRepeat();expect(service.repeating==nativeCurrent&&a.mBinding.selected==nativeCurrent);}
                        case "repeatMode" -> {service.repeating=true;a.onRepeatModeChanged(1);expect(a.mBinding.selected==nativeCurrent);}
                        case "replay" -> {
                            a.onReplay();expect(service.replayed==(nativeCurrent?1300:-1));
                            expect(a.webSeek==(event.equals("web")?1300:-1)&&a.webPlays==(event.equals("web")?1:0));
                            expect(a.reloads==(event.equals("empty")?1:0));
                        }
                        case "subtitle","danmaku" -> {
                            boolean sub=operation.equals("subtitle");
                            a.onRefreshEvent(new RefreshEvent(sub?RefreshEvent.Type.SUBTITLE:RefreshEvent.Type.DANMAKU));
                            expect(service.subs==(nativeCurrent&&sub?1:0)&&service.comments==(nativeCurrent&&!sub?1:0));
                        }
                    }
                });
            }
        }
        for(boolean redirect:List.of(false,true))check("VOD metadata events detached "+redirect,()->{
            VideoButtons a=new VideoButtons();a.redirected=redirect;
            a.onServiceDisconnected(new ComponentName());
            for(RefreshEvent.Type type:List.of(RefreshEvent.Type.DETAIL,RefreshEvent.Type.KEEP))
                a.onRefreshEvent(new RefreshEvent(type));
            expect(a.details==(redirect?0:1)&&a.keeps==(redirect?0:1));
        });
        for(String event:List.of("normal","lost","rebound","replaced","restored","stop","destroy")){
            for(int direction:List.of(-1,1))check(event+" seek "+direction,()->{
                Activity a=new Activity();
                int key=direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT;
                a.key(key);App.advance(249);expect(a.mService.lastSeek==0);
                a.transition(event);App.advance(250);
                expect(a.line==0 && (a.mController==null || a.mController.lastSeek==
                       (event.equals("normal")?60000+10000*direction:0)));
            });
            check(event+" digit",()->{
                Activity a=new Activity();
                a.key(KeyEvent.KEYCODE_0+3);a.key(KeyEvent.KEYCODE_NUMPAD_0+9);
                App.advance(1999);expect(a.number.isEmpty() && a.mBinding.visibility==View.VISIBLE);
                a.transition(event);App.advance(2000);
                expect(a.number.equals(event.equals("normal")?"39":"") && a.mBinding.visibility==View.GONE);
            });
        }
        for (int direction:List.of(-1,1)) {
            int key=direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT;
            check("pending controller "+direction,()->{
                Activity a=new Activity();a.mController=null;a.key(key);App.advance(250);
                expect(a.line==0 && a.mService.lastSeek==0);
            });
            check("live-only line "+direction,()->{
                Activity a=new Activity();a.mService.seekable=false;a.key(key);App.advance(250);
                expect(a.line==direction && a.mService.lastSeek==0);
            });
        }
        for(int direction:List.of(-1,1)) {
            int key=direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT;
            for(String mode:List.of("seek-to-line","web-to-line","line-to-seek-repeat","seek-lost-repeat",
                                   "foreign-repeat","seek-release-cancel","seek-after-release","held-seek","live-line")) {
                check("Live held key preserves action "+mode+" "+direction,()->{
                    Activity a=new Activity();PlaybackService original=a.mService;
                    boolean web=mode.equals("web-to-line");
                    a.playbackActive=web;
                    original.seekable=!mode.equals("line-to-seek-repeat")&&!mode.equals("live-line");
                    a.raw(key,0,2,131,false);
                    if(mode.equals("seek-to-line")) original.seekable=false;
                    if(web){a.webDuration=-1;original.seekable=false;}
                    if(mode.equals("line-to-seek-repeat")){
                        original.seekable=true;
                        KeyEvent repeat=new KeyEvent(key,0);repeat.time=131;repeat.held=true;
                        expect(a.mInput.onKeyEvent(repeat));
                    }
                    if(mode.equals("seek-lost-repeat")){
                        original.seekable=false;
                        KeyEvent repeat=new KeyEvent(key,0);repeat.time=131;repeat.held=true;
                        expect(a.mInput.onKeyEvent(repeat));
                    }
                    if(mode.equals("foreign-repeat")){
                        KeyEvent repeat=new KeyEvent(key,0);repeat.time=131;repeat.device=3;repeat.held=true;
                        expect(a.mInput.onKeyEvent(repeat));
                    }
                    if(mode.equals("held-seek")){
                        KeyEvent repeat=new KeyEvent(key,0);repeat.time=131;repeat.held=true;
                        expect(a.mInput.onKeyEvent(repeat));
                    }
                    a.raw(key,1,2,131,mode.equals("seek-release-cancel"));
                    if(mode.equals("seek-after-release")) original.seekable=false;
                    App.advance(250);
                    long wanted=switch(mode){
                        case "held-seek" -> 60000+direction*20000;
                        case "foreign-repeat" -> 60000+direction*10000;
                        default -> 0;
                    };
                    expect(a.line==(mode.equals("live-line")?direction:0));
                    expect(original.lastSeek==wanted && a.webSeek==-1);
                    expect(original.plays==(wanted==0?0:1));
                });
            }
            check("Live fresh key confirms alternate action "+direction,()->{
                Activity a=new Activity();
                a.raw(key,0,2,41,false);
                a.mService.seekable=false;
                a.raw(key,1,2,41,false);App.advance(250);
                expect(a.line==0 && a.mService.lastSeek==0);
                a.raw(key,0,2,47,false);a.raw(key,1,2,47,false);App.advance(250);
                expect(a.line==direction && a.mService.lastSeek==0);
            });
        }
        for(int direction:List.of(-1,1))for(String mode:List.of("steady","lost","unavailable-to-seek-repeat","canceled")){
            check("VOD held key preserves action "+mode+" "+direction,()->{
                VideoWeb a=new VideoWeb();
                a.mInput.setFullscreen(true);
                int key=direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT;
                a.mService.seekable=!mode.equals("unavailable-to-seek-repeat");
                a.remote(key,0,2,301,false,false);
                if(mode.equals("lost"))a.mService.seekable=false;
                if(mode.equals("unavailable-to-seek-repeat")){
                    a.mService.seekable=true;
                    a.remote(key,0,2,301,true,false);
                }
                a.remote(key,1,2,301,false,mode.equals("canceled"));
                App.advance(250);
                boolean moved=mode.equals("steady");
                expect(a.mService.lastSeek==(moved?60000+10000*direction:0));
                expect(a.mService.plays==(moved?1:0) && a.webSeek==-1);
            });
        }
        for(int direction:List.of(-1,1))for(boolean nativeSeek:List.of(false,true))
            for(String action:List.of("normal","pending","durationMissing","end","lost","stopped","owner","closed","durationLost")){
                check("web seek "+action+" native="+nativeSeek+" direction="+direction,()->{
                    Activity a=new Activity();
                    PlaybackService original=a.mService;
                    original.seekable=nativeSeek;
                    a.playbackActive=true;
                    if(action.equals("pending"))a.mController=null;
                    if(action.equals("durationMissing"))a.webDuration=-1;
                    if(action.equals("end"))a.webPosition=86000;
                    a.key(direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT);
                    App.advance(249);
                    expect(a.webSeek==-1 && original.lastSeek==0);
                    switch(action){
                        case "lost" -> a.transition("lost");
                        case "stopped" -> a.transition("stop");
                        case "owner" -> a.transition("replaced");
                        case "closed" -> a.stopWebPlayback();
                        case "durationLost" -> a.webDuration=-1;
                    }
                    App.advance(250);
                    boolean seek=List.of("normal","pending","end").contains(action);
                    long target=seek?Math.min(a.webDuration,a.webPosition+direction*10000):-1;
                    expect(a.line==(action.equals("durationMissing")?direction:0));
                    expect(original.lastSeek==0 && a.webSeek==target);
                    expect(a.webPlays==(seek && target<a.webDuration?1:0));
                });
            }
        for(int code:List.of(KeyEvent.KEYCODE_DPAD_UP,KeyEvent.KEYCODE_CHANNEL_DOWN,
                              KeyEvent.KEYCODE_PAGE_UP,KeyEvent.KEYCODE_MEDIA_NEXT)) {
            for(boolean append:List.of(false,true))check("numeric -> change "+code+" -> append="+append,()->{
                Activity a=new Activity();a.key(KeyEvent.KEYCODE_0+4);a.key(code);
                expect(a.mChannel.index()==1);
                if(append)a.key(KeyEvent.KEYCODE_NUMPAD_0+6);
                App.advance(2000);
                expect(a.number.equals(append?"6":"") && a.mBinding.visibility==View.GONE);
            });
        }
        check("catalog reset",()->{
            Activity a=new Activity();a.key(KeyEvent.KEYCODE_0+4);a.resetAdapter();
            App.advance(2000);expect(a.number.isEmpty() && a.mBinding.visibility==View.GONE);
        });
        check("same channel renders again",()->{
            Activity a=new Activity();a.key(KeyEvent.KEYCODE_0+4);a.renderChannelSelection(a.mChannel);
            a.key(KeyEvent.KEYCODE_0+6);App.advance(2000);expect(a.number.equals("46"));
        });
        for(boolean play:List.of(false,true))check("catalog highlight play="+play,()->{
            Activity a=new Activity();
            Channel first=a.mChannel;
            a.mChannel=null; // initially binding rows precedes the first selection callback
            a.renderGroupChannels(a.mGroup);a.renderChannelSelection(first);
            App.advance(99);expect(!a.mChannel.isSelected());
            a.resetAdapter();
            a.mGroup=new Group();a.renderGroupChannels(a.mGroup);
            if(play)a.renderChannelSelection(a.mGroup.current());
            App.advance(100);
            expect(a.mGroup.current().isSelected()==play);
        });
        for(String owner:List.of("same","duplicate","none"))for(String event:List.of("normal","lost","replaced","destroy","finish")) {
            for(boolean parseFirst:List.of(false,true))check("reload "+owner+" "+event+" parse first="+parseFirst,()->{
                Activity a=new Activity();
                PlaybackService original=a.mService;
                Live source=new Live();
                // setSelected(Live) compares display names, not which provider owns the current list.
                Live before=LiveConfig.latest=switch(owner){case "same"->source;case "duplicate"->new Live();default->null;};
                a.finishing=event.equals("finish");a.destroyed=event.equals("destroy");
                if(!a.finishing && !a.destroyed)a.transition(event);
                a.setLive(source);
                if(a.finishing || a.destroyed){
                    expect(a.loaded==0 && LiveConfig.latest==before && source.groups.size()==1 && original.stops==0);
                    return;
                }
                expect(a.loaded==1 && LiveConfig.latest==source && source.groups.isEmpty()==(before==source));
                if(before!=null && before!=source)expect(before.groups.size()==1);
                int changes=event.equals("normal")?1:0;
                expect(original.resets==changes && original.clears==changes && original.stops==changes);
                Group loaded=new Group();
                if(parseFirst)a.mLive.selectChannel(loaded.current());
                expect(a.mLive.requests==(parseFirst?changes:0));
                if(!event.equals("normal")){
                    expect(original.prepared==0);
                    if(event.equals("replaced")){
                        original.bound=true;
                        a.onReclaim();
                    }else{
                        a.mService=a.mController=new PlaybackService();
                        a.mLive.onPlaybackServiceReady();
                    }
                }
                if(!parseFirst)a.mLive.selectChannel(loaded.current());
                expect(a.mService.prepared==1 && a.mLive.requests==1);
            });
        }
        for (String event:List.of("normal", "lost", "pending", "replaced", "wrongKey")) {
            for (boolean playing:List.of(false,true)) for (boolean web:List.of(false,true)) {
                for (String op:List.of("button","play","pause")) check("control "+event+" playing="+playing+
                        " web="+web+" op="+op,()->{
                    Activity a=new Activity();
                    PlaybackService original=a.mService;
                    a.playbackActive=web;
                    a.webPlaying=web&&playing;
                    original.playing=web?!playing:playing;
                    if(event.equals("pending"))a.mController=null;
                    else if(event.equals("wrongKey"))a.mPlaybackKey="other";
                    else a.transition(event);
                    switch(op){
                        case "button" -> a.onAction();
                        case "play" -> a.onPlay();
                        case "pause" -> a.onPaused();
                    }
                    boolean owned=!event.equals("lost") && !event.equals("replaced");
                    boolean nativeOK=!web && event.equals("normal");
                    boolean pause=op.equals("button")?playing:op.equals("pause");
                    expect(original.pauses==(nativeOK && pause?1:0));
                    expect(original.plays==(nativeOK && !pause?1:0));
                    expect(a.webPauses==(owned && web && pause?1:0));
                    expect(a.webPlays==(owned && web && !pause?1:0));
                });
            }
        }
        for (String event:List.of("normal", "lost", "pending", "replaced", "wrongKey", "web")) {
            for (boolean vod:List.of(false,true)) for (int op:List.of(-1,0,1))
                check("speed "+event+" vod="+vod+" op="+op,()->{
                    LiveSpeed l=new LiveSpeed();
                    VideoSpeed v=new VideoSpeed();
                    Playback a=vod?v:l;
                    PlaybackService original=a.mService;
                    switch(event){
                        case "lost" -> a.onServiceDisconnected(new ComponentName());
                        case "pending" -> a.mController=null;
                        case "replaced" -> {a.playbackReplaced=true;original.bound=false;}
                        case "wrongKey" -> a.mPlaybackKey="other";
                        case "web" -> a.playbackActive=true;
                    }
                    if(op==0)expect(vod?v.onSpeedLong():l.onSpeedLong());
                    else if(vod){if(op==1)v.onSpeedAdd();else v.onSpeedSub();}
                    else {if(op==1)l.onSpeedAdd();else l.onSpeedSub();}
                    boolean active=event.equals("normal")||event.equals("pending");
                    expect(original.speed==(active?(op==0?2f:1f+op*0.25f):1f));
                });
        }
        for (boolean same:List.of(false,true)) for (boolean automatic:List.of(false,true)) {
            for (boolean manual:List.of(false,true)) check("catalog same="+same+" automatic="+automatic+" manual="+manual,()->{
                Activity a=new Activity();
                Live first=new Live(),second=same?first:new Live();
                a.automatic=automatic;
                LiveConfig.latest=first;
                a.onLiveParsed(first);
                expect(a.selected==automatic);
                if(manual)a.fingmiPipe.toggle(a.station,automatic);
                boolean before=manual?!automatic:automatic;
                expect(a.fingmiPipe.prefers(a.station,automatic)==before);
                a.setLive(second);
                a.onLiveParsed(second);
                expect(a.selected==(same?before:automatic));
            });
        }
        check("retire the previous pipe before the catalog is ready",()->{
            Activity a=new Activity();a.setLive(new Live());
            expect(a.fingmiPipe.stops==1 && a.loaded==1);
        });
        for(String event:List.of("normal","lost","replaced","destroy","finish","null")){
            for(boolean active:List.of(false,true))check("catalog web "+event+" active="+active,()->{
                Activity a=new Activity();
                PlaybackService original=a.mService;
                a.playbackActive=a.webPlaying=a.resumeWebPlaybackOnResume=active;
                a.finishing=event.equals("finish");a.destroyed=event.equals("destroy");
                boolean accepted=!a.finishing && !a.destroyed && !event.equals("null");
                if(accepted)a.transition(event);
                a.setLive(event.equals("null")?null:new Live());
                expect(!a.activeWhenLoading && a.loaded==(accepted?1:0));
                expect(a.isWebPlaybackActive()==(active && !accepted));
                expect(a.resumeWebPlaybackOnResume==(active && !accepted));
                int stops=accepted && active?1:0;
                expect(a.loadGeneration==stops && a.pageGeneration==stops);
                expect(stops==0?a.lastUrl==null:"about:blank".equals(a.lastUrl));
                expect(original.stops==(event.equals("normal")?1:0));
            });
        }
        for(boolean vod:List.of(false,true))for(String closing:List.of("stop","destroy","renderer"))
            for(String binding:List.of("owner","lost","replaced")) {
                check("web close vod="+vod+" "+closing+" "+binding,()->{
                    Playback a=vod?new VideoWeb():new Activity();
                    PlaybackService original=a.mService;
                    a.playbackActive=true;
                    a.onWebPlaybackChanged(true);
                    expect(original.nativeControls==0);
                    if(binding.equals("lost"))a.onServiceDisconnected(new ComponentName());
                    if(binding.equals("replaced"))original.bound=false;
                    switch(closing){
                        case "stop" -> expect(a.stopWebPlayback());
                        case "destroy" -> a.releaseWebView();
                        case "renderer" -> a.releaseWebView(false);
                    }
                    expect(!a.isWebPlaybackActive());
                    expect(original.nativeControls==(binding.equals("owner")?(vod?3:2):0));
                    expect(a.released==closing.equals("destroy"));
                });
            }
        for(String closing:List.of("none","stop","destroy","renderer"))for(int direction:List.of(-1,1)){
            check("on-demand web seek "+closing+" "+direction,()->{
                VideoWeb a=new VideoWeb();
                a.playbackActive=true;
                a.onWebPlaybackChanged(true);
                a.mInput.setFullscreen(true);
                int code=direction<0?KeyEvent.KEYCODE_DPAD_LEFT:KeyEvent.KEYCODE_DPAD_RIGHT;
                a.mInput.onKeyEvent(new KeyEvent(code,0));
                a.mInput.onKeyEvent(new KeyEvent(code,1));
                App.advance(249);
                expect(a.webSeek==-1 && a.mService.lastSeek==0);
                if(closing.equals("stop"))a.stopWebPlayback();
                else if(!closing.equals("none"))((Playback)a).releaseWebView(closing.equals("destroy"));
                App.advance(250);
                expect(a.mService.lastSeek==0 && a.webSeek==(closing.equals("none")?42000+direction*10000:-1));
            });
        }
        for(int direction:List.of(-1,1))for(String mode:List.of("web-playing","web-paused","web-clamp",
               "web-no-pos","web-cached-pos-unknown","web-no-duration","web-retired","web-finished","web-awaiting","web-failed",
               "web-cancelled","native","native-cancelled")){
            check("VOD media transport "+direction+" "+mode,()->{
                VideoWeb a=new VideoWeb();
                PlaybackService original=a.mService;
                a.playbackActive=mode.startsWith("web-");
                a.webPlaying=mode.equals("web-playing");
                original.playing=false;
                if(mode.equals("web-clamp"))a.domPosition=direction<0?3000:90000;
                if(mode.equals("web-no-pos"))a.domPosition=-1;
                if(mode.equals("web-cached-pos-unknown"))a.webPosition=-1;
                if(mode.equals("web-no-duration"))a.webDuration=0;
                if(mode.equals("web-retired"))original.bound=false;
                if(mode.equals("web-finished"))a.gone=true;
                if(mode.equals("web-awaiting"))a.awaitingPlaybackStart=true;
                if(mode.equals("web-failed"))a.failureReported=true;
                int code=direction<0?KeyEvent.KEYCODE_MEDIA_REWIND:KeyEvent.KEYCODE_MEDIA_FAST_FORWARD;
                a.dispatchKeyEvent(new KeyEvent(code,KeyEvent.ACTION_DOWN));
                expect(a.webSeek==-1 && original.nativeBack==0 && original.nativeForward==0);
                KeyEvent up=new KeyEvent(code,KeyEvent.ACTION_UP);
                up.canceled=mode.endsWith("cancelled");
                expect(a.dispatchKeyEvent(up));
                if(mode.equals("native")){
                    expect(original.nativeBack==(direction<0?1:0)&&original.nativeForward==(direction>0?1:0));
                    expect(a.webSeek==-1&&!original.playing&&original.plays==0);
                }else{
                    long target=switch(mode){
                        case "web-playing","web-paused","web-cached-pos-unknown" -> 42000+direction*10000;
                        case "web-clamp" -> direction<0?0:92000;
                        default -> -1;
                    };
                    expect(a.webSeek==target && original.nativeBack==0 && original.nativeForward==0);
                    expect(a.webPlays==0 && a.webPauses==0 && a.webPlaying==mode.equals("web-playing"));
                }
            });
        }
        for(boolean paused:List.of(false,true))check("VOD repeated relative media transport paused="+paused,()->{
            VideoWeb a=new VideoWeb();
            a.playbackActive=true;
            a.playbackPaused=paused;
            a.webPlaying=!paused;
            a.deferSeekReadback=true;
            for(int i=0;i<2;i++)a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_FAST_FORWARD,KeyEvent.ACTION_UP));
            expect(a.webSeek==62000 && a.webPosition==42000);
            a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_REWIND,KeyEvent.ACTION_UP));
            expect(a.webSeek==52000 && a.webPosition==42000 && a.webPlays==0 && a.webPauses==0);
            expect(a.seekReplies.size()==(paused?3:0));
            if(!paused)a.playbackPaused=true; // A later pause must not bless a seek issued while playing.
            for(int i=a.seekReplies.size()-1;i>=0;i--)a.seekReplies.get(i).run();
            expect(a.webPosition==(paused?52000:42000) && a.webPlays==0 && a.webPauses==0);
        });
        for(String edge:List.of("page","load","released","failure","no-playback","unpaused","same")){
            check("VOD paused relative seek readback "+edge,()->{
                VideoWeb a=new VideoWeb();
                a.playbackActive=true;
                a.playbackPaused=true;
                a.deferSeekReadback=true;
                a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_FAST_FORWARD,KeyEvent.ACTION_UP));
                expect(a.webSeek==52000 && a.webPosition==42000 && a.seekReplies.size()==1);
                switch(edge){
                    case "page" -> a.pageGeneration++;
                    case "load" -> a.loadGeneration++;
                    case "released" -> a.released=true;
                    case "failure" -> a.failureReported=true;
                    case "no-playback" -> a.stopWebPlayback();
                    case "unpaused" -> a.playbackPaused=false;
                }
                a.seekReplies.get(0).run();
                expect(a.webPosition==(edge.equals("same")?52000:42000)&&a.webPlays==0);
            });
        }
        for(boolean resumed:List.of(false,true))check("VOD paused relative seek superseded by "+(resumed?"resume":"absolute seek"),()->{
            VideoWeb a=new VideoWeb();
            a.playbackActive=true;
            a.playbackPaused=true;
            a.deferSeekReadback=true;
            a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_FAST_FORWARD,KeyEvent.ACTION_UP));
            expect(a.webSeek==52000 && a.webPosition==42000 && a.seekReplies.size()==1);
            if(resumed){a.resumeVideo();a.playbackPaused=true;}
            else a.seekVideo(15000);
            a.seekReplies.get(0).run();
            expect(a.webPosition==42000 && a.webSeek==(resumed?52000:15000));
        });
        check("VOD media transport replaces a delayed arrow",()->{
            VideoWeb a=new VideoWeb();
            a.playbackActive=true;
            a.mInput.setFullscreen(true);
            a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_DPAD_RIGHT,KeyEvent.ACTION_DOWN));
            a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_DPAD_RIGHT,KeyEvent.ACTION_UP));
            App.advance(249);expect(a.webSeek==-1);
            a.dispatchKeyEvent(new KeyEvent(KeyEvent.KEYCODE_MEDIA_REWIND,KeyEvent.ACTION_UP));
            expect(a.webSeek==32000 && a.webPlays==0);
            App.advance(250);
            expect(a.webSeek==32000 && a.webPlays==0 && a.mService.lastSeek==0);
        });
        for(String step:List.of("valid","finishing","destroyed","disconnect","pendingController",
                "replaced","otherBinding","otherTitle","newEpisode","cleared","web","unseekable")){
            boolean current=step.equals("valid")||step.equals("pendingController")||step.equals("unseekable");
            for(boolean next:List.of(false,true))check("external TV player return "+next+" "+step,()->{
                VideoButtons a=new VideoButtons();PlaybackService service=a.mService;
                a.onChoose();expect(a.launches==1);
                a.switchOwner(step);
                a.onActivityResult(1001,-1,new Intent(next?"playback_completion":"user",3400));
                App.advance(0);
                expect(service.lastSeek==(!next&&current&&!step.equals("unseekable")?3400:0));
                expect(service.next==(next&&current?1:0));
            });
            check("external TV player queued completion "+step,()->{
                VideoButtons a=new VideoButtons();PlaybackService service=a.mService;
                a.onChoose();a.onActivityResult(1001,-1,new Intent("playback_completion",0));
                expect(service.next==0);
                a.switchOwner(step);App.advance(0);expect(service.next==(current?1:0));
            });
            check("external TV player launch "+step,()->{
                VideoButtons a=new VideoButtons();a.switchOwner(step);a.onChoose();
                expect(a.launches==(current||step.equals("newEpisode")?1:0));
            });
        }
        // Distinguish an explicit zero from a player which returned no timestamp.
        // The old fixture started at zero and couldn't detect a false rewind.
        for(String owner:List.of("valid","newEpisode","otherBinding","web","disconnect","unseekable"))
            for(Object pos:new Object[]{null,0,8,0L,87654L,3_000_000_000L,-1,-1L,"0",3.5,true}) {
                check("external TV timestamp "+owner+" "+pos+" "+(pos==null?"missing":pos.getClass()),()->{
                    VideoButtons a=new VideoButtons();PlaybackService original=a.mService;
                    original.lastSeek=60_000;
                    a.onChoose();
                    a.switchOwner(owner);
                    a.onActivityResult(1001,-1,new Intent("user",pos));
                    App.advance(0);
                    long expected=owner.equals("valid")&&(pos instanceof Integer || pos instanceof Long)
                            && ((Number)pos).longValue()>=0?((Number)pos).longValue():60_000;
                    expect(original.lastSeek==expected && original.next==0);
                });
                check("external TV completion "+owner+" "+pos,()->{
                    VideoButtons a=new VideoButtons();PlaybackService original=a.mService;
                    original.lastSeek=60_000;
                    a.onChoose();
                    a.onActivityResult(1001,-1,new Intent("playback_completion",pos));
                    a.switchOwner(owner);
                    App.advance(0);
                    expect(original.lastSeek==60_000 && original.next==((owner.equals("valid")||owner.equals("unseekable"))?1:0));
                });
            }
        check("external TV player intervening chooser",()->{
            VideoButtons a=new VideoButtons();
            a.onChoose();a.onActivityResult(1001,-1,new Intent("playback_completion",0));
            a.onChoose();App.advance(0);
            expect(a.mService.next==0);
            a.onActivityResult(1001,-1,new Intent("user",839));expect(a.mService.lastSeek==839);
        });
        for(String gate:List.of("missing","negative","null","cancel","unrelated","duplicate")){
            check("external TV player receipt "+gate,()->{
                VideoButtons a=new VideoButtons();
                if(!gate.equals("missing"))a.onChoose();
                switch(gate){
                    case "cancel" -> a.onActivityResult(1001,0,null);
                    case "null" -> a.onActivityResult(1001,-1,null);
                    case "negative" -> a.onActivityResult(1001,-1,new Intent("user",-4));
                    case "unrelated" -> a.onActivityResult(700,-1,new Intent("user",104));
                    case "duplicate" -> a.onActivityResult(1001,-1,new Intent("user",932));
                }
                expect(a.mService.lastSeek==(gate.equals("duplicate")?932:0));
                a.onActivityResult(1001,-1,new Intent("playback_completion",0));App.advance(0);
                expect(a.mService.next==(gate.equals("unrelated")?1:0));
            });
        }
        check("new digit after resume",()->{
            Activity a=new Activity();a.key(KeyEvent.KEYCODE_0+4);a.onStop();a.key(KeyEvent.KEYCODE_0+6);
            App.advance(2000);expect(a.number.equals("6"));
        });
        System.out.println("TV_LIVE_KEY_TIMERS "+pass+"/"+count+" JVM only");
        if (pass!=count) System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    source = work / "LiveTimer.java"
    source.write_text(projection(), encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-d", str(work), str(source)], check=True)
    subprocess.run(["java", "-cp", str(work), "LiveTimer"], check=True)
