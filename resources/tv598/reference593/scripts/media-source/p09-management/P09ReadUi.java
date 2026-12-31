package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/** Ordinary A11y read-only view. No text, URLs or blobs cross this boundary. */
final class P09ReadUi {
    private static final String APP="com.fongmi.android.tv",PREFIX=APP+":id/";
    private static final Set<String> IDS=Set.of("progressLayout","video","control","action","episode","error",
        "next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat","speed","scale","text","audio",
        "danmaku","edition","chapter","disc_menu","opening","ending","title","content","setting","search","choose","recycler",
        "tabGroup","tabAppearance","tabTiming","tabDensity","tabDisplay","appearance","timing","density","display",
        "maxOnScreenSlider","scrollAreaSlider","scrollGapSlider","lineSpacingSlider","maxScrollLinesSlider","maxTopLinesSlider",
        "maxBottomLinesSlider","maxTopLinesValue","showScrollSwitch","showTopSwitch","showBottomSwitch","showReverseSwitch",
        "showPositionedSwitch","showSubtitleSwitch","showSpecialSwitch");
    private static final Set<String> SELECT=Set.of("Select danmaku","選擇彈幕","选择弹幕");
    private static final Set<String> SETTINGS=Set.of("Danmaku setting","彈幕設定","弹幕设置");
    private static final Set<String> AUTO=Set.of("Auto","自動","自动");
    private static final String NO="P09_MGMT_UI_UNWITNESSED";
    static String read(UiAutomation ui){
        var root=ui.getRootInActiveWindow();
        if(root==null||!app(root)||root.getWindowId()<0||!root.isVisibleToUser())return NO;
        var marks=new ArrayList<String>();
        if(!walk(root,root.getWindowId(),0,false,marks,new int[2]))return NO;
        var after=ui.getRootInActiveWindow();
        if(after==null||!root.equals(after)||!app(after)||after.getWindowId()!=root.getWindowId()||marks.isEmpty())return NO;
        String ret="P09_MGMT_UI;"+String.join(";",marks);
        return ret.length()<=5200?ret:NO;
    }
    private static boolean app(AccessibilityNodeInfo n){return APP.equals(n.getPackageName()==null?"":n.getPackageName().toString());}
    private static boolean walk(AccessibilityNodeInfo n,int window,int parent,boolean list,List<String> saved,int[] state){
        if(n==null||!n.isVisibleToUser())return true;
        if(n.getWindowId()!=window||++state[0]>680||n.getChildCount()>240)return false;
        if(!app(n))return false;
        String full=n.getViewIdResourceName();
        String id=full!=null&&full.startsWith(PREFIX)?full.substring(PREFIX.length()):"";
        if(!IDS.contains(id))id="";
        String raw=n.getText()==null?"":n.getText().toString();
        String desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
        String tag="_";
        if("title".equals(id)&&SELECT.contains(raw))tag="SELECT";
        if("setting".equals(id)&&SETTINGS.contains(desc))tag="GEAR";
        if(id.isEmpty()&&SETTINGS.contains(raw)){id="heading";tag="SETTINGS";}
        if("maxTopLinesValue".equals(id))tag=AUTO.contains(raw)?"AUTO":"1".equals(raw)?"ONE":"_";
        if(n.isFocused()){
            if(++state[1]>1)return false;
            if(id.isEmpty())id=list&&n.isClickable()&&n.isFocusable()?"item":"otherFocus";
        }
        if(!id.isEmpty()){
            Rect r=new Rect();n.getBoundsInScreen(r);
            if(r.left<0||r.top<0||r.right>4096||r.bottom>4096||r.isEmpty()||saved.size()>=96)return false;
            int flags=(n.isEnabled()?1:0)|(n.isFocusable()?2:0)|(n.isClickable()?4:0)|(n.isFocused()?8:0)|
                    (n.isCheckable()?16:0)|(n.isChecked()?32:0);
            saved.add(parent+","+id+","+r.left+","+r.top+","+r.right+","+r.bottom+","+flags+","+tag);
            parent=saved.size();
        }
        for(int i=0;i<n.getChildCount();i++)if(!walk(n.getChild(i),window,parent,list||"recycler".equals(id),saved,state))return false;
        return true;
    }
    static P09Capture.Anchor fullscreen(UiAutomation ui){
        var root=ui.getRootInActiveWindow();
        if(root==null||!app(root))return null;
        String shape=read(ui);
        if(NO.equals(shape))return null;
        String[] rows=shape.split(";");
        Rect outer=null,video=null;
        int layout=-1,clips=0;
        for(int i=1;i<rows.length;i++){
            String[] col=rows[i].split(",");
            if(col.length!=8)return null;
            String name=col[1];
            int parent=Integer.parseInt(col[0]);
            if(parent<0||parent>=i)return null;
            if(Set.of("error","episode","control","action","recycler","title","heading","tabGroup").contains(name))return null;
            Rect box=new Rect(Integer.parseInt(col[2]),Integer.parseInt(col[3]),Integer.parseInt(col[4]),Integer.parseInt(col[5]));
            if("progressLayout".equals(name)){if(outer!=null)return null;outer=box;layout=i;}
            if("video".equals(name)&&layout>0&&Integer.parseInt(col[6])%2==1){
                while(parent>0&&parent!=layout)parent=Integer.parseInt(rows[parent].split(",")[0]);
                if(parent==layout){if(video!=null)return null;video=box;clips++;}
            }
        }
        if(clips!=1||outer==null||video==null||video.width()<320||video.height()<180||!outer.contains(video)
                ||video.width()*100<outer.width()*96||video.height()*100<outer.height()*96)return null;
        var active=ui.getRootInActiveWindow();
        if(active==null||!root.equals(active)||!app(active))return null;
        int layer=-1,hits=0;
        var windows=ui.getWindows();
        if(windows==null||windows.isEmpty()||windows.size()>12)return null;
        for(var w:windows)if(w.getId()==root.getWindowId()){
            if(w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION||!w.isActive()||!w.isFocused())return null;
            layer=w.getLayer();hits++;
        }
        if(hits!=1||layer<0)return null;
        for(var w:windows)if(w.getId()!=root.getWindowId()&&w.getLayer()>=layer){
            var bounds=new Rect();w.getBoundsInScreen(bounds);
            if(Rect.intersects(bounds,video))return null;
        }
        return new P09Capture.Anchor(root.getWindowId(),video);
    }
    private P09ReadUi(){}
}
