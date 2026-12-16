# SPDX-License-Identifier: GPL-3.0-only
"""Replay a local backup restore against real, temporary SQLite tables."""
import argparse
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

TABLES = ("site", "live", "keep", "config", "history", "track", "device")


def worker(db_file):
    db = sqlite3.connect(db_file, isolation_level=None)
    for table in TABLES:
        db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
    for line in sys.stdin:
        try:
            op, *args = line.split()
            if op == "begin" and not args:
                db.execute("BEGIN IMMEDIATE")
            elif op == "commit" and not args:
                db.execute("COMMIT")
            elif op == "rollback" and not args:
                db.execute("ROLLBACK")
            elif op in ("clear", "old") and not args:
                # Model Room's nested clear: independently atomic unless a
                # caller holds an enclosing transaction for the whole restore.
                if op == "old":
                    db.execute("DROP TRIGGER IF EXISTS fail_write")
                db.execute("SAVEPOINT clear_tables")
                try:
                    for table in TABLES:
                        db.execute(f"DELETE FROM {table}")
                        if op == "old":
                            db.execute(f"INSERT INTO {table} VALUES (1)")
                    db.execute("RELEASE clear_tables")
                except sqlite3.Error:
                    db.execute("ROLLBACK TO clear_tables")
                    db.execute("RELEASE clear_tables")
                    raise
            elif op == "fail" and len(args) == 1 and (args[0] in TABLES or args[0] == "clear"):
                table = "track" if args[0] == "clear" else args[0]
                action = "DELETE" if args[0] == "clear" else "INSERT"
                db.execute(f"CREATE TEMP TRIGGER fail_write BEFORE {action} ON {table} "
                           "BEGIN SELECT RAISE(ABORT, 'synthetic write failure detail'); END")
            elif op == "insert" and len(args) == 2 and args[0] in TABLES:
                db.execute(f"INSERT INTO {args[0]} VALUES (?)", (int(args[1]),))
            elif op == "snapshot" and not args:
                rows = [db.execute(f"SELECT id FROM {table} ORDER BY id").fetchall() for table in TABLES]
                print("/".join(",".join(str(row[0]) for row in group) for group in rows), flush=True)
                continue
            else:
                raise AssertionError(op)
            print("ok", flush=True)
        except sqlite3.Error:
            print("error synthetic write failure detail", flush=True)
    db.close()
    return 0


STORE = r'''
import java.io.*;
import java.util.List;
import com.fongmi.android.tv.bean.*;
public final class AppDatabase {
    public static final AppDatabase INSTANCE=new AppDatabase();
    public static AppDatabase get(){return INSTANCE;}
    private BufferedReader response;
    private PrintWriter request;
    private Process sqlite;
    public void open(String python,String script,String database) throws IOException {
        sqlite = new ProcessBuilder(python,"-I","-B",script,"--worker",database).start();
        response = new BufferedReader(new InputStreamReader(sqlite.getInputStream()));
        request = new PrintWriter(sqlite.getOutputStream(),true);
    }
    public void close() throws Exception {
        request.close();
        if(sqlite.waitFor()!=0) throw new AssertionError("Fixture SQLite child failed");
    }
    public String sql(String query) {
        request.println(query);
        try {
            String answer=response.readLine();
            if(answer==null)throw new AssertionError("Fixture child gave no response");
            if(answer.startsWith("error "))throw new IllegalStateException(answer.substring(6));
            return answer;
        } catch(IOException e) {throw new AssertionError(e);}
    }
    public static final class Dao<T> {
        final String table;
        final java.util.function.ToIntFunction<T> id;
        Dao(String table,java.util.function.ToIntFunction<T> id){this.table=table;this.id=id;}
        public List<T> findAll(){throw new AssertionError("This test restores generated backups only");}
        public void insertOrUpdate(List<T> rows){for (T row:rows) get().sql("insert "+table+" "+id.applyAsInt(row));}
    }
    public Dao<Site> getSiteDao(){return new Dao<>("site",Site::id);}
    public Dao<Live> getLiveDao(){return new Dao<>("live",Live::id);}
    public Dao<Keep> getKeepDao(){return new Dao<>("keep",Keep::id);}
    public Dao<Config> getConfigDao(){return new Dao<>("config",Config::id);}
    public Dao<History> getHistoryDao(){return new Dao<>("history",History::id);}
    public void clearAllTables(){sql("clear");}
    public void runInTransaction(Runnable body) {
        sql("begin");
        try {body.run();sql("commit");}
        catch(RuntimeException error){sql("rollback");throw error;}
    }
}
'''

