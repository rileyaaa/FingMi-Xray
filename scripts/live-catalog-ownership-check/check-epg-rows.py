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
    controller = base / "playback/live/LivePlaybackController.java"
    recovery = ["restoreCatchupSelection"] if "void restoreCatchupSelection(" in controller.read_text() else []
    if "void selectGuideItem(" in controller.read_text():
        recovery.append("selectGuideItem")
    if "boolean canResumePosition(" in controller.read_text():
        recovery.extend(("deferPlaybackInstall", "canResumePosition"))
    slots = ["sameAiring"] if "boolean sameAiring(" in (base / "bean/EpgData.java").read_text() else []
    extra = ["schedule"] if "private Epg schedule(" in activity.read_text(encoding="utf-8") else []
    formatters = (base / "utils/Formatters.java").read_text(encoding="utf-8")
    fields = re.findall(r"(?m)^    public static final DateTimeFormatter (?:DATE|EPG_DT_SHORT|EPG_DT_LONG) = .+;$", formatters)
    return """
import java.util.*;
import java.time.*;
import java.time.format.DateTimeFormatter;
class TvEpgRows {
    @interface Nullable {}
    @interface NonNull {}
    static class TextUtils { static boolean isEmpty(String s) { return s==null || s.isEmpty(); } }
    static class Formatters {""" + "\n".join(fields) + """}
    static class EpgData {
        String title, start, end; boolean selected; long startTime,endTime;
        void trans(){}
""" + methods(base / "bean/EpgData.java", "getTitle", "getStart", "getEnd", "getStartTime", "getEndTime",
              "isSelected", "setSelected", "isInRange", "setStartTime", "setEndTime", "checkDay", "equals", "hashCode", *slots) + """
    }
    static class Epg {
        String key,date; List<EpgData> list;
""" + methods(base / "bean/Epg.java", "create", "getKey", "setKey", "getDate", "setDate", "equal",
              "getList", "setList", "getEpgData", "getSelected", "getInRange", "selected",
              "setTime", "applyTime", "parseEpgTime") + """
    }
    record Group() {String getName(){return "G";} boolean isKeep(){return false;}}
    static class Channel {
        private final Object scope=new Object();
        Object manualPlaybackScope(){return scope;}
        boolean hasCatchup(){return true;}
        boolean isRtsp(){return false;}
        int getIndex(){return 0;}
        String getCurrent(){return "https://fixture.invalid/guide";}
        Group group; String name,number,tvgId,tvgName,epg; boolean epgFromLive; List<Epg> dataList;
""" + methods(base / "bean/Channel.java", "getName", "getNumber", "getTvgId", "getTvgName", "getEpg",
              "getGroup", "hasEpgOverride", "getData", "getDataList", "setData", "equals", "hashCode") + """
    }
""" + methods(base / "api/parser/EpgParser.java", "bindEpg") + """
    static class Adapter {
        List<EpgData> mItems=new ArrayList<>();
        void notifyDataSetChanged(){}
        int updated;
        void notifyItemChanged(int index,Object payload){updated++;}
""" + methods(tv / "adapter/EpgDataAdapter.java", "get", "addAll", "clear", "getItemCount", "setSelected", "updateSelection") + """
    }
    static class View {
        static final int VISIBLE=0,GONE=8; int visible=GONE,position=-2,focusRequests;
        void setVisibility(int n){visible=n;} int getVisibility(){return visible;} void requestFocus(){focusRequests++;}
        void setSelectedPosition(int i){position=i;} int getSelectedPosition(){return position;}
    }
    static class Widget { final View digital=new View(); }
    static class Binding {
        final View epgData=new View(),channel=new View(),group=new View(),recycler=new View();
        final Widget widget=new Widget();
    }
    static class Input {
        int callbacks,stationChanges;
        void onChannelSelection(boolean changed){callbacks++;if(changed)stationChanges++;}
    }
    static class Rows {
        int size=1;
        int getItemCount(){return size;}
    }
    static class App { static void post(Runnable r,long delay){} }
    static class PlayerManager {
        int reads;
        boolean live=true;
        boolean isLive(){return live;}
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
    static class MediaMetadata {}
    static public class LivePlaybackState""" + (base / "playback/live/LivePlaybackState.java").read_text().split(
        "public class LivePlaybackState", 1)[1] + """
    class Live extends Catchup {
        EpgData selected,metadata; long position;
        public boolean selectEpg(EpgData item,long p){
            selected=item;position=p;return super.selectEpg(item,p);
        }
        void onEpgChanged(EpgData data){metadata=data;}
    }
    static public final class LivePlayRequest""" + (base / "playback/live/LivePlayRequest.java").read_text().split(
        "public final class LivePlayRequest", 1)[1] + """
    boolean activeSession=true;
    boolean hasActivePlaybackSession(){return activeSession;}
    static class LiveConfig {
        static LiveConfig get(){return new LiveConfig();}
        void setKeep(Channel channel){}
    }
    ZoneId getZoneId(){return ZoneId.systemDefault();}
    static class Feed {
        static class okhttp3 {static class Call {interface Factory{}}}
        static void fetchEpgDay(Channel c,ZoneId z,int day,okhttp3.Call.Factory calls){}
""" + methods(base / "api/LiveApi.java","getEpg") + """
    }
    class Catchup {
        final TvEpgRows host=TvEpgRows.this;
        final LivePlaybackState state=new LivePlaybackState();
        LivePlayRequest last;
        int requests,changes;
        boolean allowChange;
        void nextChannel(){if(!allowChange)throw new AssertionError("unexpected channel change");changes++;}
        void requestPlayback(LivePlayRequest request,boolean progress){last=request;requests++;}
""" + methods(controller, "selectEpg", "requestCatchup","playNextProgram","playbackEnded","refresh","requestLive",
              "getCurrentEpgData","getNextEpgData","isResolvedCatchup",*recovery) + """
    }
    static class VM { ZoneId getZoneId(){return ZoneId.systemDefault();} }
    EpgData getNextEpgData(Channel c){return ((Catchup)mLive).getNextEpgData(c);}
    EpgData getCurrentEpgData(Channel c){return ((Catchup)mLive).getCurrentEpgData(c);}
    Group mGroup=new Group(); Channel mChannel;
    final Input mInput=new Input();
    final Rows mChannelAdapter=new Rows(),mGroupAdapter=new Rows();
    boolean windowFocus=true;
    boolean hasWindowFocus(){return windowFocus;}
    static boolean isVisible(View v){return v.getVisibility()==View.VISIBLE;}
    List<Channel> drawerRows;
    int currentChannelRow(Channel channel){
        if(drawerRows==null)return 0;
        for(int i=0;i<drawerRows.size();i++)if(drawerRows.get(i)==channel)return i;
        return -1;
    }
    boolean ownsGuide(){return true;}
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
        activity, "isPlayerLive", "renderChannelSelection", "renderEpgSelection", "getPlayerPosition", "hasPlaybackSession", "getPlaybackKey", "showEpg",
        "onEpgLoaded", "hideEpg", r"onItemClick(?=\(EpgData )", *extra,
        *(("isPlayingChannelRow",) if "boolean isPlayingChannelRow(" in activity.read_text() else ())) + """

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
    void midnightReplay(){
        Channel owner=channel("midnight");
        Epg yesterday=day(1,-1,-1), today=day(1,-1,0);
        EpgData before=yesterday.list.get(0), after=today.list.get(0);
        ZoneId zone=ZoneId.systemDefault();
        LocalDate date=LocalDate.now(zone);
        before.start=after.start="23:30"; before.end=after.end="00:30";
        before.startTime=date.minusDays(1).atTime(23,30).atZone(zone).toInstant().toEpochMilli();
        before.endTime=date.atTime(0,30).atZone(zone).toInstant().toEpochMilli();
        after.startTime=date.atTime(23,30).atZone(zone).toInstant().toEpochMilli();
        after.endTime=date.plusDays(1).atTime(0,30).atZone(zone).toInstant().toEpochMilli();
        owner.setData(yesterday);owner.setData(today);
        renderChannelSelection(owner);showEpg(owner);
        check(before.equals(after) && mEpgDataAdapter.getItemCount()==2,"same show spans two midnights");
        Catchup controller=new Catchup();controller.state.setChannel(owner);
        // Opening the guide can mark either airing as current, depending on the real clock.
        int firstChanges = (before.isSelected() ? 0 : 1) + (after.isSelected() ? 1 : 0);
        controller.selectEpg(before,100);
        check(before.isSelected() && !after.isSelected() && mEpgDataAdapter.updated==firstChanges,"only earlier date selected");
        check(controller.last.getCatchupData()==before && controller.last.getPosition()==C.TIME_UNSET,"previous airing from start");
        controller.selectEpg(after,200);
        check(!before.isSelected() && after.isSelected() && mEpgDataAdapter.updated==firstChanges+2,"only later date selected");
        check(controller.last.getCatchupData()==after && controller.last.getPosition()==C.TIME_UNSET,"no resume from other date");
        controller.selectEpg(after,300);
        check(controller.last.getPosition()==300 && mEpgDataAdapter.updated==firstChanges+2,"same airing may resume");
        EpgData copy=day(1,-1,0).list.get(0);
        copy.start=before.start;copy.end=before.end;copy.startTime=before.startTime;copy.endTime=before.endTime;
        renderEpgSelection(copy);
        check(before.isSelected() && !after.isSelected(),"equivalent replacement row");
        copy.endTime++;
        renderEpgSelection(copy);
        check(!before.isSelected() && !after.isSelected(),"different end time not the same airing");
    }
    void replayEnd(String timing,boolean republish,boolean timeline){
        mService.manager.live=timeline;
        Channel owner=channel("replay");
        Epg original=day(5,1,0), fresh=republish?day(5,-1,0):original;
        long now=System.currentTimeMillis();
        for(Epg d:List.of(original,fresh))for(int i=0;i<5;i++){
            EpgData item=d.list.get(i);
            item.startTime=now+(i-3)*120000L-60000;
            item.endTime=item.startTime+120000;
            if(i==0)item.title=d.list.get(1).title; // indistinguishable clock labels
        }
        owner.setData(original);
        renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        EpgData airing=original.list.get(1);
        mLive.state.setPlayingRequest(LivePlayRequest.catchup(owner,airing,500),"current");
        showEpg(owner);
        if(republish)bindEpg(owner,Map.of(fresh.date,fresh));
        if(timing.equals("missing"))fresh.list.get(1).endTime++;
        if(!timing.equals("untouched")){
            Epg result=Feed.getEpg(owner,getZoneId());
            if(timing.equals("delivered"))onEpgLoaded(result);
            if(timing.equals("changing"))mLive.state.setPendingRequest(LivePlayRequest.live(owner,0));
        }
        mLive.playbackEnded();
        if(timing.equals("changing")){
            check(mLive.last==null && mLive.requests==0,"pending request cannot advance");
        }else if(timing.equals("missing")){
            check(mLive.requests==1 && mLive.last!=null && !mLive.last.isCatchup() && mLive.last.getChannel()==owner
                    && mLive.last.getPosition()==C.TIME_UNSET,"changed airing cannot jump to namesake or reopen finished replay");
        }else{
            check(mLive.last!=null && mLive.last.getCatchupData()==fresh.list.get(2)
                && mLive.last.getPosition()==C.TIME_UNSET && mLive.requests==1,
                "play next from requested row "+timing+" republish="+republish);
        }
    }
    // The same airing may use HH:mm in one response and HH:mm:ss in another.
    void mixedClock(boolean seconds,boolean replaced){
        Channel owner=channel("mixed");
        Epg current=day(3,-1,0);
        Epg first=day(1,-1,0);
        String suffix=seconds?":00":"", other=seconds?"":":00";
        first.list.get(0).start="10:00"+suffix;
        first.list.get(0).end="11:00"+suffix;
        for(int i=0;i<3;i++){
            current.list.get(i).start=(10+i)+":00"+other;
            current.list.get(i).end=(11+i)+":00"+other;
        }
        if(!replaced){
            EpgData duplicate=day(1,-1,0).list.get(0);
            duplicate.start=first.list.get(0).start;
            duplicate.end=first.list.get(0).end;
            current.list.add(1,duplicate);
        }
        first.setTime(getZoneId());
        current.setTime(getZoneId());
        EpgData prior=first.list.get(0), active=current.list.get(0), next=current.list.get(current.list.size()-2);
        check(current.list.size()==3 && active.start.equals("10:00"+other),"one slot, first spelling retained");
        long shift=System.currentTimeMillis()-current.list.get(current.list.size()-1).startTime-1000;
        for(Epg guide:List.of(first,current))
            for(EpgData row:guide.list){row.startTime+=shift;row.endTime+=shift;}
        owner.setData(first);renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        mLive.state.setPlayingRequest(LivePlayRequest.catchup(owner,replaced?prior:active,7),"playing");
        owner.setData(current);
        onEpgLoaded(current.selected());
        check(active.isSelected() && current.list.stream().filter(EpgData::isSelected).count()==1,"one replay highlight");
        onItemClick(active);
        check(mLive.last!=null && mLive.last.getPosition()==123,"format-only refresh preserves position");
        mLive.playbackEnded();
        check(mLive.last!=null && mLive.last.isCatchup() && mLive.last.getCatchupData()==next
                && mLive.last.getPosition()==C.TIME_UNSET,"next programme, not duplicate or live");
    }
    void emptyReplaySlot(String label) {
        Channel owner=channel("past");
        Epg guide=day(4,-1,0);
        var rows=List.copyOf(guide.list);
        rows.get(0).end="11:00";
        rows.get(1).start="11:00";rows.get(1).end=label;
        rows.get(2).start="11:00";rows.get(2).end="12:00";
        rows.get(3).start="12:00";rows.get(3).end="13:00";
        guide.setTime(getZoneId());
        long delta=System.currentTimeMillis()-rows.get(3).startTime-60000;
        for(EpgData row:guide.list){row.startTime+=delta;row.endTime+=delta;}
        owner.setData(guide);
        renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        mLive.state.setPlayingRequest(LivePlayRequest.catchup(owner,rows.get(0),77),"earlier");
        showEpg(owner);
        mLive.playbackEnded();
        check(mEpgDataAdapter.getItemCount()==3,"empty interval not offered for replay");
        check(mLive.requests==1 && mLive.last.isCatchup() && mLive.last.getCatchupData()==rows.get(2),
                "no zero-duration catchup request between valid shows");
    }
    void durationBoundaries(){
        Epg guide=day(4,-1,0);
        var rows=List.copyOf(guide.list);
        rows.get(0).start="00:00";rows.get(0).end="24:00:00";
        rows.get(1).start="12:00";rows.get(1).end="12:00:01";
        rows.get(2).start="23:59:59";rows.get(2).end="00:00";
        rows.get(3).start="23:59:59";rows.get(3).end="24:00";
        guide.setTime(getZoneId());
        check(guide.list.equals(rows),"full day, one second, overnight and explicit next midnight");
        for(int n=1;n<4;n++)check(rows.get(n).endTime-rows.get(n).startTime==1000,"one-second replay "+n);
    }
    void overnightClock(){
        var day=day(5,-1,0);
        var rows=List.copyOf(day.list);
        for(EpgData row:rows){row.title="show";row.start="23:30";row.end="00:30";}
        rows.get(1).start="23:30:00";
        rows.get(2).end="00:30:01";
        rows.get(3).start="23:30:01";
        rows.get(4).title="other";
        day.setTime(getZoneId());
        var first=rows.get(0);
        check(day.list.equals(List.of(first,rows.get(2),rows.get(4),rows.get(3))),"overnight start ties remain stable");
        check(first.sameAiring(rows.get(1)) && !first.sameAiring(rows.get(2))
                && !first.sameAiring(rows.get(3)) && !first.sameAiring(rows.get(4)),"title and exact instants required");
    }
    void sameStart() {
        var guide=day(3,-1,0);
        guide.list.get(0).start="11:00";
        guide.list.get(0).end="12:00";
        var expected=List.of(guide.list.get(1),guide.list.get(2),guide.list.get(0));
        guide.setTime(getZoneId());
        check(guide.list.equals(expected),"provider ordering within the same slot");
    }
    void sourceOrder(String order) {
        var owner=channel("order");
        var guide=day(0,-1,0);
        var rows=new EpgData[4];
        for(int i=0;i<4;i++){
            EpgData row=rows[i]=new EpgData();
            row.title="Slot"+i;
            row.start=(10+i)+(i%2==0?":00":":00:00");
            row.end=(11+i)+":00";
        }
        for(char n:order.toCharArray())guide.list.add(rows[n-'0']);
        guide.list.add(rows[1]);
        guide.list.add(new EpgData());
        guide.setTime(getZoneId()); // production JSON row finalizer, before caching
        check(guide.list.equals(Arrays.asList(rows)),"guide row order "+order);
        // Centre the same four parsed instants on the current programme regardless of test time.
        long delta=System.currentTimeMillis()-rows[2].startTime-60000;
        for(var row:rows){row.startTime+=delta;row.endTime+=delta;}
        owner.setData(guide);
        renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        mLive.state.setPlayingRequest(LivePlayRequest.catchup(owner,rows[0],300),"prior");
        showEpg(owner);
        mLive.playbackEnded();
        check(mLive.requests==1 && mLive.last.isCatchup() && mLive.last.getCatchupData()==rows[1]
                && mLive.last.getPosition()==C.TIME_UNSET,"ended replay should play next chronological slot "+order);
        check(getCurrentEpgData(owner)==rows[2],"current programme "+order);
    }
    void terminalReplay(String mode,boolean session,boolean timeline) {
        mService.manager.live=timeline;
        Channel owner=channel("terminal");
        Epg guide=day(1,0,0);
        EpgData airing=guide.list.get(0);
        long now=System.currentTimeMillis();
        airing.startTime=now-120000;
        airing.endTime=now+(mode.equals("gap")?-60000:60000);
        owner.setData(guide);
        renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        activeSession=session;
        boolean live=mode.equals("live");
        mLive.allowChange=live && !timeline;
        mLive.state.setPlayingRequest(live?LivePlayRequest.live(owner,C.TIME_UNSET)
                :LivePlayRequest.catchup(owner,airing,500),"terminal");
        showEpg(owner);
        if(mode.equals("empty"))owner.setData(day(0,-1,0));
        if(mode.equals("attaching"))mLive.deferPlaybackInstall(true);
        if(mode.equals("refresh"))mLive.refresh();
        else mLive.playbackEnded();
        if(live && !timeline){
            check(mLive.changes==1 && mLive.requests==0,"ordinary finite playlist advances to its next channel");
        } else if(mode.equals("attaching")) {
            check(mLive.requests==0 && mLive.last==null,"pending install must not advance");
        } else if(mode.equals("refresh")) {
            check(mLive.requests==1 && mLive.last.isCatchup() && mLive.last.getCatchupData()==airing
                    && mLive.last.getPosition()==(session?123:500),"explicit refresh preserves the replay");
        } else {
            check(mLive.requests==1 && mLive.last!=null && !mLive.last.isCatchup() && mLive.last.getPosition()==C.TIME_UNSET
                   && mLive.last.getChannel()==owner,"end of live guide should use live source "+mode+" session="+session);
        }
    }
    void refreshReplay(boolean pending,boolean opening) {
        Channel owner=channel("owner");
        Epg original=day(2,0,0), revised=day(2,0,0);
        long now=System.currentTimeMillis();
        for (Epg d: List.of(original,revised)){
            d.list.get(0).startTime=now-60000; d.list.get(0).endTime=now+60000;
            d.list.get(1).startTime=now-180000; d.list.get(1).endTime=now-60000;
        }
        owner.setData(original);renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        EpgData playing=original.list.get(1);
        LivePlayRequest active=LivePlayRequest.catchup(owner,playing,7);
        if(pending)mLive.state.setPendingRequest(active);else mLive.state.setPlayingRequest(active,"test");
        if(opening)mLive.deferPlaybackInstall(true);
        original.selected();
        showEpg(owner);
        check(mBinding.epgData.position==1 && playing.isSelected(),"cached guide follows replay");
        owner.setData(revised);
        onEpgLoaded(revised.selected());
        EpgData live=revised.list.get(0), repeat=revised.list.get(1);
        check(!live.isSelected() && repeat.isSelected(),"refreshed guide follows replay");
        revised.selected(); // LiveApi worker has recomputed now-playing; UI post still queued.
        onItemClick(repeat);
        check(mLive.last.getCatchupData()==repeat && mLive.last.getPosition()==(pending||opening?7:123),"preserve current replay position");
        revised.selected();
        onItemClick(live);
        check(mLive.last.getCatchupData()==live && mLive.last.getPosition()==C.TIME_UNSET,"different row starts from beginning");
        mLive.state.setPendingRequest(LivePlayRequest.live(owner,0));
        onEpgLoaded(revised.selected());
        check(live.isSelected() && !repeat.isSelected(),"pending live outranks old replay");
        onItemClick(live);
        check(mLive.last.getPosition()==C.TIME_UNSET,"pending live cannot donate position");
        Channel another=channel("owner");
        mLive.state.setPendingRequest(LivePlayRequest.catchup(another,playing,7));
        onEpgLoaded(revised.selected());
        check(live.isSelected() && !repeat.isSelected(),"same-named replacement cannot inherit request");
        mLive.state.setChannel(another);
        mLive.last=null; onItemClick(live);
        check(mLive.last==null,"stale guide not allowed to select a different channel");
        mLive.state.setChannel(owner);mLive.state.clearPlayback();onEpgLoaded(revised.selected());
        check(live.isSelected() && !repeat.isSelected(),"unowned live default");
    }
    // Reopening a cached guide without a new worker result must use the current clock.
    void cachedGuide(String mode, boolean replay) {
        Channel owner=channel("cached");
        Epg guide=day(3,0,0);
        long now=System.currentTimeMillis();
        var past=guide.list.get(0);
        var current=guide.list.get(1);
        var future=guide.list.get(2);
        past.startTime=now-240000; past.endTime=now-120000;
        current.startTime=now-110000; current.endTime=now+(mode.equals("gap")?-60000:60000);
        future.startTime=now+120000; future.endTime=now+240000;
        if(mode.equals("none"))past.selected=false;
        if(mode.equals("future")){past.selected=false;future.selected=true;}
        owner.setData(guide);
        mLive.state.setChannel(owner);renderChannelSelection(owner);
        mLive.state.setPlayingRequest(replay?LivePlayRequest.catchup(owner,past,100)
                :LivePlayRequest.live(owner,C.TIME_UNSET),"owned");
        showEpg(owner); // No XMLTV/JSON worker has answered since the previous programme.
        int expected=replay||mode.equals("gap")?0:1;
        check(mBinding.epgData.getSelectedPosition()==expected &&
                mBinding.epgData.getVisibility()==View.VISIBLE,"open cached guide: focus "+mode+" replay="+replay);
        check(past.isSelected()==replay && current.isSelected()==(!replay&&!mode.equals("gap")) &&
                !future.isSelected(),"open cached guide: current highlight "+mode+" replay="+replay);
    }
    void progressiveFocus(boolean visible, boolean replace){
        ZoneId zone=getZoneId();
        long midnight=LocalDate.now(zone).atStartOfDay(zone).toInstant().toEpochMilli();
        Channel station=channel("EPG");
        Epg today=day(2,0,0), yesterday=day(1,0,-1);
        EpgData replay=today.list.get(0), cursor=today.list.get(1), overnight=yesterday.list.get(0);
        replay.startTime=midnight; replay.endTime=midnight+2000;
        cursor.startTime=midnight+2000; cursor.endTime=midnight+3000;
        overnight.startTime=midnight-2000; overnight.endTime=midnight+1000;
        station.setData(today);
        mLive.state.setChannel(station);renderChannelSelection(station);showEpg(station);
        mLive.state.setPlayingRequest(LivePlayRequest.catchup(station,replay,9),"replay");
        mBinding.epgData.setSelectedPosition(1);
        if(!visible)mBinding.epgData.setVisibility(View.GONE);
        if(replace) {
            EpgData refreshed=new EpgData();
            refreshed.title=cursor.title;refreshed.startTime=cursor.startTime;refreshed.endTime=cursor.endTime;
            today.list.set(1,refreshed);
        }
        station.setData(yesterday);
        onEpgLoaded(today);
        check(mBinding.epgData.position==(visible?2:1),"refresh follows airing, not its row index");
        check(mEpgDataAdapter.get(0)==overnight && mEpgDataAdapter.get(2)==today.list.get(1)
            && replay.isSelected() && !cursor.isSelected(),"focus independent of replay highlight");
    }
    void replacedAiring(String mode, boolean guideVisible) {
        Channel owned=channel("same-epg-station");
        Epg old=day(3,0,0), newest=day(2,0,0);
        // Both have the same real provider local date and tvg ID, but
        // the formerly cursor-selected airing is not in the new schedule.
        long now=System.currentTimeMillis();
        EpgData live=newest.list.get(0), replay=newest.list.get(1), removed=old.list.get(2);
        for (EpgData r : old.list) {
            r.startTime=now-400000-r.hashCode()%500;
            r.endTime=r.startTime+120000;
        }
        removed.title="Repeated title";
        live.title="Repeated title";
        live.startTime=now-30000; live.endTime=now+(mode.equals("gap")?-1000:60000);
        replay.title="Earlier replay";
        replay.startTime=now-240000;replay.endTime=now-120000;
        owned.setData(old);
        mLive.state.setChannel(owned);
        renderChannelSelection(owned);
        showEpg(owned);
        mBinding.epgData.setSelectedPosition(2);
        if (!guideVisible) mBinding.epgData.setVisibility(View.GONE);
        mLive.state.setPlayingRequest(mode.equals("replay")?LivePlayRequest.catchup(owned,replay,500)
                :LivePlayRequest.live(owned,C.TIME_UNSET),"original");
        int focusRequests=mBinding.epgData.focusRequests;
        int knownPlayback=mLive.requests;
        owned.setData(newest);
        onEpgLoaded(newest);
        int expected=!guideVisible?2:mode.equals("replay")?1:0;
        check(mBinding.epgData.position==expected,
              "removed airing refresh real non-empty rows mode="+mode+" visible="+guideVisible);
        check(mBinding.epgData.focusRequests==focusRequests && mLive.requests==knownPlayback,
              "guide refresh never steals input focus or starts another playback");
        check(mEpgDataAdapter.get(0)==live && mEpgDataAdapter.get(1)==replay &&
              live.isSelected()==mode.equals("live") && replay.isSelected()==mode.equals("replay"),
              "current/replay highlight remains independent of obsolete cursor");
    }
    void run(){
        overlap(false);
        overlap(true);
        Channel a=channel("A"),b=channel("B");
        Epg first=day(1,0,0),next=day(3,2,0);
        a.setData(first); b.setData(next);
        EpgData old=first.list.get(0),current=next.list.get(0);
        long now=System.currentTimeMillis();
        old.startTime=now-60000; old.endTime=now+60000;
        current.startTime=now-180000;current.endTime=now-60000;
        next.list.get(2).startTime=now-60000;next.list.get(2).endTime=now+60000;
        check(old!=current && old.equals(current),"equal labels, distinct request targets");
        mLive.state.setChannel(a);renderChannelSelection(a);onEpgLoaded(first);showEpg(a);
        check(mEpgDataAdapter.get(0)==old && mBinding.epgData.position==0,"first day");
        mGroup=new Group(); // Same provider label and size, different section.
        mBinding.epgData.visible=View.GONE;
        showEpg(channel("A"));
        check(mBinding.epgData.visible==View.GONE,"equal sections must not open another row's guide");
        mGroup=a.getGroup();
        mBinding.epgData.visible=View.GONE;
        Channel sameLabel=channel("A");
        check(a!=sameLabel && a.equals(sameLabel),"fixture requires a namesake in the same group");
        drawerRows=List.of(a,sameLabel);
        showEpg(sameLabel);
        check(mBinding.epgData.visible==View.GONE,"right on a namesake must not open the active channel guide");
        drawerRows=List.of(sameLabel);
        showEpg(a);
        check(mBinding.epgData.visible==View.GONE,"right callback from a retired drawer row must not reopen the guide");
        drawerRows=null;
        mLive.state.setChannel(b);renderChannelSelection(b);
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
    void emptyGuideDismissal(boolean foreground, boolean finishing, boolean hasChannels){
        Channel owner=channel("emptied");
        Epg initial=day(1,0,0), empty=day(0,-1,0);
        owner.setData(initial);
        renderChannelSelection(owner);
        mLive.state.setChannel(owner);
        mBinding.recycler.setVisibility(View.VISIBLE);
        showEpg(owner);
        check(isVisible(mBinding.epgData) && !isVisible(mBinding.channel),"guide visible before an empty refresh");
        windowFocus=foreground;this.finishing=finishing;
        mChannelAdapter.size=hasChannels?1:0;
        owner.setData(empty);
        onEpgLoaded(empty);
        int expect=foreground&&!finishing?1:0;
        check(!isVisible(mBinding.epgData) && isVisible(mBinding.channel) && isVisible(mBinding.group),
              "empty refresh restores drawer surfaces");
        check(mBinding.channel.focusRequests==(hasChannels?expect:0)
           && mBinding.group.focusRequests==(hasChannels?0:expect),
              "only an active window restores channel/group focus");
    }
    void stationChangeHidesPriorNumber(){
        Channel first=channel("One"),second=channel("Two");
        renderChannelSelection(first);
        mBinding.widget.digital.setVisibility(View.VISIBLE);
        renderChannelSelection(first);
        check(isVisible(mBinding.widget.digital)&&mInput.stationChanges==1,
              "same channel retains in-progress input hint");
        renderChannelSelection(second);
        check(!isVisible(mBinding.widget.digital)&&mInput.callbacks==3&&mInput.stationChanges==2,
              "new channel clears the stale number hint only once");
    }
    public static void main(String[] args){
        for(String zone:List.of("UTC","Asia/Taipei","America/New_York")){
            TimeZone.setDefault(TimeZone.getTimeZone(zone));
            new TvEpgRows().run();
            new TvEpgRows().midnightReplay();
            new TvEpgRows().stationChangeHidesPriorNumber();
            for(boolean foreground:List.of(false,true))
                for(boolean finishing:List.of(false,true))
                    for(boolean rows:List.of(false,true))new TvEpgRows().emptyGuideDismissal(foreground,finishing,rows);
            new TvEpgRows().sameStart();
            for(boolean visible:List.of(false,true))for(boolean replace:List.of(false,true))
                new TvEpgRows().progressiveFocus(visible,replace);
            new TvEpgRows().overnightClock();
            new TvEpgRows().durationBoundaries();
            for(String mode:List.of("past","none","future","gap"))
                for(boolean replay:List.of(false,true))new TvEpgRows().cachedGuide(mode,replay);
            for(String end:List.of("11:00","11:00:00"))new TvEpgRows().emptyReplaySlot(end);
            for(boolean seconds:List.of(false,true))for(boolean replaced:List.of(false,true))
                new TvEpgRows().mixedClock(seconds,replaced);
            for(String order:List.of("0123","3210","0213","1032","2301","3012"))
                new TvEpgRows().sourceOrder(order);
            for(String timing:List.of("untouched","queued","delivered","changing","missing"))
                for(boolean republish:List.of(false,true))if(republish || !timing.equals("missing"))
                    for(boolean timeline:List.of(true,false))new TvEpgRows().replayEnd(timing,republish,timeline);
            for(String mode:List.of("last","empty","gap","attaching","refresh","live"))
                for(boolean session:List.of(true,false))for(boolean timeline:List.of(true,false))
                    new TvEpgRows().terminalReplay(mode,session,timeline);
            new TvEpgRows().refreshReplay(true,false);
            for(String mode:List.of("live","replay","gap"))
                for(boolean visible:List.of(false,true))new TvEpgRows().replacedAiring(mode,visible);
            new TvEpgRows().refreshReplay(false,true);
            new TvEpgRows().refreshReplay(false,false);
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
