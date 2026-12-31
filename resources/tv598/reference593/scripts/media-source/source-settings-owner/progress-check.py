"""Exercise the TV settings source-loading UI owner using exact source methods.
Uses Java dialog/lifecycle/loader doubles, not Android, HTTP, or a real source.
Run: python3 -I -B scripts/media-source/source-settings-owner/progress-check.py
"""
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SETTING = ROOT / "app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingActivity.java"
NOTIFY = ROOT / "app/src/main/java/com/fongmi/android/tv/utils/Notify.java"


def method(source, name, optional=False):
    match = re.search(r"^    (?:private|public|protected)(?: static)? \w+ "+name+r"\(", source, re.M)
    if optional and match is None:
        return ""
    assert match, name
    first = source.index("{", match.start())
    depth, last = 1, first+1
    while depth:
        depth += (source[last] == "{") - (source[last] == "}")
        last += 1
    return source[match.start():last]


def main():
    text, notify = SETTING.read_text(), NOTIFY.read_text()
    fields = "\n".join(line for line in text.splitlines()
                       if re.match(r"    private (?:final Object\[\] fileConfigOwner|Object backupStorageOwner|Object sourceUiOwner|History.StoreAccess sourceUiStore|int sourceUiType|AlertDialog sourceProgress|boolean sourceCacheRefreshPending)", line))
    cls = """import java.util.*;import java.io.File;
class SettingActivity extends Activity {
    int cacheReads,otherReads;
    void storage(Runnable action){withBackupStorage(action);}
    public void setOtherText(){otherReads++;}
    public enum RestoreRefresh { SETTINGS, CACHE }
    private static class RestoreCallback extends Callback {}
    public void setCacheText(){cacheReads++;}
    public void select(int type){setConfig(new Config(type));}
    public void chooseDefault(){setWallDefault(null);}
    public void refresh(){setWallRefresh(null);}
""" + fields + "\n".join(method(text, n, n in {"onStart","onStop","sourceUiVisible","ownsSourceProgress","retireSourceProgress"})
        for n in ("onStart", "onStop", "setConfig", "load", "sourceUiVisible",
                  "ownsSourceProgress", "retireSourceProgress", "getCallback", "setWallDefault", "setWallRefresh", "onRestoreRefresh", "restoreBackup", "withBackupStorage")) + "\n}\n"
    cls += """
class Notify {
    private static final Notify INSTANCE=new Notify();
    private AlertDialog mDialog;
    private static Notify get(){return INSTANCE;}
    static void show(String msg){Harness.toasts.add(msg);}
    static void show(int value){show("resource");}
""" + "\n".join(method(notify, n) for n in ("progress", "dismiss", "create")) + "\n}\n"
    with tempfile.TemporaryDirectory(prefix="tv-source-progress-") as folder:
        out = Path(folder)
        (out / "SettingActivity.java").write_text(cls)
        (out/"History.java").write_text(runpy.run_path(str(Path(__file__).with_name("store-fixture.py")))["history_class"](ROOT))
        clsfiles = [str(out/"History.java"),str(out/"SettingActivity.java"), str(Path(__file__).with_name("ProgressHarness.java"))]
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source","17",
                        "-target","17","-Xlint:-options","-encoding","UTF-8","-d",str(out),*clsfiles],
                       check=True, cwd=out)
        subprocess.run(["java","-cp",str(out),"ProgressHarness"], check=True,cwd=out)


if __name__ == "__main__":
    main()
