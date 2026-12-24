"""Compile exact ordinary subtitle dialog/API callback method projections, no service requests."""
import ast,hashlib,runpy,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def extract(text,signature):
    start=text.index(signature)
    assert text.count(signature)==1,signature
    brace=text.index("{",start); depth=0
    for end in range(brace,len(text)):
        ch=text[end]
        if ch=="{":depth+=1
        elif ch=="}":depth-=1
        if depth==0:return text[start:end+1]
    raise AssertionError(signature)
def oid(path):
    data=path.read_bytes();return hashlib.sha1(f"blob {len(data)}\0".encode()+data,usedforsecurity=False).hexdigest()
def run(generator,paths,mode):
    names= ("SubtitleSearchDialog.java","SubtitleApi.java","ApiCallback.java","SubtitleServiceSetting.java","Service.java")
    assert tuple(p.name for p in paths)==names
    expected=("23dbaf7aacf4a1874d0aad781a397f7653a3662d","ef10594812f130ee902bbc86b444f4ba8641c288","07771e1a6aad8e8c2bf5b5a11a8b9786edad19fc","252655b399b5a3121e605438d449291a45ff1e09","9617aa2b3ec12af2f9cb6a72059ac0fe3e9f79c1")
    assert tuple(oid(p) for p in paths)==expected
    dialog,api,callback,setting,bean=[p.read_text() for p in paths]
    mod=runpy.run_path(str(generator))
    if mode=="candidate":
        dialog=mod["tv_subtitle_search_owner"](dialog)
        setting=mod["tv_subtitle_service_owner"](setting)
        tree=ast.parse(generator.read_text())
        stage=next(f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=="stage")
        assert "SubtitleSearchDialog.java" in ast.get_source_segment(generator.read_text(),stage)
        assert "tv_subtitle_search_owner" in ast.get_source_segment(generator.read_text(),stage)
        assert "tv_subtitle_service_owner" in ast.get_source_segment(generator.read_text(),stage)
    d=[
    "private void search() {","private void search(List<Option> ready) {","private void resetSearch() {",
    "private void resetResults() {","private void clearSearch() {","private boolean checkSearchPlayback() {",
    "private void showDownloaded(List<SubtitleSearchItem> items) {","private void applySub(Sub sub) {",
    "private void onEmpty() {","private void onError(Exception e) {","private void onSearch(SearchResult result) {",
    "private void requestSearch() {"]
    a=["public void cancel() {","private int begin() {","private void cancelDownload() {",
       "private boolean clearDownload(Download task) {","private void completeDownload(int id, SubtitleSearchItem item, File file, Consumer<List<SubtitleSearchItem>> success, Consumer<Exception> error) {",
       "private record SubtitleDownloadCallback(SubtitleApi api, Download task, int id, SubtitleSearchItem item, Consumer<List<SubtitleSearchItem>> success, Consumer<Exception> error) implements Download.Callback {"]
    prefix=(HERE/"Harness.java.in").read_text()
    source=prefix.replace("@@POST@@",extract(callback,"public static void post(int requestId, AtomicInteger currentId, Runnable action) {")).replace("@@DIALOG@@","\n".join(extract(dialog,x) for x in d)).replace("@@API@@","\n".join(extract(api,x) for x in a))
    assert "@@" not in source
    setting_body=setting[setting.index("public final class SubtitleServiceSetting"):].replace("public final class SubtitleServiceSetting","static final class Setting",1)
    service_source=(HERE/"ServiceHarness.java.in").read_text().replace("@@SETTING@@",setting_body).replace("@@GETTER@@",extract(bean,"public String getSubtitleToken(String name) {"))
    assert "@@" not in service_source
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/"Case.java";f.write_text(source)
        q=Path(temp)/"ServiceCase.java";q.write_text(service_source)
        result=subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",temp,str(f),str(q)],check=False,capture_output=True,text=True)
        if result.returncode:print(result.stderr);return 3
        result=subprocess.run(["java","-cp",temp,"Case"],capture_output=True,text=True)
        print(result.stdout,end="")
        if result.stderr: print("JVM_ERROR",result.returncode)
        services=subprocess.run(["java","-cp",temp,"ServiceCase"],capture_output=True,text=True)
        print(services.stdout,end="")
        if services.stderr: print("JVM_SERVICE_ERROR",services.returncode)
        if mode=="baseline":
            wanted="SUBTITLE_OWNER 7/12 FAILURES explicit_empty_cancels_queued_file,explicit_empty_cancels_queued_search,no_ready_service_cancels_old_download,detail_download_error_localized_not_raw,timeout_error_localized"
            return 0 if result.returncode==2 and wanted in result.stdout and services.returncode==2 and "SUBTITLE_SERVICE_CONFIG 6/9 FAILURES null_config_map_entry_not_ready,blank_config_map_entry_not_ready,null_optional_key_cannot_enable" in services.stdout else 4
        return 0 if result.returncode==0 and "SUBTITLE_OWNER 12/12 FAILURES " in result.stdout and services.returncode==0 and "SUBTITLE_SERVICE_CONFIG 9/9 FAILURES " in services.stdout else 5
if __name__=="__main__":
    if len(sys.argv)==1:
        root=HERE.parents[2]; base=root/"app/src/main/java/com/fongmi/android/tv"
        paths=[base/name for name in ("ui/dialog/SubtitleSearchDialog.java","api/SubtitleApi.java",
                "impl/ApiCallback.java","setting/SubtitleServiceSetting.java","bean/Service.java")]
        raise SystemExit(run(HERE.parent/"tv-source.py",paths,"candidate"))
    assert len(sys.argv)==4
    mode=sys.argv[1];assert mode in ("baseline","candidate")
    generator=Path(sys.argv[2]);inputs=Path(sys.argv[3])
    paths=[inputs/name for name in ("SubtitleSearchDialog.java","SubtitleApi.java","ApiCallback.java",
            "SubtitleServiceSetting.java","Service.java")]
    raise SystemExit(run(generator,paths,mode))
