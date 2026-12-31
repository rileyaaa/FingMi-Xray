# SPDX-License-Identifier: GPL-3.0-only
"""Exercise TV episode selection/resume with original Flag, Episode and history policy."""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
args = parser.parse_args()
base = args.root / "app/src/main/java/com/fongmi/android/tv"
controller = (base / "playback/vod/VodPlaybackController.java").read_text()


def method(name):
    pattern = rf"(?ms)^    (?:public|private) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}"
    found = re.findall(pattern, controller)
    if len(found) != 1:
        raise ValueError((name, len(found)))
    return found[0]


STUBS = {
    "android/text/TextUtils": "public class TextUtils { public static boolean isEmpty(String s){return s==null||s.isEmpty();} public static boolean equals(CharSequence a,CharSequence b){return java.util.Objects.equals(a,b);} }",
    "android/os/Parcelable": """public interface Parcelable { int describeContents(); void writeToParcel(Parcel p,int flags);
        interface Creator<T> { T createFromParcel(Parcel p); T[] newArray(int n); } }""",
    "android/os/Parcel": """public class Parcel { public String readString(){throw new AssertionError();}
        public int readInt(){throw new AssertionError();} public byte readByte(){throw new AssertionError();}
        public <T> java.util.ArrayList<T> createTypedArrayList(Parcelable.Creator<T> c){throw new AssertionError();}
        public void writeInt(int i){throw new AssertionError();} public void writeString(String s){throw new AssertionError();}
        public void writeByte(byte b){throw new AssertionError();} public void writeTypedList(java.util.List<?> x){throw new AssertionError();} }""",
    "androidx/annotation/NonNull": "public @interface NonNull {}",
    "androidx/annotation/Nullable": "public @interface Nullable {}",
    "androidx/media3/common/C": "public class C { public static final long TIME_UNSET=Long.MIN_VALUE+1; }",
    "androidx/media3/common/MediaMetadata": "public class MediaMetadata {}",
    "com/fongmi/android/tv/bean/Result": """public class Result {
        private final String flag;
        private final java.util.List<Episode> children;
        public Result(String flag,Episode... children){this.flag=flag;this.children=java.util.List.of(children);}
        public static Result empty(){return new Result("");}
        public String getFlag(){return flag;} public Result getUrl(){return this;}
        public void set(int quality){} public boolean isMulti(){return false;}
        public java.util.List<Episode> getResolvedEpisodes(){return children;}
    }""",
    "org/simpleframework/xml/Attribute": "public @interface Attribute { String name(); boolean required(); }",
    "org/simpleframework/xml/Text": "public @interface Text {}",
    "com/google/gson/annotations/SerializedName": "public @interface SerializedName { String value(); }",
    "com/fongmi/android/tv/R": "public class R { public static class string { public static final int error_episode_missing=1; } }",
    "com/fongmi/android/tv/App": """public class App { public static App gson(){throw new AssertionError();}
        public String toJson(Object v){throw new AssertionError();} }""",
    "com/fongmi/android/tv/api/config/VodConfig": "public class VodConfig { public static int getCid(){throw new AssertionError();} }",
    "com/fongmi/android/tv/impl/Diffable": "public interface Diffable<T> { boolean isSameItem(T o); boolean isSameContent(T o); }",
    "com/fongmi/android/tv/utils/Util": """public class Util { public static int getNumber(String s) {
        var m=java.util.regex.Pattern.compile("[0-9]+").matcher(s); return m.find()?Integer.parseInt(m.group()):-1; } }""",
    "com/github/catvod/utils/Trans": """public class Trans { public static boolean pass(){return true;} public static String s2t(String s){return s;} }""",
    # Only the existing resolve/unresolve contract is stubbed here. No URI is opened.
    "com/fongmi/android/tv/utils/SourceUrl": """public class SourceUrl {
        public static boolean isResolved(String s){return s.startsWith("resolved:")||s.startsWith("expanded:");}
        public static boolean same(String a,String b){return isResolved(a)&&a.equals(b);}
        public static String original(String s){return s.startsWith("expanded:")?s.substring(9,s.indexOf('@')):s;}
        public static String restore(String saved,String id){return isResolved(saved)&&original(saved).equals(id)?saved:null;} }""",
    "com/fongmi/android/tv/event/RefreshEvent": "public class RefreshEvent { public static void history(){throw new AssertionError();} }",
    "com/fongmi/android/tv/setting/Setting": "public class Setting { public static boolean isIncognito(){return false;} }",
    "com/github/catvod/utils/Task": "public class Task { public static void executeSerial(Runnable r){throw new AssertionError();} }",
    "com/fongmi/android/tv/bean/Vod": """public class Vod {
        public String getName(){throw new AssertionError();} public String getPic(){throw new AssertionError();}
        public void checkName(String v){throw new AssertionError();} public java.util.List<Flag> getFlags(){throw new AssertionError();} }""",
    "com/fongmi/android/tv/bean/History": """public class History {
        public String flag="", name="", id=""; public long pos=46_000, duration=120_000; public boolean reverse;
        public Flag getFlag(){return Flag.create(flag);} public boolean isRevSort(){return reverse;}
        public long getPosition(){return pos;} public long getDuration(){return duration;}
        public String getEpisodeUrl(){return id;} public String getVodFlag(){return flag;} public String getVodRemarks(){return name;}
        public Episode getEpisode(){return Episode.create(name,id);}
        public void setEpisodeUrl(String s){id=s;} public void setVodFlag(String s){flag=s;} public void setVodRemarks(String s){name=s;}
        public void setPosition(long p){pos=p;} public void setDuration(long d){duration=d;}
        public void setKey(String s){throw new AssertionError();} public String getKey(){return "current-title";}
        public void setCid(int i){throw new AssertionError();} public static History find(String key){throw new AssertionError();}
        public void delete(){throw new AssertionError();} public String getVodName(){return "Synthetic program";}
        public void setVodName(String s){throw new AssertionError();} public void setVodPic(String s){throw new AssertionError();}
        public void findEpisode(java.util.List<Flag> flags){throw new AssertionError();} public boolean canSave(){throw new AssertionError();}
        public History merge(){throw new AssertionError();} public void save(){throw new AssertionError();}
        public boolean canScheduleSave(){throw new AssertionError();} public void setCreateTime(long n){throw new AssertionError();}
        public void markSaveScheduled(){throw new AssertionError();} public History copy(){throw new AssertionError();}
    }""",
}

