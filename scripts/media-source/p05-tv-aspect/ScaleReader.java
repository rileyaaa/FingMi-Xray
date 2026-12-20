package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/** Normal, bounded P05 TV QA adapter. Requires a separately verified stock video activity. */
final class ScaleReader {
  private static final String PACKAGE="com.fongmi.android.tv";
  private static final String PREFIX=PACKAGE+":id/";
  private static final Set<String> LABELS=Set.of("Original","Fill","Zoom");
  private static final int LIMIT=1200;
  record Scope(int window,AccessibilityNodeInfo root,AccessibilityNodeInfo video,
               AccessibilityNodeInfo area,Rect viewport,Rect crop) {}
  record Strip(Scope scope,ScaleDpad.Row row,String label) {}
  record Hidden(Scope scope,AccessibilityNodeInfo focused) {}
  record Optical(ScalePixels.Verdict verdict,long begin,long finish) {}

  static Rect bounds(AccessibilityNodeInfo n) {
    var b=new Rect();n.getBoundsInScreen(b);return b;
  }
  private static boolean owner(AccessibilityNodeInfo n,int window) {
    return n!=null&&n.getWindowId()==window&&n.isVisibleToUser()
        &&PACKAGE.contentEquals(n.getPackageName()==null?"":n.getPackageName());
  }

  private static boolean within(AccessibilityNodeInfo leaf,AccessibilityNodeInfo parent,int window) {
    for(int i=0;i<12&&owner(leaf,window);i++,leaf=leaf.getParent())
      if(leaf.equals(parent))return true;
    return false;
  }

  private static List<AccessibilityNodeInfo> ids(AccessibilityNodeInfo parent,String leaf,int window) {
    var active=new ArrayList<AccessibilityNodeInfo>();
    if(parent==null)return active;
    for(var n:parent.findAccessibilityNodeInfosByViewId(PREFIX+leaf))
      if(owner(n,window)&&within(n,parent,window))active.add(n);
    return active;
  }

  private static AccessibilityNodeInfo one(AccessibilityNodeInfo node,String label,int w) {
    var v=ids(node,label,w);return v.size()==1?v.get(0):null;
  }

  private static boolean fills(Rect b,Rect p) {
    return !p.isEmpty()&&b.contains(p)&&100*p.width()>=96*b.width()&&100*p.height()>=96*b.height();
  }

