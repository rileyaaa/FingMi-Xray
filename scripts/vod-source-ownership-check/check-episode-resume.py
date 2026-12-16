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
    "android/text/TextUtils": "public class TextUtils { public static boolean isEmpty(String s){return s==null||s.isEmpty();} }",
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
    "org/simpleframework/xml/Attribute": "public @interface Attribute { String name(); boolean required(); }",
    "org/simpleframework/xml/Text": "public @interface Text {}",
    "com/google/gson/annotations/SerializedName": "public @interface SerializedName { String value(); }",
    "com/fongmi/android/tv/App": """public class App { public static App gson(){throw new AssertionError();}
        public String toJson(Object v){throw new AssertionError();} }""",
    "com/fongmi/android/tv/api/config/VodConfig": "public class VodConfig { public static int getCid(){throw new AssertionError();} }",
    "com/fongmi/android/tv/impl/Diffable": "public interface Diffable<T> { boolean isSameItem(T o); boolean isSameContent(T o); }",
    "com/fongmi/android/tv/utils/Util": """public class Util { public static int getNumber(String s) {
        var m=java.util.regex.Pattern.compile("[0-9]+").matcher(s); return m.find()?Integer.parseInt(m.group()):-1; } }""",
    "com/github/catvod/utils/Trans": """public class Trans { public static boolean pass(){return true;} public static String s2t(String s){return s;} }""",
    # Only the existing resolve/unresolve contract is stubbed here. No URI is opened.
    "com/fongmi/android/tv/utils/SourceUrl": """public class SourceUrl {
        public static boolean isResolved(String s){return s.startsWith("resolved:");}
        public static boolean same(String a,String b){return isResolved(a)&&a.equals(b);} }""",
    "com/fongmi/android/tv/event/RefreshEvent": "public class RefreshEvent { public static void history(){throw new AssertionError();} }",
    "com/fongmi/android/tv/setting/Setting": "public class Setting { public static boolean isIncognito(){return false;} }",
    "com/github/catvod/utils/Task": "public class Task { public static void executeSerial(Runnable r){throw new AssertionError();} }",
    "com/fongmi/android/tv/bean/Vod": """public class Vod {
        public String getName(){throw new AssertionError();} public String getPic(){throw new AssertionError();}
        public void checkName(String v){throw new AssertionError();} public java.util.List<Flag> getFlags(){throw new AssertionError();} }""",
    "com/fongmi/android/tv/bean/History": """public class History {
        public String flag="", name="", id=""; public long pos=46_000, duration=120_000;
        public String getEpisodeUrl(){return id;} public String getVodFlag(){return flag;} public String getVodRemarks(){return name;}
        public Episode getEpisode(){return Episode.create(name,id);}
        public void setEpisodeUrl(String s){id=s;} public void setVodFlag(String s){flag=s;} public void setVodRemarks(String s){name=s;}
        public void setPosition(long p){pos=p;} public void setDuration(long d){duration=d;}
        public void setKey(String s){throw new AssertionError();} public String getKey(){throw new AssertionError();}
        public void setCid(int i){throw new AssertionError();} public static History find(String key){throw new AssertionError();}
        public void delete(){throw new AssertionError();} public String getVodName(){throw new AssertionError();}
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
import com.fongmi.android.tv.utils.SourceUrl;
import java.util.List;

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
        System.out.printf("TV episode identity: %d/%d (JVM, synthetic, Android not run)%n",count-failed,count);
        if(failed>0)System.exit(1);
    }
}
""".replace("[CONTROLLER_METHODS]", "\n".join(method(n) for n in ("selectEpisode", "seamless", "findHistoryEpisode")))

with TemporaryDirectory(prefix="tv-episode-resume-") as tmp:
    src = Path(tmp)
    files = [base / path for path in ("bean/Episode.java", "bean/Flag.java", "playback/vod/VodHistoryPolicy.java")]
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
