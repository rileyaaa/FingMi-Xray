"""Exact normal TV dialog methods under a delayed legitimate picker provider."""
from pathlib import Path
import argparse
import subprocess
import tempfile

sub="app/src/leanback/java/com/fongmi/android/tv/ui/dialog/ConfigDialog.java"

def method(s,signature):
    i=s.index(signature)
    begin=i+len(signature)
    if s[begin-1]!="{":begin=s.index("{",i)+1
    level=1
    for k in range(begin,len(s)):
        c=s[k]
        if c=="{":level+=1
        elif c=="}":level-=1
        if level==0:return s[i:k+1]
    raise AssertionError("SOURCE_METHOD_NOT_CLOSED")

wrapper=r"""
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.function.*;

class Picker {
    static class Activity {static final int RESULT_OK=-1;}
    static class FragmentActivity extends Activity implements ConfigListener {
        boolean finishing,destroyed;
        public boolean isFinishing(){return finishing;}
        public boolean isDestroyed(){return destroyed;}
        final List<String> commits=new ArrayList<>();
        public void setConfig(Config item){commits.add(item.name);}
    }
    interface ConfigListener {void setConfig(Config item);}
    static record Config(String name) {static Config find(String name,int type){return new Config(type+":"+name);}}
    static class UrlUtil {static String toLocalUrl(Uri uri){return uri.friendly;}}
    static record Uri(String friendly) {}
    static record Intent(Uri data) {Uri getData(){return data;}}
    static record Result(int code,Intent data) {int getResultCode(){return code;} Intent getData(){return data;}}
    static class DialogConfigBinding {}
    static class Dialog {boolean open=true;boolean isShowing(){return open;}}
    static class View {}
    static class R {static class string {static final int dialog_source_edit_changed=23;}}
    static class Notify {static void show(int message){}}
    static class ActivityResultLauncher<T> {
        final Consumer<Result> action;
        ActivityResultLauncher(Consumer<Result> action){this.action=action;}
    }
    static class ActivityResultContracts {static class StartActivityForResult {}}
    static class FileChooser {
        static final List<Runnable> work=new ArrayList<>();
        static final Set<String> error=new HashSet<>();
        static int invocations,warnings;
        static FileChooser from(ActivityResultLauncher<Intent> launcher){return new FileChooser();}
        void show(){invocations++;}
        static void getFileUri(Result r,Consumer<Uri> f){
            if(r.getResultCode()==Activity.RESULT_OK&&r.getData()!=null)getFileUri(r.getData().getData(),()->true,f,()->{});
        }
        static void getFileUri(Uri uri,BooleanSupplier current,Consumer<Uri> f,Runnable onFailure) {
            if(uri==null||!current.getAsBoolean())return;
            work.add(()->{if(!current.getAsBoolean())return;
                if(error.contains(uri.friendly)){warnings++;onFailure.run();}
                else f.accept(uri);});
        }
        static void flush(){work.remove(0).run();}
        static void reset(){work.clear();error.clear();warnings=0;invocations=0;}
    }
    final FragmentActivity activity=new FragmentActivity();
    final Dialog dialog=new Dialog();
    private DialogConfigBinding binding=new DialogConfigBinding();
    private boolean edit,added=true,stateSaved;
    private byte[] editSource;
    private String url="base";
    private int type=0;
    FragmentActivity getActivity(){return activity;}
    FragmentActivity requireActivity(){return activity;}
    boolean isAdded(){return added;}
    boolean isStateSaved(){return stateSaved;}
    Dialog getDialog(){return dialog;}
    String getUrl(){return url;}
    boolean hasSourceType(){return type>=0&&type<=2;}
    static byte[] sourceFingerprint(String url){return url==null?null:url.getBytes(StandardCharsets.UTF_8);}
    static ActivityResultLauncher<Intent> registerForActivityResult(ActivityResultContracts.StartActivityForResult c,
       Consumer<Result> action){return new ActivityResultLauncher<>(action);}
    void dismiss(){dialog.open=false;}
    void choose(){onChoose(new View());}
    void selected(String tag){launcher.action.accept(new Result(Activity.RESULT_OK,new Intent(new Uri(tag))));}
    void pick(String tag){choose();selected(tag);}
    void canceled(){launcher.action.accept(new Result(0,null));}
    List<String> got(){return activity.commits;}
    /* EXACT_FIELDS */
    /* EXACT_METHODS */

    static int pass,fail;
    static void chk(boolean good,String label){
        if(good){pass++;System.out.println("TV_PICKER_OK "+label);}
        else{fail++;System.out.println("TV_PICKER_UNMET "+label);}
    }
    static Picker fresh(){FileChooser.reset();return new Picker();}
    public static void main(String[] args){
        Picker t=fresh();t.pick("fileA");FileChooser.flush();
        chk(t.got().equals(List.of("0:fileA"))&&!t.dialog.open,"single clean local file callback still applies once");
        t=fresh();t.pick("fileA");t.choose();t.canceled();FileChooser.flush();
        chk(t.got().isEmpty()&&t.dialog.open,"cancel of newer picker never applies earlier deferred pick");
        t=fresh();t.pick("fileA");t.pick("fileB");FileChooser.flush();FileChooser.flush();
        chk(t.got().equals(List.of("0:fileB")),"ordinary new file B wins even if old A resolves first");
        t=fresh();t.pick("fileA");t.choose();FileChooser.error.add("fileA");FileChooser.flush();
        chk(FileChooser.warnings==0&&t.got().isEmpty()&&t.dialog.open,"older failed result cannot show stale error");
        t=fresh();t.pick("fileA");t.binding=new DialogConfigBinding();FileChooser.flush();
        chk(t.got().isEmpty()&&t.dialog.open,"replacement visible binding cannot receive older result");
        t=fresh();t.pick("fileA");t.dismiss();FileChooser.flush();
        chk(t.got().isEmpty(),"normal dialog Back prevents late file apply");
        t=fresh();t.pick("fileA");t.activity.destroyed=true;FileChooser.flush();
        chk(t.got().isEmpty(),"destroyed Activity never receives pending file");
        t=fresh();t.edit=true;t.editSource=sourceFingerprint("base");t.pick("fileA");t.url="edited-after-chooser";FileChooser.flush();
        chk(t.got().isEmpty(),"editing stale source fingerprint is still rejected");
        t=fresh();t.type=1;t.pick("fileA");FileChooser.flush();
        chk(t.got().equals(List.of("1:fileA")),"legitimate different config type preserved");
        t=fresh();t.choose();t.canceled();t.selected("fileA");FileChooser.flush();
        chk(t.got().equals(List.of("0:fileA")),"ordinary result after re-created callback points to live binding");
        t=fresh();t.activity.finishing=true;t.choose();
        chk(FileChooser.invocations==0,"finishing activity cannot request picker");
        t=fresh();t.pick("fileA");FileChooser.error.add("fileA");FileChooser.flush();
        chk(FileChooser.warnings==1&&t.got().isEmpty(),"current file failure still shows its existing error");
        boolean legacy=args[0].equals("legacy");
        System.out.println("TV_NORMAL_PICKER_SOURCE "+pass+"/12");
        if(legacy?pass!=8:pass!=12)throw new AssertionError("UNEXPECTED_SOURCE_CONTRACT "+pass);
    }
}
"""


