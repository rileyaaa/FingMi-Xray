import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

class Callback {
    public void start(){}
    public void success(){}
    public void error(String msg){}
}
class Lifecycle {
    enum State {
        DESTROYED, CREATED, STARTED;
        boolean isAtLeast(State wanted){return ordinal()>=wanted.ordinal();}
    }
    State state=State.CREATED;
    State getCurrentState(){return state;}
}
class Context {}
class Activity extends Context {
    final Lifecycle lifecycle=new Lifecycle();
    boolean finishing,destroyed;
    protected void onStart(){lifecycle.state=Lifecycle.State.STARTED;}
    protected void onStop(){lifecycle.state=Lifecycle.State.CREATED;}
    boolean isFinishing(){return finishing;}
    boolean isDestroyed(){return destroyed;}
    Lifecycle getLifecycle(){return lifecycle;}
    Activity getActivity(){return this;}
    LayoutInflater getLayoutInflater(){return LayoutInflater.from(this);}
}
class View {}
class LayoutInflater {
    static LayoutInflater from(Context ignored){return new LayoutInflater();}
}
class ViewProgressBinding {
    static ViewProgressBinding inflate(LayoutInflater ignored){return new ViewProgressBinding();}
    View getRoot(){return new View();}
}
class android { static class R { static class color {static final int transparent=0;} } }
class R { static class string {static final int error_file_open=1,backup_restore_storage_required=2;} }
class WindowManager { static class BadTokenException extends RuntimeException {} }
class AlertDialog {
    static class Window {void setBackgroundDrawableResource(int ignored){}}
    final Context owner;
    boolean showing;
    AlertDialog(Context owner){this.owner=owner;}
    Window getWindow(){return new Window();}
    boolean isShowing(){return showing;}
    void show(){
        if(Harness.badToken) throw new WindowManager.BadTokenException();
        showing=true;
        Harness.dialogs.add(this);
    }
    void dismiss(){showing=false;}
}
class MaterialAlertDialogBuilder {
    final Context owner;
    MaterialAlertDialogBuilder(Context owner){this.owner=owner;}
    MaterialAlertDialogBuilder setView(View view){return this;}
    AlertDialog create(){return new AlertDialog(owner);}
}
class Config {
    final int type;
    final String url;
    Config(int type){this(type,"synthetic");}
    Config(int type,String url){this.type=type;this.url=url;}
    int getType(){return type;}
    String getUrl(){return url;}
}
class Build {
    static class VERSION {static int SDK_INT=30;}
    static class VERSION_CODES {static final int R=30;}
}
class Environment {static boolean access;static boolean isExternalStorageManager(){return access;}}
class PermissionUtil {
    static BooleanSupplier current;
    static Consumer<Boolean> result;
    static void requestFile(Activity activity, BooleanSupplier check, Consumer<Boolean> callback){current=check;result=callback;}
}
class VodConfig { static void load(Config c,Callback callback){Harness.dispatch(c,callback);} }
class LiveConfig { static void load(Config c,Callback callback){Harness.dispatch(c,callback);} }
class WallConfig {
    static final WallConfig INSTANCE=new WallConfig();
    static WallConfig get(){return INSTANCE;}
    Config getConfig(){return new Config(2);}
    static void selectCustom(Config c,Callback callback){Harness.dispatch(c,callback);}
    void selectBuiltIn(){Harness.defaults++;}
}
// Opaque selection only. The production stat and revision checks are
// exercised by test-tv-backup-selection-owner.py.
record TvBackupSelection(String name) {}
class BackupManager {
    static int requests;
    static void restoreSelection(TvBackupSelection item, Callback callback){if(item!=null)requests++;}
}
class Harness {
    static final List<AlertDialog> dialogs=new ArrayList<>();
    static final List<String> toasts=new ArrayList<>();
    static final List<Callback> callbacks=new ArrayList<>();
    static final List<Integer> requests=new ArrayList<>();
    static int defaults, passed, failed;
    static boolean badToken;
    static void reset(){
        Notify.dismiss();
        dialogs.forEach(AlertDialog::dismiss);
        dialogs.clear();toasts.clear();callbacks.clear();requests.clear();
        defaults=0;BackupManager.requests=0;badToken=false;PermissionUtil.current=null;PermissionUtil.result=null;
        History.restoreHistoryStore(()->{});
    }
    static void dispatch(Config c, Callback callback){requests.add(c.type);callbacks.add(callback);callback.start();}
    static SettingActivity open(){SettingActivity a=new SettingActivity();a.onStart();return a;}
    static AlertDialog last(){return dialogs.get(dialogs.size()-1);}
    static Callback cb(){return callbacks.get(callbacks.size()-1);}
    static void check(boolean value){if(!value)throw new AssertionError();}
    static void caseOf(String name,Runnable run){
        reset();
        try{run.run();passed++;System.out.println("PASS "+name);}
        catch(AssertionError|RuntimeException wrong){failed++;System.out.println("FAIL "+name);}
    }
}

