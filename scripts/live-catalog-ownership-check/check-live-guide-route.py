# SPDX-License-Identifier: GPL-3.0-only
"""TV guide admission, actual HTTP owner and UI delivery. Inert clients, no network or Android."""
from pathlib import Path
import re
import tempfile
import subprocess

root = Path(__file__).resolve().parents[2]
main = root / "app/src/main/java/com/fongmi/android/tv"
activity = (root / "app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java").read_text()
model = (main / "model/LiveViewModel.java").read_text()
api = (main / "api/LiveApi.java").read_text()
admission = (main / "playback/live/LiveSourceAdmission.java").read_text()
controller = (main / "playback/live/LivePlaybackController.java").read_text()


def methods(text, *names):
    blocks = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:private|public) [^{}\n]+\b" + name + r"\([^\n]*\) \{.*?^    \}", text)
        if not found:
            raise ValueError(name)
        blocks += found
    return "\n".join(blocks)


# The compiler projection intentionally doesn't invoke the Android UI, parser, or player.
if any(token in activity for token in ("mViewModel.parseXml(", "mViewModel.getEpg(")):
    raise AssertionError("Unowned guide launch in TV Activity")
if "else openGuide(lease, calls);" not in activity or "else openGuide(held, calls);" not in activity:
    raise AssertionError("Both direct media and held pointers require successful player installation")
if "task.threads(1).resume(false).get(calls);" not in (main / "api/parser/EpgParser.java").read_text():
    raise AssertionError("Missing XML download owner")

