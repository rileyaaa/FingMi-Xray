# SPDX-License-Identifier: GPL-3.0-only
"""Exercise real backup archives and typed preferences with synthetic data."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

STUBS = {
    "androidx/annotation/NonNull": "public @interface NonNull {}",
    "android/util/Log": """public final class Log {
        public static void w(String tag,String message,Throwable error){throw new AssertionError(error);}
    }""",
    "android/content/SharedPreferences": """public final class SharedPreferences {
        private final java.util.Map<String,Object> map = new java.util.HashMap<>();
        public java.util.Map<String,Object> getAll(){return new java.util.HashMap<>(map);}
        public void clearFixture(){map.clear();}
        public String getString(String k,String d){return (String)map.getOrDefault(k,d);}
        public int getInt(String k,int d){return (Integer)map.getOrDefault(k,d);}
        public long getLong(String k,long d){return (Long)map.getOrDefault(k,d);}
        public float getFloat(String k,float d){return (Float)map.getOrDefault(k,d);}
        public boolean getBoolean(String k,boolean d){return (Boolean)map.getOrDefault(k,d);}
        public Editor edit(){return new Editor();}
        public final class Editor {
            private final java.util.Map<String,Object> pending=new java.util.HashMap<>();
            public Editor putString(String k,String v){pending.put(k,v);return this;}
            public Editor putInt(String k,int v){pending.put(k,v);return this;}
            public Editor putLong(String k,long v){pending.put(k,v);return this;}
            public Editor putFloat(String k,float v){pending.put(k,v);return this;}
            public Editor putBoolean(String k,boolean v){pending.put(k,v);return this;}
            public Editor remove(String k){pending.put(k,null);return this;}
            public void apply(){pending.forEach((k,v)->{if(v==null)map.remove(k);else map.put(k,v);});}
        }
    }""",
    "androidx/preference/PreferenceManager": """public class PreferenceManager {
        private static final android.content.SharedPreferences store=new android.content.SharedPreferences();
        public static android.content.SharedPreferences getDefaultSharedPreferences(Object context){return store;}
    }""",
    "com/github/catvod/Runtime": "public class Runtime {public static Object context(){return Runtime.class;} }",
    "com/github/catvod/utils/Task": """public class Task {
        public static final java.util.ArrayDeque<Runnable> serial=new java.util.ArrayDeque<>();
        public static void executeSerial(Runnable task){serial.add(task);}
    }""",
    "com/github/catvod/utils/Path": """public final class Path {
        public static java.io.File fixture;
        public static java.io.File tv(){return fixture;}
        public static java.io.File backup(){var dir=new java.io.File(tv(),"backup");dir.mkdirs();return dir;}
        public static java.util.List<java.io.File> list(java.io.File dir){
            var list=dir.listFiles(); return list==null? java.util.List.of():java.util.Arrays.asList(list);
        }
        public static void move(java.io.File from,java.io.File to) throws java.io.IOException {
            java.nio.file.Files.move(from.toPath(),to.toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
        public static void clear(java.io.File file){if(file!=null)file.delete();}
        public static String read(java.io.InputStream stream){
            try{return new String(stream.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);}
            catch(java.io.IOException invalid){return "";}
        }
        public static void requireSpace(java.io.File dir,long bytes){throw new AssertionError("not a ZIP fixture");}
        public static java.io.File create(java.io.File file){throw new AssertionError("not a ZIP fixture");}
    }""",
    "com/fongmi/android/tv/App": """public class App {
        private static final com.google.gson.Gson gson=new com.google.gson.Gson();
        public static com.google.gson.Gson gson(){return gson;}
        public static final java.util.ArrayDeque<Runnable> ui=new java.util.ArrayDeque<>();
        public static void post(Runnable task){ui.add(task);}
    }""",
    "com/fongmi/android/tv/impl/Callback": "public class Callback { public void success(){} public void error(){} }",
    "com/fongmi/android/tv/utils/Formatters": """public class Formatters {
        public static final java.time.format.DateTimeFormatter DATE=java.time.format.DateTimeFormatter.ISO_LOCAL_DATE;
    }""",
    "com/fongmi/android/tv/db/AppDatabase": """public class AppDatabase {
        public static final AppDatabase db=new AppDatabase();
        public static AppDatabase get(){return db;}
        public static class Dao<T> {
            final java.util.List<T> rows=new java.util.ArrayList<>();
            public java.util.List<T> findAll(){return new java.util.ArrayList<>(rows);}
            public void insertOrUpdate(java.util.List<T> data){rows.addAll(data);}
        }
        private final Dao<com.fongmi.android.tv.bean.Config> config=new Dao<>();
        private final Dao<com.fongmi.android.tv.bean.History> history=new Dao<>();
        private final Dao<com.fongmi.android.tv.bean.Site> site=new Dao<>();
        private final Dao<com.fongmi.android.tv.bean.Live> live=new Dao<>();
        private final Dao<com.fongmi.android.tv.bean.Keep> keep=new Dao<>();
        public Dao<com.fongmi.android.tv.bean.Config> getConfigDao(){return config;}
        public Dao<com.fongmi.android.tv.bean.History> getHistoryDao(){return history;}
        public Dao<com.fongmi.android.tv.bean.Site> getSiteDao(){return site;}
        public Dao<com.fongmi.android.tv.bean.Live> getLiveDao(){return live;}
        public Dao<com.fongmi.android.tv.bean.Keep> getKeepDao(){return keep;}
        public void clearAllTables(){config.rows.clear();history.rows.clear();site.rows.clear();live.rows.clear();keep.rows.clear();}
    }""",
}

PROBE = r'''
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.List;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.github.catvod.utils.*;

public class BackupTypes {
    static int count, pass;
    static void test(String name,boolean ok){count++;if(ok)pass++;else System.out.println("FAIL "+name);}
    static final class Result extends Callback {
        int done,failed;
        public void success(){done++;}
        public void error(){failed++;}
    }
    static Result restore(File archive){
        var r=new Result();BackupManager.restore(archive,r);
        Task.serial.removeFirst().run();App.ui.removeFirst().run();
        return r;
    }
    static File make(String name,String json){
        var f=new File(Path.backup(),name+".tv");
        if(!Archive.gzipCompress(json.getBytes(StandardCharsets.UTF_8),f))throw new AssertionError("Unable to create fixture");
        return f;
    }
    static boolean value(String key,Class<?> kind,Object value){
        Object got=Prefers.getPrefers().getAll().get(key);
        return got!=null&&got.getClass()==kind&&got.equals(value);
    }
    public static void main(String[] args){
        Path.fixture=new File(args[0]);
        var db=AppDatabase.get();db.getConfigDao().insertOrUpdate(List.of(new Config(4)));
        db.getHistoryDao().insertOrUpdate(List.of(new History(8)));
        DanmakuSetting.putDurationMs(12300L);DanmakuSetting.putFixedDurationMs(7600L);
        Prefers.put("module_update_sample",3_400_000_001L);
        Prefers.put("module_update_small",42L);
        Prefers.put("max_count",321);
        Prefers.put("caption_scale",0.125f);
        Prefers.put("unchanged_text","fixture");
        Prefers.put("menu_toggle",true);
        var saved=new Result();BackupManager.backup(saved);
        test("backup submitted asynchronously",saved.done==0&&saved.failed==0);
        Task.serial.removeFirst().run();App.ui.removeFirst().run();
        var files=BackupManager.getFiles();
        test("exact backup entry produces one readable gzip",saved.done==1&&saved.failed==0&&files.size()==1&&Archive.readGzip(files.getFirst()).contains("12300"));
        var archive=files.getFirst();
        Prefers.getPrefers().clearFixture();
        db.clearAllTables();
        var success=restore(archive);
        test("archive restore reports success once",success.done==1&&success.failed==0);
        test("ordinary backup still restores config and history",db.getConfigDao().findAll().equals(List.of(new Config(4)))&&db.getHistoryDao().findAll().equals(List.of(new History(8))));
        test("old format duration value round-trips through real settings getter",DanmakuSetting.getDurationMs()==12300L&&value("danmaku_duration",Long.class,12300L));
        test("old format fixed duration round-trips through real settings getter",DanmakuSetting.getFixedDurationMs()==7600L&&value("danmaku_fixed_duration",Long.class,7600L));
        test("larger module marker survives old-format backup without truncation",Prefers.getLong("module_update_sample")==3_400_000_001L);
        test("small module marker remains Long, not same-valued Integer",Prefers.getLong("module_update_small")==42L&&value("module_update_small",Long.class,42L));
        test("unrelated integer remains Integer",value("max_count",Integer.class,321));
        test("unrelated decimal remains Float",value("caption_scale",Float.class,0.125f));
        test("unrelated text and switch preserved",value("unchanged_text",String.class,"fixture")&&value("menu_toggle",Boolean.class,true));

        DanmakuSetting.putDurationMs(11000L);DanmakuSetting.putFixedDurationMs(6300L);
        Prefers.put("module_update_sample",17L);
        var invalid=make("out-of-range", """
            {"config":[{"id":4}],"prefers":{"danmaku_duration":12345.5,"danmaku_fixed_duration":"7000",
            "module_update_sample":9223372036854775808,"max_count":121}}
            """);
        success=restore(invalid);
        test("legacy fractional duration is not coerced to metadata",DanmakuSetting.getDurationMs()==11000L);
        test("quoted duration does not overwrite the valid setting",DanmakuSetting.getFixedDurationMs()==6300L);
        test("invalid long does not wrap a module preference",Prefers.getLong("module_update_sample")==17L);
        test("invalid typed setting does not prevent restoring other valid preferences",success.done==1&&Prefers.getInt("max_count")==121);
        Result rejected=restore(make("empty-config", "{\"config\":[],\"prefers\":{\"max_count\":9}}"));
        test("existing empty-configuration refusal still does not touch preferences",rejected.failed==1&&rejected.done==0&&Prefers.getInt("max_count")==121);
        System.out.printf("BACKUP_TYPED_PREFERENCES %d/%d JVM; real GZIP/Gson and typed preference adapter; no Android database or device%n",pass,count);
        if(pass!=count)System.exit(1);
    }
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--gson", type=Path, required=True, help="Existing pinned Gson jar; never fetched by this test.")
    args = parser.parse_args()
    base = args.root / "app/src/main/java/com/fongmi/android/tv"
    cat = args.root / "catvod/src/main/java/com/github/catvod/utils"
    settings = (base / "setting/DanmakuSetting.java").read_text()
    keys = ("getDurationMs", "putDurationMs", "getFixedDurationMs", "putFixedDurationMs")
    constants = re.findall(r"(?m)^    private static final long (?:MIN|MAX)_(?:FIXED_)?DURATION_MS = \d+L;", settings)
    assert len(constants) == 4
    methods = [re.search(rf"(?ms)^    public static (?:void|long) {name}\([^\n]*\) \{{.*?^    \}}", settings)[0] for name in keys]
    stubs = dict(STUBS)
    stubs["com/fongmi/android/tv/setting/DanmakuSetting"] = (
        "import com.github.catvod.utils.Prefers; public class DanmakuSetting {\n" + "\n".join(constants + methods) + "}"
    )
    for name in ("Config", "History", "Site", "Live", "Keep"):
        stubs["com/fongmi/android/tv/bean/" + name] = f"public record {name}(int id){{}}"
    with TemporaryDirectory(prefix="backup-pref-types-") as tmp:
        root = Path(tmp)
        data = root / "synthetic"
        data.mkdir()
        files = [base / "bean/Backup.java", base / "db/BackupManager.java", cat / "Prefers.java", cat / "Archive.java"]
        for name, src in stubs.items():
            file = root / (name + ".java")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("package " + name.rsplit("/", 1)[0].replace("/", ".") + "; " + src)
            files.append(file)
        runner = root / "BackupTypes.java"
        runner.write_text(PROBE)
        subprocess.run(["javac", "-encoding", "UTF-8", "-cp", str(args.gson), "-d", root, *files, runner], check=True)
        return subprocess.run(["java", "-cp", str(root) + ":" + str(args.gson), "BackupTypes", data]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
