"""Ordinary Leanback header visibility, exact app methods + public selection callbacks.
No Android, player, network, data source, provider, or prior device scope runs.
"""
import argparse, hashlib, re, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
p.add_argument("--baseline",action="store_true")
a=p.parse_args()
root=a.root
prefix="app/src/leanback/java/com/fongmi/android/tv/"
paths={
"grid":prefix+"ui/custom/CustomVerticalGridView.java",
"fragment":prefix+"ui/fragment/TypeFragment.java",
"keys":"app/src/main/java/com/fongmi/android/tv/utils/KeyUtil.java",
"activity_layout":"app/src/leanback/res/layout/activity_vod.xml",
"fragment_layout":"app/src/leanback/res/layout/fragment_type.xml"}
blobs={"grid":"d0121b143255b3b87ea10622b55808ed09e172fd","fragment":"7534dc1b21d1566869322f498f6064a953d43026","keys":"19674aa57e6acc58d93f6486b7a4c69661b2a08b","activity_layout":"83999ef5984f426a5ae0d0e252912c8b8659509a","fragment_layout":"a7e7a7fe4732fc7402688efef0984e9c01084475"}
raw={}
for label,path in paths.items():
    data=(root/path).read_bytes()
    if a.baseline or label not in ("grid","fragment"):
        assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==blobs[label],label
    raw[label]=data.decode()
assert '@+id/recycler' in raw["activity_layout"] and "HorizontalGridView" in raw["activity_layout"]
assert '@+id/recycler' in raw["fragment_layout"] and "CustomVerticalGridView" in raw["fragment_layout"]
def method(s,n):
    m=re.search(r"(?m)^    (?:public|private|protected) [^\n{};]+? "+n+r"\([^\n{};]*\) \{",s)
    assert m,n
    depth=1;i=m.end()
    while depth:
        depth+=(s[i]=="{")-(s[i]=="}");i+=1
    return s[m.start():i]