  static Scope scope(UiAutomation ui) {
    var root=ui.getRootInActiveWindow();
    if(root==null||root.getWindowId()<0||!owner(root,root.getWindowId()))return null;
    int window=root.getWindowId();
    var windows=ui.getWindows();
    if(windows==null||windows.isEmpty()||windows.size()>20)return null;
    AccessibilityWindowInfo focus=null;
    for(var w:windows){
      if(w.getId()==window){
        if(focus!=null||!w.isActive()||!w.isFocused()
           ||w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return null;
        focus=w;
      }else if(w.isActive()||w.isFocused())return null;
    }
    if(focus==null||!root.equals(focus.getRoot()))return null;
    var vp=new Rect();focus.getBoundsInScreen(vp);
    if(vp.left<0||vp.top<0||vp.width()<640||vp.height()<360||vp.width()>4096||vp.height()>4096)return null;
    for(var w:windows)if(w.getId()!=window&&w.getLayer()>=focus.getLayer()){
      var r=new Rect();w.getBoundsInScreen(r);
      if(r.isEmpty()||Rect.intersects(vp,r))return null; // never inspect a competing window's content
    }
    var area=one(root,"progressLayout",window);
    if(area==null||!fills(vp,bounds(area)))return null;
    var outer=new ArrayList<AccessibilityNodeInfo>();
    for(var n:ids(area,"video",window))
      if(fills(vp,bounds(n))&&n.isEnabled())outer.add(n);
    if(outer.size()!=1)return null;
    var video=outer.get(0);
    if(!root.equals(ui.getRootInActiveWindow()))return null;
    for(var name:List.of("episode","recycler","error"))
      if(!ids(root,name,window).isEmpty())return null;
    return new Scope(window,root,video,area,vp,bounds(video));
  }

  static Strip read(UiAutomation ui) {
    var s=scope(ui);
    if(s==null)return null;
    var row=one(one(s.root(),"control",s.window()),"action",s.window());
    if(row==null||!within(row,s.video(),s.window()))return null;
    var rect=bounds(row);
    if(rect.isEmpty()||!s.crop().contains(rect))return null;
    var focus=s.root().findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
    if(!within(focus,row,s.window())||!focus.isFocused())return null;
    var leaves=new ArrayList<ScaleDpad.Leaf>();
    String label="";
    int scanned=0;
    var stack=new ArrayList<AccessibilityNodeInfo>();stack.add(row);
    while(!stack.isEmpty()){
      if(++scanned>LIMIT)return null;
      var n=stack.remove(stack.size()-1);
      if(n==null||!n.isVisibleToUser())continue;
      if(!owner(n,s.window()))return null;
      if(!n.equals(row)&&(n.isFocusable()||n.isClickable()||n.isFocused())){
        String id=n.getViewIdResourceName();
        if(id==null||!id.startsWith(PREFIX))return null;
        String name=id.substring(PREFIX.length());
        var b=bounds(n);
        if(!ScaleDpad.ORDER.contains(name)||!rect.contains(b)||b.isEmpty())return null;
        if(name.equals("scale")){
          if(!label.isEmpty()||n.getText()==null)return null;
          label=n.getText().toString();
          if(!LABELS.contains(label))return null;
        }
        leaves.add(new ScaleDpad.Leaf(name,b.left,b.right,n.equals(focus)&&n.isFocused(),n.isEnabled(),
                                     n.isFocusable()&&n.isClickable()));
        // Contents of one known actionable chip cannot contain other actionable nodes.
      }
      for(int i=0;i<n.getChildCount();i++)stack.add(n.getChild(i));
    }
    leaves.sort(java.util.Comparator.comparingInt(ScaleDpad.Leaf::lo));
    var projected=new ScaleDpad.Row(s.root(),s.window(),row,rect.left,rect.right,leaves);
    return ScaleDpad.plan(projected)==null?null:new Strip(s,projected,label);
  }

  private static boolean key(UiAutomation ui,int code) {
    if(code!=KeyEvent.KEYCODE_DPAD_LEFT&&code!=KeyEvent.KEYCODE_DPAD_RIGHT&&code!=KeyEvent.KEYCODE_DPAD_CENTER
          &&code!=KeyEvent.KEYCODE_MENU&&code!=KeyEvent.KEYCODE_BACK)return false;
    long at=SystemClock.uptimeMillis();
    var down=new KeyEvent(at,at,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
    var up=KeyEvent.changeAction(down,KeyEvent.ACTION_UP);
    boolean start=ui.injectInputEvent(down,true);
    boolean finish=ui.injectInputEvent(up,true);
    return start&&finish;
  }

  static boolean navigate(UiAutomation ui,Strip first,Strip second,boolean change) {
    if(first==null||!first.equals(second)||!second.equals(read(ui)))return false;
    var move=ScaleDpad.before(first.row(),second.row());
    if(move==null||(move.key()==ScaleDpad.Key.CENTER)!=change
        ||change&&!LABELS.contains(second.label()))return false;
    return key(ui,switch(move.key()){case LEFT->KeyEvent.KEYCODE_DPAD_LEFT;
        case RIGHT->KeyEvent.KEYCODE_DPAD_RIGHT;case CENTER->KeyEvent.KEYCODE_DPAD_CENTER;});
  }

  static boolean hide(UiAutomation ui,Strip first,Strip second) {
    return first!=null&&first.equals(second)&&second.equals(read(ui))
        &&LABELS.contains(second.label())&&key(ui,KeyEvent.KEYCODE_BACK);
  }

  static Hidden hidden(UiAutomation ui) {
    var s=scope(ui);
    if(s==null)return null;
    for(var name:List.of("control","action","seek"))
      if(!ids(s.root(),name,s.window()).isEmpty())return null;
    var focus=s.root().findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
    return within(focus,s.video(),s.window())&&focus.isFocused()?new Hidden(s,focus):null;
  }

  static boolean open(UiAutomation ui,Hidden first,Hidden second) {
    return first!=null&&first.equals(second)&&second.equals(hidden(ui))&&key(ui,KeyEvent.KEYCODE_MENU);
  }

  static Optical observe(UiAutomation ui,Hidden prior) {
    if(prior==null||!prior.equals(hidden(ui)))return null;
    long begin=SystemClock.elapsedRealtime();
    Bitmap screen=ui.takeScreenshot();
    if(screen==null)return null;
    try{
      if(!prior.equals(hidden(ui))||screen.getWidth()>4096||screen.getHeight()>4096)return null;
      Bitmap p=screen.getConfig()==Bitmap.Config.HARDWARE?screen.copy(Bitmap.Config.ARGB_8888,false):screen;
      if(p==null)return null;
      try{
        var r=prior.scope().crop();
        var check=ScalePixels.classify(p::getPixel,p.getWidth(),p.getHeight(),r.left,r.top,r.right,r.bottom);
        if(check==null||!prior.equals(hidden(ui)))return null;
        long end=SystemClock.elapsedRealtime();
        return end-begin<=900?new Optical(check,begin,end):null;
      }finally{if(p!=screen)p.recycle();}
    }finally{screen.recycle();}
  }
}
