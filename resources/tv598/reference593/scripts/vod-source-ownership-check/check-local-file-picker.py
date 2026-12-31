# SPDX-License-Identifier: GPL-3.0-only
"""Run the real Leanback FileActivity/FileAdapter and normal file URI resolver offline.

The fake StorageManager exposes only temporary synthetic directories. This is
not Android permission, mounting, USB hardware, APK or playback evidence.
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

STUBS = {
    'android/content/ContentResolver.java': r"""package android.content;public class ContentResolver{public static final String SCHEME_FILE="file",SCHEME_CONTENT="content";}""",
    'android/content/Context.java': r"""package android.content;
public class Context{
 public <T> T getSystemService(Class<T> c){return c.cast(android.os.storage.StorageManager.instance);}
 public java.util.concurrent.Executor getMainExecutor(){return Runnable::run;}
}""",
    'android/content/Intent.java': r"""package android.content;
public class Intent {
 public static final String EXTRA_MIME_TYPES="android.intent.extra.MIME_TYPES";
 private android.net.Uri data;
 private String type;private String[] mimeTypes;
 public Intent setData(android.net.Uri uri){data=uri;return this;}
 public android.net.Uri getData(){return data;}
 public Intent setType(String value){type=value;return this;}
 public String getType(){return type;}
 public Intent putExtra(String key,String[] value){if(!EXTRA_MIME_TYPES.equals(key))throw new AssertionError(key);mimeTypes=value;return this;}
 public String[] getStringArrayExtra(String key){return EXTRA_MIME_TYPES.equals(key)?mimeTypes:null;}
}""",
    'android/webkit/MimeTypeMap.java': r"""package android.webkit;import java.util.*;
public class MimeTypeMap {
 private static final MimeTypeMap instance=new MimeTypeMap();
 public static MimeTypeMap getSingleton(){return instance;}
 public String getMimeTypeFromExtension(String extension){
  return switch(extension){
   case "mp4" -> "video/mp4";case "mkv" -> "video/x-matroska";
   case "jpg","jpeg" -> "image/jpeg";case "png" -> "image/png";
   case "zip" -> "application/zip";case "txt" -> "text/plain";
   case "xml" -> "application/xml";case "json" -> "application/json";
   case "srt" -> "application/x-subrip";case "ass" -> "text/x-ssa";
   case "ttf" -> "application/x-font-ttf";case "otf" -> "application/x-font-opentype";
   case "aac" -> "audio/aac";case "mp3" -> "audio/mpeg";case "wav" -> "audio/wav";
   default -> null;
  };
 }
}""",
    'android/net/Uri.java': r"""package android.net;
public record Uri(java.io.File file){
 public static Uri fromFile(java.io.File file){return new Uri(file);}public String getPath(){return file.getAbsolutePath();}public String getScheme(){return "file";}
}""",
    'android/os/Build.java': r"""package android.os;public class Build{public static class VERSION{public static int SDK_INT=30;}public static class VERSION_CODES{public static final int R=30;}}""",
    'android/os/Bundle.java': r"""package android.os; import java.util.*;
public class Bundle{
 public final Map<String,String> data=new HashMap<>();
 public Bundle(){}public Bundle(Bundle source){data.putAll(source.data);}
 public void putString(String k,String v){data.put(k,v);}public String getString(String k){return data.get(k);}
}""",
    'android/os/Environment.java': r"""package android.os;import java.io.File;import java.util.*;
public class Environment{
 public static final String MEDIA_MOUNTED="mounted",MEDIA_MOUNTED_READ_ONLY="mounted_ro",MEDIA_UNMOUNTED="unmounted";
 public static boolean allowed=true;
 public static final Set<File> denied=new HashSet<>();
 public static boolean isExternalStorageManager(){return allowed;}
 public static boolean isExternalStorageManager(File f){return allowed&&!denied.contains(f);}
}""",
    'android/os/storage/StorageManager.java': r"""package android.os.storage;import java.util.*;import java.util.concurrent.Executor;
public class StorageManager{
 public static StorageManager instance=new StorageManager();
 public List<StorageVolume> volumes=new ArrayList<>();
 public final Set<StorageVolumeCallback> callbacks=new HashSet<>();
 public int reads,registers,unregisters;
 public static class StorageVolumeCallback{public void onStateChanged(StorageVolume volume){}}
 public List<StorageVolume> getStorageVolumes(){reads++;return new ArrayList<>(volumes);}
 public void registerStorageVolumeCallback(Executor e,StorageVolumeCallback cb){registers++;callbacks.add(cb);}
 public void unregisterStorageVolumeCallback(StorageVolumeCallback cb){unregisters++;callbacks.remove(cb);}
 public void change(StorageVolume v){for(StorageVolumeCallback c:new ArrayList<>(callbacks))c.onStateChanged(v);}
}""",
    'android/os/storage/StorageVolume.java': r"""package android.os.storage;import java.io.File;import android.content.Context;
public class StorageVolume{
 public final File root;public final String uuid,label;public final boolean primary,removable;public String state;
 public StorageVolume(File root,String uuid,String label,boolean primary,boolean removable,String state){this.root=root;this.uuid=uuid;this.label=label;this.primary=primary;this.removable=removable;this.state=state;}
 public File getDirectory(){if(android.os.Build.VERSION.SDK_INT<30)throw new AssertionError("API gap");return root;}
 public boolean isPrimary(){return primary;}public boolean isRemovable(){return removable;}
 public String getState(){return state;}public String getUuid(){return uuid;}
 public String getDescription(Context c){return label;}
}""",
    'android/provider/DocumentsContract.java': r"""package android.provider;public class DocumentsContract{public static boolean isDocumentUri(android.content.Context c,android.net.Uri u){return false;}}""",
    'android/text/TextUtils.java': r"""package android.text;public class TextUtils{public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}""",
    'android/view/LayoutInflater.java': r"""package android.view;public class LayoutInflater{public static LayoutInflater from(Object o){return new LayoutInflater();}}""",
    'android/view/View.java': r"""package android.view;
