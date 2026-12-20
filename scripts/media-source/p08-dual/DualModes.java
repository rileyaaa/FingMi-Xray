package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;

/** Optional P08 dual-track structure, readable only in the stock, owned Advanced panel. */
final class DualModes {
    enum Mode { DEFAULT, OFF, AUTO, SELECT }
    record Evidence(Mode mode, boolean ownSelectedTrack) {}
    private record Stable(OffsetUi.Picking owner,Evidence evidence) {}
    private static final String[] IDS={"secondaryDefault","secondaryOff","secondaryAuto","secondarySelect"};
    private int visited;
    private boolean invalid;
    private final int window;
    private final List<AccessibilityNodeInfo> nodes=new ArrayList<>();
    private DualModes(int window){this.window=window;}
    private static boolean name(AccessibilityNodeInfo node,String id){
        return node!=null&&(OffsetUi.PREFIX+id).equals(node.getViewIdResourceName());
    }
    private boolean local(AccessibilityNodeInfo node){
        return node!=null&&node.getWindowId()==window&&OffsetUi.PKG.contentEquals(
            node.getPackageName()==null?"":node.getPackageName())&&node.isVisibleToUser();
    }
    private void walk(AccessibilityNodeInfo node,int depth){
        if(node==null||!node.isVisibleToUser())return;
        if(invalid||++visited>900||depth>38||!local(node)){invalid=true;return;}
        nodes.add(node);
        int n=node.getChildCount();
        if(n<0||n>100){invalid=true;return;}
        for(int i=0;i<n&&!invalid;i++)walk(node.getChild(i),depth+1);
    }
    private AccessibilityNodeInfo one(String id){
        AccessibilityNodeInfo chosen=null;
        for(var node:nodes)if(name(node,id)){
            if(chosen!=null){invalid=true;return null;}
            chosen=node;
        }
        return chosen;
    }
    private boolean within(AccessibilityNodeInfo node,AccessibilityNodeInfo parent){
        for(int level=0;level<8&&local(node);level++,node=node.getParent())if(node.equals(parent))return true;
        return false;
    }
    private static boolean control(AccessibilityNodeInfo node){
        return node.isCheckable()&&node.isEnabled()&&node.isClickable()&&node.isFocusable();
    }
    private Evidence shape(AccessibilityNodeInfo root){
        walk(root,0);
        if(invalid)return null;
        var panel=one("advanced");var section=one("secondarySection");var group=one("secondaryGroup");
        var tab=one("tabAdvanced");
        if(invalid||panel==null||section==null||group==null||tab==null||
           !within(section,panel)||!within(group,section)||group.getChildCount()!=4)return null;
        Mode selected=null;
        for(int i=0;i<IDS.length;i++){
            var chip=one(IDS[i]);
            if(invalid||!local(chip)||!group.equals(chip.getParent())||!control(chip))return null;
            if(chip.isChecked()){
                if(selected!=null)return null;
                selected=Mode.values()[i];
            }
        }
        if(selected==null)return null;
        var named=one("secondaryTrackSection");var options=one("secondaryTrackGroup");
        if(invalid)return null;
        if(selected!=Mode.SELECT)return named==null&&options==null?new Evidence(selected,false):null;
        if(named==null||options==null||!within(named,panel)||!within(options,named)||options.getChildCount()!=1)return null;
        var track=options.getChild(0);
        if(!local(track)||!options.equals(track.getParent())||!control(track)||!track.isChecked())return null;
        // Locale en-US is the dedicated guest's normal locale. Accept an
        // explicit synthetic authored label, or the documented language
        // label exposed by the default track-name provider. No raw labels.
        CharSequence label=track.getText();
        if(label==null||label.length()>32||
            !("Atlas Secondary South".contentEquals(label)||"Spanish".contentEquals(label)))return null;
        return new Evidence(selected,true);
    }
    static Evidence read(OffsetUi.Picking owner){
        if(owner==null)return null;
        return new DualModes(owner.window()).shape(owner.root());
    }
    static Evidence stable(UiAutomation ui) throws InterruptedException {
        Stable previous=null;
        for(int i=0;i<4;i++){
            var owner=OffsetUi.pick(ui);
            var value=read(owner);
            var end=OffsetUi.pick(ui);
            if(owner!=null&&owner.equals(end)&&value!=null){
                var current=new Stable(owner,value);
                if(current.equals(previous))return value;
                previous=current;
            }else previous=null;
            Thread.sleep(120);
        }
        return null;
    }
}
