"""Ordinary TV source-history row identity, backup store owner and atomic deletion.
Run with JDK17+ and Python; only synthetic records, real JVM locks and in-memory SQLite.
No Android device, network, SDK download or user data.
"""
from pathlib import Path
import runpy, shutil, subprocess, sys, tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LEAN=ROOT/"app/src/leanback/java/com/fongmi/android/tv"
MAIN=ROOT/"app/src/main/java/com/fongmi/android/tv"

def main():
    gen=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    with tempfile.TemporaryDirectory(prefix="tv-config-history-owner-") as tmp:
        work=Path(tmp);fixture=work/"fixture";candidate=work/"candidate"
        candidate.mkdir()
        for name,content in runpy.run_path(str(HERE/"fixtures.py"))["STUBS"].items():
            p=fixture/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
        (candidate/"History.generated.java").write_text(gen["tv_history_store_owner"]((MAIN/"bean/History.java").read_text()))
        shutil.copyfile(LEAN/"ui/adapter/ConfigAdapter.java",candidate/"ConfigAdapter.java")
        shutil.copyfile(LEAN/"ui/dialog/HistoryDialog.java",candidate/"HistoryDialog.java")
        subprocess.run([sys.executable,"-I","-B",str(HERE/"prepare.py"),"candidate"],cwd=work,check=True)
        out=work/"classes";out.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-Xlint:-options","-encoding","UTF-8","-d",str(out),
                        *[str(p) for p in fixture.rglob("*.java")],str(candidate/"ConfigAdapter.java"),
                        str(HERE/"OwnerHarness.java"),str(HERE/"StoreLockHarness.java")],cwd=work,check=True)
        for klass in ("OwnerHarness","StoreLockHarness"):
            subprocess.run(["java","-cp",str(out),klass],cwd=work,check=True)
    subprocess.run([sys.executable,"-I","-B",str(HERE/"sqlite-proof.py")],check=True)
    print("TV_CONFIG_HISTORY_OWNER_HOST_COMPLETE")
if __name__=="__main__":
    main()
