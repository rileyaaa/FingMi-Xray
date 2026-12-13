# SPDX-License-Identifier: GPL-3.0-only
"""Project the real Leanback EPG, cache, list and playback-owner methods.
Views, workers, service connection and player are in-memory test doubles.
"""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
tv = src / "leanback/java/com/fongmi/android/tv/ui"
base = src / "main/java/com/fongmi/android/tv"
activity = tv / "activity/LiveActivity.java"


def methods(path, *names):
    java = path.read_text(encoding="utf-8")
    chunks = []
    for name in names:
        hits = re.findall(r"(?ms)^    (?:public |protected |private )?(?:static )?[\w<>]+ "
                          + name + r"\([^\n]*\) \{.*?^    \}", java)
        if not hits:
            raise ValueError((path.name, name))
        chunks.extend(hits)
    return "\n".join(chunks)


def projection():
    extra = ["schedule"] if "private Epg schedule(" in activity.read_text(encoding="utf-8") else []
    return """
import java.util.*;
import java.time.*;
import java.time.format.DateTimeFormatter;
class TvEpgRows {
    @interface Nullable {}
    static class TextUtils { static boolean isEmpty(String s) { return s==null || s.isEmpty(); } }
    static class Formatters { static final DateTimeFormatter DATE=DateTimeFormatter.ISO_LOCAL_DATE; }
    static class EpgData {
        String title, start, end; boolean selected; long startTime,endTime;
""" + methods(base / "bean/EpgData.java", "getTitle", "getStart", "getEnd", "getStartTime", "getEndTime",
              "isSelected", "setSelected", "isInRange", "equals", "hashCode") + """
    }
    static class Epg {
        String key,date; List<EpgData> list;
""" + methods(base / "bean/Epg.java", "create", "getKey", "setKey", "getDate", "setDate", "equal",
              "getList", "setList", "getEpgData", "getSelected", "getInRange", "selected") + """
    }
    static class Group {}
    static class Channel {
        Group group; String name,number,tvgId,tvgName,epg; boolean epgFromLive; List<Epg> dataList;
""" + methods(base / "bean/Channel.java", "getName", "getNumber", "getTvgId", "getTvgName", "getEpg",
              "getGroup", "hasEpgOverride", "getData", "getDataList", "setData", "equals", "hashCode") + """
    }
""" + methods(base / "api/parser/EpgParser.java", "bindEpg") + """
    static class Adapter {
        List<EpgData> mItems=new ArrayList<>();
        void notifyDataSetChanged(){}
""" + methods(tv / "adapter/EpgDataAdapter.java", "get", "addAll", "clear", "getItemCount") + """
    }
    static class View {
        static final int VISIBLE=0,GONE=8; int visible=GONE,position=-2;
        void setVisibility(int n){visible=n;} void requestFocus(){} void setSelectedPosition(int i){position=i;}
    }
    static class Binding { View epgData=new View(),channel=new View(),group=new View(); }
    static class App { static void post(Runnable r,long delay){} }
    static class PlayerManager {
        int reads;
        long getPosition(){reads++; return 123;}
        String getKey(){return "owned";}
    }
    static class Service {
        PlayerManager manager=new PlayerManager(); boolean bound=true;
        PlayerManager player(){return manager;}
        boolean ownsBinding(Object callback){return bound;}
    }
    static class C { static final long TIME_UNSET=-1; }
    static class Web { long getVideoPosition(){return 456;} }
    static class Live {
        EpgData selected,metadata; long position;
        void selectEpg(EpgData item,long p){selected=item;position=p;}
        void onEpgChanged(EpgData data){metadata=data;}
    }
    static class VM { ZoneId getZoneId(){return ZoneId.systemDefault();} }
    VM host=new VM();
""" + methods(base / "playback/live/LivePlaybackController.java", "getCurrentEpgData", "getNextEpgData") + """
    Group mGroup=new Group(); Channel mChannel;
    VM mViewModel=new VM(); Live mLive=new Live();
    Binding mBinding=new Binding(); Adapter mEpgDataAdapter=new Adapter(); Runnable mR0;
    Service mService=new Service(); Web webView=new Web(); String mPlaybackKey="owned";
    boolean playbackReplaced,finishing,destroyed,web;
    boolean isFinishing(){return finishing;} boolean isDestroyed(){return destroyed;}
    boolean isWebPlaybackActive(){return web;}
    Object getNavigationCallback(){return this;}
    void setWidth(Epg day){} void setArtwork(){} void showInfo(){} void cancelLiveInput(){}
""" + methods(base / "ui/activity/PlaybackActivity.java", "player", "isPlaybackCurrent", "isBindingOwner",
              "isOwner", "getActivePlaybackPosition") + "\n" + methods(
        activity, "renderChannelSelection", "getPlayerPosition", "getPlaybackKey", "showEpg",
        "onEpgLoaded", r"onItemClick(?=\(EpgData )", *extra) + """

    Channel channel(String id) {
        Channel c=new Channel(); c.name=id; c.tvgId="same.id"; c.group=mGroup; return c;
    }
    Epg day(int size,int cursor, int shift) {
        Epg day=Epg.create("same.id",LocalDate.now().plusDays(shift).toString());
        for(int i=0;i<size;i++){
            EpgData d=new EpgData();d.title="show"+i;d.start="10:00";d.end="10:30";d.selected=i==cursor;
            day.list.add(d);
        }
        return day;
    }
    static void complete(Thread writer) {
        try { writer.join(3000); }
        catch (InterruptedException e) { throw new AssertionError(e); }
        if (writer.isAlive()) throw new AssertionError("schedule writer stalled");
    }

    // Publish XMLTV in the middle of the real Channel.getData day lookup.
    // The writer cannot finish until the controller lets go of the channel.
    void overlap(boolean nextProgram) {
        Channel c=channel("overlap");
        Epg initial=day(2,0,0), replacement=day(1,0,0);
        EpgData old=initial.list.get(1), fresh=replacement.list.get(0);
        old.startTime=fresh.startTime=System.currentTimeMillis()-30000;
        old.endTime=fresh.endTime=System.currentTimeMillis()+30000;
        Thread reader=Thread.currentThread();
        Thread writer=new Thread(() -> bindEpg(c,Map.of(replacement.date,replacement)));
        Epg probe=new Epg() {
            boolean first=true;
            @Override public boolean equal(String date) {
                if (Thread.currentThread()==reader && first) {
                    first=false;
                    writer.start();
                    if (!Thread.holdsLock(c)) complete(writer);
                }
                return super.equal(date);
            }
        };
        probe.date=initial.date; probe.key=initial.key; probe.list=initial.list;
        c.setData(probe);
        EpgData got=null;
        try {
            got=nextProgram?getNextEpgData(c):getCurrentEpgData(c);
        } catch(ConcurrentModificationException changed) {
            System.err.println("concurrent day replacement, next="+nextProgram);
        }
        complete(writer);
        check(got==old && getCurrentEpgData(c)==fresh,"old or new day intact, next="+nextProgram);
    }

    boolean xmlLocked;
    static int total,bad;
    static void check(boolean ok,String name){total++;if(!ok){bad++;System.out.println("FAIL "+name);}}
    void run(){
        overlap(false);
        overlap(true);
        Channel a=channel("A"),b=channel("B");
        Epg first=day(1,0,0),next=day(3,2,0);
        a.setData(first); b.setData(next);
        EpgData old=first.list.get(0),current=next.list.get(0);
        check(old!=current && old.equals(current),"equal labels, distinct request targets");
        renderChannelSelection(a);onEpgLoaded(first);showEpg(a);
        check(mEpgDataAdapter.get(0)==old && mBinding.epgData.position==0,"first day");
        renderChannelSelection(b);
        showEpg(b); // B is cached; its worker has not delivered yet.
        check(mEpgDataAdapter.getItemCount()==3 && mEpgDataAdapter.get(0)==current &&
              mBinding.epgData.position==2,"warm switch never shows A rows at B position");
        onEpgLoaded(next);
        check(mLive.metadata==next.list.get(2),"current metadata");
        onEpgLoaded(first); // Older LiveData result already queued with the same tvg-id.
        check(mLive.metadata==next.list.get(2) && mEpgDataAdapter.get(0)==current,"late same-key callback");
        onItemClick(old);
        check(mLive.selected==null && mService.manager.reads==0,"detached row click cannot seek B");
        onEpgLoaded(next);
        onItemClick(current);
        check(mLive.selected==current && mLive.position==123,"valid native catch-up");
        for(int i=0;i<6;i++){
            mLive.selected=null;
            Service saved=mService; int reads=saved.manager.reads;
            if(i==0)mService=null;
            if(i==1)saved.bound=false;
            if(i==2)playbackReplaced=true;
            if(i==3)mPlaybackKey="other";
            if(i==4)finishing=true;
            if(i==5)destroyed=true;
            boolean threw=false;
            try{onItemClick(current);}catch(NullPointerException disconnected){threw=true;}
            check(!threw && mLive.selected==null && saved.manager.reads==reads,"stale service/owner "+i);
            mService=saved;saved.bound=true;playbackReplaced=finishing=destroyed=false;mPlaybackKey="owned";
        }
        web=true;onItemClick(current);
        check(mLive.selected==current && mLive.position==456,"web playback position");
        mLive.selected=null;mService.bound=false;onItemClick(current);
        check(mLive.selected==null,"web player no longer bound");
        web=false;mService.bound=true;
        Epg replacement=day(2,-1,0);
        Map<String,Epg> xml=new LinkedHashMap<>(){
            @Override public Collection<Epg> values(){xmlLocked=Thread.holdsLock(b);return super.values();}
        };
        xml.put(replacement.date,replacement);
        check(bindEpg(b,xml) && xmlLocked,"XMLTV swap shares the JSON/UI channel monitor");
        onEpgLoaded(replacement);showEpg(b);
        check(mBinding.epgData.position==0 && replacement.getSelected()==-1,"schedule gap, focus only");
        onItemClick(current); check(mLive.selected==null,"superseded same-channel rows");
        Epg yesterday=day(1,0,-1);EpgData overlap=yesterday.list.get(0);
        long midnight=LocalDate.now().atStartOfDay(ZoneId.systemDefault()).toInstant().toEpochMilli();
        overlap.startTime=midnight-1000;overlap.endTime=midnight+1000;
        b.setData(yesterday);onEpgLoaded(b.getData());showEpg(b);onItemClick(overlap);
        check(mLive.selected==overlap && mEpgDataAdapter.getItemCount()==3,"overnight row in reassembled schedule");
        mChannel=null;mLive.selected=null;onItemClick(overlap);
        check(mLive.selected==null,"detached channel");
    }
    public static void main(String[] args){
        for(String zone:List.of("UTC","Asia/Taipei","America/New_York")){
            TimeZone.setDefault(TimeZone.getTimeZone(zone));
            new TvEpgRows().run();
        }
        System.out.printf("TV_EPG_OWNER %d/%d JVM checks%n",total-bad,total);
        if(bad!=0)throw new AssertionError(bad);
    }
}
"""


with tempfile.TemporaryDirectory() as tmp:
    java = Path(tmp) / "TvEpgRows.java"
    java.write_text(projection(), encoding="utf-8")
    subprocess.run(["java", str(java)], check=True, timeout=30)