public class View {
 public String text="";public int image;
 public void setText(String s){text=s;}
 public void setImageResource(int i){image=i;}
 public interface OnClickListener{void onClick(View v);}
 private OnClickListener click;
 public void setOnClickListener(OnClickListener listener){click=listener;}
 public boolean attached=true,shown=true,enabled=true,pressed;
 public final java.util.ArrayDeque<Runnable> queue=new java.util.ArrayDeque<>();
 public boolean isAttachedToWindow(){return attached;}public boolean isShown(){return shown;}public boolean isEnabled(){return enabled;}
 public void cancelPendingInputEvents(){queue.clear();}public void setPressed(boolean b){pressed=b;}
 public OnClickListener currentClick(){return click;}
 public void postClick(){queue.add(this::performClick);}public void flush(){while(!queue.isEmpty())queue.removeFirst().run();}
 public void keyDown(){pressed=true;}public void keyUp(){if(pressed){pressed=false;performClick();}}
 public void performClick(){if(click!=null)click.onClick(this);}
}""",
    'android/view/ViewGroup.java': r"""package android.view;public class ViewGroup extends View{public Object getContext(){return this;}}""",
    'androidx/annotation/NonNull.java': r"""package androidx.annotation; public @interface NonNull{}""",
    'androidx/annotation/Nullable.java': r"""package androidx.annotation;public @interface Nullable{}""",
    'androidx/annotation/RequiresApi.java': r"""package androidx.annotation;public @interface RequiresApi{int value();}""",
    'androidx/leanback/widget/VerticalGridView.java': r"""package androidx.leanback.widget;
import androidx.recyclerview.widget.RecyclerView;import java.util.*;
public class VerticalGridView extends RecyclerView{
 public boolean saveFromParent=true;
 public int selected=-1;public final List<Integer> choices=new ArrayList<>(),countsAtChoice=new ArrayList<>();
 public void setSaveFromParentEnabled(boolean active){saveFromParent=active;}
 public void setHasFixedSize(boolean b){}public void setVerticalSpacing(int spacing){}
 public void setAdapter(Adapter<?> a){adapter=a;}
 public void setSelectedPosition(int i){selected=i;choices.add(i);countsAtChoice.add(adapter.getItemCount());}
 public int getSelectedPosition(){return selected;}
 public void frameworkRestoreRow(int row){if(saveFromParent)selected=row;}
}""",
    'androidx/recyclerview/widget/RecyclerView.java': r"""package androidx.recyclerview.widget;import java.util.*;import android.view.*;
public class RecyclerView{
 public Adapter<?> adapter;
 public abstract static class ViewHolder{
  public final View itemView;public int row=-1;
  protected ViewHolder(View v){itemView=v;}
  public int getBindingAdapterPosition(){return row;}
  public View view(){return itemView;}
 }
 public abstract static class Adapter<H extends ViewHolder>{
  public abstract H onCreateViewHolder(ViewGroup group,int type);
  public abstract void onBindViewHolder(H h,int row);
  public abstract int getItemCount();
  public void notifyDataSetChanged(){} public void onViewRecycled(H h){}
 }
}""",
    'androidx/viewbinding/ViewBinding.java': r"""package androidx.viewbinding;public interface ViewBinding{}""",
    'com/fongmi/android/tv/App.java': r"""package com.fongmi.android.tv;public class App{public static android.content.Context get(){return new android.content.Context();}}""",
    'com/fongmi/android/tv/R.java': r"""package com.fongmi.android.tv;public class R{public static class drawable{public static final int ic_folder=1,ic_file=2;}}""",
    'com/fongmi/android/tv/databinding/ActivityFileBinding.java': r"""package com.fongmi.android.tv.databinding;import android.view.LayoutInflater;
import androidx.leanback.widget.VerticalGridView;import androidx.viewbinding.ViewBinding;
public class ActivityFileBinding implements ViewBinding {
 public final VerticalGridView recycler=new VerticalGridView();public final Progress progressLayout=new Progress();
 public static ActivityFileBinding inflate(LayoutInflater l){return new ActivityFileBinding();}
 public static class Progress {
  public int count=-1,updates;public void showContent(boolean content,int items){count=items;updates++;}
 }
}""",
    'com/fongmi/android/tv/databinding/AdapterFileBinding.java': r"""package com.fongmi.android.tv.databinding;import android.view.*;
public class AdapterFileBinding{
 public final View root=new View(),name=new View(),image=new View();
 public View getRoot(){return root;}
 public static AdapterFileBinding inflate(LayoutInflater i,ViewGroup g,boolean a){return new AdapterFileBinding();}
}""",
    'com/fongmi/android/tv/ui/base/BaseActivity.java': r"""package com.fongmi.android.tv.ui.base;import android.view.*;import android.os.Bundle;
import android.content.Intent;import androidx.viewbinding.ViewBinding;
public abstract class BaseActivity extends android.content.Context{
 public static final int RESULT_OK=-1;public boolean finishing,destroyed;
 public int resultCode;public Intent result;public ViewBinding view;
 private Intent intent=new Intent();public Intent getIntent(){return intent;}
 public void fixtureIntent(Intent value){intent=value;}
 protected abstract ViewBinding getBinding();
 protected void initView(Bundle s){}protected void onSaveInstanceState(Bundle b){}
 public LayoutInflater getLayoutInflater(){return new LayoutInflater();}
 public boolean isFinishing(){return finishing;}public boolean isDestroyed(){return destroyed;}
 public void setResult(int status,Intent intent){resultCode=status;result=intent;}
 public void finish(){finishing=true;}
 protected void onBackInvoked(){finish();}
 protected void onResume(){}protected void onPause(){}
 public void fixtureStart(Bundle s){view=getBinding();initView(s);onResume();}public void fixturePause(){onPause();}public void fixtureResume(){onResume();}
 public Bundle fixtureSave(){Bundle b=new Bundle();onSaveInstanceState(b);return b;}
 public void fixtureBack(){onBackInvoked();}
}""",
    'com/fongmi/android/tv/utils/PermissionUtil.java': r"""package com.fongmi.android.tv.utils;
import java.util.*;import java.util.function.Consumer;
public class PermissionUtil {
 public static boolean defer,granted=true;public static int calls;public static final Deque<Consumer<Boolean>> pending=new ArrayDeque<>();
 public static void reset(){defer=false;granted=true;calls=0;pending.clear();}
 public static void requestFile(Object a,Consumer<Boolean> cb){calls++;if(defer)pending.addLast(cb);else cb.accept(granted);}
 public static void requestFile(Object a,java.util.function.BooleanSupplier current,Consumer<Boolean> cb,Runnable failure){if(current.getAsBoolean())requestFile(a,granted->{if(current.getAsBoolean())cb.accept(granted);});}
}""",
    'com/fongmi/android/tv/utils/ResUtil.java': r"""package com.fongmi.android.tv.utils; public class ResUtil{public static int dp2px(int n){return n;}}""",
}

PROBES = {
    'FileCardOwnerHarness.java': r"""import android.os.Build;
import android.os.Environment;
import android.os.storage.StorageManager;
import android.view.*;
import com.fongmi.android.tv.databinding.*;
import com.fongmi.android.tv.ui.activity.FileActivity;
import com.fongmi.android.tv.ui.adapter.FileAdapter;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.github.catvod.utils.Path;
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import java.lang.reflect.Field;

