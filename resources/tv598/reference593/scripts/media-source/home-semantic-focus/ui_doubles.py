"""Ordinary Android saved state and Leanback public holder/selection doubles."""
FILES={}
def add(name,s): FILES[name.replace(".","/")+".java"]=s
add("androidx.annotation.NonNull","package androidx.annotation; public @interface NonNull {}")
add("android.os.Bundle",'''package android.os;import java.util.*;
public class Bundle{
 final Map<String,Object> m=new HashMap<>();
 public void putBundle(String k,Bundle b){m.put(k,b);} public Bundle getBundle(String k){return (Bundle)m.get(k);}
 public void putString(String k,String v){m.put(k,v);}public String getString(String k){return (String)m.get(k);}
 public void putInt(String k,int v){m.put(k,v);}public int getInt(String k,int def){return m.get(k) instanceof Integer n?n:def;}
 public void putLong(String k,long v){m.put(k,v);}public long getLong(String k){return m.get(k) instanceof Long n?n:0;}
 public void putBoolean(String k,boolean v){m.put(k,v);} public boolean getBoolean(String k){return getBoolean(k,false);}
 public boolean getBoolean(String k,boolean def){return m.get(k) instanceof Boolean v?v:def;}
 public boolean containsKey(String k){return m.containsKey(k);}
 public boolean containsStringValue(String x){for(Object v:m.values()){if(v instanceof String s&&s.equals(x))return true;if(v instanceof Bundle b&&b.containsStringValue(x))return true;}return false;}
}''')
add("android.view.View",'''package android.view;
public class View {
 public static View focused;public View parent;public Object item;
 public boolean attached=true,shown=true,enabled=true,focusable=true;public int requests;
 public boolean isAttachedToWindow(){return attached&&(parent==null||parent.isAttachedToWindow());}
 public boolean isShown(){return shown&&(parent==null||parent.isShown());}
 public boolean isEnabled(){return enabled;}public boolean isFocusable(){return focusable;}
 public void postInvalidateOnAnimation(){}public void setFocusable(boolean v){focusable=v;}public void setSelected(boolean s){}
 public boolean hasFocus(){return focused==this;}
 public boolean requestFocus(){requests++;if(!isAttachedToWindow()||!isShown()||!enabled||!focusable)return false;focused=this;return true;}
 public boolean includes(View v){for(;v!=null;v=v.parent)if(v==this)return true;return false;}
}''')
add("android.view.KeyEvent",'''package android.view; public class KeyEvent {
 public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_BACK=4,KEYCODE_DPAD_DOWN=20;
 final int action,code;final boolean canceled;
 public KeyEvent(int a,int c,boolean x){action=a;code=c;canceled=x;}
 public int getAction(){return action;}public int getKeyCode(){return code;}public boolean isCanceled(){return canceled;}
}''')
add("android.view.MotionEvent",'''package android.view;public class MotionEvent{
 public static final int ACTION_DOWN=0;private final int a; public MotionEvent(int a){this.a=a;}public int getActionMasked(){return a;}
}''')
add("androidx.core.view.OneShotPreDrawListener",'''package androidx.core.view;import android.view.View;import java.util.*;
public class OneShotPreDrawListener{
 public static final ArrayDeque<Runnable> pending=new ArrayDeque<>();
 public static OneShotPreDrawListener add(View v,Runnable work){pending.add(work);return new OneShotPreDrawListener();}
 public static void tick(){var old=new ArrayList<>(pending);pending.clear();old.forEach(Runnable::run);}
}''')
add("androidx.recyclerview.widget.RecyclerView",'''package androidx.recyclerview.widget;import android.view.View;
public class RecyclerView{
 public static final int NO_POSITION=-1;
 public static class ViewHolder{
  public final View itemView;protected Object adapter;protected int position;
  public ViewHolder(View v){itemView=v;}
  public Object getBindingAdapter(){return adapter;}public int getBindingAdapterPosition(){return position;}
  public void bind(Object a,int n){adapter=a;position=n;}
 }
}''')
add("androidx.leanback.widget.Presenter",'''package androidx.leanback.widget;import android.view.View;
public class Presenter {public static class ViewHolder{public final View view;public ViewHolder(View v){view=v;}}}''')
add("androidx.leanback.widget.RowPresenter",'''package androidx.leanback.widget;import android.view.View;
public class RowPresenter extends Presenter{
 public static class ViewHolder extends Presenter.ViewHolder{public ViewHolder(View v){super(v);}}
 public static class Container extends Presenter.ViewHolder{final ViewHolder row;public Container(ViewHolder h){super(h.view);row=h;}}
 public final ViewHolder getRowViewHolder(Presenter.ViewHolder h){return h instanceof Container c?c.row:(ViewHolder)h;}
}''')
add("androidx.leanback.widget.ObjectAdapter",'''package androidx.leanback.widget;import java.util.*;
public class ObjectAdapter{
 public final List<Object> data=new ArrayList<>();
 public int size(){return data.size();}public Object get(int i){return data.get(i);}
 public void add(Object item){data.add(item);}public void add(int i,Object item){data.add(i,item);}
 public int indexOf(Object o){return data.indexOf(o);}public void removeItems(int i,int n){data.subList(i,i+n).clear();}
 public void setItems(List<?> items,Object diff){data.clear();data.addAll(items);}
 public void notifyArrayItemRangeChanged(int start,int count){if(start<0||start+count>size())throw new AssertionError();}
}''')
add("androidx.leanback.widget.ArrayObjectAdapter",'''package androidx.leanback.widget;public class ArrayObjectAdapter extends ObjectAdapter{public ArrayObjectAdapter(Object p){} }''')
add("androidx.leanback.widget.ListRow",'''package androidx.leanback.widget;public class ListRow{
 final ObjectAdapter a;public ListRow(ObjectAdapter a){this.a=a;}public ObjectAdapter getAdapter(){return a;}
}''')
add("androidx.leanback.widget.ItemBridgeAdapter",'''package androidx.leanback.widget;import android.view.View;import androidx.recyclerview.widget.RecyclerView;
public class ItemBridgeAdapter{
 final ObjectAdapter data;public ItemBridgeAdapter(ObjectAdapter a){data=a;}
 public static class ViewHolder extends RecyclerView.ViewHolder{
  final Object item;final Presenter presenter;final Presenter.ViewHolder vh;
  public ViewHolder(View v,Object item,Presenter p,Presenter.ViewHolder h){super(v);this.item=item;presenter=p;vh=h;}
  public Object getItem(){return item;}public Presenter getPresenter(){return presenter;}public Presenter.ViewHolder getViewHolder(){return vh;}
 }
}''')
add("androidx.leanback.widget.ListRowPresenter",'''package androidx.leanback.widget;import android.view.View;
public class ListRowPresenter extends RowPresenter{
 public static class ViewHolder extends RowPresenter.ViewHolder{
  final HorizontalGridView grid;public ViewHolder(View v,HorizontalGridView g){super(v);grid=g;}
  public HorizontalGridView getGridView(){return grid;}public ItemBridgeAdapter getBridgeAdapter(){return grid.getAdapter();}
 }
}''')
add("androidx.leanback.widget.BaseGridView",'''package androidx.leanback.widget;
import android.view.View;import androidx.recyclerview.widget.RecyclerView;import java.util.*;
public class BaseGridView extends View{
 ItemBridgeAdapter adapter;public final Map<Integer,ItemBridgeAdapter.ViewHolder> holders=new HashMap<>();
 public int selected=0,scrolls;public boolean all=true,saveFromParent=true;
 public void setAdapter(ItemBridgeAdapter a){adapter=a;holders.clear();}
 public ItemBridgeAdapter getAdapter(){return adapter;}
 public void setSaveFromParentEnabled(boolean yes){saveFromParent=yes;}
 public View findFocus(){return includes(View.focused)?View.focused:null;}
 public RecyclerView.ViewHolder findContainingViewHolder(View child){for(var h:holders.values())if(h.itemView.includes(child))return h;return null;}
 public ItemBridgeAdapter.ViewHolder findViewHolderForAdapterPosition(int i){return holders.get(i);}
 public View getChildAt(int i){var h=holders.get(i);return h==null?null:h.itemView;}
 public int getSelectedPosition(){return selected;}public void setSelectedPosition(int n){selected=n;scrolls++;}
 public void scrollToPosition(int n){setSelectedPosition(n);}
 public void layout(){
  if(adapter==null)return;
  var data=adapter.data;
  holders.entrySet().removeIf(e->e.getKey()>=data.size()||data.get(e.getKey())!=e.getValue().getItem()||(!all&&e.getKey()!=selected));
  for(int i=0;i<data.size();i++){
   if(!all&&i!=selected)continue;
   Object item=data.get(i);
   var h=holders.get(i);
   if(h==null){
    View root=new View();root.parent=this;root.item=item;
    Presenter p;Presenter.ViewHolder v;
    if(item instanceof ListRow row){
     var g=new HorizontalGridView();g.parent=root;g.all=all;g.setAdapter(new ItemBridgeAdapter(row.getAdapter()));root.focusable=false;
     p=new ListRowPresenter();v=new RowPresenter.Container(new ListRowPresenter.ViewHolder(root,g));
    }else{p=new Presenter();v=new Presenter.ViewHolder(root);}
    h=new ItemBridgeAdapter.ViewHolder(root,item,p,v);h.bind(adapter,i);holders.put(i,h);
   }
   var inner=inner(h);if(inner!=null)inner.layout();
  }
 }
 public HorizontalGridView inner(ItemBridgeAdapter.ViewHolder h){
  if(h==null||!(h.getPresenter() instanceof ListRowPresenter p))return null;
  return ((ListRowPresenter.ViewHolder)p.getRowViewHolder(h.getViewHolder())).getGridView();
 }
 @Override public boolean requestFocus(){
  if(!holders.containsKey(selected)) layout();
  var h=holders.get(selected);if(h==null)return false;
  var g=inner(h);return g==null?h.itemView.requestFocus():g.requestFocus();
 }
 public boolean focusItem(Object item){
  for(var h:holders.values()){
   if(h.getItem()==item&&h.itemView.requestFocus())return true;
   var g=inner(h);if(g!=null&&g.focusItem(item))return true;
  }
  return false;
 }
}''')
add("androidx.leanback.widget.HorizontalGridView","package androidx.leanback.widget;public class HorizontalGridView extends BaseGridView{}")
add("com.fongmi.android.tv.bean.Func",'''package com.fongmi.android.tv.bean;
public record Func(int resId) {public static Func create(int i){return new Func(i);}public int getResId(){return resId;}}''')
add("com.fongmi.android.tv.bean.Vod",'''package com.fongmi.android.tv.bean;
public record Vod(String id,String name,String action,boolean folder,String siteKey){
 public Vod(String id){this(id,id,"",false,"");}public String getId(){return id;}public String getName(){return name;}
 public String getAction(){return action;}public boolean isFolder(){return folder;}public String getSiteKey(){return siteKey;}
}''')
add("com.fongmi.android.tv.bean.History",'''package com.fongmi.android.tv.bean;import java.util.*;import java.util.function.BooleanSupplier;
public record History(int cid,String key,long createTime,boolean owns){
 public int getCid(){return cid;}public String getKey(){return key;}public long getCreateTime(){return createTime;}public boolean ownsHistoryStore(){return owns;}
 public static List<History> rows=List.of();public static List<History> get(int cid){return rows;}
 public static StoreAccess captureStoreAccess(){return new StoreAccess();}
 public static class StoreAccess{public boolean current=true;public boolean isCurrent(){return current;}public boolean use(BooleanSupplier work){return current&&work.getAsBoolean();}}
}''')
