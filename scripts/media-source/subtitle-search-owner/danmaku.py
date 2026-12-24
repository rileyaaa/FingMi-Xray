"""Exercise real TV danmaku search/response/cancel methods with synthetic calls only."""
import importlib.util,runpy,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
# Use the same exact Java method projection and Git-pin check as subtitle owner.
helpers=runpy.run_path(str(HERE/"check.py"))
extract,oid=helpers["extract"],helpers["oid"]
def run(mode):
    root=HERE.parents[2];base=root/"app/src/main/java/com/fongmi/android/tv"
    paths=[base/name for name in ("ui/dialog/DanmakuSearchDialog.java","api/DanmakuApi.java","impl/ApiCallback.java")]
    assert tuple(oid(p) for p in paths)==("f3f0f73c36bfc98cf0b4be71055807ec62da6efe",
        "a9a1e649c6f42b6685aba6e5325a923a0a0e1cb7","07771e1a6aad8e8c2bf5b5a11a8b9786edad19fc")
    dialog,api,cb=[p.read_text() for p in paths]
    if mode=="candidate":
        generator=runpy.run_path(str(HERE.parent/"tv-source.py"))
        dialog=generator["tv_danmaku_search_owner"](dialog)
    d=("private void search() {","public void onItemClick(Danmaku item) {","private void onSuccess(List<Danmaku> items) {",
       "private void onError(Exception e) {","private boolean checkSearchEndpoint() {","private boolean checkSearchPlayback() {",
       "private boolean isCurrentPlayback() {","private void clearResults() {")
    a=("public void cancel() {","public void searchAt(String endpoint, String name, String episode, Call.Factory scope,",
       "private static String read(Response response) throws IOException {")
    c=("public static void post(int requestId, AtomicInteger currentId, Runnable action) {",
       "public void onResponse(@NonNull Call call, @NonNull Response response) {","public void onFailure(@NonNull Call call, @NonNull IOException e) {")
    template=(HERE/"DanmakuHarness.java.in").read_text()
    callbacks="\n".join(extract(cb,x).replace("@NonNull ","") for x in c)
    output=template.replace("@@CALLBACK@@",callbacks).replace("@@API@@","\n".join(extract(api,x) for x in a)).replace("@@DIALOG@@","\n".join(extract(dialog,x).replace("    @Override\n","") for x in d))
    assert "@@" not in output
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/"DanmakuCase.java";f.write_text(output)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",temp,str(f)],check=True)
        r=subprocess.run(["java","-cp",temp,"DanmakuCase"],capture_output=True,text=True)
        print(r.stdout,end="")
        expected="DANMAKU_SEARCH_OWNER 8/12 FAILURES explicit_blank_retires_queued_reply,explicit_blank_retires_selectable_rows,failure_localized_not_provider_text,timeout_localized"
        if mode=="baseline":return 0 if r.returncode==2 and expected in r.stdout else 4
        return 0 if r.returncode==0 and "DANMAKU_SEARCH_OWNER 12/12 FAILURES " in r.stdout else 5
if __name__=="__main__":
    mode=sys.argv[1] if len(sys.argv)==2 else "candidate"
    assert mode in ("baseline","candidate")
    raise SystemExit(run(mode))