class FileCardOwnerHarness {
    static int total, ok;
    static final List<String> failures=new ArrayList<>();
    interface Check { boolean run(Case c)throws Exception; }
    static class Case {
        final java.nio.file.Path box;
        final File a,b,folder;
        final FileActivity picker;
        final FileAdapter adapter;
        final FileAdapter.ViewHolder holder;
        Case()throws Exception {
            box=Files.createTempDirectory(java.nio.file.Path.of(".").toAbsolutePath(),"tv-file-card-");
            Path.ROOT=box.toFile(); PermissionUtil.reset(); Environment.allowed=true;Environment.denied.clear();
            StorageManager.instance=new StorageManager();Build.VERSION.SDK_INT=30;
            a=Files.writeString(box.resolve("a.txt"),"synthetic-A").toFile();
            b=Files.writeString(box.resolve("b.txt"),"synthetic-B").toFile();
            folder=Files.createDirectory(box.resolve("sub")).toFile();
            picker=new FileActivity();picker.fixtureStart(null);
            adapter=(FileAdapter)((ActivityFileBinding)picker.view).recycler.adapter;
            adapter.addAll(List.of(a,b,folder));
            holder=adapter.onCreateViewHolder(new ViewGroup(),0);holder.row=0;bind();
        }
        View v(){return holder.view();}
        void bind(){adapter.onBindViewHolder(holder,0);}
        void next(File item){adapter.addAll(List.of(item));bind();}
        File chosen(){return picker.result==null?null:picker.result.getData().file();}
        File dir(){try{Field f=FileActivity.class.getDeclaredField("dir");f.setAccessible(true);return(File)f.get(picker);}catch(Exception e){throw new AssertionError(e);}}
        int updates(){return ((ActivityFileBinding)picker.view).progressLayout.updates;}
        void clean()throws Exception{try(var walk=Files.walk(box)){for(var p:walk.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(p);}}
    }
    static void test(String name,Check work)throws Exception {
        total++;Case c=new Case();try{if(work.run(c))ok++;else failures.add(name);}
        catch(Throwable e){failures.add(name);}
        finally {c.picker.fixturePause();c.clean();}
    }
    public static void main(String[] args)throws Exception {
        // The original ten tests, now exercising the complete actual Activity too.
        test("normal_file_pick",c->{c.v().performClick();return c.a.equals(c.chosen())&&c.picker.isFinishing();});
        test("normal_directory_navigation",c->{int before=c.updates();c.next(c.folder);c.v().performClick();return c.chosen()==null&&c.dir().equals(c.folder)&&c.updates()==before+1;});
        test("queued_click_rebind_never_selects_new_file",c->{c.v().postClick();c.next(c.b);c.v().flush();if(c.chosen()!=null)return false;c.v().performClick();return c.b.equals(c.chosen());});
        test("held_ok_rebind_never_selects_new_file",c->{c.v().keyDown();c.next(c.b);c.v().keyUp();return c.chosen()==null;});
        test("same_cached_row_old_listener_rejected",c->{View.OnClickListener old=c.v().currentClick();c.next(c.a);old.onClick(c.v());return c.chosen()==null;});
        test("recycled_old_queue_refused",c->{c.v().postClick();c.adapter.onViewRecycled(c.holder);c.next(c.b);c.v().flush();return c.chosen()==null;});
        test("hidden_or_detached_refused",c->{c.v().shown=false;c.v().performClick();c.v().shown=true;c.v().attached=false;c.v().performClick();return c.chosen()==null;});
        test("other_directory_existing_guard",c->{c.next(c.folder);c.v().performClick();c.picker.onItemClick(c.a,false);return c.chosen()==null;});
        test("missing_file_refresh_guard",c->{int before=c.updates();Files.delete(c.a.toPath());c.v().performClick();return c.chosen()==null&&c.updates()==before+1;});
        test("type_changed_existing_guard",c->{int before=c.updates();Files.delete(c.a.toPath());Files.createDirectory(c.a.toPath());c.v().performClick();return c.chosen()==null&&c.updates()==before+1;});
        System.out.println("FILE_CARD_OWNER "+ok+"/"+total+" FAILURES "+String.join(",",failures));if(ok!=total)System.exit(2);
    }
}
""",
    'FileNavigationHarness.java': r"""import android.os.Bundle;
import android.view.*;
import com.fongmi.android.tv.databinding.*;
import com.fongmi.android.tv.ui.activity.*;
import com.fongmi.android.tv.ui.adapter.FileAdapter;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.github.catvod.utils.Path;
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import java.lang.reflect.Field;

class FileNavigationHarness {
 static final String DIR="file_directory",SELECTION="file_selection";
 static int total,pass;
 interface Trial {void run()throws Exception;}
 static java.nio.file.Path box;
 static void test(String n,Trial work)throws Exception{
  total++;PermissionUtil.reset();Path.last=null;
  box=Files.createTempDirectory(java.nio.file.Path.of(".").toAbsolutePath().normalize(),"tv-chooser-fixture-");
  // Android's public shared-storage root is absolute. Do not let a host
  // provider's relative-vs-absolute directory-creation return value alter
  // the exact File equality used to check restored ownership.
  Path.ROOT=Files.createDirectory(box.resolve("root")).toFile().getCanonicalFile();
  if(!Path.ROOT.isAbsolute())throw new AssertionError("non-Android fixture root");
  try{work.run();pass++;}catch(Throwable e){System.out.println("FAIL "+n+" | "+e.getMessage());}
  finally{try(var walk=Files.walk(box)){for(var p:walk.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(p);}}
 }
 static void expect(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 static File folder(String name)throws Exception{
  var target=Path.ROOT.toPath().resolve(name);
  boolean missingParent=!Files.isDirectory(target.getParent());
  var created=Files.createDirectories(target);
  return (missingParent?created.toAbsolutePath().normalize():created).toFile();
 }
 static File file(String name)throws Exception{return Files.writeString(Path.ROOT.toPath().resolve(name),"data").toFile();}
 static File dir(FileActivity a){
  try{Field f=FileActivity.class.getDeclaredField("dir");f.setAccessible(true);return (File)f.get(a);}
  catch(Exception e){throw new AssertionError(e);}
 }
 static FileActivity show(Bundle state){
  FileActivity a=new FileActivity();a.fixtureStart(state);return a;
 }
 static ActivityFileBinding binding(FileActivity a){return (ActivityFileBinding)a.view;}
 static FileAdapter adapter(FileActivity a){return (FileAdapter)binding(a).recycler.adapter;}
 static List<File> entries(FileActivity a){
  File real=dir(a);if(real==null)return List.of();
  var raw=real.listFiles();
  if(raw==null)return List.of();
  Path.sort(raw);return List.of(raw);
 }
 static int index(FileActivity a,String name){
  var list=entries(a);
  for(int i=0;i<list.size();i++)if(list.get(i).getName().equals(name))return i;
  throw new AssertionError("fixture missing expected row "+name);
 }
 static String active(FileActivity a){
  int i=binding(a).recycler.getSelectedPosition();
  var rows=entries(a);
  return i>=0&&i<rows.size()? rows.get(i).getName():null;
 }
 static void highlight(FileActivity a,String name){binding(a).recycler.setSelectedPosition(index(a,name));}
 static void tap(FileActivity a,String name){
  int i=index(a,name);FileAdapter adapter=adapter(a);
  var holder=adapter.onCreateViewHolder(new ViewGroup(),0);holder.row=i;adapter.onBindViewHolder(holder,i);holder.view().performClick();
 }
 static void expectDirectory(FileActivity a,File where,String selected){
  expect(Objects.equals(dir(a),where),"wrong directory");
  expect(Objects.equals(active(a),selected),"wrong focus "+active(a)+" expected "+selected);
 }
 static Bundle saved(File dir,String item){
  Bundle b=new Bundle();if(dir!=null)b.putString(DIR,dir.getPath());
  if(item!=null)b.putString(SELECTION,item);
  return b;
 }
 public static void main(String[] args)throws Exception{
  test("root entry ordinary TV focus",()->{
   folder("B");folder("A");file("config.json");
   var a=show(null);expectDirectory(a,Path.ROOT,"A");expect(PermissionUtil.calls==1,"existing permission path lost");
  });
  test("fresh select ordinary returns real path and finishes",()->{
   folder("A");File f=file("config.json");var a=show(null);tap(a,"config.json");
   expect(a.isFinishing()&&a.resultCode==FileActivity.RESULT_OK&&a.result.getData().file().equals(f),"ordinary result changed");
  });
  test("D-pad Back in nested picker returns exact folder row, not index zero",()->{
   folder("A");File b=folder("B");folder("B/A");File leaf=folder("B/L3");file("B/L3/item.txt");
   var a=show(null);tap(a,"B");tap(a,"L3");
   expectDirectory(a,leaf,"item.txt");a.fixtureBack();
   System.out.println("TRACE BACK focus="+active(a));
   expectDirectory(a,b,"L3");a.fixtureBack();expectDirectory(a,Path.ROOT,"B");
  });
  test("Back finds previous folder after a sibling is inserted",()->{
   folder("B");File d=folder("D");file("D/inside.txt");var a=show(null);tap(a,"D");folder("A");folder("C");
   a.fixtureBack();expectDirectory(a,Path.ROOT,"D");checkStableOrder(d);
  });
  test("restored hierarchy returns to same directory and named file",()->{
   folder("A");File dir=folder("B/deeper");file("B/deeper/a.m3u");file("B/deeper/z.m3u");
   var a=show(null);tap(a,"B");tap(a,"deeper");highlight(a,"z.m3u");Bundle state=new Bundle(a.fixtureSave());
   var fresh=show(state);
   System.out.println("TRACE RECREATE directory="+(dir.equals(dir(fresh))?"saved":"root-or-other")+" focus="+active(fresh));
   expectDirectory(fresh,dir,"z.m3u");
  });
  test("restored selection survives sorted insertion and framework stale row",()->{
   File dir=folder("B");file("B/c.json");file("B/z.json");var a=show(null);tap(a,"B");highlight(a,"z.json");
   int row=binding(a).recycler.getSelectedPosition();Bundle state=new Bundle(a.fixtureSave());file("B/b.json");
   var fresh=show(state);binding(fresh).recycler.frameworkRestoreRow(row);expectDirectory(fresh,dir,"z.json");
  });
  test("restored current folder state waits for same permission prompt",()->{
   File dir=folder("B");file("B/a");file("B/z");PermissionUtil.defer=true;
   var a=show(saved(dir,"z"));expect(dir(a)==null&&adapter(a).getItemCount()==0,"access before authorization callback");
   PermissionUtil.pending.removeFirst().accept(true);expectDirectory(a,dir,"z");
  });
  test("denied permission opens same root fallback but not prior nested directory",()->{
   folder("A");File nested=folder("B");file("B/z");PermissionUtil.granted=false;
   var a=show(saved(nested,"z"));expectDirectory(a,Path.ROOT,"A");
   expect(Path.ROOT.equals(Path.last),"denied branch listed saved folder");
  });
  test("removed child falls back to nearest still-readable ancestor",()->{
   folder("A");File mid=folder("B");File gone=folder("B/deleted");file("B/a");file("B/z");Files.delete(gone.toPath());
   var a=show(saved(gone,"z"));expectDirectory(a,mid,"a");
  });
  test("folder changed to regular file similarly falls back, not a result",()->{
   folder("A");File mid=folder("B");File prev=folder("B/old");file("B/a.txt");Files.delete(prev.toPath());file("B/old");
   var a=show(saved(prev,"old"));expectDirectory(a,mid,"a.txt");expect(a.result==null&&!a.isFinishing(),"restoration selected file without a click");
  });
  test("missing saved item retains directory and picks first fresh valid item",()->{
   folder("A");File mid=folder("B");file("B/b.txt");file("B/z.txt");var a=show(null);tap(a,"B");highlight(a,"z.txt");
   Bundle state=a.fixtureSave();Files.delete(Path.ROOT.toPath().resolve("B/z.txt"));
   var next=show(state);expectDirectory(next,mid,"b.txt");
  });
  test("unrecognized or absent stored path does not focus unrelated entry at root",()->{
   folder("A");folder("Z");var a=show(saved(null,"Z"));expectDirectory(a,Path.ROOT,"A");
  });
  test("root selection itself survives recreation",()->{
   folder("A");folder("Z");var a=show(null);highlight(a,"Z");
   var next=show(new Bundle(a.fixtureSave()));expectDirectory(next,Path.ROOT,"Z");
  });
  test("missing framework numeric position does not create an arbitrary anchor",()->{
   File mid=folder("B");file("B/a.json");file("B/z.json");var a=show(null);tap(a,"B");
   binding(a).recycler.selected=-1;var next=show(new Bundle(a.fixtureSave()));expectDirectory(next,mid,"a.json");
  });
  test("original root Back still finishes",()->{
   folder("A");var a=show(null);a.fixtureBack();expect(a.isFinishing()&&a.result==null,"root failed to exit");
  });
  test("discard deferred callback after user backs out before path restored",()->{
   File mid=folder("B");PermissionUtil.defer=true;var a=show(saved(mid,"anything"));a.fixtureBack();
   PermissionUtil.pending.removeFirst().accept(true);
   expect(a.isFinishing()&&dir(a)==null&&Path.last==null,"retired window listed a directory");
  });
  test("known external synthetic directory does not replace local root",()->{
   folder("A");File outside=Files.createDirectory(box.resolve("external")).toFile();
   var a=show(saved(outside,"untouched"));expectDirectory(a,Path.ROOT,"A");expect(!outside.equals(Path.last),"did not confine to root");
  });
  test("saved alias to private sibling fixture cannot restore outside canonical root",()->{
   folder("A");var external=Files.createDirectory(box.resolve("external"));Files.writeString(external.resolve("sentinel"),"keep");
   var alias=Files.createSymbolicLink(Path.ROOT.toPath().resolve("B-alias"),external.toAbsolutePath());
   var a=show(saved(alias.toFile(),"sentinel"));expectDirectory(a,Path.ROOT,"A");
   expect(Path.ROOT.equals(Path.last)&&Files.readString(external.resolve("sentinel")).equals("keep"),"scanned external fixture");
  });
  test("explicit read still returns requested file after restore",()->{
   folder("A");File mid=folder("B");file("B/a");File item=file("B/z");
   var a=show(saved(mid,"z"));expectDirectory(a,mid,"z");tap(a,"z");
   expect(a.result!=null&&a.result.getData().file().equals(item),"wrong restored chooser result");
  });
  test("restore known empty directory does not request a phantom row",()->{
   File mid=folder("B");var a=show(saved(mid,"last"));
   expectDirectory(a,mid,null);expect(binding(a).progressLayout.count==0&&binding(a).recycler.choices.isEmpty(),"empty list requests focus");
  });
  test("folder and file reading remain delegated to existing parent constraints",()->{
   File mid=folder("B");File file=file("B/data");
   var a=show(null);a.onItemClick(file,false);expect(a.result==null&&!a.isFinishing(),"clicked outside displayed directory");
   tap(a,"B");expectDirectory(a,mid,"data");
  });
  test("restored chosen row is applied only after the current adapter owns new data",()->{
   File mid=folder("B");file("B/a");file("B/z");var a=show(saved(mid,"z"));expectDirectory(a,mid,"z");
   var list=binding(a).recycler.countsAtChoice;expect(!list.isEmpty()&&list.get(list.size()-1)==2,"selection happened before file data");
  });
  test("second recreation before permission callback preserves folder and filename",()->{
   folder("A");File mid=folder("B");file("B/a.m3u");file("B/z.m3u");
   PermissionUtil.defer=true;
   var restored=show(new Bundle(saved(mid,"z.m3u")));
   expect(dir(restored)==null&&Path.last==null,"listed restored folder before grants");
   Bundle pending=new Bundle(restored.fixtureSave());restored.destroyed=true;
   var newest=show(pending);
   PermissionUtil.pending.removeFirst().accept(true);
   expect(dir(restored)==null&&dir(newest)==null&&Path.last==null,"retired dialog applied grant");
   PermissionUtil.pending.removeFirst().accept(true);
   System.out.println("TRACE TWICE_RECREATE_PENDING keptBundle="+mid.getPath().equals(pending.getString(DIR))+" restored="+mid.equals(dir(newest))+" focus="+active(newest));
   expectDirectory(newest,mid,"z.m3u");
  });
  test("folder disappears during a second deferred recreation and resolves only when granted",()->{
   folder("A");File mid=folder("B");File gone=folder("B/leaf");file("B/a");
   PermissionUtil.defer=true;
   var prior=show(new Bundle(saved(gone,"old.txt")));Bundle pending=new Bundle(prior.fixtureSave());
   prior.destroyed=true;var newest=show(pending);
   Files.delete(gone.toPath());
   PermissionUtil.pending.removeFirst().accept(true);
   expect(dir(prior)==null&&dir(newest)==null&&Path.last==null,"directory read before current grant");
   PermissionUtil.pending.removeFirst().accept(true);
   System.out.println("TRACE TWICE_RECREATE_REMOVED resolvedParent="+mid.equals(dir(newest))+" focus="+active(newest)+" hasResult="+(newest.result!=null));
   expectDirectory(newest,mid,"a");expect(newest.result==null&&!newest.isFinishing(),"restoration implicitly selected a file");
  });
  System.out.println("TV_FILE_NAVIGATION "+pass+"/"+total);
  if(pass!=total)System.exit(1);
 }
 static void checkStableOrder(File d){expect(d.isDirectory(),"fixture didn't retain original folder");}
}
""",
    'MountedVolumesHarness.java': r"""import android.os.Bundle;
import android.os.Build;
import android.os.Environment;
import android.os.storage.*;
import android.view.*;
import com.fongmi.android.tv.databinding.*;
import com.fongmi.android.tv.ui.activity.FileActivity;
import com.fongmi.android.tv.ui.adapter.FileAdapter;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.github.catvod.utils.Path;
import java.io.File;
import java.nio.file.Files;
import java.util.*;
import java.lang.reflect.Field;

class MountedVolumesHarness {
 static final String DIR="file_directory",SELECTION="file_selection",SELECTION_PATH="file_selection_path",VOL="file_volume",VOL_ROOT="file_volume_root";
 static java.nio.file.Path box;
 static int pass,total;
 static int fails;
 interface Trial {void run()throws Exception;}
 static void expect(boolean x,String why) {if(!x)throw new AssertionError(why);}
 static void check(String name,Trial work)throws Exception {
  total++;PermissionUtil.reset();Environment.allowed=true;Environment.denied.clear();Build.VERSION.SDK_INT=30;StorageManager.instance=new StorageManager();Path.last=null;
  box=Files.createTempDirectory(java.nio.file.Path.of(".").toAbsolutePath(),"tv-volume-fixture-");
  Path.ROOT=Files.createDirectory(box.resolve("primary")).toFile();
  try {work.run();pass++;}catch(Throwable e){fails++;System.out.println("FAIL "+name+": "+e.getMessage());}
  finally {try(var walk=Files.walk(box)){for(var p:walk.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(p);}}
 }
 static File dirs(String n)throws Exception{return Files.createDirectories(box.resolve(n)).toFile();}
 static File data(String n,String s)throws Exception{return Files.writeString(box.resolve(n),s).toFile();}
 static StorageVolume volume(File f,String id,String label,String state){return new StorageVolume(f,id,label,false,true,state);}
 static StorageManager manager(){return StorageManager.instance;}
 static StorageVolume usb()throws Exception{var f=dirs("usb");var v=volume(f,"USB-1","External drive",Environment.MEDIA_MOUNTED);manager().volumes.add(v);return v;}
 static FileActivity show(Bundle b){var a=new FileActivity();a.fixtureStart(b);return a;}
 static ActivityFileBinding binding(FileActivity a){return (ActivityFileBinding)a.view;}
 static FileAdapter adapter(FileActivity a){return (FileAdapter)binding(a).recycler.adapter;}
 static File dir(FileActivity a){try{Field f=FileActivity.class.getDeclaredField("dir");f.setAccessible(true);return(File)f.get(a);}catch(Exception e){throw new AssertionError(e);}}
 @SuppressWarnings("unchecked")
 static List<File> rows(FileActivity a){try{Field f=FileAdapter.class.getDeclaredField("mItems");f.setAccessible(true);return new ArrayList<>((List<File>)f.get(adapter(a)));}catch(Exception e){throw new AssertionError(e);}}
 static int index(FileActivity a,File file){int n=rows(a).indexOf(file);if(n<0)throw new AssertionError("row absent");return n;}
 static File focus(FileActivity a){int n=binding(a).recycler.getSelectedPosition();var xs=rows(a);return n>=0&&n<xs.size()?xs.get(n):null;}
 static void highlight(FileActivity a,File f){binding(a).recycler.setSelectedPosition(index(a,f));}
 static FileAdapter.ViewHolder holder(FileActivity a,File f){int n=index(a,f);var ad=adapter(a);var h=ad.onCreateViewHolder(new ViewGroup(),0);h.row=n;ad.onBindViewHolder(h,n);return h;}
 static void click(FileActivity a,File f){var h=holder(a,f);h.view().performClick();}
 static void at(FileActivity a,File folder,File focus){expect(folder.equals(dir(a)),"wrong folder");expect(Objects.equals(focus,focus(a)),"wrong named file");}
 static Bundle saved(File dir,File file,StorageVolume v){var b=new Bundle();b.putString(DIR,dir.getPath());if(file!=null){b.putString(SELECTION,file.getName());b.putString(SELECTION_PATH,file.getPath());}if(v!=null){b.putString(VOL,v.uuid);b.putString(VOL_ROOT,v.root.getPath());}return b;}
 static void gotFile(FileActivity a,File f,String bytes)throws Exception{
  expect(a.isFinishing()&&a.resultCode==FileActivity.RESULT_OK&&a.result!=null,"no explicit file result");
  expect(f.equals(a.result.getData().file()),"wrong file identity");File original=com.fongmi.android.tv.utils.FileChooser.getLocalFile(a.result.getData());
  expect(f.equals(original),"ordinary local resolver did not return the selected original");expect(bytes.equals(Files.readString(original.toPath())),"wrong real file contents");
 }
 public static void main(String[] args)throws Exception{
  check("mounted USB reachable by normal row and explicit file pick",()->{
   var v=usb();var sub=dirs("usb/Movies");var f=data("usb/Movies/Test clip #1.mkv","synthetic movie bytes");var a=show(null);
   expect(rows(a).contains(v.root),"mounted volume absent from picker");click(a,v.root);at(a,v.root,sub);click(a,sub);at(a,sub,f);click(a,f);gotFile(a,f,"synthetic movie bytes");
  });
  check("mounted read-only SD remains a readable source",()->{
   var r=dirs("sd");var v=volume(r,"SD-2","SD card",Environment.MEDIA_MOUNTED_READ_ONLY);manager().volumes.add(v);var f=data("sd/config.json","{\"name\":\"synthetic\"}");var a=show(null);click(a,r);click(a,f);gotFile(a,f,"{\"name\":\"synthetic\"}");
  });
  check("ordinary nested Back stays within volume and then returns exact root row",()->{
   var v=usb();var l=dirs("usb/Dir");data("usb/Dir/data.json","fixture");var a=show(null);click(a,v.root);click(a,l);a.fixtureBack();at(a,v.root,l);a.fixtureBack();at(a,Path.ROOT,v.root);a.fixtureBack();expect(a.isFinishing()&&a.result==null,"root back not cancel");
  });
  check("positive recreation after volume path+UUID and exact file preserved",()->{
   var v=usb();var l=dirs("usb/Dir");var first=data("usb/Dir/A.json","A");var f=data("usb/Dir/Z.json","Z");var a=show(null);click(a,v.root);click(a,l);highlight(a,f);Bundle state=a.fixtureSave();a.fixturePause();data("usb/Dir/B.json","B");var b=show(state);at(b,l,f);click(b,f);gotFile(b,f,"Z");
  });
  check("root row same basename as primary directory restores exact absolute identity",()->{
   var v=usb();var same=dirs("primary/usb");data("primary/usb/one.json","one");var a=show(null);highlight(a,same);var b=show(a.fixtureSave());at(b,Path.ROOT,same);click(b,same);at(b,same,new File(same,"one.json"));
  });
  check("disconnected current removable returns primary on mount event without implicit result",()->{
   var v=usb();var l=dirs("usb/Dir");var f=data("usb/Dir/item","fixture");var primary=data("primary/p","P");var a=show(null);click(a,v.root);click(a,l);v.state=Environment.MEDIA_UNMOUNTED;manager().change(v);at(a,Path.ROOT,primary);expect(a.result==null&&!a.isFinishing(),"unmounted file returned");
  });
  check("removed/changed media before confirming stale row fails closed",()->{
   var v=usb();var f=data("usb/item","old");var a=show(null);click(a,v.root);var h=holder(a,f);manager().volumes.clear();manager().volumes.add(volume(v.root,"NEW-UUID","Replacement",Environment.MEDIA_MOUNTED));h.view().performClick();expect(Path.ROOT.equals(dir(a))&&a.result==null&&!a.isFinishing(),"stale file click matched replacement");
  });
  check("cold restore with same mount path but replaced UUID does not enter new media",()->{
   var v=usb();var f=data("usb/item","old");var b=saved(v.root,f,v);manager().volumes.clear();manager().volumes.add(volume(v.root,"DIFFERENT","Replacement",Environment.MEDIA_MOUNTED));var a=show(b);expect(dir(a).equals(Path.ROOT)&&a.result==null,"automatic restore crossed physical volume");
  });
  check("denied permission does not query any secondary volume or restore it",()->{
   var v=usb();var f=data("usb/item","fixture");PermissionUtil.granted=false;var a=show(saved(v.root,f,v));expect(Path.ROOT.equals(dir(a))&&!rows(a).contains(v.root)&&manager().reads==0&&manager().registers==0,"queried secondary without grant");
  });
  check("per-volume missing OS permission excludes that volume",()->{
   var v=usb();Environment.denied.add(v.root);var a=show(null);expect(!rows(a).contains(v.root),"displayed unavailable volume");expect(dir(a).equals(Path.ROOT),"unexpected root");
  });
  check("API 28 existing primary behavior does not invoke API 30",()->{
   var v=usb();Build.VERSION.SDK_INT=28;var f=data("primary/x.json","x");var a=show(null);expect(manager().reads==0&&manager().registers==0&&!rows(a).contains(v.root),"unsupported API used");click(a,f);gotFile(a,f,"x");
  });
  check("hot add visible while chooser owns window; no late callback after pause",()->{
   var f=data("primary/file","p");var a=show(null);expect(manager().registers==1&&manager().callbacks.size()==1,"missing visible activity watcher");highlight(a,f);var v=usb();manager().change(v);expect(rows(a).contains(v.root)&&focus(a).equals(f),"hot add lost selection");var cb=manager().callbacks.iterator().next();a.fixturePause();expect(manager().unregisters==1&&manager().callbacks.isEmpty(),"watcher retained");v.state=Environment.MEDIA_UNMOUNTED;cb.onStateChanged(v);expect(rows(a).contains(v.root),"old callback touched paused view");a.fixtureResume();expect(!rows(a).contains(v.root)&&focus(a).equals(f)&&manager().callbacks.size()==1,"resume did not refresh");
  });
  check("revocation while away restores primary, no stale result",()->{
   var v=usb();var f=data("usb/file","usb");var a=show(null);click(a,v.root);a.fixturePause();Environment.allowed=false;a.fixtureResume();expect(Path.ROOT.equals(dir(a))&&a.result==null&&!rows(a).contains(v.root),"revoked volume remains selectable");
  });
  check("saved nested folder removed falls back to nearest folder within same volume",()->{
   var v=usb();var l=dirs("usb/Dir/deleted");var parent=l.getParentFile();var f=data("usb/Dir/keep","kept");var b=saved(l,null,v);Files.delete(l.toPath());var a=show(b);at(a,parent,f);
  });
  check("unmounted/not removable/primary aliases/null identity not offered",()->{
   var good=usb();var detached=dirs("detached");var other=dirs("other");var invalid=dirs("no-uuid");manager().volumes.add(volume(detached,"removed","removed",Environment.MEDIA_UNMOUNTED));
   manager().volumes.add(new StorageVolume(other,"fixed","fixed",false,false,Environment.MEDIA_MOUNTED));
   manager().volumes.add(volume(invalid,null,"no identity",Environment.MEDIA_MOUNTED));
   manager().volumes.add(volume(Path.ROOT,"alias","alias",Environment.MEDIA_MOUNTED));
   var a=show(null);expect(rows(a).equals(List.of(good.root)),"unavailable or aliased volume accepted");
  });
  check("known symlink outside selected synthetic shared volume not listed",()->{
   var v=usb();var other=dirs("outside");data("outside/sentinel","unchanged");var link=Files.createSymbolicLink(v.root.toPath().resolve("not-shared"),other.toPath()).toFile();var f=data("usb/normal","normal");var a=show(null);click(a,v.root);
   expect(rows(a).equals(List.of(f))&&!rows(a).contains(link),"outside folder shown as volume child");
   expect("unchanged".equals(Files.readString(other.toPath().resolve("sentinel"))),"fixture content changed");
  });
  check("deferred grant through two recreations remembers removable only after actual callback",()->{
   var v=usb();var l=dirs("usb/Dir");var f=data("usb/Dir/file","fixture");PermissionUtil.defer=true;var a=show(saved(l,f,v));var b=show(a.fixtureSave());a.fixturePause();a.destroyed=true;PermissionUtil.pending.removeFirst().accept(true);expect(dir(a)==null&&dir(b)==null&&manager().reads==0,"old grant scanned before active owner");PermissionUtil.pending.removeFirst().accept(true);at(b,l,f);
  });
  check("old recycled D-pad row may not act after mount list changed",()->{
   var p=data("primary/file","primary");var a=show(null);var h=holder(a,p);var v=usb();manager().change(v);h.view().performClick();expect(a.result==null&&!a.isFinishing(),"old adapter confirmation accepted");
   click(a,p);gotFile(a,p,"primary");
  });
  check("conflicting platform claims for one UUID never choose either volume",()->{
   var one=usb();var other=dirs("second");manager().volumes.add(volume(other,one.uuid,"Second",Environment.MEDIA_MOUNTED));
   var valid=dirs("third");manager().volumes.add(volume(valid,"DISTINCT","Third",Environment.MEDIA_MOUNTED));
   var a=show(null);expect(rows(a).equals(List.of(valid)),"ambiguous volume selectable");
  });
  check("old name-only primary saved state never focuses a new matching removable root",()->{
   var v=usb();var same=dirs("primary/usb");var b=new Bundle();b.putString(DIR,Path.ROOT.getPath());b.putString(SELECTION,"usb");var a=show(b);at(a,Path.ROOT,same);
  });
  check("paused activity cannot consume a queued ordinary confirmation",()->{
   var f=data("primary/item","fixture");var a=show(null);var h=holder(a,f);a.fixturePause();h.view().performClick();expect(a.result==null&&!a.isFinishing(),"paused owner returned file");
  });
  check("folder changed to file before confirmation never returns it as folder",()->{
   var d=dirs("primary/old");var a=show(null);var h=holder(a,d);Files.delete(d.toPath());Files.createFile(d.toPath());h.view().performClick();expect(a.result==null&&!a.isFinishing()&&rows(a).contains(d),"old type click passed");click(a,d);gotFile(a,d,"");
  });
  check("file changed to directory before confirmation never enters it as file",()->{
   var p=data("primary/old","old");var a=show(null);var h=holder(a,p);Files.delete(p.toPath());Files.createDirectory(p.toPath());h.view().performClick();expect(a.result==null&&!a.isFinishing()&&Path.ROOT.equals(dir(a)),"old type click opened wrong row");click(a,p);at(a,p,null);
  });
  check("removed ordinary file never returns RESULT_OK",()->{
   var f=data("primary/file","old");var a=show(null);var h=holder(a,f);Files.delete(f.toPath());h.view().performClick();expect(a.result==null&&!a.isFinishing()&&rows(a).isEmpty(),"removed item returned");
  });
  check("stale ordinary row, invalid binding position and double result are rejected",()->{
   var f=data("primary/file","old");var d=dirs("primary/sub");var a=show(null);var h=holder(a,f);click(a,d);h.view().performClick();expect(a.result==null&&!a.isFinishing(),"old row returned");a.fixtureBack();var p=holder(a,f);p.row=-1;p.view().performClick();expect(a.result==null,"invalid adapter index returned");var current=holder(a,f);current.view().performClick();var result=a.result;current.view().performClick();expect(a.result==result&&a.isFinishing(),"double result or release changed");
  });
  check("normal adapter presents the system volume description separately from file names",()->{
   var v=usb();var same=dirs("primary/usb");var a=show(null);
   var h=holder(a,v.root);Field field=FileAdapter.ViewHolder.class.getDeclaredField("binding");field.setAccessible(true);
   var b=(AdapterFileBinding)field.get(h);expect("External drive · usb".equals(b.name.text),"volume name does not identify the mounted storage");
   var ordinary=holder(a,same);var c=(AdapterFileBinding)field.get(ordinary);
   expect("usb".equals(c.name.text),"ordinary folder label was changed");
  });
  check("A07 resume lists newly added primary file while keeping current focus",()->{
   var old=data("primary/z.json","old");var a=show(null);highlight(a,old);a.fixturePause();var added=data("primary/a.json","new");a.fixtureResume();
   expect(rows(a).equals(List.of(added,old)),"new ordinary file not listed");at(a,Path.ROOT,old);
   click(a,added);gotFile(a,added,"new");
  });
  check("A07 resume re-lists nested directory after rename and keeps surviving focus",()->{
   var sub=dirs("primary/folder");var before=data("primary/folder/a","A");var z=data("primary/folder/z","Z");
   var a=show(null);click(a,sub);highlight(a,z);a.fixturePause();var moved=Files.move(before.toPath(),sub.toPath().resolve("b")).toFile();a.fixtureResume();
   expect(rows(a).equals(List.of(moved,z)),"renamed ordinary file not refreshed");at(a,sub,z);
   click(a,z);gotFile(a,z,"Z");
  });
  check("A07 removed selected file returns to ordinary first remaining item on resume",()->{
   var aFile=data("primary/a","A");var bFile=data("primary/b","B");var a=show(null);highlight(a,bFile);
   a.fixturePause();Files.delete(bFile.toPath());a.fixtureResume();expect(rows(a).equals(List.of(aFile)),"deleted file retained");at(a,Path.ROOT,aFile);expect(a.result==null,"refresh selected a file implicitly");
  });
  check("A07 changed file type at same path rebuilds row before normal confirmation",()->{
   var f=data("primary/item","old");var a=show(null);var old=holder(a,f);var progress=binding(a).progressLayout;int count=progress.updates;
   a.fixturePause();Files.delete(f.toPath());Files.createDirectory(f.toPath());a.fixtureResume();
   expect(progress.updates==count+1,"same-name file-to-folder not republished");expect(rows(a).equals(List.of(f)),"ordinary path changed");
   old.view().performClick();expect(a.result==null&&Path.ROOT.equals(dir(a)),"old confirmation crossed changed row");
   click(a,f);at(a,f,null);
  });
  check("A07 unchanged directory keeps adapter generation and current focus",()->{
   data("primary/a","A");var z=data("primary/z","Z");var a=show(null);highlight(a,z);var old=holder(a,z);
   var progress=binding(a).progressLayout;int updates=progress.updates,choices=binding(a).recycler.choices.size();
   a.fixturePause();a.fixtureResume();at(a,Path.ROOT,z);expect(progress.updates==updates&&binding(a).recycler.choices.size()==choices,"unchanged directory rebound");
   old.view().performClick();gotFile(a,z,"Z");
  });
  check("A07 ordinary volume callback updates a changed folder even with unchanged mount identity",()->{
   var v=usb();var sub=dirs("usb/folder");var z=data("usb/folder/z","Z");var a=show(null);click(a,v.root);click(a,sub);var old=holder(a,z);
   var added=data("usb/folder/a","A");manager().change(v);expect(rows(a).equals(List.of(added,z)),"same mount event did not refresh contents");at(a,sub,z);
   old.view().performClick();expect(a.result==null&&!a.isFinishing(),"old row acted after directory republish");click(a,added);gotFile(a,added,"A");
  });
  check("A07 empty directory gains an ordinary file on return",()->{
   var sub=dirs("primary/folder");var a=show(null);click(a,sub);at(a,sub,null);a.fixturePause();
   var f=data("primary/folder/a","A");a.fixtureResume();at(a,sub,f);
   expect(rows(a).equals(List.of(f))&&binding(a).progressLayout.count==1,"empty directory presentation did not recover");click(a,f);gotFile(a,f,"A");
  });
  System.out.println("TV_A07_MOUNTED_VOLUMES "+pass+"/"+total);if(fails!=0)System.exit(1);
 }
}
""",
}

def extract(source, name):
    found = re.search(r"(?ms)^    (?:public|private) static [^\n]*\b" + name
                      + r"\([^\n]*\) \{.*?^    \}", source)
    if not found:
        raise ValueError("Expected ordinary source method: " + name)
    return found[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--card-only", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    leanback = root / "app/src/leanback/java/com/fongmi/android/tv/ui"
    path = (root / "catvod/src/main/java/com/github/catvod/utils/Path.java").read_text()
    chooser = (root / "app/src/main/java/com/fongmi/android/tv/utils/FileChooser.java").read_text()
    stubs = dict(STUBS)
    probes = dict(PROBES)
    probes["FileMimePickerHarness.java"] = Path(__file__).with_name("FileMimePickerHarness.java.in").read_text()
    stubs["com/github/catvod/utils/Path.java"] = (
        "package com.github.catvod.utils; import java.io.File; import java.util.*; public class Path {"
        "public static File ROOT,last; public static File root(){return ROOT;}"
        + extract(path, "sort") + "\n"
        + extract(path, "list").replace("        File[] files", "        last=dir;\n        File[] files") + "}"
    )
    stubs["com/fongmi/android/tv/utils/FileChooser.java"] = (
        "package com.fongmi.android.tv.utils; import java.io.File; import android.net.Uri;"
        "import android.content.Context; import android.content.ContentResolver;"
        "import android.provider.DocumentsContract; import android.text.TextUtils;"
        "import androidx.annotation.Nullable; import com.fongmi.android.tv.App;"
        "public class FileChooser {" + extract(chooser, "getLocalFile") + "\n"
        + extract(chooser, "getLocalPath") +
        'private static String getDocumentPath(Context c,Uri u){throw new AssertionError("not FILE");}'
        'private static String getDataColumn(Context c,Uri u){throw new AssertionError("not FILE");}}'
    )
    javac = ["javac"] if shutil.which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
    with TemporaryDirectory(prefix="fingmi-local-picker-") as temp:
        work = Path(temp)
        files = [leanback / "activity/FileActivity.java", leanback / "adapter/FileAdapter.java"]
        roots = leanback / "activity/TvStorageRoots.java"
        if roots.is_file():
            files.append(roots)
        mime_filter = leanback / "activity/TvFileTypeFilter.java"
        if mime_filter.is_file():
            files.append(mime_filter)
        for name, source in (stubs | probes).items():
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source)
            files.append(target)
        subprocess.run(javac + ["-encoding", "UTF-8", "-source", "17", "-target", "17",
                                "-Xlint:-options", "-d", str(work), *map(str, files)], check=True, cwd=work)
        codes = [subprocess.run(["java", "-cp", str(work), Path(name).stem], cwd=work).returncode for name in probes if not args.card_only or name == "FileCardOwnerHarness.java"]
    return int(any(codes))


if __name__ == "__main__":
    raise SystemExit(main())
