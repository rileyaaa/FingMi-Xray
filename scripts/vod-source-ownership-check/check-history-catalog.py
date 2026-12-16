# SPDX-License-Identifier: GPL-3.0-only
"""Replay ordinary history saves and catalog sync with a controlled JVM queue and DAO."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
args = parser.parse_args()

STUBS = {
    "android/text/TextUtils": "public class TextUtils { public static boolean isEmpty(String v) { return v == null || v.isEmpty(); } }",
    "android/view/View": "public class View { public static final int VISIBLE=0, GONE=8; }",
    "androidx/annotation/NonNull": "public @interface NonNull {}",
    "androidx/annotation/Nullable": "public @interface Nullable {}",
    "androidx/room/Entity": "public @interface Entity {}",
    "androidx/room/PrimaryKey": "public @interface PrimaryKey {}",
    "androidx/media3/common/C": "public class C { public static final long TIME_UNSET=Long.MIN_VALUE+1; }",
    "com/google/gson/annotations/SerializedName": "public @interface SerializedName { String value(); }",
    "com/google/gson/reflect/TypeToken": """
        public class TypeToken {
            public static TypeToken getParameterized(Class<?> raw, Class<?> type) { return new TypeToken(); }
            public java.lang.reflect.Type getType() { return java.util.List.class; }
        }
    """,
    "com/fongmi/android/tv/App": """
        public class App {
            public static java.util.List<com.fongmi.android.tv.bean.History> incoming = java.util.List.of();
            public static App gson() { return new App(); }
            @SuppressWarnings("unchecked")
            public <T> T fromJson(String value, java.lang.reflect.Type type) {
                if (!"synthetic-batch".equals(value) || type != java.util.List.class) throw new AssertionError();
                return (T) incoming;
            }
            public String toJson(Object value) { throw new AssertionError(); }
        }
    """,
    "com/fongmi/android/tv/Constant": "public class Constant { public static final long HISTORY_TIME=1000; }",
    "com/fongmi/android/tv/R": """
        public class R { public static class string {
            public static final int play_backward=1, play_forward=2, play_backward_hint=3, play_forward_hint=4;
        } }
    """,
    "com/fongmi/android/tv/api/config/VodConfig": """
        public class VodConfig {
            public static int selected;
            public static com.fongmi.android.tv.impl.Callback loading;
            public static Runnable afterUrlRead;
            public static String getUrl() {
                String owned = "catalog-" + selected;
                var callback=afterUrlRead;
                afterUrlRead=null;
                if (callback!=null) callback.run();
                return owned;
            }
            public static void load(com.fongmi.android.tv.bean.Config config, com.fongmi.android.tv.impl.Callback callback) {
                selected=config.getId();
                loading=callback;
            }
            public static int getCid() {
                if (selected < 0) throw new IllegalStateException("No selected catalog yet");
                return selected;
            }
            public static VodConfig get() { return new VodConfig(); }
            public VodConfig getSite(String key) { throw new AssertionError(); }
            public String getName() { throw new AssertionError(); }
        }
    """,
    "com/fongmi/android/tv/bean/Config": """
        public record Config(int id) {
            public static Config objectFrom(String value) { return new Config(Integer.parseInt(value)); }
            public static Config find(Config value) { return value; }
            public String getUrl() { return id==0?null:"catalog-"+id; }
            public int getId() { return id; }
        }
    """,
    "com/fongmi/android/tv/impl/Callback": """
        public class Callback { public void success() {} public void error(String msg) {} }
    """,
    "com/fongmi/android/tv/utils/Notify": """
        public class Notify { public static void show(String msg) { throw new AssertionError(); } }
    """,
    "com/fongmi/android/tv/impl/Diffable": """
        public interface Diffable<T> { boolean isSameItem(T other); boolean isSameContent(T other); }
    """,
    "com/fongmi/android/tv/setting/SpeedSetting": "public class SpeedSetting { public static final float NORMAL=1; }",
    "com/fongmi/android/tv/setting/Setting": "public class Setting { public static boolean isIncognito() { return false; } }",
    "com/fongmi/android/tv/event/RefreshEvent": """
        public class RefreshEvent { public static int count; public static void history() { ++count; } }
    """,
    "com/fongmi/android/tv/utils/SourceUrl": """
        public class SourceUrl {
            public static boolean isResolved(String value) { return false; }
            public static boolean same(String a, String b) { return a.equals(b); }
        }
    """,
    "com/fongmi/android/tv/bean/Episode": """
        public record Episode(String name, String url) {
            public static Episode create(String name,String url) { return new Episode(name,url); }
            public String getName() { return name; }
            public String getUrl() { return url; }
            public boolean matchesName(Episode other) { return name.equals(other.name); }
        }
    """,
    "com/fongmi/android/tv/bean/Flag": """
        import java.util.List;
        public record Flag(String flag, List<Episode> episodes) {
            public static Flag create(String flag) { return new Flag(flag,List.of()); }
            public String getFlag() { return flag; }
            public List<Episode> getEpisodes() { return episodes; }
            public Episode find(String name, boolean exact) {
                return episodes.stream().filter(e -> name.equals(e.name())).findFirst().orElse(null);
            }
        }
    """,
    "com/fongmi/android/tv/bean/Vod": """
        import java.util.List;
        public class Vod {
            public String getName() { return "Common title"; }
            public String getPic() { return ""; }
            public void checkName(String name) {}
            public List<Flag> getFlags() { return List.of(); }
        }
    """,
    "com/github/catvod/utils/Task": """
        import java.util.ArrayDeque;
        public class Task {
            public static final ArrayDeque<Runnable> queue = new ArrayDeque<>();
            public static void executeSerial(Runnable work) { queue.addLast(work); }
        }
    """,
    "com/fongmi/android/tv/db/AppDatabase": """
        import com.fongmi.android.tv.bean.History;
        import java.util.*;

        public class AppDatabase {
            public static final String SYMBOL="@@@";
            private static final AppDatabase db=new AppDatabase();
            public record Key(int cid,String key) {}
            public final Map<Key,History> rows=new HashMap<>();
            public final List<String> removedTracks=new ArrayList<>();
            public final List<Integer> lookups=new ArrayList<>();
            public Runnable afterLookup;
            public static AppDatabase get() { return db; }
            public AppDatabase getHistoryDao() { return this; }
            public AppDatabase getTrackDao() { return this; }
            public History find(int cid,String key) {
                var row=rows.get(new Key(cid,key));
                return row==null?null:row.copy();
            }
            public List<History> find(int cid,long since) { throw new AssertionError(); }
            public List<History> findByName(int cid,String name) {
                lookups.add(cid);
                var results=rows.values().stream().filter(r -> r.getCid()==cid && name.equals(r.getVodName()))
                    .sorted(Comparator.comparingLong(History::getCreateTime).reversed())
                    .map(History::copy).toList();
                var callback=afterLookup;
                afterLookup=null;
                if (callback!=null) callback.run();
                return results;
            }
            public void insertOrUpdate(History row) { rows.put(new Key(row.getCid(),row.getKey()),row.copy()); }
            public void delete(int cid,String key) { rows.remove(new Key(cid,key)); }
            public void delete(int cid) { rows.keySet().removeIf(key -> key.cid()==cid); }
            public void delete(String key) { removedTracks.add(key); }
        }
    """,
}

PROBE = """
import androidx.media3.common.C;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.playback.vod.VodHistoryPolicy;
import com.github.catvod.utils.Task;
import java.util.List;
import java.util.Map;