public class ProgressHarness extends Harness {
    public static void main(String[] args){
        caseOf("single VOD load completes and refreshes cache",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);
            AlertDialog d=last();check(d.isShowing());cb().success();
            check(!d.isShowing() && a.cacheReads==old+1 && requests.equals(List.of(0)));
        });
        caseOf("single live error preserves normal feedback",()->{
            SettingActivity a=open();a.select(1);AlertDialog d=last();cb().error("synthetic failure");
            check(!d.isShowing() && toasts.equals(List.of("synthetic failure")));
        });
        caseOf("Back then live selection: late VOD success cannot hide live progress",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);Callback vod=cb();last().dismiss();
            a.select(1);AlertDialog live=last();Callback latest=cb();vod.success();
            check(live.isShowing() && a.cacheReads==old+1);
            latest.success();check(!live.isShowing() && a.cacheReads==old+2);
            check(requests.equals(List.of(0,1)));
        });
        caseOf("late live failure cannot replace custom-wall feedback",()->{
            SettingActivity a=open();a.select(1);Callback live=cb();last().dismiss();
            a.refresh();AlertDialog wall=last();live.error("obsolete");
            check(wall.isShowing() && toasts.isEmpty());cb().error("current");
            check(!wall.isShowing() && toasts.equals(List.of("current")));
        });
        caseOf("latest successful selection remains complete after older terminal",()->{
            SettingActivity a=open();a.select(0);Callback old=cb();last().dismiss();a.select(2);
            AlertDialog d=last();cb().success();old.error("obsolete");
            check(!d.isShowing() && toasts.isEmpty());
        });
        caseOf("Back cancels only the dialog, never restarts a duplicate start",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);Callback c=cb();last().dismiss();
            c.start();check(dialogs.size()==1 && !last().isShowing());
            c.success();c.success();check(a.cacheReads==old+1 && requests.equals(List.of(0)));
        });
        caseOf("duplicate error reports one current failure",()->{
            SettingActivity a=open();a.select(1);Callback c=cb();c.error("current");c.error("duplicate");
            check(toasts.equals(List.of("current")));
        });
        caseOf("Settings stop dismisses its own still-pending progress",()->{
            SettingActivity a=open();a.select(2);AlertDialog own=last();a.onStop();
            check(!own.isShowing());cb().error("not visible");check(toasts.isEmpty());
        });
        caseOf("retired activity cannot dismiss newly opened Settings progress",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);Callback c=cb();a.onStop();
            SettingActivity b=open();b.select(1);AlertDialog d=last();c.success();
            check(d.isShowing() && a.cacheReads==old);cb().success();check(!d.isShowing());
        });
        caseOf("return to Settings does not resurrect obsolete progress",()->{
            SettingActivity a=open();a.select(0);Callback c=cb();a.onStop();a.onStart();
            c.start();c.error("retired");check(dialogs.size()==1 && !last().isShowing() && toasts.isEmpty());
        });
        caseOf("cache refresh from hidden success occurs once on return, not every cold start",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);Callback c=cb();a.onStop();c.success();
            check(a.cacheReads==old);a.onStart();check(a.cacheReads==old+1);
            a.onStop();a.onStart();check(a.cacheReads==old+1);
        });
        caseOf("finishing Activity suppresses obsolete error and detached view read",()->{
            SettingActivity a=open();int old=a.cacheReads;a.select(0);Callback c=cb();a.finishing=true;c.success();
            check(a.cacheReads==old);a.onStop();check(!last().isShowing());
        });
        caseOf("selectBuiltIn retires the pending wallpaper feedback",()->{
            SettingActivity a=open();a.refresh();Callback pending=cb();last().dismiss();
            a.chooseDefault();pending.error("obsolete wallpaper");
            check(defaults==1 && toasts.isEmpty());
        });
        caseOf("built-in wallpaper does not retire an independent live selection",()->{
            SettingActivity a=open();a.select(1);AlertDialog d=last();a.chooseDefault();
            check(d.isShowing() && defaults==1);cb().error("live");check(!d.isShowing() && toasts.equals(List.of("live")));
        });
        caseOf("ordinary permission denial performs no source submission",()->{
            SettingActivity a=open();a.setConfig(new Config(0,"file://synthetic"));
            check(PermissionUtil.current.getAsBoolean());PermissionUtil.result.accept(false);
            check(requests.isEmpty() && dialogs.isEmpty() && toasts.equals(List.of("resource")));
        });
        caseOf("permission then normal selection submits only its current owner",()->{
            SettingActivity a=open();a.setConfig(new Config(1,"file://synthetic"));Consumer<Boolean> late=PermissionUtil.result;
            a.select(1);late.accept(true);check(requests.equals(List.of(1)) && last().isShowing());
            cb().success();check(!last().isShowing());
        });
        caseOf("other global progress cannot be dismissed by Settings completion",()->{
            SettingActivity a=open();a.select(1);Callback c=cb();last().dismiss();
            Notify.progress(new Context());AlertDialog shared=last();c.success();
            check(shared.isShowing());
        });
        caseOf("Settings progress does not dismiss unrelated shared progress",()->{
            Notify.progress(new Context());AlertDialog shared=last();SettingActivity a=open();a.select(0);
            check(shared.isShowing() && last().isShowing());cb().success();check(shared.isShowing());
        });
        caseOf("failed dialog window does not abort ordinary source callback",()->{
            SettingActivity a=open();int old=a.cacheReads;badToken=true;a.select(0);badToken=false;
            cb().success();check(requests.equals(List.of(0)) && a.cacheReads==old+1);
        });
        caseOf("restored database invalidates previous pending VOD file permission",()->{
            SettingActivity a=open();a.setConfig(new Config(0,"file://synthetic"));var prior=PermissionUtil.result;var check=PermissionUtil.current;
            History.restoreHistoryStore(()->{});
            check(!check.getAsBoolean());prior.accept(true);check(requests.isEmpty() && dialogs.isEmpty());
        });
        caseOf("old permission refusal after restore does not report current source error",()->{
            SettingActivity a=open();a.setConfig(new Config(1,"file://synthetic"));var prior=PermissionUtil.result;
            History.restoreHistoryStore(()->{});prior.accept(false);check(requests.isEmpty()&&toasts.isEmpty());
        });
        caseOf("same source load feedback retired when ordinary restore completes",()->{
            SettingActivity a=open();a.select(0);var old=cb();var d=last();int cache=a.cacheReads;
            History.restoreHistoryStore(()->{});a.onRestoreRefresh(SettingActivity.RestoreRefresh.SETTINGS);
            check(!d.isShowing()&&a.otherReads==1);old.error("retired");check(toasts.isEmpty()&&a.cacheReads==cache);
        });
        caseOf("old success after database restore cannot update current cache label",()->{
            SettingActivity a=open();a.select(2);var old=cb();int cache=a.cacheReads;
            History.restoreHistoryStore(()->{});a.onRestoreRefresh(SettingActivity.RestoreRefresh.SETTINGS);old.success();
            check(a.cacheReads==cache&&!last().isShowing());
        });
        caseOf("new ordinary source selected after store replacement survives queued restore notification",()->{
            SettingActivity a=open();a.select(0);var old=cb();History.restoreHistoryStore(()->{});
            a.select(1);var newDialog=last();var next=cb();int cache=a.cacheReads;
            a.onRestoreRefresh(SettingActivity.RestoreRefresh.SETTINGS);old.success();
            check(newDialog.isShowing() && a.cacheReads==cache);next.success();check(!newDialog.isShowing()&&a.cacheReads==cache+1);
        });
        caseOf("new file selection in restored database still follows normal permission",()->{
            SettingActivity a=open();a.setConfig(new Config(0,"file://synthetic"));var old=PermissionUtil.result;
            History.restoreHistoryStore(()->{});a.onRestoreRefresh(SettingActivity.RestoreRefresh.SETTINGS);
            a.setConfig(new Config(2,"file://synthetic-fresh"));var fresh=PermissionUtil.result;old.accept(true);fresh.accept(true);
            check(requests.equals(List.of(2))&&!dialogs.isEmpty());
        });
        caseOf("confirming ordinary backup restore retires already pending file selection before worker starts",()->{
            SettingActivity a=open();a.setConfig(new Config(0,"file://synthetic"));var old=PermissionUtil.result;var allowed=PermissionUtil.current;
            a.restoreBackup(new TvBackupSelection("synthetic.tv"));check(BackupManager.requests==1&&!allowed.getAsBoolean());old.accept(true);
            check(requests.isEmpty()&&dialogs.isEmpty());
        });
        caseOf("confirming backup restore dismisses only obsolete ordinary source progress",()->{
            SettingActivity a=open();a.select(1);var old=cb();var oldDialog=last();Notify.progress(a);var unrelated=last();
            a.restoreBackup(new TvBackupSelection("synthetic.tv"));check(BackupManager.requests==1&&!oldDialog.isShowing()&&unrelated.isShowing());
            old.error("retired");check(toasts.isEmpty()&&unrelated.isShowing());
        });
        caseOf("new restore choice supersedes older backup permission",()->{
            var a=open();Environment.access=true;
            a.storage(()->requests.add(1));var first=PermissionUtil.result;var owner=PermissionUtil.current;
            a.storage(()->requests.add(2));var second=PermissionUtil.result;
            if(owner.getAsBoolean())first.accept(true);
            second.accept(true);check(requests.equals(List.of(2)));
        });
        caseOf("one storage request cannot save twice",()->{
            var a=open();Environment.access=true;a.storage(()->requests.add(1));
            var owner=PermissionUtil.current;var deliver=PermissionUtil.result;
            deliver.accept(true);if(owner.getAsBoolean())deliver.accept(true);
            check(requests.equals(List.of(1)));
        });
        caseOf("profile restore cancels pending backup permission",()->{
            var a=open();Environment.access=true;a.storage(()->requests.add(1));
            History.restoreHistoryStore(()->{});
            if(PermissionUtil.current.getAsBoolean())PermissionUtil.result.accept(true);
            check(requests.isEmpty()&&toasts.isEmpty());
        });
        caseOf("Android 11 denial checks current all-files state",()->{
            var a=open();Environment.access=false;a.storage(()->requests.add(1));
            PermissionUtil.result.accept(true);check(requests.isEmpty()&&toasts.size()==1);
        });
        caseOf("Android 9 follows ordinary grant and retains request across settings stop",()->{
            Build.VERSION.SDK_INT=28;
            try{var a=open();a.storage(()->requests.add(1));a.onStop();a.onStart();
                check(PermissionUtil.current.getAsBoolean());PermissionUtil.result.accept(true);
                check(requests.equals(List.of(1)));}finally{Build.VERSION.SDK_INT=30;}
        });
        System.out.println("TV_SOURCE_PROGRESS_HOST "+passed+"/"+(passed+failed));
        if(failed!=0)System.exit(2);
    }
}
