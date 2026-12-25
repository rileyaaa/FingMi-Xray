#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Ordinary TV Danmaku menu and document picker owner, exact product Java.
Android widgets, fragment lifecycle and player/service are local doubles.
No real files, sites, media, native calls, or external services.
"""
import argparse,re,runpy,subprocess,tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
parser=argparse.ArgumentParser()
parser.add_argument("--root",type=Path,default=ROOT)
parser.add_argument("--baseline",action="store_true")
args=parser.parse_args()
root=args.root.resolve()
common=root/"app/src/main/java/com/fongmi/android/tv"

def block(src,signature):
 anchor="\n    "+signature+" {"
 if src.count(anchor)!=1:raise ValueError(signature)
 start=src.index(anchor)+5
 i=src.index("{",start)+1;depth=1
 while depth:
  depth+=(src[i]=="{")-(src[i]=="}");i+=1
 return src[start:i]

with tempfile.TemporaryDirectory(prefix="tv-danmaku-menu-") as d:
 dst=Path(d);classes=dst/"classes";classes.mkdir()
 jav=dst/"java";jav.mkdir()
 def put(pkg,name,code):
  p=jav/pkg.replace(".","/")/(name+".java");p.parent.mkdir(parents=True,exist_ok=True)
  p.write_text("package "+pkg+";\n"+code)
 def exact(rel):
  return (common/rel).read_text()
 dialog=exact("ui/dialog/DanmakuDialog.java")
 gen=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))
 if "tv_danmaku_menu_owner" in gen:
  if 'app / "ui/dialog/DanmakuDialog.java": tv_danmaku_menu_owner' not in (root/"scripts/media-source/tv-source.py").read_text():
   raise ValueError("TV menu transform not staged")
  dialog=gen["tv_danmaku_menu_owner"](dialog)
 elif not args.baseline:raise ValueError("TV menu transform missing")
 package="com.fongmi.android.tv.ui.dialog"
 put(package,"DanmakuDialog",dialog.split("package "+package+";",1)[1])
 adapter=exact("ui/adapter/DanmakuAdapter.java")
 put("com.fongmi.android.tv.ui.adapter","DanmakuAdapter",adapter.split("package com.fongmi.android.tv.ui.adapter;",1)[1])
 own=exact("ui/dialog/PlaybackDialog.java")
 put(package,"PlaybackDialog","""
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.Observer;
import android.os.Bundle;
import android.view.View;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.utils.Util;
final class PlaybackDialog {
"""+ "\n".join(block(own,n) for n in (
 "static void observe(Fragment fragment, Observer<PlayerManager> observer)",
 "static boolean isCurrentPlayer(Fragment fragment, PlayerManager player)",
 "static boolean ownsSearchPlayback(Fragment fragment, PlayerManager player)",
 "static final class DocumentTarget"))+"\n}")
 put(package,"Harness",(HERE/"Harness.java.in").read_text())
 # Ordinary Android / UI doubles: no OS access, no external files, no device.
 put("android.content","Context","public class Context {}")
 put("android.content","Intent","public class Intent {}")
 put("android.net","Uri","public record Uri(String value) {}")
 put("android.os","Bundle","""import java.util.HashMap;
public class Bundle {
 final HashMap<String,Object> values=new HashMap<>();
 public String getString(String n){return (String)values.get(n);}
 public void putString(String n,String v){values.put(n,v);}
 @SuppressWarnings("unchecked") public <T>T getParcelable(String n){return (T)values.get(n);}
 public void putParcelable(String n,Object v){values.put(n,v);}
}""")
 put("android.text","TextUtils","public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}")
 put("androidx.annotation","Nullable","public @interface Nullable {}")
 put("androidx.annotation","NonNull","public @interface NonNull {}")
 put("androidx.lifecycle","Observer","public interface Observer<T>{void onChanged(T value);}")
 put("androidx.lifecycle","LiveData","""import java.util.*;
public class LiveData<T> {
 private T value; private Observer<T> observer;
 public T getValue(){return value;}
 public void observe(Object owner,Observer<T> o){observer=o;o.onChanged(value);}
 public void setValue(T v){value=v;if(observer!=null)observer.onChanged(v);}
}""")
 put("android.view","View","""import android.content.Context;
public class View {
 public static final int VISIBLE=0,INVISIBLE=4,GONE=8;
 private final Context ctx=new Context();
 public int visibility=VISIBLE, canceled; public boolean enabled=true,attached=true,pressed;
 public OnClickListener click;
 public interface OnClickListener{void onClick(View v);}
 public Context getContext(){return ctx;}
 public void setVisibility(int v){visibility=v;}
 public boolean isShown(){return visibility==VISIBLE;}
 public boolean isAttachedToWindow(){return attached;}
 public boolean isEnabled(){return enabled;}
 public void setEnabled(boolean v){enabled=v;}
 public void cancelPendingInputEvents(){canceled++;}
 public void setPressed(boolean v){pressed=v;}
 public void setOnClickListener(OnClickListener c){click=c;}
 // Deliberately deliver a previously queued callback, including a stale control.
 public void fire(){if(click!=null)click.onClick(this);}
}""")
 put("android.view","ViewGroup","public class ViewGroup extends View {}")
 put("android.view","LayoutInflater","public class LayoutInflater {public static LayoutInflater from(android.content.Context c){return new LayoutInflater();}}")
 put("android.widget","TextView","public class TextView extends android.view.View {public void setText(String s){} public void setSelected(boolean b){}}")
 put("androidx.viewbinding","ViewBinding","public interface ViewBinding {android.view.View getRoot();}")
 put("androidx.recyclerview.widget","RecyclerView","""import android.view.*;
public class RecyclerView extends View {
 public Adapter<?> adapter;
 public void setItemAnimator(Object o){} public void setHasFixedSize(boolean b){}
 public void addItemDecoration(Object o){} public void scrollToPosition(int p){}
 public void setAdapter(Adapter<?> a){adapter=a;} public Adapter<?> getAdapter(){return adapter;}
 public abstract static class Adapter<T extends ViewHolder>{
    public abstract T onCreateViewHolder(ViewGroup p,int t);
    public abstract void onBindViewHolder(T h,int p);
    public abstract int getItemCount();
    public void notifyItemRangeRemoved(int start,int count){}
    public void notifyItemRangeInserted(int start,int count){}
 }
 public static class ViewHolder {
    public final View itemView; private int pos;
    public ViewHolder(View v){this.itemView=v;}
    public int getBindingAdapterPosition(){return pos;}
    public void testPosition(int i){pos=i;}
 }
}""")
 put("androidx.activity.result.contract","ActivityResultContracts","public class ActivityResultContracts {public static class StartActivityForResult{}}")
 put("androidx.activity.result","ActivityResult","public record ActivityResult(android.net.Uri uri){}")
 put("androidx.activity.result","ActivityResultLauncher","""import java.util.function.Consumer;
public class ActivityResultLauncher<T>{
 private final Consumer<ActivityResult> callback;
 public ActivityResultLauncher(Consumer<ActivityResult> c){callback=c;}
 public void deliver(ActivityResult r){callback.accept(r);}
}""")
 put("androidx.fragment.app","FragmentManager","""import java.util.List;
public class FragmentManager {
 public boolean isStateSaved(){return false;}
 public List<Fragment> getFragments(){return List.of();}
}""")
 put("androidx.fragment.app","FragmentActivity","public class FragmentActivity extends android.content.Context {public FragmentManager getSupportFragmentManager(){return new FragmentManager();}}")
 put("androidx.fragment.app","Fragment","""import android.os.Bundle;
import android.view.View;
import android.content.Intent;
import androidx.activity.result.*;
import androidx.activity.result.contract.ActivityResultContracts;
import java.util.function.Consumer;
public class Fragment {
 protected FragmentActivity activity; protected View view; protected boolean added;
 private ActivityResultLauncher<Intent> document;
 public boolean isAdded(){return added;}
 public FragmentActivity getActivity(){return activity;}
 public FragmentActivity requireActivity(){if(!added)throw new IllegalStateException("detached");return activity;}
 public View getView(){return view;}
 public View requireView(){if(view==null)throw new IllegalStateException("no view");return view;}
 public Object getViewLifecycleOwner(){return this;}
 public void onCreate(Bundle b){} public void onSaveInstanceState(Bundle b){}
 public void onDestroyView(){view=null;}
 public ActivityResultLauncher<Intent> registerForActivityResult(ActivityResultContracts.StartActivityForResult c,Consumer<ActivityResult> cb){
  document=new ActivityResultLauncher<>(cb);return document;
 }
 public void deliverDocument(android.net.Uri uri){document.deliver(new ActivityResult(uri));}
}""")
 put("androidx.media3.common","Player","public interface Player {}")
 put("com.fongmi.android.tv.bean","Danmaku","""public class Danmaku{
 public final String name; public boolean selected;
 public Danmaku(String n){name=n;}
 public String getName(){return name;}public boolean isSelected(){return selected;}
}""")
 put("com.fongmi.android.tv.player","PlayerManager","""import androidx.media3.common.Player;
import com.fongmi.android.tv.bean.Danmaku;
import android.net.Uri;
import java.util.*;
public class PlayerManager {
 public Player engine=new Player(){};
 public String document="one-document",playback="one-playback";
 public long attempt=1;
 public boolean empty;
 public int toggles,pauses,picks;
 public Danmaku selected;
 public final List<Danmaku> items=new ArrayList<>();
 public PlayerManager(){items.add(new Danmaku("synthetic-A"));items.add(new Danmaku("synthetic-B"));}
 public Player getPlayer(){return engine;}public String getDocumentId(){return document;}
 public String getPlaybackId(){return playback;}public long getPlaybackAttempt(){return attempt;}
 public boolean isEmpty(){return empty;} public Object getMetadata(){return new Object();}
 public List<Danmaku> getDanmakus(){return Collections.unmodifiableList(items);}
 public void toggleDanmaku(Danmaku item){toggles++;selected=item;}
 public void pause(){pauses++;}
 public void setPickedDanmaku(String name,Uri uri){picks++;}
}""")
 put("com.fongmi.android.tv.ui.activity","PlaybackActivity","""import androidx.lifecycle.LiveData;
import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.player.PlayerManager;
public class PlaybackActivity extends FragmentActivity{
 public final LiveData<PlayerManager> state=new LiveData<>();
 public boolean nativeOwner=true;
 public int search,content,settings;
 public LiveData<PlayerManager> getPlaybackPlayerState(){return state;}
 public boolean ownsNativeTrackSelection(PlayerManager p){return nativeOwner&&state.getValue()==p;}
}""")
 put("com.fongmi.android.tv.utils","Util","public class Util {public static boolean isLeanback(){return true;}}")
 put("com.fongmi.android.tv.utils","FileUtil","public class FileUtil {public static String getDisplayName(android.net.Uri u){return \"fixture.xml\";}}")
 put("com.fongmi.android.tv.utils","FileChooser","""import android.net.Uri;
import android.content.Intent;
import androidx.activity.result.*;
import java.util.function.Consumer;
public class FileChooser{
 public static int opens;
 public static FileChooser from(ActivityResultLauncher<Intent> l){return new FileChooser();}
 public void show(String[] mime){opens++;}
 public static void getUri(ActivityResult r,Consumer<Uri> answer){if(r.uri()!=null)answer.accept(r.uri());}
}""")
 put("com.fongmi.android.tv.setting","DanmakuSetting","public class DanmakuSetting {public static String api=\"synthetic\";public static String getEffectiveApiUrl(){return api;}}")
 put("com.fongmi.android.tv.ui.custom","SpaceItemDecoration","public record SpaceItemDecoration(int span,int space){}")
 put("com.fongmi.android.tv.databinding","DialogDanmakuBinding","""import android.view.*;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;
public class DialogDanmakuBinding implements ViewBinding{
 public final View root=new View(),search=new View(),choose=new View(),setting=new View(),content=new View();
 public final RecyclerView recycler=new RecyclerView();
 public View getRoot(){return root;}
 public static DialogDanmakuBinding inflate(LayoutInflater i,ViewGroup g,boolean attach){return new DialogDanmakuBinding();}
}""")
 put("com.fongmi.android.tv.databinding","AdapterDanmakuBinding","""import android.view.*;
import android.widget.TextView;
public class AdapterDanmakuBinding {
 public final View root=new View();public final TextView text=new TextView();
 public View getRoot(){return root;}
 public static AdapterDanmakuBinding inflate(LayoutInflater i,ViewGroup g,boolean a){return new AdapterDanmakuBinding();}
}""")
 put(package,"BaseBottomSheetDialog","""import android.view.*;
import androidx.fragment.app.*;
import androidx.viewbinding.ViewBinding;
abstract class BaseBottomSheetDialog extends Fragment{
 public boolean dismissed;
 protected abstract ViewBinding getBinding(LayoutInflater i,ViewGroup g);
 protected abstract void initView();protected abstract void initEvent();
 public void show(FragmentManager m,String t){}
 public void dismiss(){dismissed=true;}
 public void dismissNow(){dismissed=true;}
 public ViewBinding open(FragmentActivity a){activity=a;added=true;ViewBinding b=getBinding(new LayoutInflater(),new ViewGroup());view=b.getRoot();initView();initEvent();return b;}
 public ViewBinding recreate(){onDestroyView();return open(activity);}
}""")
 for name,field in (("DanmakuSearchDialog","search"),("DanmakuSettingDialog","settings")):
  put(package,name,"""import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
class """+name+"""{public static """+name+""" create(){return new """+name+"""();}public void show(FragmentActivity a){((PlaybackActivity)a)."""+field+"""++;}}""")
 put(package,"PlaybackContentDialog","""import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
class PlaybackContentDialog {
 public static final int DANMAKU=1;
 public static PlaybackContentDialog create(){return new PlaybackContentDialog();}
 public PlaybackContentDialog type(int t){if(t!=DANMAKU)throw new AssertionError();return this;}
 public void show(FragmentActivity a){((PlaybackActivity)a).content++;}
}""")
 subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(classes),*map(str,jav.rglob("*.java"))],check=True,timeout=40)
 assert int.from_bytes((classes/"com/fongmi/android/tv/ui/dialog/Harness.class").read_bytes()[6:8],"big")==61
 subprocess.run(["java","-cp",str(classes),package+".Harness","baseline" if args.baseline else "candidate"],check=True,timeout=10)
