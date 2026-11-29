# SPDX-License-Identifier: GPL-3.0-only
# Host-only Android layout API fixture. The real bridge source is compiled, not emulated.
UI_STUBS = {
'android/content/Context.java':'public class Context {}',
'android/graphics/PixelFormat.java':'public class PixelFormat {public static final int TRANSLUCENT=-3;}',
'android/view/Gravity.java':'public class Gravity {public static final int LEFT=3, TOP=48;}',
'android/view/ViewParent.java':'public interface ViewParent {}',
'android/view/View.java':'''public class View {
 public ViewParent parent; public ViewGroup.LayoutParams params; private int l,t,w,h; private final android.content.Context context;
 public View(android.content.Context c){context=c;} public android.content.Context getContext(){return context;}
 public void layout(int l,int t,int r,int b){this.l=l;this.t=t;w=r-l;h=b-t;}
 public int getLeft(){return l;}public int getTop(){return t;}public int getWidth(){return w;}public int getHeight(){return h;}
 public int getPaddingLeft(){return 0;}public int getPaddingTop(){return 0;}public int getPaddingRight(){return 0;}public int getPaddingBottom(){return 0;}
 public float getScaleX(){return 1;}public float getScaleY(){return 1;}public float getTranslationX(){return 0;}public float getTranslationY(){return 0;}public float getRotation(){return 0;}
 public ViewParent getParent(){return parent;}public boolean isAttachedToWindow(){return true;}
 public ViewGroup.LayoutParams getLayoutParams(){return params;}public void setLayoutParams(ViewGroup.LayoutParams p){params=p;}
 public void setClickable(boolean v){}public void setFocusable(boolean v){}
}''',
'android/view/ViewGroup.java':'''public class ViewGroup extends View implements ViewParent {
 private final java.util.ArrayList<View> children=new java.util.ArrayList<>();public ViewGroup(android.content.Context c){super(c);}
 public static class LayoutParams {public static final int MATCH_PARENT=-1;public int width,height;public LayoutParams(int w,int h){width=w;height=h;}}
 public void addView(View v,LayoutParams p){addView(v,children.size(),p);}
 public void addView(View v,int n,LayoutParams p){if(v.parent!=null)throw new AssertionError("already parented");children.add(n,v);v.parent=this;v.params=p;}
 public void removeView(View v){if(children.remove(v))v.parent=null;}
 public int indexOfChild(View v){return children.indexOf(v);}public int getChildCount(){return children.size();}
}''',
'android/view/SurfaceView.java':'''public class SurfaceView extends View {
 public SurfaceView(android.content.Context c){super(c);}public void setZOrderMediaOverlay(boolean v){}
 public static class Holder{public void setFormat(int f){}} public Holder getHolder(){return new Holder();}
}''',
'android/widget/FrameLayout.java':'''public class FrameLayout extends android.view.ViewGroup {
 private final java.util.ArrayList<Runnable> tasks=new java.util.ArrayList<>();public FrameLayout(android.content.Context c){super(c);}
 public static class LayoutParams extends android.view.ViewGroup.LayoutParams {public int leftMargin,topMargin;public LayoutParams(int w,int h){super(w,h);}public LayoutParams(int w,int h,int g){super(w,h);}}
 public boolean post(Runnable r){tasks.add(r);return true;}public boolean removeCallbacks(Runnable r){return tasks.remove(r);}
 public void drain(){while(!tasks.isEmpty())tasks.remove(0).run();}
}''',
'androidx/annotation/Nullable.java':'public @interface Nullable {}',
'androidx/media3/common/util/UnstableApi.java':'public @interface UnstableApi {}',
'androidx/media3/common/Player.java':'public interface Player {}',
'androidx/media3/common/util/Log.java':'public class Log {public static void w(String a,String b,Throwable t){throw new AssertionError(t);}}',
}
