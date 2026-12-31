import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import androidx.activity.result.*;
import com.fongmi.android.tv.api.config.*;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.databinding.DialogConfigBinding;
import com.fongmi.android.tv.event.ServerEvent;
import com.fongmi.android.tv.ui.activity.SettingActivity;
import com.fongmi.android.tv.ui.dialog.ConfigDialog;
import com.fongmi.android.tv.utils.*;
class PickerHarness {
 static final String FILE="file:///synthetic/playlist", ALT="synthetic:alternate";
 static int pass,total;
 static void check(boolean yes,String rule){if(!yes)throw new AssertionError(rule);}
 static Object field(Object o,String name){try{var f=o.getClass().getDeclaredField(name);f.setAccessible(true);return f.get(o);}catch(Exception e){throw new AssertionError(e);}}
 static DialogConfigBinding ui(ConfigDialog d){return (DialogConfigBinding)field(d,"binding");}
 @SuppressWarnings("unchecked") static ActivityResultLauncher<Intent> launcher(ConfigDialog d){return (ActivityResultLauncher<Intent>)field(d,"launcher");}
 static void result(ConfigDialog d){launcher(d).deliver(new ActivityResult(Activity.RESULT_OK,new Intent().setData(Uri.parse(FILE))));}
 static void cancel(ConfigDialog d){launcher(d).deliver(new ActivityResult(Activity.RESULT_CANCELED,null));}
 static void worker(){if(FileChooser.pending!=null)FileChooser.pending.run();}
 static void choose(ConfigDialog d){ui(d).choose.performClick();}
 static void noCommit(SettingActivity s){check(s.selected.isEmpty()&&Config.calls.isEmpty()&&FileChooser.published==0,"stale file published or committed");}
 static void selected(SettingActivity s,int id){check(s.selected.size()==1&&FILE.equals(s.selected.get(0).value)&&s.selected.get(0).id==id,"expected exact detached row selection");}
 static int row(int t,String u){return Config.rows.get(new Config.Key(t,u));}
 static void replaceRow(int type,String url){
  int old=row(type,url);Config.delete(url,type);Config.find(url,type);
  check(row(type,url)!=old,"expected replaced row identity");Config.calls.clear();
 }
 static void test(String name,Runnable body){
  total++;Config.init();VodConfig.selected="synthetic:original-0";LiveConfig.selected="synthetic:original-1";WallConfig.selected="synthetic:original-2";
  VodConfig.activeId=LiveConfig.activeId=WallConfig.activeId=null;
  FileChooser.pending=null;FileChooser.published=FileChooser.staged=0;FileChooser.failLaunch=false;PermissionUtil.pending=null;PermissionUtil.grant=true;PermissionUtil.defer=false;PermissionUtil.requests=0;
  try{body.run();pass++;System.out.println("PASS "+name);}catch(Throwable e){System.out.println("FAIL "+name+" "+e.getMessage());}
 }
 public static void main(String[] args){
  test("new source typed while selected file materializes",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);result(d);ui(d).text.setText(ALT);worker();noCommit(h);check(!d.dismissed,"dialog closed");});
  test("edit name changed while file materializes",()->{var h=new SettingActivity();var d=h.open(1,true);choose(d);result(d);ui(d).name.setText("later");worker();noCommit(h);});
  test("QR filling wins over older file selection",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);result(d);d.onServerEvent(new ServerEvent(ServerEvent.Type.SETTING,"new",ALT));worker();noCommit(h);check(ALT.equals(ui(d).text.getText()),"new draft lost");});
  test("source changes before result nonedit",()->{var h=new SettingActivity();var d=h.open(1,false);choose(d);LiveConfig.selected=ALT;result(d);worker();noCommit(h);});
  test("draft changes before result",()->{var h=new SettingActivity();var d=h.open(1,false);choose(d);ui(d).name.setText("new");result(d);worker();noCommit(h);});
  test("unsolicited result cannot select",()->{var h=new SettingActivity();var d=h.open(0,false);result(d);worker();noCommit(h);});
  test("cancelled picker cannot accept stale result",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);cancel(d);result(d);worker();noCommit(h);});
  test("cancel then new choice works",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);cancel(d);choose(d);result(d);worker();selected(h,row(0,FILE));check(launcher(d).launches==2,"cannot re-open");});
  test("duplicate chooser click does not launch twice",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);choose(d);check(launcher(d).launches==1,"duplicate launcher");});
  test("ordinary VOD file edit uses prior row ID, no premature insert or update",()->{var h=new SettingActivity();var d=h.open(0,true);int id=row(0,VodConfig.selected);choose(d);result(d);worker();selected(h,id);check(Config.calls.isEmpty()&&!Config.rows.containsKey(new Config.Key(0,FILE)),"edited before source verified");});
  test("ordinary live edit existing target retains target ID",()->{var h=new SettingActivity();var d=h.open(1,true);Config.find(FILE,1);int id=row(1,FILE);Config.calls.clear();choose(d);result(d);worker();selected(h,id);check(Config.calls.isEmpty(),"premature persistence");});
  test("ordinary wallpaper picker stages without premature history",()->{var h=new SettingActivity();var d=h.open(2,false);choose(d);result(d);worker();selected(h,0);check(Config.calls.isEmpty()&&!Config.rows.containsKey(new Config.Key(2,FILE)), "unvalidated wallpaper inserted");});
  test("wallpaper edit uses detached prior row",()->{var h=new SettingActivity();var d=h.open(2,true);int prior=row(2,WallConfig.selected);choose(d);result(d);worker();selected(h,prior);check(Config.calls.isEmpty()&&row(2,WallConfig.selected)==prior&&!Config.rows.containsKey(new Config.Key(2,FILE)),"prior wallpaper written before validation");});
  test("wallpaper edit to exact saved target keeps its row",()->{var h=new SettingActivity();int prior=row(2,WallConfig.selected);Config.find(FILE,2);int target=row(2,FILE);Config.calls.clear();var d=h.open(2,true);choose(d);result(d);worker();selected(h,target);check(Config.calls.isEmpty()&&row(2,WallConfig.selected)==prior,"other row rewritten");});
  test("typed wallpaper is detached on normal add",()->{var h=new SettingActivity();var d=h.open(2,false);ui(d).text.setText(ALT);ui(d).positive.performClick();check(h.selected.size()==1&&h.selected.get(0).id==0&&ALT.equals(h.selected.get(0).value)&&Config.calls.isEmpty(),"typed unvalidated wallpaper persisted");});
  test("explicit wallpaper clear is passed to its owning loader",()->{var h=new SettingActivity();var d=h.open(2,true);ui(d).text.setText("");ui(d).positive.performClick();check(h.selected.size()==1&&h.selected.get(0).value.isEmpty()&&Config.calls.isEmpty()&&Config.rows.containsKey(new Config.Key(2,WallConfig.selected)),"unowned dialog deletion");});
  test("duplicate callback only publishes once",()->{var h=new SettingActivity();var d=h.open(0,true);choose(d);result(d);result(d);worker();worker();check(h.selected.size()==1&&FileChooser.published==1,"duplicate publish");});
  test("closed dialog does not publish",()->{var h=new SettingActivity();var d=h.open(0,true);choose(d);result(d);ui(d).negative.performClick();worker();noCommit(h);});
  test("restored exact chooser request can apply normally",()->{var h=new SettingActivity();var d=h.open(1,true);int id=row(1,LiveConfig.selected);choose(d);Bundle state=new Bundle();d.onSaveInstanceState(state);d.onStop();var other=new SettingActivity();var fresh=new ConfigDialog();fresh.setArguments(new Bundle(d.requireArguments()));fresh.host(other.getSupportFragmentManager(),state);fresh.onStart();result(fresh);worker();selected(other,id);});
  test("restored changed draft cannot accept old picker",()->{var h=new SettingActivity();var d=h.open(1,true);choose(d);Bundle state=new Bundle();d.onSaveInstanceState(state);d.onStop();var other=new SettingActivity();var fresh=new ConfigDialog();fresh.setArguments(new Bundle(d.requireArguments()));fresh.host(other.getSupportFragmentManager(),state);fresh.onStart();ui(fresh).text.setText(ALT);result(fresh);worker();noCommit(other);});
  test("launch error permits later normal retry",()->{var h=new SettingActivity();var d=h.open(0,false);FileChooser.failLaunch=true;choose(d);FileChooser.failLaunch=false;choose(d);result(d);worker();selected(h,row(0,FILE));});
  test("new typed local source denied before touching history",()->{var h=new SettingActivity();var d=h.open(0,false);PermissionUtil.grant=false;ui(d).text.setText(FILE);ui(d).positive.performClick();noCommit(h);check(!d.dismissed&&PermissionUtil.requests==1,"denied typed input closed or not checked");});
  test("new typed local source granted normally",()->{var h=new SettingActivity();var d=h.open(0,false);ui(d).text.setText(FILE);ui(d).positive.performClick();selected(h,row(0,FILE));check(PermissionUtil.requests==1,"permission gate missing");});
  test("picker denial prevents import and source history",()->{var h=new SettingActivity();var d=h.open(0,false);PermissionUtil.grant=false;choose(d);result(d);worker();noCommit(h);check(FileChooser.staged==0&&!d.dismissed&&PermissionUtil.requests==1,"denied import staged");});
  test("wallpaper picker denial cannot create saved source",()->{var h=new SettingActivity();var d=h.open(2,false);PermissionUtil.grant=false;choose(d);result(d);worker();noCommit(h);check(FileChooser.staged==0,"denied wallpaper staged");});
  test("older picker authorization cannot override newly typed draft",()->{var h=new SettingActivity();var d=h.open(1,false);PermissionUtil.defer=true;choose(d);result(d);ui(d).name.setText("changed");if(PermissionUtil.pending!=null)PermissionUtil.pending.run();worker();noCommit(h);check(FileChooser.staged==0,"stale permission staged");});
  test("ordinary deferred grant permits exactly one file materialization",()->{var h=new SettingActivity();var d=h.open(0,true);int id=row(0,VodConfig.selected);PermissionUtil.defer=true;choose(d);result(d);check(PermissionUtil.pending!=null&&FileChooser.staged==0,"file was staged before grant");PermissionUtil.pending.run();PermissionUtil.pending.run();worker();selected(h,id);check(FileChooser.staged==1&&FileChooser.published==1,"duplicate grant");});
  test("invalid result does not request unneeded permission",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);launcher(d).deliver(new ActivityResult(Activity.RESULT_OK,new Intent().setData(Uri.parse("synthetic:unsupported"))));worker();noCommit(h);check(PermissionUtil.requests==0&&FileChooser.staged==0,"invalid result staged");});
  test("named VOD file add keeps trimmed source label",()->{var h=new SettingActivity();var d=h.open(0,false);ui(d).name.setText("  My VOD  ");choose(d);result(d);worker();selected(h,row(0,FILE));check("My VOD".equals(h.selected.get(0).name),"chosen file lost explicit name");});
  test("named live file add keeps selected source label",()->{var h=new SettingActivity();var d=h.open(1,false);ui(d).name.setText("Live List");choose(d);result(d);worker();selected(h,row(1,FILE));check("Live List".equals(h.selected.get(0).name),"chosen live file lost name");});
  test("same-file ordinary edit preserves new name without early row update",()->{var h=new SettingActivity();VodConfig.selected=FILE;Config.find(FILE,0);int id=row(0,FILE);Config.calls.clear();var d=h.open(0,true);ui(d).name.setText("Rename");choose(d);result(d);worker();selected(h,id);check("Rename".equals(h.selected.get(0).name)&&Config.calls.stream().noneMatch(x->x.startsWith("UPDATE(")),"same-file rename lost or premature write");});
  test("changed-file detached edit retains new label and prior row",()->{var h=new SettingActivity();int id=row(0,VodConfig.selected);var d=h.open(0,true);ui(d).name.setText("Renamed");choose(d);result(d);worker();selected(h,id);check("Renamed".equals(h.selected.get(0).name)&&Config.calls.isEmpty(),"detached edit altered prior row");});
  test("same URL replacement rejects older normal edit confirmation",()->{var h=new SettingActivity();var d=h.open(0,true);VodConfig.activeId=row(0,VodConfig.selected);replaceRow(0,VodConfig.selected);ui(d).text.setText(ALT);ui(d).positive.performClick();noCommit(h);check(!d.dismissed,"stale edit closed dialog");});
  test("same URL replacement rejects already staged ordinary picker",()->{var h=new SettingActivity();var d=h.open(1,false);LiveConfig.activeId=row(1,LiveConfig.selected);choose(d);result(d);replaceRow(1,LiveConfig.selected);worker();noCommit(h);check(!d.dismissed,"stale picker closed dialog");});
  test("recreated old edit does not publish into replacement row",()->{var h=new SettingActivity();var d=h.open(1,true);choose(d);Bundle state=new Bundle();d.onSaveInstanceState(state);d.onStop();replaceRow(1,LiveConfig.selected);var other=new SettingActivity();var fresh=new ConfigDialog();fresh.setArguments(new Bundle(d.requireArguments()));fresh.host(other.getSupportFragmentManager(),state);fresh.onStart();result(fresh);worker();noCommit(other);});
  test("late granted typed-file result refuses another row with same URL",()->{var h=new SettingActivity();var d=h.open(0,false);PermissionUtil.defer=true;VodConfig.activeId=row(0,VodConfig.selected);ui(d).text.setText(FILE);ui(d).positive.performClick();replaceRow(0,VodConfig.selected);if(PermissionUtil.pending!=null)PermissionUtil.pending.run();noCommit(h);check(!d.dismissed,"stale permission closed dialog");});
  test("replacement of a different profile type leaves normal pending picker current",()->{var h=new SettingActivity();var d=h.open(0,false);choose(d);result(d);replaceRow(1,LiveConfig.selected);worker();selected(h,row(0,FILE));});
  System.out.println("PICKER_OWNERSHIP "+pass+"/"+total);
  if(pass!=total)System.exit(1);
 }
}
