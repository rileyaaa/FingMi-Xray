"""Runs exact TV onPositive and setConfig methods with deterministic Android callbacks, not file reads."""
from pathlib import Path
import re
import subprocess as sp
import sys

CASE='''class Harness {
    interface ConfigListener {void setConfig(Config config);}
    static class View {}
    static class Activity {}
    static class TextUtils {static boolean equals(String a,String b){return Objects.equals(a,b);}}
    static class R {static class string {static final int error_file_open=99;}}
    static class Notify {static int notices;static void show(int val){if(val!=99)throw new AssertionError();notices++;}}
    static class Text {String value;Text(String v){value=v;}String getText(){return value;}}
    static class DialogConfigBinding {
        Text text=new Text(FILE),name=new Text("Synthetic");
    }
    static final String FILE="file:///synthetic/ordinary-file.json", HTTP="http://127.0.0.1:8333/catalog.json",
                        OLD="http://127.0.0.1:8333/old-not-a-real-source";
    static class Config {
        static int persistentWrites, deletes;
        String url, label="";
        final int kind;
        Config(String url,int k){this.url=url;this.kind=k;}
        static Config find(String url,int k){return new Config(url,k);}
        static Config find(String url,String n,int k){return new Config(url,k);}
        static void delete(String u,int k){deletes++;}
        // The ordinary changed-URL TV commit enumerates detached selected
        // rows before it submits a load, and never calls update prematurely.
        static List<Config> getAll(int k){return List.of(new Config(OLD,k));}
        static Config create(int k){return new Config("",k);}
        Config name(String n){label=n;return this;}
        Config url(String u){url=u;return this;}
        void update(){persistentWrites++;}
        int getType(){return kind;}
        String getUrl(){return url;}
    }
    static class PermissionUtil {
        static final List<java.util.function.Consumer<Boolean>> requests=new ArrayList<>();
        static void requestFile(Object a,java.util.function.Consumer<Boolean> cb){requests.add(cb);}
        static void requestFile(Object a,java.util.function.BooleanSupplier current,java.util.function.Consumer<Boolean> cb) {
            if(current.getAsBoolean())requests.add(cb);
        }
        static void deliver(int i, boolean grant){requests.get(i).accept(grant);}
    }
    static class SettingFake extends Activity implements ConfigListener {
        boolean finished, destroyed;
        static final List<Config> loads=new ArrayList<>();
        void load(Config c){loads.add(c);}
        boolean isFinishing(){return finished;}
        boolean isDestroyed(){return destroyed;}
'''
CASE2='''    }
    static class DialogFake {
        DialogConfigBinding binding=new DialogConfigBinding();
        long fileChoiceVersion;
        boolean edit=true,attached=true;
        String url=OLD,current=OLD;
        int type=0;
        SettingFake owner=new SettingFake();
        SettingFake requireActivity(){return owner;}
        String getUrl(){return current;}
        boolean canApply(){return attached;}
        boolean canApply(String x,boolean explain){return attached;}
        void dismiss(){attached=false;}
'''
CASE3='''    }
    static void reset(){
        SettingFake.loads.clear();PermissionUtil.requests.clear();
        Notify.notices=0;Config.persistentWrites=0;Config.deletes=0;
    }
    static int ok,total;
    static void check(boolean c,String label){
        ++total; if(c)++ok;
        System.out.println((c?"HOST_CONTROL_PASS ":"HOST_CONTROL_UNMET ")+label);
    }
    public static void main(String[] args){
        var file=new Config(FILE,0);var http=new Config(HTTP,0);
        reset();
        var host=new SettingFake();host.setConfig(file);
        check(SettingFake.loads.isEmpty()&&PermissionUtil.requests.size()==1,"wait_before_permission");
        PermissionUtil.deliver(0,false);
        check(SettingFake.loads.isEmpty(),"normal_deny_does_not_start_file_load");
        reset();
        host.setConfig(file);PermissionUtil.deliver(0,true);
        check(SettingFake.loads.equals(List.of(file)),"normal_grant_loads_once");
        PermissionUtil.deliver(0,true);
        check(SettingFake.loads.equals(List.of(file)),"same_delivery_does_not_load_twice");
        reset();
        host.setConfig(file);host.setConfig(http);PermissionUtil.deliver(0,true);
        check(SettingFake.loads.equals(List.of(http)),"late_allowed_result_cannot_replace_later_selected_source");
        reset();
        host.setConfig(file);var other=new Config(HTTP,1);host.setConfig(other);PermissionUtil.deliver(0,true);
        check(SettingFake.loads.equals(List.of(other,file)),"different_source_type_keeps_independent_owner");
        reset();
        host.setConfig(file);host.destroyed=true;PermissionUtil.deliver(0,true);
        check(SettingFake.loads.isEmpty(),"closed_settings_does_not_use_late_result");
        reset();
        var dialog=new DialogFake();dialog.onPositive(new View());
        check(Config.persistentWrites==0&&SettingFake.loads.isEmpty(),"existing_row_is_not_replaced_before_permission");
        PermissionUtil.deliver(0,false);
        check(Config.persistentWrites==0&&Config.deletes==0&&SettingFake.loads.isEmpty(),"existing_row_denial_leaves_prior_state");
        reset();
        dialog=new DialogFake();dialog.onPositive(new View());dialog.attached=false;PermissionUtil.deliver(0,true);
        check(Config.persistentWrites==0&&SettingFake.loads.isEmpty(),"cancelled_edit_cannot_commit_late");
        reset();
        dialog=new DialogFake();dialog.onPositive(new View());dialog.binding.text.value=HTTP;PermissionUtil.deliver(0,true);
        check(Config.persistentWrites==0&&SettingFake.loads.isEmpty(),"new_editor_text_retires_older_permission_result");
        reset();
        dialog=new DialogFake();dialog.binding.text.value=HTTP;dialog.onPositive(new View());
        // Current changed-URL commit intentionally defers persistent update
        // until the successful configuration loader. The legacy negative
        // control still expects the old eager path here.
        boolean legacy=Integer.parseInt(args[0])==4;
        check(Config.persistentWrites==(legacy?1:0)&&SettingFake.loads.size()==1&&
                HTTP.equals(SettingFake.loads.get(0).getUrl())&&PermissionUtil.requests.isEmpty(),
                "ordinary_nonfile_edit_submits_once_without_premature_save");
        System.out.println("ACTUAL_TV_METHOD_PERMISSION_CHECKS "+ok+"/"+total+" ANDROID_NOT_RUN");
        if(total!=12||ok!=Integer.parseInt(args[0]))throw new AssertionError("unexpected exact result "+ok);
    }
}
'''
def method(raw,name):
    found=list(re.finditer(r"^[ \t]*(?:(?:public|private) void) "+name+r"\(",raw,re.M))
    assert len(found)==1,(name,len(found))
    a=raw.index("{",found[0].end()); depth=1
    for i in range(a+1,len(raw)):
        depth+=(raw[i]=="{")-(raw[i]=="}")
        if depth==0:return raw[found[0].start():i+1]
    raise AssertionError(name)
