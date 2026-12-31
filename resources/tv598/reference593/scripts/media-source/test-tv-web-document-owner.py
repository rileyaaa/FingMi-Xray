"""TV ordinary Web document result ownership: exact product methods, no web or file access.
The two retained ActivityResult callback slots and selected URI/download labels are
synthetic. No actual WebView, remote page, document, storage grant or upload runs.
"""
import argparse, ast, re, subprocess, tempfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
parser.add_argument('--baseline', action='store_true', help='Compare the exact unmodified shared source.')
args = parser.parse_args()
root = args.root
raw = (root/'app/src/main/java/com/fongmi/android/tv/ui/activity/WebActivity.java').read_text()
chooser = (root/'app/src/main/java/com/fongmi/android/tv/utils/FileChooser.java').read_text()
source = raw
browser=(root/"app/src/main/java/com/fongmi/android/tv/ui/custom/BrowserWebView.java").read_text()
browser_source=browser
if not args.baseline:
    generator = root/'scripts/media-source/tv-source.py'
    # Execute just the ordinary string transform and its exact replacement
    # helper. Never invoke the source builder, player, native or another lane.
    tree = ast.parse(generator.read_text())
    permitted = {'one', 'tv_web_document_results', 'tv_browser_document_generation'}
    projection = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in permitted], type_ignores=[])
    assert {n.name for n in projection.body} == permitted
    ns = {}
    exec(compile(projection, str(generator), 'exec'), ns)
    source = ns['tv_web_document_results'](raw)
    browser_source = ns['tv_browser_document_generation'](browser)
    assert generator.read_text().count('app / "ui/custom/BrowserWebView.java": tv_browser_document_generation') == 1
    assert generator.read_text().count('app / "ui/activity/WebActivity.java": tv_web_document_results') == 1

# The lifecycle registrations, original URI policy and actual file writer
# are not reconfigured by the TV-only ordinary result mapping.
def method(src, name, optional=False):
    matches = list(re.finditer(r'(?m)^    (?:(?:private|public|protected) )?(?:static )?[^\n{};]*?\b'+name+r'\([^\n{};]*\)(?: throws [^\n{};]+)? \{', src))
    if optional and not matches: return ''
    assert len(matches) == 1, name
    m=matches[0];depth=0
    for i in range(m.end()-1,len(src)):
        depth+=(src[i]=='{')-(src[i]=='}')
        if depth==0:return src[m.start():i+1]
    raise AssertionError(name)
if not args.baseline:
    assert raw.split('    private final ActivityResultLauncher<Intent> fileLauncher =')[1].split('    public static boolean openWeb')[0] == source.split('    private final ActivityResultLauncher<Intent> fileLauncher =')[1].split('    public static boolean openWeb')[0]
    for n in ('createDownloadIntent','writeDownload','externalIntent','onRendererGone','onDestroy'):
        # All such methods keep their original bodies; only ordinary result
        # admission and its saved state are new.
        original = method(raw,n)
        assert original == method(source,n),n
