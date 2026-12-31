#!/usr/bin/env python3
"""Execute the exact 598 TV TrackAdapter with inert Android widget doubles.
Checks labels and stale-row admission only, not actual player/Android behavior.
"""
from pathlib import Path
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[2]
def put(root, rel, content):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)

STUBS={
 'androidx/annotation/NonNull.java': 'package androidx.annotation; public @interface NonNull{}',
 'androidx/annotation/StringRes.java': 'package androidx.annotation; public @interface StringRes{}',
 'android/content/res/ColorStateList.java': 'package android.content.res; public class ColorStateList{public static ColorStateList valueOf(int n){return new ColorStateList();}}',
 'android/view/View.java':'''package android.view;
public class View{
 public static final int VISIBLE=0,GONE=8; boolean selected,enabled=true,attached=true,focus;int visibility;
 OnClickListener click;OnFocusChangeListener focusListener;
 public void setSelected(boolean value){selected=value;}public boolean isSelected(){return selected;}
 public void setEnabled(boolean value){enabled=value;}public boolean isEnabled(){return enabled;}
 public boolean isAttachedToWindow(){return attached;}public boolean isShown(){return visibility==VISIBLE;}public void cancelPendingInputEvents(){}public void setPressed(boolean value){}public boolean hasFocus(){return focus;}
 public Object getContext(){return this;}public void setVisibility(int value){visibility=value;}public int getVisibility(){return visibility;}
 public void setOnClickListener(OnClickListener listener){click=listener;}public void setOnFocusChangeListener(OnFocusChangeListener listener){focusListener=listener;}
 public void performClick(){if(click!=null)click.onClick(this);}
 public interface OnClickListener{void onClick(View view);}
 public interface OnFocusChangeListener{void onFocusChange(View view,boolean hasFocus);}
}''',
 'android/view/ViewGroup.java':'package android.view;public class ViewGroup extends View{}',
 'android/view/LayoutInflater.java':'package android.view;public class LayoutInflater{public static LayoutInflater from(Object o){return new LayoutInflater();}}',
 'androidx/recyclerview/widget/RecyclerView.java':'''package androidx.recyclerview.widget;import android.view.*;
public class RecyclerView {
 public abstract static class Adapter<T extends ViewHolder>{
  public abstract int getItemCount();public int getItemViewType(int p){return 0;}public void notifyDataSetChanged(){}
  public void onViewRecycled(T holder){}public abstract T onCreateViewHolder(ViewGroup parent,int type);public abstract void onBindViewHolder(T holder,int p);
 }
 public static class ViewHolder{
  public final View itemView;private Adapter<?> adapter;private int position;
  public ViewHolder(View itemView){this.itemView=itemView;}
  public void bindFixture(Adapter<?> a,int p){adapter=a;position=p;}
  public int getBindingAdapterPosition(){return position;}public int getLayoutPosition(){return position;}
  public Adapter<?> getBindingAdapter(){return adapter;}
 }
}''',
 'com/fongmi/android/tv/R.java':'''package com.fongmi.android.tv;public class R{public static class string{public static final int subtitle_primary_role=21,subtitle_secondary_role=22;}}''',
 'com/google/android/material/R.java':'''package com.google.android.material;public class R{public static class attr{public static final int colorPrimaryContainer=1,colorTertiaryContainer=2,colorOnPrimaryContainer=3,colorOnTertiaryContainer=4;}}''',
 'com/google/android/material/color/MaterialColors.java': 'package com.google.android.material.color;import android.view.View;public class MaterialColors{public static int getColor(View v,int n){return n;}}',
 'com/google/android/material/textview/MaterialTextView.java':'''package com.google.android.material.textview;import android.view.View;import android.content.res.ColorStateList;
public class MaterialTextView extends View{
 private CharSequence text;public void setText(CharSequence s){text=s;}public void setText(int res){text="res:"+res;}public CharSequence getText(){return text;}
 public void setTextColor(int color){}public void setBackgroundTintList(ColorStateList c){}
}''',
 'com/fongmi/android/tv/databinding/AdapterTrackBinding.java':'''package com.fongmi.android.tv.databinding;import android.view.*;import com.google.android.material.textview.MaterialTextView;
public class AdapterTrackBinding{
 public static class TrackRoot extends ViewGroup {public final MaterialTextView text=new MaterialTextView(),role=new MaterialTextView();}
 final TrackRoot root=new TrackRoot();public final MaterialTextView text=root.text,role=root.role;
 public static AdapterTrackBinding inflate(LayoutInflater l,ViewGroup v,boolean a){return new AdapterTrackBinding();}
 public TrackRoot getRoot(){return root;}
}'''
}
if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tv598-track-rows-") as temp:
        root = Path(temp)
        path = "app/src/main/java/com/fongmi/android/tv/ui/adapter/TrackAdapter.java"
        put(root, "com/fongmi/android/tv/ui/adapter/TrackAdapter.java",
            (ROOT / "tv/overrides" / path).read_text())
        for rel, content in STUBS.items():
            put(root, rel, content)
        put(root, "TrackRowNames.java", (ROOT / "scripts/tv598/TrackRowNames.java.in").read_text())
        subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-d", temp,
                        *map(str, root.rglob("*.java"))], check=True, timeout=30)
        subprocess.run(["java", "-XX:-UsePerfData", "-cp", temp, "TrackRowNames"], check=True, timeout=15)