PROBE = r'''
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.List;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.impl.Callback;
import com.github.catvod.utils.*;
public class BackupRollback {
    static final String OLD="1/1/1/1/1/1/1", RESTORED="2/2/2/2/2//";
    static int count, pass;
    static void check(String name,boolean ok){count++;if(ok)pass++;else System.out.println("FAIL "+name);}
    static final class Finish extends Callback {
        int done, failed, thrown;
        public void success(){done++;}
        public void error(){failed++;}
    }
    static Finish restore(File backup){
        Finish finish=new Finish();
        BackupManager.restore(backup,finish);
        check("restore scheduled once on serial queue",Task.serial.size()==1&&App.ui.isEmpty());
        try {Task.serial.remove().run();} catch(RuntimeException escaped){finish.thrown++;}
        while(!App.ui.isEmpty()) App.ui.remove().run();
        return finish;
    }
    static File write(String name,String json){
        File file=new File(Path.backup(),name+".tv");
        if(!Archive.gzipCompress(json.getBytes(StandardCharsets.UTF_8),file)) throw new AssertionError();
        return file;
    }
    public static void main(String[] args) throws Exception {
        Path.fixture=new File(args[0]);
        AppDatabase db=AppDatabase.get();
        db.open(args[1],args[2],new File(Path.fixture,"scratch.sqlite").getPath());
        File next=write("ordinary","""
            {"config":[{"id":2}],"site":[{"id":2}],"live":[{"id":2}],"keep":[{"id":2}],
             "history":[{"id":2}],"prefers":{"view_preference":"from backup"}}
            """);
        try {
            for(String phase:List.of("clear","site","live","keep","config","history")){
                db.sql("old");
                db.sql("fail "+phase);
                Prefers.put("view_preference","original");
                android.util.Log.messages.clear();
                Finish r=restore(next);
                check("restore failure at "+phase+" reaches UI once, without escaping worker",r.done==0&&r.failed==1&&r.thrown==0);
                check("failure at "+phase+" leaves all seven original SQLite tables",OLD.equals(db.sql("snapshot")));
                check("failure at "+phase+" doesn't apply backup preferences",Prefers.getString("view_preference").equals("original"));
                check("failure at "+phase+" doesn't log supplied record/exception text from backup",
                        android.util.Log.messages.stream().noneMatch(m->m.contains("synthetic write failure detail")));
            }
            db.sql("old");
            var success=restore(next);
            check("healthy subsequent backup completes once",success.done==1&&success.failed==0&&success.thrown==0);
            check("healthy restore replaces all backed rows with same original clear behavior",RESTORED.equals(db.sql("snapshot")));
            check("healthy restore still applies backup preferences",Prefers.getString("view_preference").equals("from backup"));

            var empty=write("no-configuration","""
                {"config":[],"prefers":{"view_preference":"invalid"}}
                """);
            var rejected=restore(empty);
            check("missing config is still refused, with no table or preference changes",
                    rejected.done==0&&rejected.failed==1&&RESTORED.equals(db.sql("snapshot"))&&Prefers.getString("view_preference").equals("from backup"));
        } finally {
            db.close();
        }
        System.out.printf("BACKUP_SQLITE_ROLLBACK %d/%d; synthetic SQLite data; Android Room NOT_RUN%n",pass,count);
        if(pass!=count) System.exit(1);
    }
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    script = Path(__file__).resolve()
    parser.add_argument("--root", type=Path, default=script.parents[2])
    parser.add_argument("--gson", type=Path, help="Pinned local Gson JAR.")
    parser.add_argument("--worker", type=Path)
    args = parser.parse_args()
    if args.worker is not None:
        return worker(args.worker)
    if args.gson is None:
        parser.error("--gson is required")
    base = args.root / "app/src/main/java/com/fongmi/android/tv"
    cat = args.root / "catvod/src/main/java/com/github/catvod/utils"
    # Reuse only the Android/queue/IO doubles, not the previous preference test.
    stubs = dict(runpy.run_path(str(script.with_name("check-backup-preference-types.py")))["STUBS"])
    stubs["com/fongmi/android/tv/db/AppDatabase"] = STORE
    stubs["android/util/Log"] = """public final class Log {
        public static final java.util.List<String> messages=new java.util.ArrayList<>();
        public static int w(String tag,String message){messages.add(message);return 0;}
        public static int w(String tag,String message,Throwable error){messages.add(message+" "+error.getMessage());return 0;}
    }"""
    for name in ("Config", "History", "Site", "Live", "Keep"):
        stubs["com/fongmi/android/tv/bean/" + name] = f"public record {name}(int id){{}}"
    with TemporaryDirectory(prefix="backup-sqlite-rollback-") as td:
        t = Path(td)
        data = t / "only-synthetic-data"
        data.mkdir()
        files = [base / "bean/Backup.java", base / "db/BackupManager.java", cat / "Prefers.java", cat / "Archive.java"]
        for name, body in stubs.items():
            file = t / (name + ".java")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("package " + name.rsplit("/", 1)[0].replace("/", ".") + "; " + body)
            files.append(file)
        probe = t / "BackupRollback.java"
        probe.write_text(PROBE)
        subprocess.run(["javac", "-encoding", "UTF-8", "-cp", str(args.gson), "-d", t, *files, probe], check=True)
        return subprocess.run(["java", "-cp", f"{t}:{args.gson}", "BackupRollback", data, sys.executable, script]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