fields='\n'.join(re.findall(r'(?m)^    private (?:static final String TV_DOCUMENT_STATE = "[^"]+"|(?:boolean|BrowserWebView|String|int) tv\w+(?: = -1)?);',source))
methods='\n'.join(method(source,n,optional=n=='onSaveInstanceState') for n in ('initView','onSaveInstanceState','onShowFileChooser','onFileChooserResult','completeFileChooser','onDownload','createDownloadIntent','onDownloadResult','onRendererGone','onDestroy'))
code = r'''
import java.util.*;
import java.util.function.*;
public final class WebDocumentTest {
    @interface Nullable{} static final int MATCH_PARENT=-1;
    static class android{static class R{static class attr{static final int colorBackground=0;}}static class graphics{static class Bitmap{}}}
    static class MaterialColors{static int getColor(Object a,int id,String name){return 0;}}
    static class R{static class string{static final int error_file_open=1,error_file_save=2;}}
    static class Notify{static int errors;static int getError(int id,Exception e){return id;}static void show(int id){errors++;}}
    static class Bundle{
        final Map<String,Object> entries=new HashMap<>();
        void putBundle(String k,Bundle b){entries.put(k,b);}Bundle getBundle(String k){return (Bundle)entries.get(k);}
        void putBoolean(String k,boolean value){entries.put(k,value);}boolean getBoolean(String k){return entries.get(k) instanceof Boolean x&&x;}
        public String toString(){return entries.toString();}
    }
    record Uri(String scheme,String label){String getScheme(){return scheme;}}
    static class ContentResolver{static final String SCHEME_CONTENT="content",SCHEME_FILE="file";}
    static class Intent{
        static final String ACTION_CREATE_DOCUMENT="create",CATEGORY_OPENABLE="openable",EXTRA_TITLE="title";
        static final int FLAG_GRANT_WRITE_URI_PERMISSION=2;
        Uri data;Intent(){}Intent(String action){}Intent setType(String v){return this;}Intent addCategory(String v){return this;}
        Intent putExtra(String k,String v){return this;}Intent addFlags(int v){return this;}
        Uri getData(){return data;}String getStringExtra(String key){return "";}Intent setData(Uri uri){data=uri;return this;}
    }
    record ActivityResult(int getResultCode,Intent getData){}
    static final class ActivityResultLauncher<T>{int launches;boolean fail;void launch(T input){if(fail)throw new IllegalStateException("synthetic launch failure");launches++;}}
    interface ValueCallback<T>{void onReceiveValue(T value);}
    static class WebChromeClient{static class FileChooserParams{
        String[] getAcceptTypes(){return new String[]{"text/plain"};}
        static Uri[] parseResult(int code,Intent data){return code==Activity.RESULT_OK&&data!=null&&data.getData()!=null?new Uri[]{data.getData()}:null;}
    }}
    static class FileChooser{
        final ActivityResultLauncher<Intent> launcher;
        FileChooser(ActivityResultLauncher<Intent> l){launcher=l;}static FileChooser from(ActivityResultLauncher<Intent> l){return new FileChooser(l);}
        void show(String[] types){launcher.launch(new Intent());}
        @@URI_VALIDATION@@
    }
    static class ViewGroup{static class LayoutParams{LayoutParams(int w,int h){}}void addView(Object v,LayoutParams p){}void removeView(Object v){}}
    static class ActivityWebBinding{final ViewGroup container=new ViewGroup();}
    static class Web{static Web objectFrom(String v){return new Web();}String getUrl(){return "synthetic-page-a";}}
    interface WebView {String getUrl();}
    static class BrowserWebView implements WebView{
        String url="synthetic-page-a";boolean released;
        int pageGeneration;Object browserListener=new Object();
        @@DOCUMENT_GENERATION@@
        // The original normal browser onPageStarted returns before any
        // playback branch. Never run a real browser or player.
        boolean isPlayback(){return false;}
        boolean playbackActive,awaitingPlaybackStart;String previousPlaybackUrl,requestedPlaybackUrl;
        void resetPlaybackState(){throw new AssertionError("not an examined browser behavior");}
        void ordinaryNavigation(String to){url=to;onPageStarted(this,to,null);}
        @@PAGE_STARTED@@
        static BrowserWebView createBrowser(Activity a,String url,Object listener){var v=new BrowserWebView();v.url=url;return v;}
        public String getUrl(){return url;}void requestFocus(){}void removeCallbacks(Runnable r){}void release(){released=true;}
        record Download(String fileName,String mimeType,byte[] data){}
    }
    static class Task{static void execute(Runnable task){task.run();}}
    static class Activity{static final int RESULT_OK=-1;boolean finishing,destroyed;void finish(){finishing=true;}boolean isFinishing(){return finishing;}boolean isDestroyed(){return destroyed;}Intent getIntent(){return new Intent();}}
    static class BaseActivity extends Activity{protected void initView(Bundle s){}protected void onSaveInstanceState(Bundle s){}protected void onDestroy(){destroyed=true;}}
    static final class WebActivity extends BaseActivity {
        private static final String EXTRA_WEB="web";
        @@FIELDS@@
        private ActivityWebBinding binding=new ActivityWebBinding();private BrowserWebView webView;
        private ValueCallback<Uri[]> fileCallback;private BrowserWebView.Download download;private Web options;
        private final Runnable loginCheck=()->{};
        private final ActivityResultLauncher<Intent> fileLauncher=new ActivityResultLauncher<>(),downloadLauncher=new ActivityResultLauncher<>();
        boolean initOptions(Web value){options=value;return true;}void setSystemBars(int color){}
        final List<String> writes=new ArrayList<>();
        // No actual document output. Record the chosen label and original
        // download identity at the existing ordinary writeDownload boundary.
        void writeDownload(Uri selected,BrowserWebView.Download pending){writes.add(selected.label()+":"+pending.fileName());}
        @@METHODS@@
    }
    static final class Callback implements ValueCallback<Uri[]>{
        final ArrayList<String> replies=new ArrayList<>(); Runnable onReply;
        public void onReceiveValue(Uri[] items){replies.add(items==null?"cancel":items[0].label());if(onReply!=null)onReply.run();}
        boolean cancelled(){return replies.equals(List.of("cancel"));}boolean chosen(String name){return replies.equals(List.of(name));}
    }
    static WebActivity open(Bundle state){var a=new WebActivity();a.initView(state);return a;}
    static WebActivity open(){return open(null);}
    static Callback pick(WebActivity a){var cb=new Callback();a.onShowFileChooser(cb,new WebChromeClient.FileChooserParams());return cb;}
    static ActivityResult result(String name){return new ActivityResult(Activity.RESULT_OK,new Intent().setData(new Uri("file",name)));}
    static ActivityResult invalid(){return new ActivityResult(Activity.RESULT_OK,new Intent().setData(new Uri("https","not-file")));}
    static ActivityResult cancel(){return new ActivityResult(0,null);}
    static BrowserWebView.Download download(String name){return new BrowserWebView.Download(name,"text/plain",new byte[]{1,2,3});}
    static Bundle save(WebActivity a){var state=new Bundle();a.onSaveInstanceState(state);return state;}
    static int pass,total;static List<String> failures=new ArrayList<>();
    static void check(String n,BooleanSupplier test){total++;try{if(test.getAsBoolean()){pass++;return;}}catch(RuntimeException failure){}failures.add(n);}
    public static void main(String[] args){
        check("ordinary_selected_file_and_cancel_then_new_request",()->{var a=open();var first=pick(a);a.onFileChooserResult(result("one"));var second=pick(a);a.onFileChooserResult(cancel());var third=pick(a);a.onFileChooserResult(result("three"));return first.chosen("one")&&second.cancelled()&&third.chosen("three")&&a.fileLauncher.launches==3;});
        check("previous_file_must_not_be_delivered_to_replacement",()->{var a=open();var first=pick(a);var second=pick(a);a.onFileChooserResult(result("old-selected"));if(!first.cancelled()||!second.cancelled()||a.fileLauncher.launches!=1)return false;var third=pick(a);a.onFileChooserResult(result("new-selected"));return third.chosen("new-selected")&&a.fileLauncher.launches==2;});
        check("same_callback_only_cancelled_once",()->{var a=open();var first=pick(a);a.onShowFileChooser(first,new WebChromeClient.FileChooserParams());a.onFileChooserResult(result("old-selected"));return first.cancelled()&&a.fileLauncher.launches==1;});
        check("ordinary_navigation_change_during_picker_drops_old_uri",()->{var a=open();var first=pick(a);a.webView.url="synthetic-page-b";a.onFileChooserResult(result("old-selected"));return first.cancelled();});
        check("ordinary_replaced_webview_same_address_drops_old_uri",()->{var a=open();var first=pick(a);a.webView=new BrowserWebView();a.onFileChooserResult(result("old-selected"));return first.cancelled();});
        check("recreated_file_result_drains_before_new_selection",()->{var old=open();var first=pick(old);var state=save(old);old.onDestroy();var next=open(state);var second=pick(next);if(!second.cancelled()||next.fileLauncher.launches!=0)return false;next.onFileChooserResult(result("old-selected"));var third=pick(next);next.onFileChooserResult(result("new-selected"));return first.cancelled()&&second.cancelled()&&third.chosen("new-selected")&&next.fileLauncher.launches==1;});
        check("recreated_download_cannot_write_new_bytes_to_old_destination",()->{var old=open();old.onDownload(download("first"));var state=save(old);old.onDestroy();var next=open(state);next.onDownload(download("second"));if(next.downloadLauncher.launches!=0)return false;next.onDownloadResult(result("old-destination"));if(!next.writes.isEmpty())return false;next.onDownload(download("third"));next.onDownloadResult(result("new-destination"));return next.writes.equals(List.of("new-destination:third"))&&next.downloadLauncher.launches==1;});
        check("legacy_unwitnessed_saved_state_returns_normal_caller",()->{var a=open(new Bundle());return a.finishing&&a.webView==null;});
        check("ordinary_recreation_without_pending_results_still_works",()->{var old=open();var next=open(save(old));var chosen=pick(next);next.onFileChooserResult(result("fresh"));return chosen.chosen("fresh")&&next.fileLauncher.launches==1;});
        check("saved_state_contains_only_drain_booleans",()->{var a=open();a.webView.url="synthetic-private-page";a.onDownload(download("synthetic-private-label"));Bundle state=save(a);Bundle doc=state.getBundle("tv_web_document_state");return doc!=null&&doc.entries.size()==2&&doc.getBoolean("download")&&!doc.getBoolean("file")&&!state.toString().contains("synthetic-private");});
        check("ordinary_download_success_and_cancel",()->{var a=open();a.onDownload(download("first"));a.onDownloadResult(result("destination"));a.onDownload(download("cancelled"));a.onDownloadResult(cancel());a.onDownload(download("new"));a.onDownloadResult(result("fresh"));return a.writes.equals(List.of("destination:first","fresh:new"))&&a.downloadLauncher.launches==3;});
        check("new_download_while_open_picker_waits_is_not_launched",()->{var a=open();var cb=pick(a);a.onDownload(download("second"));if(a.downloadLauncher.launches!=0)return false;a.onFileChooserResult(result("selected"));a.onDownload(download("third"));a.onDownloadResult(result("dest"));return cb.chosen("selected")&&a.writes.equals(List.of("dest:third"));});
        check("new_open_while_save_picker_waits_is_not_launched",()->{var a=open();a.onDownload(download("first"));var cb=pick(a);a.onDownloadResult(result("dest"));return cb.cancelled()&&a.fileLauncher.launches==0&&a.writes.equals(List.of("dest:first"));});
        check("ordinary_file_launch_exception_releases_slot",()->{var a=open();a.fileLauncher.fail=true;var cb=pick(a);a.fileLauncher.fail=false;var good=pick(a);a.onFileChooserResult(result("good"));return cb.cancelled()&&good.chosen("good");});
        check("ordinary_download_launch_exception_releases_slot",()->{var a=open();a.downloadLauncher.fail=true;a.onDownload(download("failed"));a.downloadLauncher.fail=false;a.onDownload(download("good"));a.onDownloadResult(result("dest"));return a.writes.equals(List.of("dest:good"));});
        check("original_non_file_uri_rejection_preserved",()->{var a=open();var cb=pick(a);a.onFileChooserResult(invalid());a.onDownload(download("first"));a.onDownloadResult(invalid());return cb.cancelled()&&a.writes.isEmpty();});
        check("renderer_retirement_cancels_file_and_refuses_later_launch",()->{var a=open();var cb=pick(a);a.onRendererGone(a.webView);var late=pick(a);a.onFileChooserResult(result("old"));return cb.cancelled()&&late.cancelled()&&a.fileLauncher.launches==1;});
        check("destroyed_owner_does_not_start_or_write_another_document",()->{var a=open();a.onDownload(download("first"));a.onDestroy();a.onDownloadResult(result("dest"));a.onDownload(download("late"));return a.writes.isEmpty()&&a.downloadLauncher.launches==1;});
        check("reentrant_cancellation_cannot_steal_outstanding_slot",()->{var a=open();var first=pick(a);var third=new Callback();first.onReply=()->a.onShowFileChooser(third,new WebChromeClient.FileChooserParams());var second=pick(a);a.onFileChooserResult(result("old"));return first.cancelled()&&second.cancelled()&&third.cancelled()&&a.fileLauncher.launches==1;});
        check("ordinary_completion_allows_reentrant_next_request",()->{var a=open();var first=pick(a);var next=new Callback();first.onReply=()->a.onShowFileChooser(next,new WebChromeClient.FileChooserParams());a.onFileChooserResult(result("one"));a.onFileChooserResult(result("two"));return first.chosen("one")&&next.chosen("two")&&a.fileLauncher.launches==2;});
        check("ordinary_same_url_new_document_old_callback_must_cancel",()->{
            var a=open();var first=pick(a);int before=a.webView.pageGeneration;
            a.webView.ordinaryNavigation("synthetic-page-a");
            if(a.webView.pageGeneration!=before+1)return false;
            a.onFileChooserResult(result("old-document-selection"));
            return first.cancelled()&&a.fileLauncher.launches==1;
        });
        check("ordinary_a_b_a_new_document_old_callback_must_cancel",()->{
            var a=open();var first=pick(a);int before=a.webView.pageGeneration;
            a.webView.ordinaryNavigation("synthetic-page-b");a.webView.ordinaryNavigation("synthetic-page-a");
            if(a.webView.pageGeneration!=before+2)return false;
            a.onFileChooserResult(result("old-document-selection"));
            if(!first.cancelled())return false;
            var next=pick(a);a.onFileChooserResult(result("fresh-document-selection"));return next.chosen("fresh-document-selection");
        });
        check("ordinary_released_document_cannot_start_new_picker",()->{var a=open();a.webView.release();var cb=pick(a);return cb.cancelled()&&a.fileLauncher.launches==0;});
        check("ordinary_released_document_cannot_receive_old_selection",()->{var a=open();var first=pick(a);a.webView.release();a.onFileChooserResult(result("old-private"));return first.cancelled();});
        System.out.println("TV_WEB_DOCUMENT_LOCAL "+pass+"/"+total+" FAILURES "+String.join(",",failures));if(pass!=total)System.exit(2);
    }
}
'''
code=code.replace('@@FIELDS@@',fields).replace('@@METHODS@@',methods).replace('@@URI_VALIDATION@@',method(chooser,'isFileSource'))
page_started=method(browser,"onPageStarted")
assert page_started==method(browser_source,"onPageStarted")
assert "pageGeneration++;" in page_started and "if (!isPlayback()) return;" in page_started
getter=method(browser_source,"tvBrowserDocumentGeneration",optional=args.baseline)
if not args.baseline:
    # No browser code except this read-only ordinary getter may differ.
    assert browser_source.replace("\n\n"+getter,"",1)==browser
code=code.replace("@@PAGE_STARTED@@",page_started).replace("@@DOCUMENT_GENERATION@@",getter)
assert '@@' not in code
with tempfile.TemporaryDirectory(prefix='tv593-web-document-') as td:
    path=Path(td)/'WebDocumentTest.java';path.write_text(code)
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options','-d',td,str(path)],check=True,timeout=30)
    raise SystemExit(subprocess.run(['java','-cp',td,'WebDocumentTest'],timeout=10).returncode)
