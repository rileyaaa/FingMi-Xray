"""Normal TV file picker row ownership; real Leanback adapter/selection, only temporary synthetic files."""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]/"app/src/leanback/java/com/fongmi/android/tv/ui"
def oid(p):
    b=p.read_bytes();return hashlib.sha1(f"blob {len(b)}\0".encode()+b,usedforsecurity=False).hexdigest()
def run(mode,base=None):
    extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
    ap=ROOT/"adapter/FileAdapter.java" if base is None else base/"FileAdapter.java"
    fp=ROOT/"activity/FileActivity.java" if base is None else base/"FileActivity.java"
    if mode=="baseline":
        assert oid(ap)=="b14eecf87668a3f43ab13a8d7209ca3ea6ccd660"
    assert oid(fp)=="b5eba22c0a49622b23e50bc5843521564bee5a1a"
    adapter=ap.read_text();adapter=adapter[adapter.index("public class FileAdapter"):].replace("public class FileAdapter","static class FileAdapter",1)
    activity=extract(fp.read_text(),"public void onItemClick(File file, boolean directory) {")
    code=(HERE/"library-card-input-owner/FilePicker.java.in").read_text().replace("@@ADAPTER@@",adapter).replace("@@ACTIVITY@@",activity)
    with TemporaryDirectory(prefix="tv593-stock-file-input-") as td:
        p=Path(td)/"FilePicker.java";p.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        for cls in Path(td).glob("*.class"):assert int.from_bytes(cls.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"FilePicker",td],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":
            return 0 if r.returncode==2 and "FILE_CARD_OWNER 5/10 FAILURES queued_click_rebind_never_selects_new_file,held_ok_rebind_never_selects_new_file,same_cached_row_old_listener_rejected,recycled_old_queue_refused,hidden_or_detached_refused" in r.stdout else 3
        return 0 if r.returncode==0 and "FILE_CARD_OWNER 10/10 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:
        # The replacement picker is compiled as a complete class against the
        # real adapter. Keep all ten earlier input-owner checks and also run
        # the full mounted-volume/legacy-selection contract before Android.
        suite=HERE.parent/"vod-source-ownership-check/check-local-file-picker.py"
        result=subprocess.run([sys.executable,"-I","-B",str(suite)],capture_output=True,text=True,timeout=40)
        print(result.stdout,end="")
        if result.stderr:print(result.stderr,end="",file=sys.stderr)
        required=("FILE_CARD_OWNER 10/10 FAILURES ", "TV_FILE_NAVIGATION 24/24", "TV_A07_MOUNTED_VOLUMES 33/33")
        if result.returncode!=0 or not all(line in result.stdout for line in required):
            raise SystemExit(4)
        # The selected original file must remain usable when its normal path
        # contains a space, Unicode, or percent characters on a removable volume.
        paths=subprocess.run([sys.executable,"-I","-B",str(HERE/"test-tv-selected-file-url.py")],
                             check=False,timeout=20)
        raise SystemExit(paths.returncode)
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
