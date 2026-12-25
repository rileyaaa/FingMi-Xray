"""Exact TV Home history UI and generated read-owner/forget methods, synthetic storage and serial/main queues only."""
import ast
import hashlib
import re
import sqlite3
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOME = "app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java"
HISTORY = "app/src/main/java/com/fongmi/android/tv/bean/History.java"
GEN = "scripts/media-source/tv-source.py"


def read(root, path, pin=None):
    raw = (root / path).read_bytes()
    if pin:
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False).hexdigest() == pin
    return raw.decode("utf-8")


def block(source, signature):
    anchor = "\n    " + signature + " {"
    assert source.count(anchor) == 1, signature
    start = source.index(anchor) + 5
    end = source.index("{", start)
    depth = 1
    while depth:
        end += 1
        depth += (source[end] == "{") - (source[end] == "}")
    return source[start:end + 1]


def literal(tree, func, prefix):
    node = next(f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == func)
    values = [c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.startswith(prefix)]
    assert len(values) == 1, (func, prefix)
    return values[0]


def project(root, baseline):
    home = read(root, HOME, "05072005d488290444808a2081dc77243b252eb5" if baseline else None)
    hist = read(root, HISTORY, "f56940e6a049dc5a1464f11925a617fe883b0251")
    gen = ast.parse(read(root, GEN, "41590a411d75224cb369d5bdef003ecf397f5dac"))
    owner = literal(gen, "tv_history_store_owner", "    private transient long saveTime;\n")
    fence = literal(gen, "tv_incognito_history_order", "public class VodHistoryPolicy {\n\n")
    fence = fence[fence.index("    private record HistoryWriteKey"):fence.index("    private static void retireHistoryWrite")]
    wrapper = literal(gen, "tv_history_write_ownership", "    public static History forgetHistory")
    forget = fence.replace("    private static void forgetIncognitoHistory(History history) {", wrapper, 1)
    fields = "private final Map<Integer, History> pendingHistoryClears = new HashMap<>();"
    names = ["private void getHistory()", "private void getHistory(boolean renew)", "private void setHistoryDelete(boolean delete)",
             "private void clearHistory(History item)", "private int getHistoryIndex()", "private int getRecommendIndex()",
             "public boolean isCurrentHistory(HistoryPresenter source, History item)", "public void onItemDelete(History item)",
             "public boolean onLongClick(History item)"]
    if not baseline:
        assert fields in home
        names += ["private boolean historyClearPending(History item)", "private void finishHistoryClear(History item, boolean committed)",
                  "private void refreshHistoryAfterDelete(History item, boolean committed)"]
    fixture = (HERE / "history-delete-receipt/HomeHistoryReceipt.java.in").read_text()
    history_methods = ["public static List<History> get()", "public static List<History> get(int cid)",
                       "public static void delete(int cid)", "public History delete()", "public boolean equals(@Nullable Object obj)",
                       "public int hashCode()"]
    methods = "\n".join(block(home, name) for name in names)
    methods = methods.replace("com.fongmi.android.tv.playback.vod.VodHistoryPolicy", "VodHistoryPolicy")
    fixture = fixture.replace("@@STORE@@", owner).replace("@@FORGET@@", forget)
    fixture = fixture.replace("@@HOME_FIELDS@@", "" if baseline else fields).replace("@@HOME_METHODS@@", methods)
    fixture = fixture.replace("@@HISTORY_METHODS@@", "\n".join(block(hist, name) for name in history_methods))
    assert "@@" not in fixture
    return fixture


def sql_proof(root):
    source = read(root, "app/src/main/java/com/fongmi/android/tv/db/dao/HistoryDao.java", "ef213b1782b7fbdce76d9f0c53cc0ffaf1747d23")
    query = re.findall(r'@Query\("([^"]+)"\)\s+public abstract void delete\(int cid(?:, String key)?\);', source)
    assert len(query) == 2
    one, all_rows = query
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE History(cid INTEGER, key TEXT, PRIMARY KEY(cid,key))")
        conn.executemany("INSERT INTO History VALUES (?,?)", [(1,"a"),(1,"b"),(2,"a")])
        rows = lambda: conn.execute("SELECT cid,key FROM History ORDER BY cid,key").fetchall()
        conn.execute(one, {"cid":1,"key":"a"})
        assert rows() == [(1,"b"),(2,"a")]
        conn.execute("CREATE TRIGGER refuse BEFORE DELETE ON History WHEN OLD.cid=1 BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        try:
            conn.execute(all_rows, {"cid":1})
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("synthetic storage refusal was not observed")
        assert rows() == [(1,"b"),(2,"a")]
        conn.execute("DROP TRIGGER refuse")
        conn.execute(all_rows, {"cid":1})
        assert rows() == [(2,"a")]
        conn.execute("INSERT INTO History VALUES (1,'new')")
        assert rows() == [(1,"new"),(2,"a")]
    print("TV_HOME_HISTORY_DAO_SQL 4/4 actual SQLite; synthetic rows")


if __name__ == "__main__":
    baseline = len(sys.argv) == 3 and sys.argv[1] == "baseline"
    assert baseline or len(sys.argv) == 1
    root = Path(sys.argv[2]) if baseline else ROOT
    sql_proof(root)
    with TemporaryDirectory(prefix="tv593-home-delete-") as scratch:
        java = Path(scratch) / "HomeHistoryReceipt.java"
        java.write_text(project(root, baseline))
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-Xlint:-options", "-d", scratch, str(java)], check=True, timeout=30)
        assert int.from_bytes((Path(scratch)/"HomeHistoryReceipt.class").read_bytes()[6:8], "big") == 61
        result = subprocess.run(["java", "-cp", scratch, "HomeHistoryReceipt"], capture_output=True, text=True, timeout=10)
        print(result.stdout,end="")
        if result.stderr:
            print(result.stderr)
            raise SystemExit(5)
        raise SystemExit(result.returncode)
