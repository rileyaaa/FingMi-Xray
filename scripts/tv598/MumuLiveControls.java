package org.fingmi.tv598mumulivecontrols;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.*;
/** Separate own-package test runner. Public UI reads and ordinary paired
 * remote/touch events only. No product fields/methods/network or app patch. */
public final class MumuLiveControls extends Instrumentation {
 static final String P="com.fongmi.android.tv.tv598test";UiAutomation ui;String op;String stage="SETUP";
 @Override public void onCreate(Bundle args){super.onCreate(args);op=args==null?null:args.getString("operation");start();}
 AccessibilityNodeInfo root(){long end=SystemClock.uptimeMillis()+2000;do{var n=ui.getRootInActiveWindow();if(n!=null&&P.contentEquals(n.getPackageName()))return n;SystemClock.sleep(60);}while(SystemClock.uptimeMillis()<end);throw new IllegalStateException();}
 void collect(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> found){if(n==null)return;if((P+":id/playPause").equals(n.getViewIdResourceName())&&n.isVisibleToUser()&&n.isEnabled()&&n.isClickable())found.add(n);for(int i=0;i<n.getChildCount();i++)collect(n.getChild(i),found);}
 AccessibilityNodeInfo button(){var list=new ArrayList<AccessibilityNodeInfo>();collect(root(),list);if(list.size()>1)throw new IllegalStateException();return list.isEmpty()?null:list.get(0);}
 String text(AccessibilityNodeInfo n){return n.getText()==null?"":n.getText().toString();}
 Rect box(AccessibilityNodeInfo n){Rect r=new Rect(),screen=new Rect();n.getBoundsInScreen(r);root().getBoundsInScreen(screen);if(!screen.contains(r)||r.width()<=0||r.width()>=600||r.height()<=0||r.height()>=180)throw new IllegalStateException();return r;}
 void key(int code){root();long t=SystemClock.uptimeMillis();if(!ui.injectInputEvent(new KeyEvent(t,t,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD),true))throw new IllegalStateException();SystemClock.sleep(40);if(!ui.injectInputEvent(new KeyEvent(t,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD),true))throw new IllegalStateException();}
 void tap(Rect r){root();long t=SystemClock.uptimeMillis();var d=MotionEvent.obtain(t,t,MotionEvent.ACTION_DOWN,r.exactCenterX(),r.exactCenterY(),0);d.setSource(InputDevice.SOURCE_TOUCHSCREEN);if(!ui.injectInputEvent(d,true))throw new IllegalStateException();d.recycle();SystemClock.sleep(70);var u=MotionEvent.obtain(t,SystemClock.uptimeMillis(),MotionEvent.ACTION_UP,r.exactCenterX(),r.exactCenterY(),0);u.setSource(InputDevice.SOURCE_TOUCHSCREEN);if(!ui.injectInputEvent(u,true))throw new IllegalStateException();u.recycle();}
 @Override public void onStart(){Bundle result=new Bundle();int code=1;try{
  if(!List.of("pause","play","back","mediaPause").contains(op))throw new IllegalArgumentException();ui=getUiAutomation();var info=ui.getServiceInfo();info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;ui.setServiceInfo(info);stage="OWN_ROOT";root();
  if(op.equals("back")||op.equals("mediaPause")){stage="PAIRED_REMOTE_KEY";key(op.equals("back")?KeyEvent.KEYCODE_BACK:KeyEvent.KEYCODE_MEDIA_PAUSE);}
  else{var expected=op.equals("pause")?List.of("暫停","暂停","Pause","PAUSE"):List.of("播放","Play","PLAY");stage="VISIBLE_CONTROL";var b=button();if(b==null){stage="PAIRED_MENU";key(KeyEvent.KEYCODE_MENU);long end=SystemClock.uptimeMillis()+2500;do{SystemClock.sleep(60);b=button();}while(b==null&&SystemClock.uptimeMillis()<end);}if(b==null||!expected.contains(text(b)))throw new IllegalStateException();Rect r=box(b);stage="RECHECK_VISIBLE_BUTTON";b=button();if(b==null||!expected.contains(text(b))||!box(b).equals(r))throw new IllegalStateException();stage="ORDINARY_TOUCH";tap(r);SystemClock.sleep(180);b=button();if(b!=null&&expected.contains(text(b))){if(!b.isFocused()||!box(b).equals(r))throw new IllegalStateException();stage="FOCUSED_REMOTE_ACTIVATE";key(KeyEvent.KEYCODE_DPAD_CENTER);}}
  result.putString("TV598_LIVE_CONTROL","ORDINARY_EVENT_SENT");code=0;
 }catch(Throwable problem){result.putString("TV598_LIVE_CONTROL","NOT_WITNESSED");}finally{result.putString("operation",op);result.putString("stage",stage);finish(code,result);}}
}