code = """
import java.util.*;
import java.util.function.*;
import java.util.concurrent.*;
import java.time.*;
import java.io.*;
class Guide {
    @interface NonNull {}
    static """ + admission[admission.index("public final class LiveSourceAdmission"):] + """
    static class okhttp3 {
        record Request(String url) {
            static class Builder {
                String url;
                Builder url(String url){this.url=url;return this;}
                Request build(){return new Request(url);}
            }
        }
        static class Call implements AutoCloseable {
            interface Factory {Call newCall(Request request);}
            boolean canceled,fail;
            Call execute() throws IOException {if(canceled||fail)throw new IOException();return this;}
            boolean isSuccessful(){return !canceled;}
            Call body(){return this;} String string(){return "fixture";}
            void cancel(){canceled=true;}
            public void close(){}
        }
    }
    static class Client implements okhttp3.Call.Factory {
        final List<okhttp3.Call> calls=new ArrayList<>();
        boolean fail;
        @Override public okhttp3.Call newCall(okhttp3.Request request) {
            var call=new okhttp3.Call();call.fail=fail;calls.add(call);return call;
        }
        int count(){return calls.size();}
        boolean retired(){return calls.stream().allMatch(c->c.canceled);}
    }
    static class OkHttp {
        static final Client direct=new Client();
        static Client client(){return direct;}
        static String string(String url){throw new AssertionError("unowned JSON");}
    }
    static class EpgParser {
        static void start(Live l,String url,okhttp3.Call.Factory f) throws IOException {
            f.newCall(new okhttp3.Request(url)).execute();
        }
    }
    static class Live {List<String> getEpgXml(){return List.of("guide.xml");}}
    static class Channel {
        int logos;
        String getShow(){return "station";}
        String getLogo(){return "logo";}
        void loadLogo(Guide g){logos++;}
    }
    record Epg() {}
    record EpgData() {}
    record MediaMetadata(String logo) {}
    static class MediaItemFactory {
        static MediaMetadata buildLiveMetadata(String name,EpgData data,String logo){return new MediaMetadata(logo);}
    }
    record LivePlayRequest(Channel selected, boolean scoped) {
        boolean matches(Channel item){return selected==item;}
    }
    static class LiveApi {
""" + methods(api,"parseXml","startXml","guideBody") + """
        static Epg getEpg(Channel c,ZoneId zone,okhttp3.Call.Factory f) {
            for (int i=0;i<3;i++) guideBody("day"+i,f);
            return new Epg();
        }
        static void getPlaybackEpg(Channel c,ZoneId zone,okhttp3.Call.Factory f,Consumer<Epg> publish) {
            publish.accept(getEpg(c,zone,f));
        }
    }
    enum TaskType {XML,EPG;int timeout;}
    static class App {static void post(Runnable r){r.run();}}
    static class Tasks {
        void cancel(TaskType type){}
        <R> void execute(TaskType t,int timeout,Callable<R> job,Consumer<R> done,Consumer<Throwable> err,Executor ui){
            try {var v=job.call();ui.execute(()->done.accept(v));}catch(Exception e){throw new AssertionError(e);}
        }
    }
    static class Signal {void setValue(Object ignored){}}
    static class Model {
        Tasks tasks=new Tasks();
        ZoneId zoneId=ZoneId.systemDefault();
        Signal xml=new Signal(), epg=new Signal();
""" + model[model.index("    private GuideCalls playbackXml"):model.index("    @Override\n    public void getUrl(")] + """
    }
    static class Glide {static Guide with(Guide g){return g;}}
    final Guide mBinding=this, widget=this, logo=this, mChannelAdapter=this, fingmiPipe=this, host=this;
    Live mRouteCatalog=new Live(), mParsedGuide, home=mRouteCatalog;
    Channel mChannel=new Channel();
    LivePlayRequest mGuideRequest;
    okhttp3.Call.Factory mGuideCalls;
    LiveSourceAdmission.Owner liveSources=new LiveSourceAdmission.Owner();
    final Model mViewModel=new Model();
    boolean allowed, destroyed, finishing, bound=true, valid=true;
    int artwork;
    boolean isDestroyed(){return destroyed;}
    boolean isFinishing(){return finishing;}
    boolean isBindingOwner(){return bound;}
    boolean canResume(okhttp3.Call.Factory f){return valid;}
    Live getHome(){return home;}
    void clear(Guide g){} void setImageDrawable(Object d){}
    void allowLogos(boolean yes){allowed=yes;}
    void discardUncommittedPointer(){}
    void setArtwork(){artwork++;}
    void clearArtwork(){artwork=0;}
    LiveSourceAdmission.Ticket captureLiveSource(LivePlayRequest r){
        retireLiveSource();
        return liveSources.replace(r.scoped());
    }
""" + methods(activity, "ownsGuide","allowLiveArtwork","refreshGuide","admitLiveSource","hideGuide",
              "openGuide","retireLiveSource").replace("com.github.catvod.net.OkHttp","OkHttp") + \
    methods(controller,"buildPlaybackMetadata") + """
    static int tests;
    static void check(boolean result){if(!result)throw new AssertionError("check "+tests);tests++;}
    void run(String mode,boolean prior) {
        var direct=OkHttp.direct;direct.calls.clear();
        if(prior) {
            admitLiveSource(new LivePlayRequest(mChannel,false));
            check(direct.count()==4 && mChannel.logos==1 && artwork==1 && allowed);
        }
        var next=mChannel=new Channel();
        var ticket=admitLiveSource(new LivePlayRequest(next,true));
        int before=direct.count();
        refreshGuide();
        check(direct.retired() && !allowed && artwork==0 && next.logos==0 && !ownsGuide());
        check(buildPlaybackMetadata(next,null).logo().isEmpty());
        var scoped=new Client();
        switch(mode) {
            case "expired" -> retireLiveSource();
            case "channel" -> mChannel=new Channel();
            case "feed" -> home=new Live();
            case "destroy" -> destroyed=true;
            case "exit" -> finishing=true;
            case "lost" -> bound=false;
            case "retired" -> valid=false;
            case "error" -> scoped.fail=true;
            case "replace" -> admitLiveSource(new LivePlayRequest(next,true));
        }
        openGuide(ticket,scoped);
        refreshGuide();
        check(direct.count()==before && !allowed && artwork==0 && next.logos==0);
        boolean active=mode.equals("ok")||mode.equals("error");
        check(scoped.count()==(active?7:0) && ownsGuide()==active);
        check(buildPlaybackMetadata(next,null).logo().isEmpty());
        if(active) {
            var worker=mViewModel.playbackEpg;
            retireLiveSource();
            check(scoped.retired() && !ownsGuide());
            try {worker.newCall(new okhttp3.Request("late"));throw new AssertionError("accepted after close");}
            catch(CancellationException good){check(scoped.count()==7);}
        }
        destroyed=finishing=false;bound=valid=true;home=mRouteCatalog;
        admitLiveSource(new LivePlayRequest(mChannel,false));
        mViewModel.cancelPlaybackGuide(ticket);
        var foreign = new LiveSourceAdmission.Owner().replace(true);
        mViewModel.getPlaybackEpg(mChannel,foreign,scoped);
        mViewModel.parsePlaybackXml(mRouteCatalog,foreign,scoped);
        check(scoped.count()==(active?7:0));
        check(direct.count()==before+4 && !direct.retired() && allowed && artwork==1);
        check(buildPlaybackMetadata(mChannel,null).logo().equals("logo"));
        retireLiveSource();
        check(direct.retired());
    }
    public static void main(String[] args) {
        for(String mode:List.of("ok","expired","channel","feed","destroy","exit","lost","retired","error","replace"))
            for(boolean prior:List.of(false,true))new Guide().run(mode,prior);
        System.out.println("TV_LIVE_GUIDE_ROUTE "+tests+"/"+tests+" JVM; 20 handoffs, controlled clients, no network");
    }
}
"""
with tempfile.TemporaryDirectory() as temp:
    source = Path(temp) / "Guide.java"
    source.write_text(code)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-encoding", "UTF-8", "-d", temp, str(source)], check=True)
    subprocess.run(["java", "-cp", temp, "Guide"], check=True)
