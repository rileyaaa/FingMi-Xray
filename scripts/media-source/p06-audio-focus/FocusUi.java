package org.fingmi593.audiofocus;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;

/** Same-root readback for one synthetic episode. Does not issue control actions. */
final class FocusUi {
    static final String PKG="com.fongmi.android.tv";
    static final String TITLE="Atlas Audio Focus 593";
    static final String EP="Atlas Episode One";
    static final String LINE="AtlasFocus";
    record Node(String role,String text,int parent,boolean focus,boolean selectable,Rect box) {}
    record Reading(AccessibilityNodeInfo root,int id,String state) {}

    private static String role(String id){
        if(id==null||!id.startsWith(PKG+":id/"))return "";
        String name=id.substring(PKG.length()+4);
        return switch(name){
            case "progressLayout","video","player","control","action","name","flag","episode","text"->name;
            default->"";
        };
    }
    private static boolean own(AccessibilityNodeInfo n){
        return n!=null&&n.getPackageName()!=null&&PKG.contentEquals(n.getPackageName());
    }
    private static boolean walk(AccessibilityNodeInfo n,int parent,int id,int depth,Rect root,List<Node> out){
        if(n==null||!n.isVisibleToUser())return true;
        if(depth>22||out.size()>=210||n.getWindowId()!=id||!own(n))return false;
        Rect b=new Rect();
        n.getBoundsInScreen(b);
        if(b.isEmpty()||!Rect.intersects(root,b))return true;
        String type=role(n.getViewIdResourceName());
        CharSequence text=n.getText();
        String fixed=text!=null&&TITLE.contentEquals(text)?"TITLE":
                     text!=null&&EP.contentEquals(text)?"EP":
                     text!=null&&LINE.contentEquals(text)?"LINE":
                     text!=null&&"EXO".contentEquals(text)?"EXO":"";
        int here=out.size();
        out.add(new Node(type,fixed,parent,n.isFocused()&&n.isEnabled(),
                         n.isClickable()&&n.isFocusable()&&n.isEnabled(),b));
        for(int i=0;i<n.getChildCount();i++)if(!walk(n.getChild(i),here,id,depth+1,root,out))return false;
        return true;
    }
    private static int unique(List<Node> ns,String role){
        int at=-1;
        for(int i=0;i<ns.size();i++)if(ns.get(i).role().equals(role)){
            if(at!=-1)return -2;at=i;
        }
        return at;
    }
    private static boolean inside(List<Node> ns,int q,int want){
        if(q<0||want<0)return false;
        for(int j=q;j>=0&&j<ns.size()&&ns.get(j).parent()<j;j=ns.get(j).parent())if(j==want)return true;
        return false;
    }
    static String form(List<Node> ns,Rect screen){
        if(ns.isEmpty()||!ns.get(0).role().isEmpty()&&!ns.get(0).role().equals("progressLayout"))return null;
        int video=-1,player=-1,chip=-1,focus=-1;
        int title=unique(ns,"name"),panel=unique(ns,"control"),rail=unique(ns,"action");
        if(panel==-2||rail==-2||title==-2)return null;
        for(int i=0;i<ns.size();i++){
            Node n=ns.get(i);
            if(n.focus()){if(focus!=-1)return null;focus=i;}
            if(n.role().equals("video")&&!inside(ns,i,panel)){
                if(video!=-1)return null;
                video=i;
            }
            if(n.role().equals("player")){
                if(inside(ns,i,rail)){if(chip!=-1)return null;chip=i;}
                else {if(player!=-1)return null;player=i;}
            }
        }
        if(video<0||player<0||!inside(ns,player,video)||inside(ns,player,panel)||video==player)return null;
        Node frame=ns.get(video);
        Rect r=frame.box();
        boolean big=r.width()*100>=screen.width()*96&&r.height()*100>=screen.height()*96&&
                    Math.abs(r.left-screen.left)<=4&&Math.abs(r.top-screen.top)<=4;
        // The real TV strip repeats the player/video IDs, but only the
        // controlled, contained action chip is engine evidence.
        if(big){
            if(panel==-1)return rail==-1&&chip==-1&&focus==video?"FULL":null;
            if(rail<0||chip<0||!inside(ns,panel,video)||!inside(ns,rail,panel)||!inside(ns,focus,panel)
               ||!ns.get(rail).box().contains(ns.get(chip).box())||!ns.get(chip).selectable())return null;
            return ns.get(chip).text().equals("EXO")?"RAIL_EXO":"RAIL_OTHER";
        }
        if(title<0||!ns.get(title).text().equals("TITLE")||unique(ns,"control")!=-1)return null;
        int row=unique(ns,"episode"),line=unique(ns,"flag"),ep=-1,flag=-1;
        if(row<0||line<0||inside(ns,row,video)||inside(ns,line,video)||inside(ns,row,line)||inside(ns,line,row))return null;
        for(int i=0;i<ns.size();i++){
            Node x=ns.get(i);
            if(x.role().equals("text")&&inside(ns,i,row)){
                if(ep!=-1||!x.text().equals("EP"))return null;ep=i;
            }
            if(x.role().equals("text")&&inside(ns,i,line)){
                if(flag!=-1||!x.text().equals("LINE"))return null;flag=i;
            }
        }
        if(ep<0||flag<0||focus<0)return null;
        if(focus==video)return "PREVIEW";
        Node hit=ns.get(focus);
        if(!hit.selectable())return null;
        if(inside(ns,focus,line)&&inside(ns,flag,focus))return "LINE";
        if(inside(ns,focus,row)&&inside(ns,ep,focus))return "EPISODE";
        return null;
    }

    private static Reading current(UiAutomation ui){
        List<AccessibilityWindowInfo> all=ui.getWindows();
        if(all==null||all.isEmpty()||all.size()>16)return null;
        AccessibilityWindowInfo exact=null;
        for(var win:all)if(win.isActive()||win.isFocused()){
            if(exact!=null||!win.isActive()||!win.isFocused()||win.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return null;
            exact=win;
        }
        if(exact==null)return null;
        var root=exact.getRoot();
        if(!own(root)||!root.isVisibleToUser()||root.getWindowId()!=exact.getId())return null;
        Rect bounds=new Rect();
        exact.getBoundsInScreen(bounds);
        List<Node> ns=new ArrayList<>();
        if(bounds.isEmpty()||!walk(root,-1,exact.getId(),0,bounds,ns))return null;
        String form=form(ns,bounds);
        return form==null?null:new Reading(root,exact.getId(),form);
    }
    static String read(UiAutomation ui){
        if(ui==null)return null;
        var settings=ui.getServiceInfo();
        if(settings==null)return null;
        settings.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS|AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
        ui.setServiceInfo(settings);
        var a=current(ui);
        SystemClock.sleep(125L);
        var b=current(ui);
        return a!=null&&a.equals(b)?a.state():null;
    }
}
