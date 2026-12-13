# SPDX-License-Identifier: GPL-3.0-only
# Extract named source bodies for the local SDK fixture; no source or path is fetched.
import pathlib,re,sys
repo,out=sys.argv[1:]
out=pathlib.Path(out)
fixed=True
def read(p):
    return (pathlib.Path(repo)/p).read_text()
def method(t,n):
    matches=list(re.finditer(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{n}\([^;{{}}]*\) \{{.*?^    \}}",t))
    if len(matches)!=1: raise ValueError((n,len(matches)))
    return matches[0].group()
p="app/src/main/java/com/fongmi/android/tv/"
a=read(p+"ui/activity/PlaybackActivity.java")
v=read("app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java")
ctl=read(p+"playback/vod/VodPlaybackController.java")
pipe=read("app/src/leanback/java/com/fingmi593/tv/TvPlaybackPipe.java")
pm=read(p+"player/PlayerManager.java")
start=pipe.index("    final class Start implements ServiceConnection")
pipeOwn=re.search(r"(?m)^        private boolean owns\(\) \{.*$",pipe[start:])[0]
pipeFail=re.search(r"(?ms)^        private void fail\(\) \{.*?^        \}",pipe[start:])[0]
finger=re.search(r"(?ms)^    private boolean commitScopedHttpPlayback\(.*?^    \}",a)[0]
needle="IsoDiscPreparation.isIso(pick)"
if finger.count(needle)!=1: raise ValueError("existing optical boundary moved")
finger=finger.replace(needle,"nonOpticalFixture(pick)")
# Do not silently replace any production callback or admission predicate.
(out/"Custody.java").write_text("""package com.fongmi.android.tv.playback.vod;
import android.net.Uri;
import android.os.Bundle;
import androidx.annotation.Nullable;
import androidx.media3.common.*;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.bean.*;
import com.fingmi593.policy.PlaybackOwnership;
import okhttp3.Call;
import java.util.*;
import java.util.function.Consumer;

final class Custody {
    final VodPlaybackState state=new VodPlaybackState();
    final Host host=new Host();
    final Controller mVod=new Controller();
    final TvPlaybackPipe fingmiPipe=new TvPlaybackPipe();
    java.util.function.BiConsumer<Result,Call.Factory> pendingComments;
    final Service mService=new Service();
    final Input mInput=new Input();
    final Clock mClock=new Clock();
    final Set<String> discMenuHeldKeys=new HashSet<>();
    final Binding mBinding=new Binding();
    final List<String> events=new ArrayList<>();
    boolean finishing;
    String historyKey="synthetic-series";
    String getHistoryKey(){return historyKey;}
    Object getIntent(){return null;}
    Nav getNavigationCallback(){return mService.binding;}
    Site getSite(){return new Site();}
    Manager player(){return mService.manager;}
    void stopWebPlayback(){}
    static boolean startWebPlayback(Object surface,Result result){return false;}
    void updateNavigationKey(String key){events.add("nav:"+key);}
    long endingDurationMs(){return 0;}
    Float initialPlaybackSpeed(){return null;}
    void startPlayer(String key,Result result,boolean useParse,long timeout,long position,MediaMetadata m) {
        player().start(PlaySpec.from(result,key,m),timeout,position);
    }
    void showProgress(){events.add("progress");}
    void onError(String msg) {
        events.add("error:"+(state.getPendingRequest()==null?"current":"pending-"+state.getPendingRequest().getId()));
        mVod.playbackError(msg);
    }
    void resetPlaybackForError(String msg){host.resetPlaybackForError(msg);}
    void skipEpisode(){stopVideoPlayback(true);}
    void rotateBinding(){mService.owns=false;}
    void select(VodPlayRequest request){
        state.setPendingRequest(request);
        onPlaybackRequested();
    }
    void resolve(VodPlayRequest request,Result result){
        if(state.getPendingRequest()!=request) throw new AssertionError("fixture submitted stale resolver result");
        state.setQuality(result); state.setPlayingRequest(request);
        startPlayback(result,false,17,MediaMetadata.EMPTY);
    }
    void manualToggle(){
        Object identity=mVod.resolvedIdentity();
        if(identity==null)return;
        fingmiPipe.toggle(identity,false);
        mVod.refresh();
    }
    public void stopPlaybackForRefresh(){stopVideoPlayback(false);}
    class Controller {
        final Host host=Custody.this.host;
        final Preloader preloader=new Preloader();
        final Fallback fallbackPolicy=new Fallback();
        public void refresh(){reloadPlayback();}
        boolean isResolvedPlayback(){return false;}
        void cancelResolvedPlayback(){}
        boolean restorePlaybackSelection(VodPlayRequest request){return request!=null;}
        void requestSelectedEpisode(){
            VodPlayRequest p=state.getPlayingRequest();
            if(p!=null) select(VodPlayRequest.create(p.getKey(),new Flag(p.getFlag(),true,0,List.of()),new Episode(p.getId())));
        }
"""+ "\n".join(method(ctl,n) for n in ["isCurrentResult","resolvedIdentity","reloadPlayback","playbackError"])+"\n"+
    (method(ctl,"captureResolvedSource")+"\n"+
     re.search(r"(?ms)^    public final class ResolvedSource \{.*?^    \}",ctl)[0]+"\n" if fixed else "")+
    re.search(r"(?ms)^    private record Identity\(.*?^    \}",ctl)[0]+"""
    }
    class Host {
        boolean isHostFinishing(){return finishing;}
        void stopPlaybackForRefresh(){Custody.this.stopPlaybackForRefresh();}
        void resetPlaybackForError(String msg){events.add("reset");}
    }
    static class Preloader {void clear(){}}
    static class Fallback {void playbackError(){}}
    static class ExternalPlayback {static void apply(Result r,Object i){} static long takePosition(Object i,long p){return p;}}
    static class Input {void cancelSeek(){} void cancelControls(){}}
    static class Clock {void setCallback(Object c){}}
    static class Binding {final Object video=new Object();}
    static class Site {long getTimeout(){return 15000;}}
    static class ResUtil {static String getString(int i){return "fixture error";}}
    static class R {static class string {static final int error_play_url=0;}}
    static class Notify {static void show(String s){}}
    static class UriUtil {static Uri uri(String url){return Uri.parse(url);}static String scheme(String url){return uri(url).getScheme();}}
    static class UrlUtil {static boolean isWebView(String s){return false;}}
    // The inherited vendor classifier isn't linked. Only the known synthetic fixture
    // addresses are supplied here, and the real App optical admission still runs.
    static boolean nonOpticalFixture(MediaItem i){
        if(i.localConfiguration==null || !"media.invalid".equals(i.localConfiguration.uri.getHost()))
            throw new AssertionError("unexpected fixture URI at optical boundary");
        return false;
    }
    // The genuine caller attaches the exact Factory in this same order; this stand-in records
    // the committed immutable result snapshot and never invokes a supplied Factory.
    static class PlaySpec {
        final String key;
        final String url;
        final Map<String,String> headers;
        Call.Factory factory;
        private PlaySpec(Result r,String k){key=k;url=r.getRealUrl();headers=Map.copyOf(r.getHeader());}
        static PlaySpec from(Result r,String k,MediaMetadata m){return new PlaySpec(r,k);}
        PlaySpec setEnding(long end){return this;}
        PlaySpec setInitialSpeed(Float v){return this;}
        PlaySpec scopedCalls(Call.Factory c){factory=c;return this;}
    }
    class Manager {
        private final NetworkWakeRetry networkWakeRetry=new NetworkWakeRetry();
        PlaySpec spec;
        String getKey(){return spec==null?null:spec.key;}
        final List<PlaySpec> starts=new ArrayList<>();
        void start(PlaySpec s,long timeout,long position){spec=s;starts.add(s);}
        void clearPreload(){}
        void cancelSubtitleTranslation(){}
        void updateSubtitleOutputVisibility(){}
        void clearMediaItems(){}
        void stop(){}
        void rememberAudioTranslationForEpisode(){}
        void cancelTextSubtitleTranslation(){}
        void cancelAudioTranslationForSourceChange(){}
        AudioSubtitleTranslation getAudioSubtitleTranslation(){return null;}
        void stopPlayback(){}
"""+ "\n".join(method(pm,n) for n in ["clear","stopForEpisodeTransition"]) +"""
    }
    static class AudioSubtitleTranslation{void resetForEpisode(){}}
    class Nav {}
    class Service {
        final Nav binding=new Nav();
        final Manager manager=new Manager();
        boolean owns=true;
        boolean ownsBinding(Nav owner){return owns&&owner==binding;}
        boolean stopPlayback(Nav owner){if(!ownsBinding(owner))return false;manager.stop();return true;}
        boolean stopPlaybackForEpisodeTransition(Nav owner){if(!ownsBinding(owner))return false;manager.stopForEpisodeTransition();return true;}
    }
    class TvPlaybackPipe {
        final PlaybackOwnership policy=new PlaybackOwnership();
        Object overrideOwner;
        Boolean overrideEnabled;
        Start active;
        int discarded,opened;
        final class Epoch{boolean current(){return true;}}
        final Epoch epoch=new Epoch();
        Runnable reset;
        void open(Consumer<Call.Factory> ready,Runnable failed,Runnable onReset){
            reset=onReset;
            stop();
            active=new Start(policy.begin(PlaybackOwnership.Route.XRAY,false),ready,failed);
            opened++;
        }
        public void stop(){active=null;policy.retire();}
        void discardIfInstalledFactory(Call.Factory expected){
            if(active!=null&&active.factory==expected){discarded++;stop();}
        }
"""+ "\n".join(method(pipe,n) for n in ["clearManualSelection","prefers","toggle"])+"""
        class Start {
            final PlaybackOwnership.Ticket ticket;
            final Consumer<Call.Factory> ready;
            final Runnable failed;
            Call.Factory factory;
            Start(PlaybackOwnership.Ticket t,Consumer<Call.Factory> r,Runnable f){ticket=t;ready=r;failed=f;}
            boolean deliver(Call.Factory calls){
                if(!owns()||factory!=null)return false;
                if(!policy.acknowledgeProxy(ticket,true))return false;
                factory=calls; ready.accept(calls); return true;
            }
"""+pipeOwn+"\n"+pipeFail+"""
            void failFixture(){fail();}
        }
    }
"""+ "\n".join(method(a,n) for n in ["isOwner","isBindingOwner","stopPlaybackForRefresh",
                "canAttachScopedHttpPlayback","startScopedHttpPlayback","onScopedPlaybackStarting",
                "getPlaybackError","scopedPlaybackBlocked"])+"\n"+finger+"\n"+
    (re.search(r"(?ms)^    protected boolean startScopedVodPlayback\(.*?^    \}",a)[0]
          .replace("com.fongmi.android.tv.playback.vod.VodPlaybackController.ResolvedSource","Controller.ResolvedSource")+"\n" if fixed else "")+
    "\n".join(method(v,n) for n in ["startPlayback","onPlaybackRequested","stopVideoPlayback"])+"\n}\n".replace("",""))
p=out/"Custody.java"
s=p.read_text()
s=s.replace("    @Override\n","").replace("        @Override\n","").replace("!host.isDestroyed() && !host.isFinishing()","!host.isHostFinishing()")
s=s.replace("TvPlaybackPipe.this.stop();","TvPlaybackPipe.this.stop();")
s=s.replace('String getHistoryKey(){return historyKey;}','String getHistoryKey(){return historyKey;}\n    String getPlaybackKey(){return getHistoryKey();}')
p.write_text(s)
