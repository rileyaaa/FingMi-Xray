"""Host proof for the generated TV owner; no Android, network, or native bridge."""
from pathlib import Path
import argparse
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

p=argparse.ArgumentParser()
p.add_argument("root",type=Path)
p.add_argument("--projection",type=Path,default=Path(__file__).with_name("tv-source.py"))
p.add_argument("--expect-baseline",action="store_true")
args=p.parse_args()
src=args.root.resolve()/"app/src/main/java/com/fongmi/android/tv/player"
projection=runpy.run_path(str(args.projection.resolve()))
manager=projection["manager"]((src/"PlayerManager.java").read_text())
wake=(src/"NetworkWakeRetry.java").read_text()
if "network_wake_retry" in projection:
    wake=projection["network_wake_retry"](wake)
targets=re.findall(r"(?ms)^    public void setMetadata\(@NonNull MediaMetadata metadata\) \{.*?^    \}",manager)
method,=targets
java=r"""
package com.fongmi.android.tv.player;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import java.io.InterruptedIOException;
import java.net.ProtocolException;
import java.net.SocketTimeoutException;
import java.util.Objects;
import javax.net.ssl.SSLException;

final class MetadataWake {
    static int tests, failed;
    record MediaMetadata(String name) {}
    @interface NonNull {}
    static final class TextUtils { static boolean isEmpty(String s) { return s.isEmpty(); }}
    static final class Spec {
        MediaMetadata title=new MediaMetadata("first");
        String url="synthetic";
        MediaMetadata getMetadata(){return title;}
        void setMetadata(MediaMetadata next){title=next;}
        String getUrl(){return url;}
    }
    static final class Probe implements Player {
        MediaItem item=new MediaItem("program",new Object());
        PlaybackException error;
        Runnable replaceHook=()->{};
        boolean wanted=true, command=true;
        int state=STATE_READY, preparations, count=1;
        public boolean isPlaying(){return state==STATE_READY&&wanted;}
        public MediaItem getCurrentMediaItem(){return item;}
        public int getCurrentMediaItemIndex(){return 0;}
        public int getMediaItemCount(){return count;}
        public boolean isCommandAvailable(int flag){return command&&flag==COMMAND_PREPARE;}
        public boolean getPlayWhenReady(){return wanted;}
        public int getPlaybackState(){return state;}
        public PlaybackException getPlayerError(){return error;}
        void replaceMediaItem(int index,MediaItem installed){
            if(index!=0)throw new AssertionError("index");
            item=installed;
            replaceHook.run();
        }
        public void prepare(){preparations++;state=2;error=null;}
        void ready(){state=STATE_READY;error=null;wanted=true;}
        void fail(Throwable why){state=STATE_IDLE;error=new PlaybackException(2001,why);}
        void offline(){fail(new SocketTimeoutException("synthetic offline"));}
    }
    static final class Manager {
        final NetworkWakeRetry networkWakeRetry=new NetworkWakeRetry();
        final Probe player=new Probe();
        Object owner=new Object(), route=new Object();
        long attempt=1;
        String occurrence="first";
        Spec spec=new Spec();
        NetworkWakeRetry.Scope wakeRetryScope(){
            return owner!=null&&player.item!=null ?
                    new NetworkWakeRetry.Scope(owner,player,player.item,spec,route,occurrence,attempt) : null;
        }
        void playing(){networkWakeRetry.observedPlaying(wakeRetryScope());}
        void retitle(){setMetadata(new MediaMetadata("next"));}
        boolean eligible(){return networkWakeRetry.eligible(wakeRetryScope(),player.error);}
        NetworkWakeRetry.Pending claim(){return networkWakeRetry.claim(wakeRetryScope(),player.error,owner);}
        boolean retry(){return networkWakeRetry.retry(wakeRetryScope(),owner);}
        // EXACT_PROJECTED_SET_METADATA
    }
    static void test(boolean ok, String why){
        tests++;
        if(!ok)failed++;
        System.out.println((ok?"PASS ":"FAIL ")+why);
    }
    static Manager withHistory(){
        var p=new Manager();
        p.playing();
        return p;
    }
    public static void main(String[] args){
        var direct=withHistory();direct.player.offline();
        test(direct.eligible()&&direct.claim()!=null&&direct.retry()&&direct.player.preparations==1,"unchanged-title-original-one-retry");
        var title=withHistory();var original=title.player.item;
        title.retitle();
        test(title.player.item!=original&&title.player.item.localConfiguration==original.localConfiguration&&title.player.isPlaying(),
                "metadata-item-replaced-in-place-and-state-still-playing");
        title.player.offline();
        test(title.eligible(),"prior-playing-stays-eligible-after-metadata-only-update");
        var spent=withHistory();spent.player.offline();
        boolean initial=spent.claim()!=null&&spent.retry();
        spent.player.ready();spent.retitle();spent.playing();spent.player.offline();
        test(initial&&!spent.eligible()&&!spent.retry()&&spent.player.preparations==1,"spent-attempt-not-refilled-by-title-or-playing-notification");
        var pending=withHistory();pending.player.offline();
        var originalToken=pending.claim();
        pending.retitle();
        test(originalToken!=null&&pending.retry()&&pending.player.preparations==1&&
                !pending.networkWakeRetry.expire(originalToken,pending.wakeRetryScope()),"same-pending-error-token-can-retry-once");
        var expiry=withHistory();expiry.player.offline();
        var token=expiry.claim();
        expiry.retitle();expiry.setMetadata(new MediaMetadata("third"));
        test(token!=null&&expiry.networkWakeRetry.expire(token,expiry.wakeRetryScope())&&
                !expiry.networkWakeRetry.expire(token,expiry.wakeRetryScope())&&expiry.player.preparations==0,
                "original-expiry-remains-valid-after-two-retitles");
        var unplayed=new Manager();unplayed.retitle();unplayed.player.offline();
        test(!unplayed.eligible(),"changing-title-cannot-mint-prior-play");
        var paused=withHistory();paused.player.wanted=false;paused.networkWakeRetry.invalidate();
        paused.retitle();paused.player.offline();
        test(!paused.eligible()&&!paused.retry(),"pause-remains-invalidated");
        var changed=withHistory();changed.player.item=new MediaItem("program",new Object());
        changed.retitle();changed.player.offline();
        test(!changed.eligible(),"different-playback-item-not-adopted-by-retitle");
        for(String dimension: new String[]{"owner","source","route","attempt","occurrence","installed-reference","unavailable","playlist","command"}){
            var foreign=withHistory();
            foreign.player.replaceHook=()->{
                switch(dimension){
                    case "owner" -> foreign.owner=new Object();
                    case "source" -> foreign.spec=new Spec();
                    case "route" -> foreign.route=new Object();
                    case "attempt" -> foreign.attempt=2;
                    case "occurrence" -> foreign.occurrence="second";
                    case "installed-reference" -> foreign.player.item=new MediaItem("program",foreign.player.item.localConfiguration);
                    case "unavailable" -> foreign.owner=null;
                    case "playlist" -> foreign.player.count=2;
                    case "command" -> foreign.player.command=false;
                }
            };
            foreign.retitle();foreign.player.offline();
            test(!foreign.eligible()&&!foreign.retry(),"deny-change-"+dimension);
        }
        for(Throwable hard: new Throwable[]{new SSLException("synthetic"),new ProtocolException("synthetic"),new InterruptedIOException("synthetic")}) {
            var denied=withHistory();denied.retitle();denied.player.fail(hard);
            test(!denied.eligible()&&!denied.retry(),"deny-"+hard.getClass().getSimpleName());
        }
        var overwritten=withHistory();overwritten.player.offline();
        var old=overwritten.claim();overwritten.retitle();
        overwritten.player.offline();
        test(old!=null&&!overwritten.retry()&&!overwritten.networkWakeRetry.expire(old,overwritten.wakeRetryScope()),
                "do-not-claim-replacement-error");
        System.out.println("TV_METADATA_WAKE_HOST "+(tests-failed)+"/"+tests+" tests; failures="+failed+"; exact generated Java methods, framework doubles");
        if(failed>0)System.exit(3);
    }
}
"""
types={
"androidx/media3/common/MediaItem.java":"""package androidx.media3.common;
public final class MediaItem {
    public final String mediaId; public final Object localConfiguration;
    public MediaItem(String id,Object local) { mediaId=id; localConfiguration=local; }
    public Builder buildUpon(){ return new Builder(this); }
    public static final class Builder {
        final MediaItem source;
        Builder(MediaItem source){this.source=source;}
        public Builder setMediaMetadata(Object title){if(title==null)throw new AssertionError();return this;}
        public MediaItem build(){return new MediaItem(source.mediaId,source.localConfiguration);}
    }
}
""",
"androidx/media3/common/Player.java":"""package androidx.media3.common;
public interface Player {
    int COMMAND_PREPARE=1, STATE_IDLE=1, STATE_READY=3;
    boolean isPlaying();
    MediaItem getCurrentMediaItem();
    int getMediaItemCount();
    boolean isCommandAvailable(int command);
    boolean getPlayWhenReady();
    int getPlaybackState();
    PlaybackException getPlayerError();
    void prepare();
}
""",
"androidx/media3/common/PlaybackException.java":"""package androidx.media3.common;
public final class PlaybackException extends Exception {
    private static final long serialVersionUID=1L;
    public static final int ERROR_CODE_IO_NETWORK_CONNECTION_FAILED=2001, ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT=2002;
    public final int errorCode;
    public PlaybackException(int code,Throwable cause){super(cause);errorCode=code;}
}
""",
"MetadataWake.java":java.replace("// EXACT_PROJECTED_SET_METADATA",method),
"NetworkWakeRetry.java":wake,
}
with TemporaryDirectory(prefix="tv-wake-host-") as temp:
    t=Path(temp)
    for name,value in types.items():
        f=t/name
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(value)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-proc:none","-encoding","UTF-8","-Xlint:all","-Werror","-d",str(t),
                    *[str(t/n) for n in types]],check=True,timeout=30)
    r=subprocess.run(["java","-cp",str(t),"com.fongmi.android.tv.player.MetadataWake"],
                     text=True,stdout=subprocess.PIPE,check=False,timeout=12)
    print(r.stdout,end="")
    failures={s[5:] for s in r.stdout.splitlines() if s.startswith("FAIL ")}
    if args.expect_baseline:
        assert r.returncode==3 and failures=={
          "prior-playing-stays-eligible-after-metadata-only-update",
          "spent-attempt-not-refilled-by-title-or-playing-notification",
          "same-pending-error-token-can-retry-once",
          "original-expiry-remains-valid-after-two-retitles",
        }, failures
        print("EXACT_ORIGINAL_NEGATIVE_CONFIRMED four scoped cases only")
    else:
        r.check_returncode()
        assert not failures
