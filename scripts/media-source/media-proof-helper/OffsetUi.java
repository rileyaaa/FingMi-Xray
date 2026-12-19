package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/** Read-only structural evidence for the isolated, known P08 subtitle fixture. */
final class OffsetUi {
    static final String PKG="com.fongmi.android.tv", PREFIX=PKG+":id/";
    static final String READY="OFFSET_READ_ONLY;";
    static final Set<String> IDS=Set.of("progressLayout","control","action","recycler","channel","scroll",
        "episode","error","next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat",
        "speed","scale","text","audio","video","danmaku","edition","chapter","disc_menu","opening","ending",
        "title","setting","content","translate","search","choose","tabGroup","tabAppearance","tabAdjust","tabOffset","tabAdvanced","offset",
        "secondaryOffset","linkOffsetsRow","linkOffsets","subtitleResetAdjust","subtitleResetAdvanced",
        "timeOffset","slider","value","subtitleResetOffset");
    static final List<String> TERMS=List.of("Select subtitle track","選擇字幕","选择字幕","Subtitle settings",
        "字幕設定","字幕设置","Subtitle offset","字幕偏移");
    static final Pattern VALUE=Pattern.compile("[+-][0-9]{1,3}[.][0-9]{3}s");
    static final int MAX=96, BOUND=5200;
    private final StringBuilder rows=new StringBuilder();
    private int visited,used;
    private boolean invalid;
    // Accessibility can replace the root inside the same window while
    // leaving every visible label and rectangle identical. This private
    // equality guard never serializes the AccessibilityNodeInfo.
    record Picking(int window,AccessibilityNodeInfo root,String wire) {}

    static boolean acceptable(Rect a) {
        return a.left>=0&&a.top>=0&&a.right<=4096&&a.bottom<=4096&&a.width()>0&&a.height()>0;
    }
    private static String tag(CharSequence field,boolean numeric) {
        if(field==null||field.length()>40)return "_";
        String exact=field.toString();
        if(numeric&&VALUE.matcher(exact).matches())return exact;
        int i=TERMS.indexOf(exact);return i<0?"_":Integer.toString(i);
    }

    private void walk(AccessibilityNodeInfo n,int parent,int depth,int window) {
        if(invalid||n==null)return;
        if(++visited>1200||depth>40){invalid=true;return;}
        if(!n.isVisibleToUser())return;
        if(!PKG.equals(String.valueOf(n.getPackageName()))||n.getWindowId()!=window){invalid=true;return;}
        var id=n.getViewIdResourceName();
        String role=id!=null&&id.startsWith(PREFIX)?id.substring(PREFIX.length()):"";
        if(!IDS.contains(role))role="_";
        var area=new Rect();n.getBoundsInScreen(area);
        String label=tag(n.getText(),"value".equals(role));
        String desc=tag(n.getContentDescription(),false);
        if(acceptable(area)&&(!role.equals("_")||n.isFocusable()||n.isFocused()||!label.equals("_")||!desc.equals("_"))){
            if(++used>MAX){invalid=true;return;}
            int bits=(n.isEnabled()?1:0)|(n.isFocusable()?2:0)|(n.isClickable()?4:0)|(n.isFocused()?8:0);
            if(rows.length()>0)rows.append(';');
            rows.append(parent).append(',').append(role).append(',').append(area.left).append(',').append(area.top)
                .append(',').append(area.right).append(',').append(area.bottom).append(',').append(bits).append(',')
                .append(label).append(',').append(desc);
            if(rows.length()>BOUND){invalid=true;return;}
            parent=used;
        }
        for(int i=0;i<n.getChildCount()&&!invalid;i++)walk(n.getChild(i),parent,depth+1,window);
    }

    static Picking pick(UiAutomation ui) {
        var root=ui.getRootInActiveWindow();
        if(root==null||!root.isVisibleToUser()||!PKG.equals(String.valueOf(root.getPackageName()))||root.getWindowId()<0)return null;
        int id=root.getWindowId(); var windows=ui.getWindows();
        AccessibilityWindowInfo active=null;
        for(var w:windows){
            if(w.getId()==id){
                if(active!=null||!w.isActive()||!w.isFocused()||w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)
                    return null;
                active=w;
            }else if(w.isActive()||w.isFocused())return null;
        }
        if(active==null||!root.equals(active.getRoot()))return null;
        var area=new Rect();active.getBoundsInScreen(area);
        if(!acceptable(area))return null;
        for(var w:windows)if(w.getId()!=id&&w.getLayer()>=active.getLayer()&&w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            var box=new Rect();w.getBoundsInScreen(box);
            if(Rect.intersects(area,box))return null;
        }
        var p=new OffsetUi();p.walk(root,0,0,id);
        if(p.invalid||p.used==0)return null;
        return new Picking(id,root,p.rows.toString());
    }

    static String stable(UiAutomation ui) throws InterruptedException {
        Picking old=null;
        for(int i=0;i<5;i++){
            Thread.sleep(125);
            var now=pick(ui);
            if(now!=null&&now.equals(old))return READY+now.wire();
            old=now;
        }
        return "OFFSET_READ_ONLY_UNWITNESSED";
    }
}
