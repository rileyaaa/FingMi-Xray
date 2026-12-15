# SPDX-License-Identifier: GPL-3.0-only
"""Replay the TV guide entry point with real job/HTTP admission and synthetic provider calls.

The clocks use UTC. The scheduler, HTTP responses, JSON rows and LiveData are
in-memory doubles; no sockets or Android device are required.
"""
from pathlib import Path
import re
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"


def methods(code, *names):
    blocks = []
    for name in names:
        found = re.findall(
            r"(?ms)^    (?:(?:private|public|static|final|protected) )*[\w.$]+(?:<[^>\n]+>)? " + name
            + r"\([^{}]*\) \{.*?^    \}", code)
        assert found, name
        blocks.extend(found)
    return "\n".join(blocks)


def body(path):
    return (base / path).read_text(encoding="utf-8")


api = body("api/LiveApi.java")
model = body("model/LiveViewModel.java")
leases = body("playback/live/LiveSourceAdmission.java")
channel = body("bean/Channel.java")
date = re.search(r"(?m)^    public static final DateTimeFormatter DATE = .+;$",
                 body("utils/Formatters.java")).group()
extra = ("getPlaybackEpg", "publishPlaybackEpg", "sameGuideRows") if "void getPlaybackEpg(" in api else ()
progress_record = re.search(r"(?m)^    private record GuidePublication\(.+\) \{\}$", api)
source = """
import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;
import java.time.*;
import java.time.format.*;
import java.io.*;
class GuideProgress {
    @interface NonNull {}
    static """ + leases[leases.index("public final class LiveSourceAdmission"):] + """
    static class Formatters {""" + date + """}
    static final LocalDate TODAY=LocalDate.now(ZoneOffset.UTC);
    static String day(int n){return TODAY.plusDays(n).format(Formatters.DATE);}
    static final long MIDNIGHT=TODAY.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli();
    static long now=MIDNIGHT+100;
    static int mutations;
    record EpgData(String label,long getStartTime,long getEndTime){}
    record Epg(String getKey,String getDate,List<EpgData> getList){
        Epg(){this("","",List.of());}
        static Epg create(String key,String date){return new Epg(key,date,new ArrayList<>());}
        boolean equal(String date){return getDate.equals(date);}
        Epg selected(){mutations++;return this;}
        int getInRange(){
            for(int n=0;n<getList.size();n++)
                if(getList.get(n).getStartTime()<=now && now<getList.get(n).getEndTime())return n;
            return -1;
        }
        void setList(List<EpgData> rows){getList.addAll(rows);}
        static Epg objectFrom(String body,String key,String date,ZoneId zone){
            if(body.isEmpty())return new Epg();
            long midnight=LocalDate.parse(date).atStartOfDay(zone).toInstant().toEpochMilli();
            Epg p=create(key,date);
            if(body.equals("RANGE")){
                p.getList.add(new EpgData("FIRST",midnight,midnight+1_000));
                p.getList.add(new EpgData("SECOND",midnight+1_000,midnight+2_000));
                return p;
            }
            p.getList.add(new EpgData(body,body.equals("OVERLAP") ? midnight+82_800_000 : midnight,
                                     body.equals("OVERLAP") ? midnight+90_000_000 : midnight+3_600_000));
            return p;
        }
        List<String> titles(){return getList.stream().map(EpgData::label).toList();}
    }
    static class Channel {
        List<Epg> dataList;
        String getTvgId(){return "same-station";}
        String getEpg(){return "https://fixture.invalid/guide/{date}";}
    """ + methods(channel, "getData", "getDataList", "setData") + """
    }
    static class okhttp3 {
        record Request(String url) {
            static class Builder {
                String url;
                Builder url(String value){url=value;return this;}
                Request build(){return new Request(url);}
            }
        }
        record Call(Client client,String day) implements AutoCloseable {
            interface Factory {Call newCall(Request request);}
            Call execute() throws IOException {
                client.before.accept(day);
                if (Thread.currentThread().isInterrupted()) throw new IOException("fixture timeout");
                return this;
            }
            boolean isSuccessful(){return true;}
            Call body(){return this;}
            String string(){return client.content.getOrDefault(day,"");}
            void cancel(){client.cancelled++;}
            public void close(){}
        }
    }
    static class Client implements okhttp3.Call.Factory {
        final List<String> requests=new ArrayList<>();
        final Map<String,String> content=new HashMap<>();
        Consumer<String> before=ignored->{};
        int cancelled;
        public okhttp3.Call newCall(okhttp3.Request request){
            final String prefix="https://fixture.invalid/guide/";
            if (!request.url().startsWith(prefix)) throw new AssertionError("unowned route");
            String day=request.url().substring(prefix.length());
            requests.add(day);
            return new okhttp3.Call(this,day);
        }
    }
    static class OkHttp {static String string(String uri){throw new AssertionError("unscoped HTTP");}}
    static class Live{}
    static class LiveApi {
        static boolean parseXml(Live l,okhttp3.Call.Factory f){return false;}
    """ + (progress_record.group() if progress_record else "") + "\n" + methods(
        api, "getEpg", "guideBody", "fetchEpgDay", "hasDay", *extra) + """
    }
    static class App {
        static final Queue<Runnable> main=new ArrayDeque<>();
        static void post(Runnable r){main.add(r);}
        static void drain(){while(!main.isEmpty())main.remove().run();}
    }
    // Explicitly advance the worker before the UI; old terminal delivery uses
    // the same task-id suppression as the real ViewModelTaskRunner.
    enum TaskType {XML,EPG;final int timeout=5000;}
    static class Tasks {
        int generation;
        void cancel(TaskType t){if(t==TaskType.EPG)generation++;}
        <R> void execute(TaskType t,int timeout,Callable<R> job,Consumer<R> done,Consumer<Throwable> failed,Executor ui){
            int id=++generation;
            try {
                R result=job.call();
                if(Thread.currentThread().isInterrupted())throw new TimeoutException();
                ui.execute(()->{if(id==generation)done.accept(result);});
            } catch (Exception e) {
                ui.execute(()->{if(id==generation)failed.accept(e);});
            } finally {Thread.interrupted();}
        }
    }
    static class Signal<T> {
        final List<T> values=new ArrayList<>();
        void setValue(T item){values.add(item);}
    }
    static class Model {
        final Tasks tasks=new Tasks();
        final ZoneId zoneId=ZoneOffset.UTC;
        final Signal<Boolean> xml=new Signal<>();
        final Signal<Epg> epg=new Signal<>();
    """ + model[model.index("    private GuideCalls playbackXml"):model.index("    @Override\n    public void getUrl(")] + """
        List<List<String>> titles(){return epg.values.stream().map(Epg::titles).toList();}
    }
    final Model m=new Model();
    final Channel channel=new Channel();
    final Client client=new Client();
    final LiveSourceAdmission.Owner owner=new LiveSourceAdmission.Owner();
    final LiveSourceAdmission.Ticket ticket=owner.replace(false);
    void run(){
        m.beginPlaybackGuide(ticket);
        m.getPlaybackEpg(channel,ticket,client);
        App.drain();
    }
    static int total,fail;
    static void check(boolean ok,String name){total++;if(!ok){fail++;System.out.println("FAIL "+name);}}
    void slowAdjacent(int slow,boolean cached,boolean timeout) {
        final String description=slow+"/"+cached+"/"+timeout;
        if(cached)channel.setData(Epg.objectFrom("TODAY",channel.getTvgId(),day(0),ZoneOffset.UTC));
        else client.content.put(day(0),"TODAY");
        client.before=date->{
            if(!date.equals(day(slow)))return;
            App.drain();
            check(m.titles().equals(List.of(List.of("TODAY"))),"show today before adjacent "+description);
            if(timeout)Thread.currentThread().interrupt();
        };
        int before=mutations;
        run();
        check(mutations==before,"worker does not replace TV replay selections "+description);
        if(timeout)check(client.cancelled==client.requests.size(),"timeout closes owned calls "+description);
        List<String> expected=new ArrayList<>();
        if(!cached)expected.add(day(0));
        expected.add(day(-1));
        if(slow!= -1 || !timeout)expected.add(day(1));
        check(client.requests.equals(expected),"request order and cancellation "+description);
        check(m.titles().equals(List.of(List.of("TODAY"))),"no duplicate or erasure "+description);
    }
    void merge(boolean hasToday,boolean timeout){
        if(hasToday)client.content.put(day(0),"TODAY");
        client.content.put(day(-1),"OVERLAP");
        var expected=hasToday?List.of(List.of("TODAY"),List.of("OVERLAP","TODAY")):List.of(List.of("OVERLAP"));
        client.before=date->{
            if(!date.equals(day(1)))return;
            App.drain();
            check(m.titles().equals(expected),"previous-day overlap before tomorrow "+hasToday);
            if(timeout)Thread.currentThread().interrupt();
        };
        run();
        check(m.titles().equals(expected),"previous-day overlap retained "+hasToday+"/"+timeout);
    }
    void replace(String mode){
        var b=new Channel();
        var next=new Client();
        client.content.put(day(0),"OLD");
        next.content.put(day(0),"NEW");
        m.beginPlaybackGuide(ticket);
        m.getPlaybackEpg(channel,ticket,client); // old results queued, not yet drawn
        switch(mode) {
            case "refresh" -> m.getPlaybackEpg(b,ticket,next);
            case "replace" -> {
                var newTicket=owner.replace(false);
                m.beginPlaybackGuide(newTicket);
                m.getPlaybackEpg(b,newTicket,next);
            }
            case "cancel" -> m.cancelPlaybackGuide(ticket);
            case "retire" -> owner.retire();
            default -> throw new AssertionError(mode);
        }
        App.drain();
        check(m.titles().equals(mode.equals("refresh")||mode.equals("replace")?List.of(List.of("NEW")):List.of()),
                "queued UI generation "+mode);
    }
    void nextProgram(){
        client.content.put(day(0),"RANGE");
        client.before=date->{
            if(date.equals(day(-1))){
                App.drain();
                check(m.epg.values.size()==1 && m.epg.values.get(0).getInRange()==0,"before schedule boundary");
                now=MIDNIGHT+1_000;
            }
            if(date.equals(day(1))){
                App.drain();
                check(m.epg.values.size()==2 && m.epg.values.get(1).getInRange()==1,"same rows, second programme");
            }
        };
        try {
            run();
            check(m.epg.values.size()==2,"one delivery per programme");
        } finally {now=MIDNIGHT+100;}
    }
    void empty(){
        run();
        check(m.titles().equals(List.of(List.of())) && m.epg.values.get(0).getKey().equals(channel.getTvgId()),
                "no false previous/current rows when every response is empty");
    }
    void mobile(){
        client.content.put(day(0),"TODAY");
        check(LiveApi.getEpg(channel,ZoneOffset.UTC,client).titles().equals(List.of("TODAY"))
                && client.requests.equals(List.of(day(-1),day(0),day(1))),"non-TV fetch order and terminal result unchanged");
    }
    public static void main(String[] args){
        for(int n:List.of(-1,1))for(boolean cached:List.of(false,true))for(boolean timeout:List.of(false,true))
            new GuideProgress().slowAdjacent(n,cached,timeout);
        for(boolean today:List.of(false,true))for(boolean timeout:List.of(false,true))
            new GuideProgress().merge(today,timeout);
        for(String mode:List.of("refresh","replace","cancel","retire"))new GuideProgress().replace(mode);
        new GuideProgress().nextProgram();
        new GuideProgress().empty();
        new GuideProgress().mobile();
        System.out.printf("TV_GUIDE_PROGRESS %d/%d JVM; projected LiveViewModel and LiveApi; staged provider and UI%n",
                          total-fail,total);
        if(fail>0)throw new AssertionError(fail);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "GuideProgress.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-encoding", "UTF-8", "-d", tmp, str(path)], check=True)
    subprocess.run(["java", "-cp", tmp, "GuideProgress"], check=True)