def run_one(root,out,expected):
    p=root/"app/src/leanback/java/com/fongmi/android/tv/ui"
    activity=(p/"activity/SettingActivity.java").read_text()
    dialog=(p/"dialog/ConfigDialog.java").read_text()
    field=re.search(r".*Object\[\] fileConfigOwner = .*?;",activity)
    init=field.group(0) if field else ""
    part=method(dialog,"onPositive")
    if "private void commit(" in dialog:part+="\n"+method(dialog,"commit")
    j=out/"Harness.java"
    j.write_text("import java.util.*;\n"+CASE+init+"\n"+method(activity,"setConfig")+"\n"+CASE2+part+"\n"+CASE3)
    sp.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
            "-Xlint:all,-options","-Werror","-d",str(out),str(j)],check=True,timeout=15)
    sp.run(["java","-cp",str(out),"Harness",str(expected)],check=True,timeout=10)

if __name__=="__main__":
    import argparse
    from tempfile import TemporaryDirectory
    choose=argparse.ArgumentParser()
    choose.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    choose.add_argument("--old",action="store_true",help="Require the exact original unmet cases.")
    args=choose.parse_args()
    with TemporaryDirectory(prefix="tv-source-permission-") as folder:
        run_one(args.root,Path(folder),4 if args.old else 12)