setup=method(raw["fragment"],"setRecyclerView")
header=next(l.strip() for l in setup.splitlines() if ".setHeader(" in l)
assert header=="mBinding.recycler.setHeader(getActivity(), R.id.recycler);"
grid=raw["grid"]
registration=next((l.strip() for l in setup.splitlines() if ".setCategoryHeaderOwner(" in l),"")
if not a.baseline:assert registration=="mBinding.recycler.setCategoryHeaderOwner(this::ownsCategoryItem);"
files={}
def j(name,body):files[name.replace(".","/")+".java"]=body
j("android.content.Context","package android.content; public class Context {}")
j("android.util.AttributeSet","package android.util; public interface AttributeSet{}")
keynames=sorted(set(re.findall(r"KEYCODE_[A-Z0-9_]+",raw["keys"])))
j("android.view.KeyEvent",'''package android.view;
public record KeyEvent(int action,int keyCode){
  public static final int ACTION_DOWN=0,ACTION_UP=1;
  public int getAction(){return action;}
  public int getKeyCode(){return keyCode;}
  public boolean isCanceled(){return false;}
'''+ "\n".join(f"public static final int {k}={i+20};" for i,k in enumerate(keynames))+"}")
j("android.view.View",'''package android.view;
public class View{
 public static final int VISIBLE=0,INVISIBLE=4,GONE=8;
 public int id,visibility=VISIBLE,visWrites,focusRequests;
 public boolean focused,attached=true,shown=true;
 public View(){}
 public View(int id){this.id=id;}
 public int getVisibility(){return visibility;}
 public int getId(){return id;}
 public void setVisibility(int v){visWrites++;visibility=v;}
 public boolean hasFocus(){return focused;}
 public boolean isShown(){return visibility==VISIBLE&&shown;}
 public boolean isAttachedToWindow(){return attached;}
 public boolean requestFocus(){focusRequests++;focused=true;return isShown();}
}''')
j("androidx.annotation.NonNull","package androidx.annotation;public @interface NonNull{}")
j("androidx.annotation.Nullable","package androidx.annotation;public @interface Nullable{}")
j("androidx.fragment.app.FragmentActivity",'''package androidx.fragment.app;
import android.view.View;
import java.util.Map;
import java.util.HashMap;
public class FragmentActivity{
 public final Map<Integer,View> views=new HashMap<>();
 public View findViewById(int id){return views.get(id);}
}''')
j("androidx.recyclerview.widget.RecyclerView",'''package androidx.recyclerview.widget;
import android.view.View;
public class RecyclerView extends View{
 public static final int NO_POSITION=-1;
 public static final class ViewHolder{public final View itemView=new View();}
 public record Adapter(int count){public int getItemCount(){return count;}}
}''')
j("androidx.leanback.widget.OnChildViewHolderSelectedListener",'''package androidx.leanback.widget;
import androidx.recyclerview.widget.RecyclerView;
public abstract class OnChildViewHolderSelectedListener{
 public abstract void onChildViewHolderSelected(RecyclerView parent,RecyclerView.ViewHolder child,int position,int subposition);
}''')
j("androidx.leanback.widget.VerticalGridView",'''package androidx.leanback.widget;
import android.content.Context;
import android.util.AttributeSet;
import android.view.KeyEvent;
import androidx.recyclerview.widget.RecyclerView;
public class VerticalGridView extends RecyclerView{
 public int position=0,dispatched;
 public Adapter adapter=new Adapter(8);
 public boolean defer;
 public Integer queued;
 public OnChildViewHolderSelectedListener listener;
 public VerticalGridView(Context c,AttributeSet a,int s){initAttributes(c,a);}
 protected void initAttributes(Context c,AttributeSet a){}
 public void setOnChildViewHolderSelectedListener(OnChildViewHolderSelectedListener l){listener=l;}
 public Adapter getAdapter(){return adapter;}
 public int getSelectedPosition(){return position;}
 // The public Leanback callback can be made before pending layout; this
 // test supplies explicit ordinary selection/layout events, never a device.
 public void layoutSelection(int to){position=to;listener.onChildViewHolderSelected(this,new ViewHolder(),to,0);}
 public void callback(RecyclerView parent,ViewHolder holder,int to){listener.onChildViewHolderSelected(parent,holder,to,0);}
 public void scrollToPosition(int to){if(defer)queued=to;else layoutSelection(to);}
 public void completeLayout(){if(queued!=null){int p=queued;queued=null;layoutSelection(p);}}
 public boolean dispatchKeyEvent(KeyEvent e){
  dispatched++;
  if(e.getAction()!=KeyEvent.ACTION_DOWN)return false;
  int next=e.getKeyCode()==KeyEvent.KEYCODE_DPAD_DOWN?position+1:e.getKeyCode()==KeyEvent.KEYCODE_DPAD_UP?position-1:position;
  if(focused&&next>=0&&next<adapter.getItemCount()&&next!=position){
   if(defer)queued=next;else layoutSelection(next);return true;
  }
  return false;
 }
}''')
j("com.fongmi.android.tv.R","package com.fongmi.android.tv;public class R {public static class id{public static final int recycler=7;}}")
j("com.fongmi.android.tv.utils.KeyUtil",raw["keys"])
j("com.fongmi.android.tv.ui.custom.CustomVerticalGridView",grid)
j("com.fongmi.android.tv.ui.fragment.TypeFragment",'''package com.fongmi.android.tv.ui.fragment;
import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.ui.custom.CustomVerticalGridView;
class BaseFragment {
 public void onHiddenChanged(boolean hidden){}
 public void setUserVisibleHint(boolean v){}
}
public class TypeFragment extends BaseFragment{
 public static class Binding {public final CustomVerticalGridView recycler;Binding(CustomVerticalGridView r){recycler=r;}}
 public static class FolderFragment{
  boolean isFilterVisible(){return false;}
  public boolean current;
  boolean ownsCategoryItem(TypeFragment owner){return current;}
 }
 final FragmentActivity activity;
 final Binding mBinding;
 public final FolderFragment parent=new FolderFragment();
 public boolean headerVisible=true;
 public TypeFragment(FragmentActivity a,CustomVerticalGridView grid){activity=a;mBinding=new Binding(grid);'''+header+registration+'''mBinding.recycler.setMoveTop(false);}
 FragmentActivity getActivity(){return activity;}
 Object getView(){return mBinding;}
 FolderFragment getParent(){return parent;}
 void toggleFilter(boolean b){}
'''+method(raw["fragment"],"hasCategoryView")+"\n"+method(raw["fragment"],"ownsCategoryItem")+"\n"+method(raw["fragment"],"onHiddenChanged")+"\n"+method(raw["fragment"],"setUserVisibleHint")+"\n}")
j("HeaderInteraction",'''import android.content.Context;
import android.view.View;
import android.view.KeyEvent;
import androidx.fragment.app.FragmentActivity;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.ui.custom.CustomVerticalGridView;
import com.fongmi.android.tv.ui.fragment.TypeFragment;
import java.util.function.BooleanSupplier;
public class HeaderInteraction{
 static int pass,total;
 static final int UP=KeyEvent.KEYCODE_DPAD_UP,DOWN=KeyEvent.KEYCODE_DPAD_DOWN;
 static class Rig{
  final FragmentActivity activity=new FragmentActivity();
  final View header=new View(R.id.recycler);
  final CustomVerticalGridView a=new CustomVerticalGridView(new Context()),b=new CustomVerticalGridView(new Context());
  final TypeFragment fa,fb;
  Rig(){activity.views.put(R.id.recycler,header);fa=new TypeFragment(activity,a);fb=new TypeFragment(activity,b);activate(a);}
  void activate(CustomVerticalGridView g){a.focused=g==a;b.focused=g==b;fa.parent.current=g==a;fb.parent.current=g==b;header.focused=false;}
  void key(CustomVerticalGridView g,int k){g.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,k));g.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP,k));}
  boolean visible(){return header.getVisibility()==View.VISIBLE;}
  boolean hidden(){return header.getVisibility()==View.GONE;}
 }
 static void check(String name,BooleanSupplier body){
  total++;boolean ok=body.getAsBoolean();if(ok)pass++;
  System.out.println((ok?"PASS ":"FAIL ")+name);
 }
 public static void main(String[] args){
  check("normal_down_hides_up_restores",()->{var r=new Rig();r.key(r.a,DOWN);boolean hidden=r.hidden();r.key(r.a,UP);return hidden&&r.visible();});
  check("normal_deferred_current_selection",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);if(!r.visible()||r.a.queued!=1)return false;r.a.completeLayout();return r.hidden();});
  check("passive_layout_without_direction_does_not_toggle",()->{var r=new Rig();r.a.layoutSelection(1);return r.visible();});
  check("ordinary_back_explicit_header_restore",()->{var r=new Rig();r.key(r.a,DOWN);if(!r.hidden())return false;return r.a.moveToTopForBack()&&r.visible()&&r.a.getSelectedPosition()==0;});
  check("retained_previous_grid_must_not_show_current_header",()->{
   var r=new Rig();r.key(r.a,DOWN);r.key(r.a,UP);if(!r.visible())return false;
   // Ordinary ViewPager visibility change; on the retained old grid the
   // real setUserVisibleHint calls moveToTop. The shared header is reused.
   r.fa.setUserVisibleHint(false);r.activate(r.b);r.fb.setUserVisibleHint(true);
   r.key(r.b,DOWN);if(!r.hidden())return false;
   int writes=r.header.visWrites;
   r.a.layoutSelection(0); // Selection callback on still-attached old page.
   return r.hidden()&&r.header.visWrites==writes;
  });
  check("hidden_old_folder_grid_must_not_show_current_header",()->{
   var r=new Rig();r.key(r.a,DOWN);r.key(r.a,UP);
   r.fa.onHiddenChanged(true);r.a.shown=false;r.activate(r.b);
   r.key(r.b,DOWN);if(!r.hidden())return false;
   int writes=r.header.visWrites;r.a.layoutSelection(0);
   return r.hidden()&&r.header.visWrites==writes;
  });
  check("unfocused_old_direction_cannot_hide_new_header",()->{
   var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);if(r.a.queued!=1)return false;
   r.activate(r.b);r.fa.setUserVisibleHint(false);r.fb.setUserVisibleHint(true);
   int writes=r.header.visWrites;r.a.completeLayout();
   return r.visible()&&r.header.visWrites==writes;
  });
  check("retained_old_grid_with_stale_focus_cannot_hide_header",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.activate(r.b);r.a.focused=true;int writes=r.header.visWrites;r.a.completeLayout();return r.visible()&&r.header.visWrites==writes;});
  check("same_owner_detached_callback_cannot_hide_header",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.a.attached=false;int writes=r.header.visWrites;r.a.completeLayout();return r.visible()&&r.header.visWrites==writes;});
  check("ordinary_key_selection_consumed_not_reused_by_passive_layout",()->{var r=new Rig();r.key(r.a,DOWN);r.a.showHeader();int writes=r.header.visWrites;r.a.layoutSelection(1);return r.visible()&&r.header.visWrites==writes;});
  check("normal_folder_hide_then_restore_consumes_old_direction",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.fa.onHiddenChanged(true);r.fa.onHiddenChanged(false);int writes=r.header.visWrites;r.a.completeLayout();return r.visible()&&r.header.visWrites==writes;});
  check("normal_viewpager_reset_at_start_consumes_pending_direction",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.fa.setUserVisibleHint(false);r.fa.setUserVisibleHint(true);int writes=r.header.visWrites;r.a.completeLayout();return r.visible()&&r.header.visWrites==writes;});
  check("passive_callback_wrong_recycler_is_not_direction_commit",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.a.position=1;int writes=r.header.visWrites;r.a.callback(r.b,new androidx.recyclerview.widget.RecyclerView.ViewHolder(),1);return r.visible()&&r.header.visWrites==writes;});
  check("passive_callback_no_child_is_not_direction_commit",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);r.a.position=1;int writes=r.header.visWrites;r.a.callback(r.a,null,1);return r.visible()&&r.header.visWrites==writes;});
  check("passive_callback_not_current_position_is_not_direction_commit",()->{var r=new Rig();r.a.defer=true;r.key(r.a,DOWN);int writes=r.header.visWrites;r.a.callback(r.a,new androidx.recyclerview.widget.RecyclerView.ViewHolder(),1);return r.visible()&&r.header.visWrites==writes;});
  check("legacy_noncategory_grid_behavior_preserved",()->{var r=new Rig();var legacy=new CustomVerticalGridView(new Context());legacy.setHeader(r.activity,R.id.recycler);legacy.focused=true;legacy.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,DOWN));if(!r.hidden())return false;legacy.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,UP));return r.visible();});
  check("normal_active_grid_after_switch_still_owns_dpad",()->{
   var r=new Rig();r.activate(r.b);r.key(r.b,DOWN);boolean hidden=r.hidden();
   r.key(r.b,UP);return hidden&&r.visible();
  });
  System.out.println("TV_HEADER_SELECTION_LOCAL "+pass+"/"+total);
  if(pass!=total)System.exit(2);
 }
}''')
with tempfile.TemporaryDirectory(prefix="tv-header-selection-") as tmp:
    tmp=Path(tmp)
    for name,body in files.items():
        f=tmp/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(tmp),*map(str,tmp.rglob("*.java"))],check=True,timeout=30)
    raise SystemExit(subprocess.run(["java","-cp",str(tmp),"HeaderInteraction"],timeout=10).returncode)
