package org.fingmi.tv598liveautomation;

import android.app.Instrumentation;
import android.app.UiAutomation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.os.Bundle;
import android.os.SystemClock;
import android.graphics.Rect;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.InputDevice;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.*;
import org.json.*;

/** Own-package instrumentation: ordinary public accessibility reads and
 * touchscreen/remote input only. No product fields, methods or network. */
public final class LiveLibraryAutomation extends Instrumentation {
 static final String P="com.fongmi.android.tv.tv598test";
 UiAutomation ui;String command;String stage="SETUP";List<Row> lastExpectedRows;
 record Row(AccessibilityNodeInfo node,String name,String number,Rect box){}
 @Override public void onCreate(Bundle b){super.onCreate(b);command=b==null?null:b.getString("operation");start();}
 AccessibilityNodeInfo root(){
  long until=SystemClock.uptimeMillis()+2000;
  do{var n=ui.getRootInActiveWindow();if(n!=null&&P.contentEquals(n.getPackageName()))return n;SystemClock.sleep(60);}while(SystemClock.uptimeMillis()<until);
  throw new IllegalStateException();
 }
 void find(AccessibilityNodeInfo n,String id,List<AccessibilityNodeInfo> found){
  if(n==null)return;if(n.isVisibleToUser()&&(P+":id/"+id).equals(n.getViewIdResourceName()))found.add(n);
  for(int i=0;i<n.getChildCount();i++)find(n.getChild(i),id,found);
 }
 AccessibilityNodeInfo pane(String id){var list=new ArrayList<AccessibilityNodeInfo>();find(root(),id,list);return list.size()==1?list.get(0):null;}
 String label(AccessibilityNodeInfo n,String id,boolean required){var list=new ArrayList<AccessibilityNodeInfo>();find(n,id,list);if(list.isEmpty()&&!required)return "";if(list.size()!=1)throw new IllegalStateException();var text=list.get(0).getText();return text==null?"":text.toString();}
 void collect(AccessibilityNodeInfo n,List<Row> out,boolean group){
  if(n==null)return;
  if(n.isClickable()&&n.isFocusable()&&n.isEnabled()&&n.isVisibleToUser()&&P.contentEquals(n.getPackageName())){
   Rect r=new Rect();n.getBoundsInScreen(r);
   if(r.left>=0&&r.top>=0&&r.right<=1280&&r.bottom<=720&&r.width()>0&&r.height()>0&&r.height()<160){
    try{out.add(new Row(n,label(n,"name",group),group?"":label(n,"number",true),r));return;}catch(IllegalStateException notRow){}
   }
  }
  for(int i=0;i<n.getChildCount();i++)collect(n.getChild(i),out,group);
 }
 List<Row> rows(String id){var p=pane(id);if(p==null)return null;var out=new ArrayList<Row>();for(int i=0;i<p.getChildCount();i++)collect(p.getChild(i),out,id.equals("group"));out.sort(Comparator.comparingInt(x->x.box.top));return out;}
 void key(int code){long t=SystemClock.uptimeMillis();if(!ui.injectInputEvent(new KeyEvent(t,t,KeyEvent.ACTION_DOWN,code,0),true))throw new IllegalStateException();SystemClock.sleep(40);if(!ui.injectInputEvent(new KeyEvent(t,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0),true))throw new IllegalStateException();}
 void touch(Row row,long hold){root();long t=SystemClock.uptimeMillis();float x=row.box.exactCenterX(),y=row.box.exactCenterY();MotionEvent down=MotionEvent.obtain(t,t,MotionEvent.ACTION_DOWN,x,y,0);down.setSource(InputDevice.SOURCE_TOUCHSCREEN);if(!ui.injectInputEvent(down,true))throw new IllegalStateException();down.recycle();SystemClock.sleep(hold);MotionEvent up=MotionEvent.obtain(t,SystemClock.uptimeMillis(),MotionEvent.ACTION_UP,x,y,0);up.setSource(InputDevice.SOURCE_TOUCHSCREEN);if(!ui.injectInputEvent(up,true))throw new IllegalStateException();up.recycle();SystemClock.sleep(180);root();}
 List<Row> groups(){var r=rows("group");if(r==null||r.size()!=4)throw new IllegalStateException();String[] names={"Keep","Lab","Anonymous","Keep"};for(int i=0;i<4;i++)if(!r.get(i).name.equals(names[i]))throw new IllegalStateException();return r;}
 void open(){
  if(rows("group")==null){var video=pane("video");if(video==null||pane("control")!=null)throw new IllegalStateException();Rect b=new Rect();video.getBoundsInScreen(b);if(!b.equals(new Rect(0,0,1280,720)))throw new IllegalStateException();key(KeyEvent.KEYCODE_TAB);key(KeyEvent.KEYCODE_DPAD_CENTER);SystemClock.sleep(160);}
  groups();key(KeyEvent.KEYCODE_TAB);groups();
 }
 void group(int index){stage="GROUP_"+index;groups();key(KeyEvent.KEYCODE_TAB);touch(groups().get(index),70);}
 List<Row> expect(String...numbers){
  long until=SystemClock.uptimeMillis()+1200;
  do{var rs=rows("channel");lastExpectedRows=rs;if(rs!=null&&rs.size()==numbers.length){boolean yes=true;for(int i=0;i<numbers.length;i++){var r=rs.get(i);yes&=r.number.equals(numbers[i])&&r.name.equals(numbers[i].equals("204")?"ProviderSentinel":"");}if(yes)return rs;}SystemClock.sleep(60);}while(SystemClock.uptimeMillis()<until);
  throw new IllegalStateException();
 }
 JSONArray snapshot(List<Row> rows)throws Exception{var a=new JSONArray();for(var r:rows)a.put(new JSONObject().put("name",r.name).put("number",r.number));return a;}
 @Override public void onStart(){Bundle out=new Bundle();int code=1;
  try{
   if(!List.of("save202","save203","both","one","provider","source","remove202","play203").contains(command))throw new IllegalArgumentException();
   ui=getUiAutomation();var info=ui.getServiceInfo();info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;ui.setServiceInfo(info);root();stage="OPEN";open();List<Row> result;
   switch(command){
    case "save202","save203"->{group(2);result=expect("202","203");stage="HOLD_SOURCE";touch(result.get(command.equals("save202")?0:1),1200);group(0);result=command.equals("save202")?expect("202"):expect("202","203");}
    case "both"->{group(0);result=expect("202","203");}
    case "one"->{group(0);result=expect("203");}
    case "provider"->{group(3);result=expect("204");}
    case "source"->{group(2);result=expect("202","203");}
    case "remove202"->{group(0);result=expect("202","203");stage="HOLD_FAVORITE";touch(result.get(0),1200);result=expect("203");}
    case "play203"->{group(0);result=expect("203");stage="PLAY_REMAINING";touch(result.get(0),70);if(rows("channel")!=null){var latest=expect("203").get(0);if(!latest.node.isFocused())throw new IllegalStateException();key(KeyEvent.KEYCODE_DPAD_CENTER);} }
    default->throw new IllegalArgumentException();
   }
   out.putString("TV598_LIVE",new JSONObject().put("operation",command).put("observed_rows",snapshot(result)).put("state","PASS").toString());code=0;
  }catch(Throwable failure){out.putString("TV598_LIVE","NOT_WITNESSED");try{out.putString("TV598_LIVE_DIAGNOSTIC",lastExpectedRows==null?"NO_ROWS":snapshot(lastExpectedRows).toString());}catch(Exception ignored){}}
  finally{out.putString("stage",stage);finish(code,out);}
 }
}