public class HistoryCatalog {
    static final AppDatabase db = AppDatabase.get();
    static final VodHistoryPolicy policy = new VodHistoryPolicy();
    final static class SyncEntry {
        // INSERT_PRODUCTION_SYNC_ENTRY
    }
    static void sync(int target, boolean force, History... remote) {
        // Invoke the production receiving method directly. No HTTP server or real device.
        App.incoming=List.of(remote);
        new SyncEntry().syncHistory(Map.of("config",Integer.toString(target),"targets","synthetic-batch"),force);
    }
    static final int A=41,B=72,CATALOG_C=85;
    static int total, bad;
    static History row(int cid, String id, long opening, long ending, long position) {
        var h=new History();
        h.setKey("site@@@"+id+"@@@"+cid);
        h.setCid(cid);
        h.setVodName("Common title");
        h.setVodRemarks("Episode 1");
        h.setVodFlag("main");
        h.setEpisodeUrl("E1");
        h.setOpening(opening);
        h.setEnding(ending);
        h.setPosition(position);
        if (position>=0) h.setDuration(72_000);
        h.setCreateTime(2_000);
        return h;
    }
    static History saved(History h) { return db.find(h.getCid(),h.getKey()); }
    static void require(boolean ok,String problem) { if (!ok) throw new AssertionError(problem); }
    static void check(String name,Runnable run) {
        ++total;
        db.rows.clear(); db.removedTracks.clear(); db.lookups.clear(); db.afterLookup=null;
        Task.queue.clear(); RefreshEvent.count=0; VodConfig.selected=A;
        VodConfig.loading=null; VodConfig.afterUrlRead=null; App.incoming=List.of();
        try { run.run(); System.out.println("PASS "+name); }
        catch (AssertionError failure) { ++bad; System.out.println("FAIL "+name+" "+failure.getMessage()); }
    }
    public static void main(String[] ignored) {
        check("exit_then_switch_keep_destination", () -> {
            var old=row(A,"old",2_000,5_000,2100).save();
            var foreign=row(B,"foreign",8_000,9_000,43_000).save();
            var current=row(A,"new",C.TIME_UNSET,C.TIME_UNSET,C.TIME_UNSET);
            policy.saveProgress(current,true,8_000,16_000,72_000);
            require(Task.queue.size()==1 && saved(current)==null,"save was not queued");
            VodConfig.selected=B;
            Task.queue.remove().run();
            var kept=saved(foreign);
            require(kept!=null && kept.getPosition()==43_000 && kept.getOpening()==8_000
                && kept.getEnding()==9_000 && !db.removedTracks.contains(foreign.getKey()),
                "closing A removed or changed B's watch history/tracks");
            var updated=saved(current);
            require(saved(old)==null && updated!=null && updated.getPosition()==16_000 &&
                updated.getOpening()==2_000 && updated.getEnding()==5_000,"A did not keep its own skip markers");
            require(RefreshEvent.count==1 && db.lookups.equals(List.of(A)),"wrong query or refresh");
        });
        check("no_match_in_owner_never_inherit_from_destination", () -> {
            var foreign=row(B,"foreign",8_000,9_000,30_000).save();
            var current=row(A,"new",C.TIME_UNSET,C.TIME_UNSET,12_000);
            policy.save(current);
            VodConfig.selected=B;
            Task.queue.remove().run();
            var updated=saved(current);
            require(updated!=null && updated.getOpening()==C.TIME_UNSET && updated.getEnding()==C.TIME_UNSET,
                "A copied B's intro/end markers");
            require(saved(foreign)!=null && db.removedTracks.isEmpty() &&
                db.lookups.equals(List.of(A)) && RefreshEvent.count==0,"B was changed");
        });
        check("multiple_queued_catalogs_survive_third_selection", () -> {
            var first=row(A,"a",1_000,2_000,5_000).save();
            var second=row(B,"b",3_000,4_000,6_000).save();
            var third=row(CATALOG_C,"c",5_000,6_000,7_000).save();
            var one=row(A,"new-a",C.TIME_UNSET,C.TIME_UNSET,12_000);
            var two=row(B,"new-b",C.TIME_UNSET,C.TIME_UNSET,13_000);
            policy.save(one);
            VodConfig.selected=B;
            policy.save(two);
            VodConfig.selected=CATALOG_C;
            Task.queue.remove().run(); Task.queue.remove().run();
            require(saved(third)!=null && saved(third).getPosition()==7_000 &&
                !db.removedTracks.contains(third.getKey()),"C was altered by queued saves");
            require(saved(first)==null && saved(second)==null && saved(one).getOpening()==1_000 &&
                saved(two).getOpening()==3_000 && db.lookups.equals(List.of(A,B)),"saves lost catalog ownership");
        });
        check("resume_lookup_from_existing_catalog_identity", () -> {
            row(A,"old",2_000,5_000,17_000).save();
            row(B,"foreign",8_000,9_000,39_000).save();
            var resume=row(A,"new",C.TIME_UNSET,C.TIME_UNSET,C.TIME_UNSET);
            VodConfig.selected=B;
            resume.findEpisode(List.of(new Flag("main",List.of(new Episode("Episode 1","E1")))));
            require(resume.getPosition()==17_000 && resume.getOpening()==2_000 &&
                db.lookups.equals(List.of(A)),"resume read the other catalog's title");
        });
        check("same_catalog_merge_preserves_current_markers_and_exclusions", () -> {
            var old=row(A,"old",2_000,5_000,10_000).save();
            var local=row(A,"new",1_200,C.TIME_UNSET,33_000);
            var other=row(A,"other",8_000,9_000,20_000);
            other.setVodName("Another title"); other.save();
            var foreign=row(B,"foreign",8_000,9_000,30_000).save();
            policy.save(local);
            Task.queue.remove().run();
            var updated=saved(local);
            require(updated!=null && updated.getPosition()==33_000 && updated.getOpening()==1_200 &&
                updated.getEnding()==5_000 && saved(old)==null && saved(other)!=null &&
                saved(foreign)!=null && db.removedTracks.equals(List.of(old.getKey())),
                "existing same-catalog merge changed behavior");
        });
        check("explicit_transfer_records_destination_even_if_not_selected", () -> {
            var source=row(A,"src",2_000,5_000,10_000).save();
            var target=row(B,"old",8_000,9_000,32_000).save();
            var incoming=row(A,"new",C.TIME_UNSET,C.TIME_UNSET,7_000);
            incoming.save(B);
            require(saved(source)!=null && saved(target)==null && incoming.getCid()==B &&
                saved(incoming).getOpening()==8_000 && saved(incoming).getEnding()==9_000 &&
                db.lookups.equals(List.of(B)) && db.removedTracks.equals(List.of(target.getKey())),
                "explicit destination ignored while A selected");
        });
        check("public_lookup_retains_active_catalog_and_exception_behavior", () -> {
            row(A,"a",1_000,2_000,5_000).save();
            row(B,"b",3_000,4_000,6_000).save();
            VodConfig.selected=B;
            var active=History.findByName("Common title");
            require(active.size()==1 && active.get(0).getCid()==B,"public lookup no longer follows current catalog");
            VodConfig.selected=-1;
            require(History.findByName("Common title").isEmpty(),"public lookup threw during startup");
        });
        check("invalid_progress_remains_unsaved", () -> {
            var current=row(A,"new",C.TIME_UNSET,C.TIME_UNSET,C.TIME_UNSET);
            policy.saveProgress(current,true,8_000,-1,72_000);
            require(Task.queue.isEmpty() && saved(current)==null && RefreshEvent.count==0 &&
                db.lookups.isEmpty(),"invalid progress would schedule a save");
        });
        check("sync_switch_after_route_decision_never_writes_another_catalog", () -> {
            var inScope=row(A,"existing-a",2_000,5_000,17_000).save();
            var untouched=row(B,"existing-b",8_000,9_000,39_000).save();
            var imports=row(CATALOG_C,"remote",C.TIME_UNSET,C.TIME_UNSET,48_000);
            imports.setCreateTime(10_000);
            VodConfig.afterUrlRead=() -> VodConfig.selected=B;
            sync(A,false,imports);
            require(saved(untouched)!=null && !db.removedTracks.contains(untouched.getKey()) &&
                db.find(B,"site@@@remote@@@"+B)==null,"sync overwrote the other catalog");
            var landed=db.find(A,"site@@@remote@@@"+A);
            require(landed!=null && landed.getOpening()==2_000 && saved(inScope)==null &&
                db.lookups.equals(List.of(A)) && RefreshEvent.count==1,"wrong merge destination");
        });
        check("sync_switch_during_first_lookup_keeps_whole_incoming_batch", () -> {
            var inScope=row(A,"existing-a",2_000,5_000,17_000).save();
            var untouched=row(B,"existing-b",8_000,9_000,39_000).save();
            var first=row(CATALOG_C,"remote",C.TIME_UNSET,C.TIME_UNSET,48_000);
            first.setCreateTime(10_000);
            var second=row(CATALOG_C,"next",4_000,6_000,52_000);
            second.setVodName("Other title");
            db.afterLookup=() -> VodConfig.selected=B;
            sync(A,false,first,second);
            require(saved(untouched)!=null && db.find(B,"site@@@remote@@@"+B)==null &&
                db.find(B,"site@@@next@@@"+B)==null,"sync split across two catalogs");
            var landed=db.find(A,"site@@@remote@@@"+A);
            require(landed!=null && landed.getOpening()==2_000 && db.find(A,"site@@@next@@@"+A)!=null &&
                saved(inScope)==null && db.lookups.equals(List.of(A,A)),"lost some rows from destination");
        });
        check("successful_deferred_force_sync_only_replaces_target", () -> {
            var a=row(A,"keep-a",2_000,5_000,17_000).save();
            var b=row(B,"replace-b",8_000,9_000,39_000).save();
            var imports=row(CATALOG_C,"remote",3_000,4_000,48_000);
            sync(B,true,imports);
            require(VodConfig.loading!=null && saved(b)!=null && saved(a)!=null && RefreshEvent.count==0,
                "load must complete before force replacement");
            VodConfig.loading.success();
            require(saved(a)!=null && saved(b)==null && db.find(B,"site@@@remote@@@"+B)!=null &&
                db.lookups.equals(List.of(B)) && RefreshEvent.count==1,"successful sync used another catalog");
        });
        check("older_sync_still_does_not_replace_newer_local_row", () -> {
            var a=row(A,"keep-a",2_000,5_000,17_000).save();
            var imports=row(CATALOG_C,"remote",3_000,4_000,48_000);
            imports.setCreateTime(1_000);
            sync(A,false,imports);
            require(saved(a)!=null && db.find(A,"site@@@remote@@@"+A)==null &&
                db.removedTracks.isEmpty() && RefreshEvent.count==1,"older item replaced newer local progress");
        });
        System.out.printf("TV_HISTORY_CATALOG %d/%d host (production History/VodHistoryPolicy/Action entry; fake queue/DAO)%n",total-bad,total);
        if (bad!=0) System.exit(1);
    }
}
"""

base = args.root.resolve(strict=True) / "app/src/main/java/com/fongmi/android/tv"
with TemporaryDirectory(prefix="tv-history-catalog-") as temporary:
    temp = Path(temporary)
    out = temp / "classes"
    generated = []
    for name, body in STUBS.items():
        p = temp / (name + ".java")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("package " + name.rsplit("/", 1)[0].replace("/", ".") + ";\n" + body, encoding="utf-8")
        generated.append(p)
    fixture = temp / "HistoryCatalog.java"
    action = (base / "server/process/Action.java").read_text(encoding="utf-8")
    def action_method(name):
        start = action.index(name)
        end = action.index("\n    }", start) + len("\n    }")
        return action[start:end]
    entry = "\n".join(action_method(name) for name in
                      ("    public void syncHistory(", "    private Callback getCallback("))
    fixture.write_text(PROBE.replace("// INSERT_PRODUCTION_SYNC_ENTRY", entry), encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-d", out, fixture, base / "bean/History.java", base / "playback/vod/VodHistoryPolicy.java",
                    *generated], check=True, timeout=45)
    audit = subprocess.run(["java", "-cp", out, "HistoryCatalog"], check=False, timeout=15)
    raise SystemExit(audit.returncode)