PROBE = """
package com.fongmi.android.tv.playback.vod;
import androidx.media3.common.C;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.utils.SourceUrl;
import com.fongmi.android.tv.playback.PlaybackResult;
import java.util.*;
import java.util.stream.Collectors;

public final class EpisodeResume {
    static class Host {
        String mark="", explicit="";
        Episode rendered;
        String getVodMark(){return mark;}
        String getVodPlayId(){return explicit;}
        void clearVodPlayId(){explicit="";}
        void renderEpisodeSelection(Episode e){rendered=e;}
        void renderQualityVisible(boolean show){}
    }
    static class State {
        Flag flag;
        History history;
        boolean hasFlags(){return flag!=null;}
        List<Flag> getFlags(){return List.of(flag);}
        Flag getFlag(){return flag;}
        History getHistory(){return history;}
        Quality getQuality(){return new Quality();}
    }
    static class Quality {
        Quality getUrl(){return this;} boolean isMulti(){return false;}
    }
    final Host host=new Host();
    final State state=new State();
    final VodHistoryPolicy historyPolicy=new VodHistoryPolicy();
    final Preloader preloader=new Preloader();
    static class Preloader {boolean seek(Episode item){return false;}}
    Episode played;
    EpisodeResume(String flag, String name, String id, Flag line){
        state.flag=line; state.history=new History();
        state.history.flag=flag; state.history.name=name; state.history.id=id;
    }
    void saveCurrentHistory(){}
    void playEpisode(Episode e){played=e;}
    [CONTROLLER_METHODS]

    static class CallbackProbe {
        final VodPlaybackState state=new VodPlaybackState();
        final CallbackHost host=new CallbackHost();
        final CallbackDataSource dataSource=new CallbackDataSource();
        final CallbackPreloader preloader=new CallbackPreloader();
        final VodHistoryPolicy historyPolicy=new VodHistoryPolicy();
        Episode rendered, started;
        int errors;
        static class CallbackHost {
            String key="program";
            boolean finished;
            String getVodKey(){return key;}
            String getHistoryKey(){return "current-title";}
            String getVodPlayId(){return "";} String getVodMark(){return "";}
            boolean isHostFinishing(){return finished;}
            void renderEpisodes(List<Episode> rows){}
            void renderEpisodeSelection(Episode episode){}
            void onPlaybackRequested(){}
        }
        static class CallbackDataSource {
            VodPlayRequest resolved;
            void resolveContent(VodPlayRequest r,Result result){resolved=r;}
        }
        static class CallbackPreloader {void update(Result result){} void clear(){}}
        CallbackProbe(Flag... lines){state.setFlags(List.of(lines));state.setHistory(new History());}
        boolean redirectPush(Result result){return false;}
        void showMissingEpisode(History history,int message){
            if (message!=R.string.error_episode_missing) throw new AssertionError();
            errors++;
            state.clearPlayRequest();
        }
        void updateResolvedVod(Result result){} // The fixtures send only resolved children, no replacement title.
        void applyPlaybackState(Result result,VodPlayRequest req){state.setQuality(result);state.setPlayingRequest(req);}
        void renderPlaybackResult(Result result,Episode item){rendered=item;}
        long startPositionMs(){return C.TIME_UNSET;}
        void startPlayback(Result result,long startPositionMs,Episode item){
            started=item;
            VodPlaybackInfo.update(state.getHistory(),state.getFlag(),item);
        }
        [CALLBACK_METHODS]

        VodPlayRequest expand(Flag line,Episode parent,Episode... children){
            var request=VodPlayRequest.create("program",line,parent);
            state.setPendingRequest(request);
            dataSource.resolved=null;
            children[0].setSelected(true);
            onPlaybackResult(new PlaybackResult<>(request,new Result("",children)));
            return dataSource.resolved;
        }
        boolean deliver(VodPlayRequest req,Episode item){
            onPlaybackResult(new PlaybackResult<>(req,Result.empty()));
            return rendered==item && started==item && (item==null ? state.getPlayingRequest()==null :
                    VodPlaybackInfo.get().episodeName().equals(item.getName())&&state.getPlayingRequest()==req);
        }
    }

    private static void playbackCallbacks() {
        Episode pilot=row("Pilot","shared-aa"), finale=row("Finale","shared-aa"), sample=row("Sample","other");
        Flag same=line("Main",pilot,sample,finale);
        var flow=new CallbackProbe(same);
        var next=VodPlayRequest.create("program",same,finale);
        flow.state.setPendingRequest(next);
        check("returned media, danmaku target and published title use clicked Finale, not first ID match",flow.deliver(next,finale));
        var first=VodPlayRequest.create("program",same,pilot);
        flow.state.setPendingRequest(first);
        check("first label with a shared ID is playable too",flow.deliver(first,pilot));
        var reload=new CallbackProbe(line("Main",row("Pilot","shared-aa"),row("Finale","shared-aa")));
        Episode returned=reload.state.getFlag().getEpisodes().get(1);
        reload.state.setPendingRequest(next);
        check("fresh provider rows preserve exact paired ID and display label",reload.deliver(next,returned));
        var removed=new CallbackProbe(line("Main",pilot));
        removed.state.setPendingRequest(next);
        check("when clicked shared-ID label vanishes, remaining sibling never replaces it",removed.deliver(next,null));
        check("current retired episode reports missing and clears pending rather than waiting",
                removed.errors==1&&removed.state.getPendingRequest()==null);
        var normal=new CallbackProbe(line("Main",pilot,sample,finale));
        var plain=VodPlayRequest.create("program",same,sample);
        normal.state.setPendingRequest(plain);
        check("unique ID is unchanged",normal.deliver(plain,sample));
        Episode renamed=row("New name","other");
        var renamedFlow=new CallbackProbe(line("Main",renamed));
        renamedFlow.state.setPendingRequest(plain);
        check("metadata-only rename of once and still unique ID stays resumable",renamedFlow.deliver(plain,renamed));
        var otherNew=row("Different new name","other");
        var renamedAmbiguous=new CallbackProbe(line("Main",renamed,otherNew));
        renamedAmbiguous.state.setPendingRequest(plain);
        check("unique ID that became ambiguous cannot pick either replacement label",renamedAmbiguous.deliver(plain,null));
        var oldCallback=new CallbackProbe(same);
        oldCallback.state.setPendingRequest(next);
        check("stale request with the same provider ID still rejected by exact pending object",
                oldCallback.deliver(first,null)&&oldCallback.errors==0&&oldCallback.state.getPendingRequest()==next);
        var wrongProvider=new CallbackProbe(same);
        wrongProvider.state.setPendingRequest(next); wrongProvider.host.key="different";
        check("same label and ID from different provider rejected",wrongProvider.deliver(next,null)&&wrongProvider.errors==0);
        var wrongLine=new CallbackProbe(line("Backup",pilot,finale));
        wrongLine.state.setPendingRequest(next);
        check("same label and ID from different line rejected",wrongLine.deliver(next,null));
        var withResolution=new CallbackProbe(same);
        withResolution.requestResolvedPlayback(same,finale,Result.empty(),plain);
        var child=withResolution.dataSource.resolved;
        check("resolved handoff keeps the selected child label",withResolution.deliver(child,finale));
        var withPreload=new CallbackProbe(same);
        withPreload.state.beginPreload(next);
        withPreload.state.completePreload(Result.empty(),100);
        check("preload for Finale cannot be sought from the Pilot row",!next.matches("program",same,pilot));
        check("preload for Finale cannot be consumed by Pilot",withPreload.state.consumePreload("program",same,pilot)==null);
        check("preload remains available to the exact row",withPreload.state.consumePreload("program",same,finale)!=null);
    }

    private static void playbackExpansion() {
        Episode pilot=row("Pilot","raw"), finale=row("Finale","raw"), bonus=row("Bonus","other");
        Episode clip=row("Segment A","expanded:raw@a"), credits=row("Segment B","expanded:raw@b");
        Flag line=line("Main",pilot,finale,bonus);
        var flow=new CallbackProbe(line);
        var child=flow.expand(line,finale,clip,credits);
        check("real resolver replaces selected Finale at its index and leaves Pilot",line.getEpisodes().equals(List.of(pilot,clip,credits,bonus)));
        check("expanded selected child reaches the real response and publishes its title",child!=null&&flow.deliver(child,clip));

        var startedWhileSiblingExpanded=VodPlayRequest.create("program",line,pilot);
        var onlyOtherParent=new CallbackProbe(line("Main",finale));
        onlyOtherParent.state.setPendingRequest(startedWhileSiblingExpanded);
        check("raw sibling becomes unavailable after its other parent expanded, never acquires that parent",
                onlyOtherParent.deliver(startedWhileSiblingExpanded,null));

        Flag next=line("Main",row("Pilot","raw"),row("Finale","raw"),bonus);
        flow.restoreExpandedEpisodes(next);
        check("warm refresh restores the group only beneath the remembered parent",next.getEpisodes().equals(List.of(pilot,clip,credits,bonus)));

        Episode newClip=row("Segment C","expanded:raw@c"), newCredits=row("Segment D","expanded:raw@d");
        if(line.getEpisodes().contains(pilot)) flow.expand(line,pilot,newClip,newCredits);
        check("expanding sibling restores first parent and shows only new group",line.getEpisodes().equals(List.of(newClip,newCredits,finale,bonus)));
        Flag swapped=line("Main",row("Pilot","raw"),row("Finale","raw"),bonus);
        flow.restoreExpandedEpisodes(swapped);
        check("subsequent warm refresh does not re-attach new group to old parent",swapped.getEpisodes().equals(List.of(newClip,newCredits,finale,bonus)));
        Flag onlyRetired=line("Main",row("Finale","raw"),bonus);
        flow.restoreExpandedEpisodes(onlyRetired);
        check("if selected shared parent vanishes, its group is not attached to sibling",onlyRetired.getEpisodes().equals(List.of(finale,bonus)));

        Flag unique=line("Main",row("One","solo"),bonus);
        var uniqueFlow=new CallbackProbe(unique);
        Episode one=row("One file","expanded:solo@1"), two=row("Two file","expanded:solo@2");
        uniqueFlow.state.getHistory().reverse=true;
        var soloChild=uniqueFlow.expand(unique,unique.getEpisodes().get(0),one,two);
        check("normal unique parent still expands in reverse and resolves selected file",
                unique.getEpisodes().equals(List.of(two,one,bonus))&&soloChild!=null&&uniqueFlow.deliver(soloChild,one));
        Flag replacement=line("Main",row("Renamed parent","solo"),bonus);
        uniqueFlow.restoreExpandedEpisodes(replacement);
        check("unique metadata refresh preserves group and inherited order handling",replacement.getEpisodes().equals(List.of(one,two,bonus)));

        var firstAgain=line("Main",row("Renamed parent","solo"),row("Another label","solo"),bonus);
        uniqueFlow.restoreExpandedEpisodes(firstAgain);
        check("one formerly unique expansion only restores the now exact parent label",
                firstAgain.getEpisodes().equals(List.of(one,two,row("Another label","solo"),bonus)));
        Flag siblingOnly=line("Main",row("Another label","solo"));
        uniqueFlow.restoreExpandedEpisodes(siblingOnly);
        check("observing a new sibling retires later rename fallback into it",
                siblingOnly.getEpisodes().equals(List.of(row("Another label","solo"))));

        Flag cold=line("Main",row("Pilot","raw"),row("Finale","raw"),bonus);
        var coldFlow=new CallbackProbe(cold);
        coldFlow.state.getHistory().flag="Main";
        coldFlow.state.getHistory().name="Segment A";
        coldFlow.state.getHistory().id="expanded:raw@a";
        coldFlow.restoreSavedEpisode(coldFlow.state.getHistory());
        check("legacy saved child never substitutes arbitrary same-ID raw row",cold.getEpisodes().equals(List.of(pilot,finale,bonus)));
        Flag coldNormal=line("Main",row("Unique","raw"),bonus);
        var resume=new CallbackProbe(coldNormal);
        resume.state.getHistory().flag="Main";
        resume.state.getHistory().name="Segment A";
        resume.state.getHistory().id="expanded:raw@a";
        resume.restoreSavedEpisode(resume.state.getHistory());
        check("legacy saved child still restores when original parent is unique",coldNormal.getEpisodes().equals(List.of(clip,bonus)));
    }

    static Episode row(String name,String id){return Episode.create(name,id);}
    static Flag line(String flag,Episode... cases){
        Flag f=Flag.create(flag);f.getEpisodes().addAll(List.of(cases));return f;
    }
    boolean checkSelection(Episode e,boolean resume){
        selectEpisode(e);
        return checkPosition(e,resume);
    }
    boolean checkReopen(Episode e,boolean resume){
        state.flag.setPosition(-1);
        state.flag.getEpisodes().forEach(Episode::deselect);
        seamless(state.flag);
        return checkPosition(e,resume);
    }
    private boolean checkPosition(Episode e, boolean resume){
        History h=state.history;
        return played==e&&host.rendered==e&&e.isSelected()&&h.id.equals(e.getUrl())&&
            h.pos==(resume?46_000:C.TIME_UNSET)&&h.duration==(resume?120_000:C.TIME_UNSET);
    }

    static int count, failed;
    static void check(String name,boolean ok) {
        ++count;
        if(!ok) ++failed;
        System.out.println((ok?"PASS ":"FAIL ")+name);
    }
    public static void main(String[] args) {
        Episode a=row("Bonus","opaque-A"), b=row("Bonus","opaque-B"), c=row("Bonus","opaque-C");
        Flag main=line("Main",a,b), backup=line("Backup",c);
        check("same-line different item never inherits position or duration",
            new EpisodeResume("Main","Bonus","opaque-A",main).checkSelection(b,false));
        var restart=new EpisodeResume("Main","Bonus","opaque-B",main);
        check("cold reopen exact item instead of first same-title row",restart.checkReopen(b,true));
        check("same line exact reselect preserves resume",
            new EpisodeResume("Main","Bonus","opaque-B",main).checkSelection(b,true));
        check("case-insensitive display labels cannot alias a different selected row",
            new EpisodeResume("Main","BONUS","opaque-B",main).checkSelection(a,false));
        var renamed=row("Updated bonus","opaque-B");
        Flag reloaded=line("Main",a,renamed);
        var entry=new EpisodeResume("Main","Bonus","opaque-B",reloaded);
        check("same item still found after its metadata was renamed",entry.findHistoryEpisode(reloaded,entry.state.history)==renamed);
        check("renamed same exact item preserves its position",entry.checkSelection(renamed,true));
        check("alternate source retains existing same-title resume",new EpisodeResume("Main","bonus","opaque-B",backup).checkSelection(c,true));
        var legacy=new EpisodeResume("Main","Bonus","",main);
        check("legacy history without identity preserves label fallback",legacy.findHistoryEpisode(main,legacy.state.history)==a&&legacy.checkSelection(a,true));
        var rotated=new EpisodeResume("Main","Bonus","expired-id",line("Main",b));
        check("single-label fallback when provider replaced its old ID",rotated.checkReopen(b,true));

        Episode special=row("Requested","special-ID");
        Flag both=line("Main",a,special);
        var ambiguous=new EpisodeResume("Main","Bonus","expired-id",main);
        check("ambiguous legacy label does not inherit retired item position",ambiguous.checkSelection(a,false));
        var marked=new EpisodeResume("Main","Requested","opaque-A",both);
        marked.host.mark="Requested";
        check("explicit mark not overridden by old identity",marked.findHistoryEpisode(both,marked.state.history)==special);
        var chooseId=new EpisodeResume("Main","Bonus","opaque-A",main);
        chooseId.host.explicit="opaque-B";
        check("explicit-ID branch remains exact",chooseId.checkSelection(b,false)&&chooseId.host.explicit.isEmpty());

        Episode pilot=row("Pilot","shared-id"), finale=row("Finale","shared-id");
        Flag shared=line("Main",pilot,finale);
        var sharedRestart=new EpisodeResume("Main","Finale","shared-id",shared);
        check("reused ID: reopen chooses stored label not the first row",sharedRestart.checkReopen(finale,true));
        check("reused ID: another display row does not inherit saved progress",
            new EpisodeResume("Main","Finale","shared-id",shared).checkSelection(pilot,false));
        Episode otherFinale=row("Finale","different-id");
        Flag twoDimensions=line("Main",otherFinale,pilot,finale);
        check("reused ID plus reused label: pair wins over either alone",
            new EpisodeResume("Main","Finale","shared-id",twoDimensions).checkReopen(finale,true));
        Episode first=row("First Run 01","replacement-1"), second=row("Second Run 01","replacement-2");
        Flag alternatives=line("Main",first,second);
        check("same episode number alone never inherits a retired item's progress on reopen",
            new EpisodeResume("Main","Archived 01","retired-id",alternatives).checkReopen(first,false));
        check("old records with no ID retain the established number fallback",
            new EpisodeResume("Main","Archived 01","",alternatives).checkReopen(first,true));
        Episode resolved=row("Bonus","resolved:one"), other=row("Bonus","resolved:two");
        Flag nested=line("Main",resolved,other);
        var pinned=new EpisodeResume("Main","Bonus","resolved:two",nested);
        check("resolved replay still uses exact stored selection",pinned.findHistoryEpisode(nested,pinned.state.history)==other&&pinned.checkSelection(other,true));
        var missing=new EpisodeResume("Main","Bonus","resolved:missing",nested);
        check("unavailable resolved selection does not pick an arbitrary row",missing.findHistoryEpisode(nested,missing.state.history)==null);
        check("resolved-to-new-target clears old resume",pinned.checkSelection(resolved,false));
        playbackCallbacks();
        playbackExpansion();
        System.out.printf("TV episode identity, callback and preload: %d/%d (JVM, synthetic, Android not run)%n",count-failed,count);
        if(failed>0)System.exit(1);
    }
}
""".replace("[CONTROLLER_METHODS]", "\n".join(method(n) for n in ("selectEpisode", "seamless", "findHistoryEpisode"))).replace("[CALLBACK_METHODS]", "\n".join(method(n) for n in ("onPlaybackResult", "findEpisode", "cannotApply", "applyPlaybackResult", "requestResolvedPlayback",
        "resolveEpisodes", "updateResolvedEpisodes", "selectResolvedEpisode", "findFlag", "ownsHistory",
        "restoreExpandedEpisodes", "restoreSavedEpisode", *(n for n in
            ("replaceResolvedEpisodes", "restoreExpandedEpisode", "restoreResolvedSelection") if re.search(r"private [^\n]+ " + n + r"\(", controller)))))

with TemporaryDirectory(prefix="tv-episode-resume-") as tmp:
    src = Path(tmp)
    files = [base / path for path in (
        "bean/Episode.java", "bean/Flag.java", "playback/vod/VodHistoryPolicy.java",
        "playback/vod/VodPlayRequest.java", "playback/vod/VodPlaybackState.java",
        "playback/vod/VodPlaybackInfo.java", "playback/PlaybackResult.java",
    )]
    expansion = base / "playback/vod/VodEpisodeExpansion.java"
    if expansion.is_file():
        files.append(expansion)
    for key, source in STUBS.items():
        path = src / (key + ".java")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("package " + key.rsplit("/", 1)[0].replace("/", ".") + "; " + source)
        files.append(path)
    probe = src / "EpisodeResume.java"
    probe.write_text(PROBE)
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(src), *map(str, files), str(probe)], check=True)
    result = subprocess.run(["java", "-cp", str(src), "com.fongmi.android.tv.playback.vod.EpisodeResume"], check=False)
    raise SystemExit(result.returncode)
