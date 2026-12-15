# SPDX-License-Identifier: GPL-3.0-only
"""Profile removal vs in-flight TV playback. Use controlled preference receipts and a queued main looper.
No actual alias, profile, Binder, upstream connection or Android runtime.
"""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
tv = root / "app/src/leanback/java/com/fingmi593/tv"
policy = root / "tv-extension/src/main/java/com/fingmi593/policy"
store = (tv / "TvXrayStore.java").read_text()
pipe = (tv / "TvPlaybackPipe.java").read_text()


def area(source, start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]


def nested(name):
    text = (policy / (name + ".java")).read_text()
    return "static " + text[text.index("public final class "):]


source = """
import java.util.*;
import java.util.concurrent.atomic.*;
import java.util.function.*;
public class ClearMedia {
""" + nested("PlaybackOwnership") + nested("SettingWrites") + """
    static class SharedPreferences {
        static final Queue<Boolean> replies=new ArrayDeque<>();
        Map<String,Object> getAll(){return Map.of();}
        Editor edit(){return new Editor();}
        static class Editor {
            Editor remove(String name){return this;}
            Editor putBoolean(String name,boolean b){return this;}
            boolean commit(){return replies.isEmpty()||replies.remove();}
        }
    }
    static class KeyStore {
        static boolean unavailable;
        static KeyStore getInstance(String name){return new KeyStore();}
        void load(Object o){if(unavailable)throw new IllegalStateException();}
        boolean containsAlias(String key){return false;}
        void deleteEntry(String key){throw new AssertionError();}
    }
    static class TvXrayStore {
""" + area(store,"    private static final Object GUARD","    private final SharedPreferences prefs;") + """
        private final SharedPreferences prefs=new SharedPreferences();
        enum State { READY }
        record Value(String pin){Value withoutPin(){return new Value("");}}
        record Read(State state,Value value){}
        static boolean pinned;
        static Runnable afterRead;
        TvXrayStore(Object host){}
        Read read(){
            var prior=new Read(State.READY,new Value(pinned?"fixture":""));
            var callback=afterRead;afterRead=null;
            if(callback!=null)callback.run();
            return prior;
        }
        void write(Value v){
            commitRecordEdit(prefs.edit());
            pinned=!v.pin().isEmpty();
        }
        static void restorePreference(SharedPreferences.Editor edit,String key,Object value){}
""" + area(store,"    boolean resetVerifiedFingerprint()","    private void write(") + """
""" + area(store,"    private void commitRecordEdit(","    private static void restorePreference(") + """
""" + area(store,"    void clear()","    private static SecretKey key(") + """
    }
    static class Handler {
        static final Queue<Runnable> posted=new ArrayDeque<>();
        static void drain(){while(!posted.isEmpty())posted.remove().run();}
        void post(Runnable action){posted.add(action);}
        void postDelayed(Runnable action,long delay){}
        void removeCallbacks(Runnable action){}
    }
    static class TvNetworkRecovery {static Object liveVisit(Host host){return null;}}
    static class SystemClock {static long elapsedRealtimeNanos(){return 1L;}}
    static class Intent {Intent(Host host,Class<?> type){}}
    static class Context {static final int BIND_AUTO_CREATE=1;}
    interface ServiceConnection {}
    static class Host {
        int binds,unbinds;
        boolean destroyed;
        boolean isDestroyed(){return destroyed;} boolean isFinishing(){return false;}
        boolean bindService(Intent i,ServiceConnection c,int flag){binds++;return true;}
        void unbindService(ServiceConnection c){unbinds++;}
    }
    interface Call {interface Factory {}}
    static class OkHttpClient implements Call.Factory {
        int cancels,evictions,shutdowns;
        OkHttpClient dispatcher(){return this;} OkHttpClient connectionPool(){return this;}
        OkHttpClient executorService(){return this;} void shutdown(){shutdowns++;}
        void cancelAll(){cancels++;} void evictAll(){evictions++;}
    }
    static class TvXrayService {static final int STOP=2;static final String OWNER="owner";}
    static class Message {
        static Message obtain(Object o,int code){return new Message();}
        Bundle data;void setData(Bundle d){data=d;}
    }
    static class Bundle {long owner;void putLong(String key,long n){owner=n;}}
    static class RemoteException extends Exception {}
    static class Messenger {final List<Long> stops=new ArrayList<>();void send(Message m)throws RemoteException{stops.add(m.data.owner);}}
    static class TvPlaybackPipe {
        final Host host=new Host();
        final Handler main=new Handler();
        final PlaybackOwnership policy=new PlaybackOwnership();
        static final AtomicLong SERIAL=new AtomicLong();
        Start active;
        Runnable parked;
        boolean backgroundOff;
        int errors,deliveries;
        void cancelHeldPointer(){}
        void begin(){open(x->deliveries++,()->{throw new AssertionError("unexpected generic fail");},()->errors++);}
""" + area(pipe,"    public void open(","    @FunctionalInterface public interface PointerResult") + """
""" + area(pipe,"    public void stop()","        @Override public void onServiceConnected(") + """
        boolean matches(TvXrayStore.MediaEpoch e,TvXrayStore.Value v,Object c,Object w) {return false;}
        void handoff(BooleanSupplier s, Consumer<Call.Factory> c,Runnable err,Runnable reset){throw new AssertionError();}
        boolean receipt(Runnable during) {
            if(!owns()||media!=null)return true;
            service=new Messenger();
            media=new OkHttpClient();
            during.run();
            deliver();return true;
        }
""" + area(pipe,"        private void retry()","        @Override public void onServiceDisconnected(") + """
""" + pipe[pipe.index("        private void fail()"):] + """
    static boolean exercise(String action,String phase,boolean replace) throws Exception {
        KeyStore.unavailable=false;
        TvXrayStore.pinned=!action.equals("noPin");
        SharedPreferences.replies.clear();
        TvXrayStore saved=new TvXrayStore(null);
        TvPlaybackPipe a=new TvPlaybackPipe(),b=new TvPlaybackPipe();
        a.begin();b.begin();
        var first=a.active;var second=b.active;
        second.receipt(()->{});
        if(phase.equals("active"))first.receipt(()->{});
        Runnable reset=()->{
            switch(action){
                case "keyFailure"->KeyStore.unavailable=true;
                case "restored"->SharedPreferences.replies.addAll(List.of(false,true));
                case "uncertain"->SharedPreferences.replies.addAll(List.of(false,false));
                case "finishFailure"->SharedPreferences.replies.addAll(List.of(true,false,true));
            }
            boolean failed=false;
            try{
                if(action.equals("pin")||action.equals("noPin"))saved.resetVerifiedFingerprint();
                else saved.clear();
            } catch(Exception expected){failed=true;}
            if(failed!=Set.of("keyFailure","restored","uncertain","finishFailure").contains(action))
                throw new AssertionError(action);
        };
        if(phase.equals("during"))first.receipt(reset);else reset.run();
        if(phase.equals("pending"))first.receipt(()->{});
        boolean revoked=!Set.of("noPin","restored").contains(action);
        boolean eligible=first.open.get()!=revoked&&second.open.get()!=revoked
                &&first.owns()!=revoked&&second.owns()!=revoked
                &&a.deliveries==(revoked&&!phase.equals("active")?0:1);
        if(replace){
            // A later valid synthetic save reinstates a new owner before the UI event.
            KeyStore.unavailable=false;
            saved.clear();
            TvXrayStore.pinned=true;
            a.begin();a.active.receipt(()->{});
        }
        Handler.drain();
        boolean replaced=replace&&a.active!=null&&a.active!=first&&a.active.open.get()&&a.errors==0;
        boolean detached=!replace&&(revoked?a.active==null:a.active==first)&&a.errors==(revoked?1:0);
        boolean closed=revoked||replace;
        boolean valid=eligible&&(replaced||detached)
                &&a.host.unbinds==(closed?1:0)&&b.host.unbinds==(closed?1:0)
                &&b.errors==(closed?1:0)&&second.media.cancels==(closed?1:0)
                &&second.media.evictions==(closed?1:0)&&second.media.shutdowns==(closed?1:0)
                &&second.service.stops.equals(closed?List.of(second.token):List.of());
        KeyStore.unavailable=false;a.stop();b.stop();saved.clear();Handler.drain();
        return valid;
    }
    public static void main(String[] args)throws Exception{
        int ok=0,total=0;
        for(String reset:List.of("all","pin","noPin","keyFailure","restored","uncertain","finishFailure"))
            for(String phase:List.of("pending","during","active"))for(boolean next:List.of(false,true)){
                total++;
                if(exercise(reset,phase,next))ok++;else System.err.printf("failed %s %s next=%s%n",reset,phase,next);
            }
        var r=new TvPlaybackPipe();
        TvXrayStore.afterRead=()->{try{new TvXrayStore(null).clear();}catch(Exception e){throw new AssertionError(e);}};
        r.begin();Handler.drain();total++;
        if(r.host.binds==0&&r.errors==1&&r.active==null)ok++;
        System.out.printf("TV_PROFILE_RETIRE %d/%d JVM; controlled commits, queued owners, no Android%n",ok,total);
        if(ok!=total)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "ClearMedia.java"
    path.write_text(source)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "ClearMedia"], check=True)