def check(repo,legacy=False):
    sample=(repo/sub).read_text()
    exact=[method(sample,key) for key in ("private boolean canApply() {","private boolean canApply(String currentUrl, boolean explain) {",
                     "private void onChoose(View view) {","private void setConfig(Uri uri) {")]
    marker="private final ActivityResultLauncher<Intent> launcher"
    i=sample.index(marker)
    j=sample.index("\n    });",i)
    exact.append(sample[i:j+len("\n    });")])
    fields="private long fileChoiceVersion;" if "private long fileChoiceVersion;" in sample else ""
    with tempfile.TemporaryDirectory(prefix="tv593-picker-") as directory:
        out=Path(directory)
        generated=out/"Picker.java"
        generated.write_text(wrapper.replace("/* EXACT_FIELDS */",fields).replace("/* EXACT_METHODS */","\n".join(exact)))
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(out),str(generated)],check=True,timeout=15)
        subprocess.run(["java","-cp",str(out),"Picker","legacy" if legacy else "candidate"],check=True,timeout=12)

def main():
    cli=argparse.ArgumentParser(description="Prove ordinary TV source dialog picker ordering with generated synthetic callbacks.")
    cli.add_argument("source",nargs="?",default=Path(__file__).resolve().parents[2],type=Path)
    cli.add_argument("--expect-original",action="store_true",help="Verify the exact old behavior as a negative control.")
    args=cli.parse_args()
    check(args.source.resolve(strict=True),args.expect_original)

if __name__=="__main__":main()
