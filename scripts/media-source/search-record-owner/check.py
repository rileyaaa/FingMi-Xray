"""Normal TV recommendation and recent-search contracts.
Requires a local executable Android framework reference JAR containing org.json
(not the stub-only compile SDK), JDK21+, and Python. No network or device calls.
Example: python3 -I -B scripts/media-source/search-record-owner/check.py /path/to/android-all.jar
"""
from pathlib import Path
import shutil, subprocess, sys, tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LEAN=ROOT/"app/src/leanback/java/com/fongmi/android/tv"

def main():
    if len(sys.argv)!=2:
        raise SystemExit("Provide an existing Android framework reference JAR")
    ref=Path(sys.argv[1]).resolve(strict=True)
    if not ref.is_file():
        raise SystemExit("Reference must be a local file")
    with tempfile.TemporaryDirectory(prefix="tv-search-record-owner-") as tmp:
        work=Path(tmp);candidate=work/"candidate";candidate.mkdir()
        for part in ("ui/activity/SearchActivity.java","ui/activity/CollectActivity.java",
                     "ui/adapter/RecordAdapter.java","utils/TvSearchRecords.java"):
            source=LEAN/part
            shutil.copyfile(source,candidate/source.name)
        subprocess.run([sys.executable,"-I","-B",str(HERE/"project-search.py"),"candidate"],cwd=work,check=True)
        out=work/"classes";out.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8",
                        "-cp",str(ref),"-d",str(out),str(work/"project/SearchProjection.java"),
                        str(candidate/"TvSearchRecords.java"),str(HERE/"SearchHarness.java"),
                        str(HERE/"InteractionHarness.java")],cwd=work,check=True)
        for klass in ("SearchHarness","InteractionHarness"):
            subprocess.run(["java","-cp",f"{out}:{ref}",klass],cwd=work,check=True)
    print("TV_SEARCH_RECORD_OWNER_HOST_COMPLETE")
if __name__=="__main__":
    main()
