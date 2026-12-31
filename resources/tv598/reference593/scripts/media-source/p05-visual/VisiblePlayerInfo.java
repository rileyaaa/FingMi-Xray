package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.function.Supplier;
import java.util.regex.Pattern;

/** Read-only projection of the ordinary Info overlay; no pixels or raw text leave Android. */
final class VisiblePlayerInfo {
    private static final String PKG="com.fongmi.android.tv";
    private static final Pattern FIXED=Pattern.compile(
        "(Playing|Ready|Ended|Buffering|Idle)  ·  320 × 180  ·  "+
        "(TextureView|SurfaceView)  (0|[1-9][0-9]{0,5}) ms  ·  (0|[1-9][0-9]{0,5}) ms");
    private static final Pattern POTENTIAL=Pattern.compile(
        "(Playing|Ready|Ended|Buffering|Idle)  ·  [0-9]{1,5} × [0-9]{1,5}  ·  (TextureView|SurfaceView).*");
    private static final String NO="P05_PUBLIC_INFO_UNWITNESSED";
    private static final String STALLED="P05_PUBLIC_INFO_POSITION_UNWITNESSED";
    private static final String TOKEN="P05_PUBLIC_INFO_TEXTURE_REPORTED_AND_CLOCK_ADVANCING";
    private static final String FALLBACK="P05_PUBLIC_INFO_NON_TEXTURE_OR_PENDING_AND_CLOCK_ADVANCING";
    private static final String ABSENT="P05_PUBLIC_INFO_ENTRIES_ABSENT";
    private static final int MAX_NODES=650;
    private static final int MAX_DEPTH=35;
    record Read(Object owner,boolean playing,boolean texture,int pos,long start,long finish) {}
    record Result(Object owner,Read read,boolean missing) {}
    private int visits;
    private boolean ambiguous;
    private Read found;

    // An overlay missing timing (or still resizing) is unknown, not off.
    static boolean potential(CharSequence label){
        return label!=null&&label.length()<=122&&POTENTIAL.matcher(label).matches();
    }

    private static boolean local(AccessibilityNodeInfo node,int win){
        return node!=null&&node.getWindowId()==win&&PKG.contentEquals(
                node.getPackageName()==null?"":node.getPackageName());
    }

    private void scan(AccessibilityNodeInfo n,int depth,int win,P05Optical.Region owner,long mark){
        if(n==null||!n.isVisibleToUser())return;
        if(ambiguous||++visits>MAX_NODES||depth>MAX_DEPTH||!local(n,win)){
            ambiguous=true;return;
        }
        CharSequence text=n.getText();
        if(potential(text)){
            var m=FIXED.matcher(text);
            if(!m.matches()){ambiguous=true;return;}
            {
                var b=new Rect();n.getBoundsInScreen(b);
                Rect box=owner.player();
                int a=Integer.parseInt(m.group(3)),buf=Integer.parseInt(m.group(4));
                if(found!=null||n.isClickable()||n.isFocusable()||n.isFocused()||
                    !"android.widget.TextView".contentEquals(n.getClassName()==null?"":n.getClassName())||
                    n.getViewIdResourceName()!=null||b.isEmpty()||!box.contains(b)||
                    b.left>box.left+box.width()/8||b.top>box.top+box.height()/8||
                    b.right>box.left+box.width()*7/8||b.bottom>box.top+box.height()/4||
                    a>106000||buf>106000){
                    ambiguous=true;return;
                }
                found=new Read(owner,"Playing".equals(m.group(1)),"TextureView".equals(m.group(2)),a,mark,mark);
            }
        }
        int count=n.getChildCount();
        if(count<0||count>100){ambiguous=true;return;}
        for(int i=0;i<count&&!ambiguous;i++)scan(n.getChild(i),depth+1,win,owner,mark);
    }

    private static Result snapshot(UiAutomation ui,Supplier<P05Optical.Region> census){
        long start=SystemClock.elapsedRealtime();
        var before=census.get();
        if(before==null||before.player().isEmpty())return null;
        var root=ui.getRootInActiveWindow();
        if(root==null||!root.isVisibleToUser()||!local(root,root.getWindowId()))return null;
        var read=new VisiblePlayerInfo();read.scan(root,0,root.getWindowId(),before,start);
        long end=SystemClock.elapsedRealtime();
        if(read.ambiguous||start<0||end<start||end-start>450||!before.equals(census.get())||
              !root.equals(ui.getRootInActiveWindow()))return null;
        Read x=read.found;
        return new Result(before,x==null?null:new Read(before,x.playing(),x.texture(),x.pos(),start,end),x==null);
    }

    static String judge(Read a,Read b) {
        if(a==null||b==null||a.owner()==null||!a.owner().equals(b.owner())||
            !a.playing()||!b.playing()||a.texture()!=b.texture()||
            a.start()<0||a.finish()<a.start()||b.start()<0||b.finish()<b.start()||
            b.start()-a.finish()<400||b.finish()-a.start()>2600||
            a.pos()<0||a.pos()>106000||b.pos()<0||b.pos()>106000)return NO;
        if(b.pos()-a.pos()<280||b.pos()-a.pos()>b.finish()-a.start()+600)return STALLED;
        return a.texture()?TOKEN:FALLBACK;
    }

    static String read(UiAutomation ui,Supplier<P05Optical.Region> census,boolean confirmOff) throws InterruptedException {
        var a=snapshot(ui,census);
        if(a==null)return NO;
        Thread.sleep(confirmOff?440:1140);
        var b=snapshot(ui,census);
        if(b==null||!a.owner().equals(b.owner()))return NO;
        if(confirmOff)return a.missing()&&b.missing()?ABSENT:NO;
        return judge(a.read(),b.read());
    }
}
