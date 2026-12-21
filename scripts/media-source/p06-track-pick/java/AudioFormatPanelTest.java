package org.fingmi593.wholeproof;

import java.util.ArrayList;
import java.util.List;

final class AudioFormatPanelTest {
    static int pass;
    static void check(boolean p){if(!p)throw new AssertionError(pass);pass++;}
    static AudioFormatPanel.Focused panel(Object root,int sel,int focus){
        var c=new ArrayList<AudioFormatPanel.Cell>();
        for(int i=0;i<3;i++)c.add(new AudioFormatPanel.Cell(i,i,20+40*i,55+40*i,i==sel,i==focus));
        return new AudioFormatPanel.Focused(root,List.copyOf(c));
    }
    static AudioFormatPanel.Focused changed(AudioFormatPanel.Focused f,int row,AudioFormatPanel.Cell replacement){
        var r=new ArrayList<>(f.cells());r.set(row,replacement);
        return new AudioFormatPanel.Focused(f.window(),r);
    }
    static void verifyRead(AudioFormatPanel.Focused f,int target,AudioFormatPanel.Decision wanted) {
        check(AudioFormatPanel.plan(f,f,f,target)==wanted);
    }
    public static void main(String[] args){
        var unchanged=panel("root",0,1);
        var stale=panel("stale",0,1);
        var nofocus=panel("root",0,-1);
        var badselected=panel("root",-1,1);
        var duplicates=changed(unchanged,2,new AudioFormatPanel.Cell(2,1,100,135,false,false));
        var crossing=changed(unchanged,2,new AudioFormatPanel.Cell(2,2,78,135,false,false));
        var extraFocus=changed(unchanged,2,new AudioFormatPanel.Cell(2,2,100,135,false,true));
        var extraSel=changed(unchanged,2,new AudioFormatPanel.Cell(2,2,100,135,true,false));
        var noIdentity=changed(unchanged,2,new AudioFormatPanel.Cell(null,2,100,135,false,false));
        var invalid=List.of(nofocus,badselected,duplicates,crossing,extraFocus,extraSel,noIdentity);
        for(var s:invalid)verifyRead(s,1,AudioFormatPanel.Decision.DECLINE);
        check(AudioFormatPanel.plan(unchanged,unchanged,stale,1)==AudioFormatPanel.Decision.DECLINE);
        check(AudioFormatPanel.plan(unchanged,unchanged,panel("root",2,1),1)==AudioFormatPanel.Decision.DECLINE);
        check(AudioFormatPanel.plan(unchanged,unchanged,panel("root",0,2),1)==AudioFormatPanel.Decision.DECLINE);
        verifyRead(unchanged,0,AudioFormatPanel.Decision.READ_ONLY);
        verifyRead(unchanged,-1,AudioFormatPanel.Decision.READ_ONLY);
        verifyRead(unchanged,1,AudioFormatPanel.Decision.CENTER);
        verifyRead(unchanged,2,AudioFormatPanel.Decision.DOWN);
        verifyRead(panel("root",2,2),1,AudioFormatPanel.Decision.UP);
        verifyRead(unchanged,3,AudioFormatPanel.Decision.DECLINE);
        for(int i=0;i<3;i++){
            check(AudioFormatPanel.role(AudioFormatPanel.LABELS[i])==i);
            check(AudioFormatPanel.role(AudioFormatPanel.LABELS[i]+", 0.38 Mbps")==i);
            check(AudioFormatPanel.role(AudioFormatPanel.LABELS[i]+", 0.38 mbps")==-1);
        }
        check(AudioFormatPanel.role("English, 5.1 surround sound")==-1);
        check(AudioFormatPanel.role(null)==-1);
        check(AudioFormatPanel.chosen(unchanged)==0);
        check(AudioFormatPanel.focused(unchanged)==1);
        System.out.printf("P06_ANDROID_API_DPAD_PROJECTION %d/%d; Java shape/one-key plan, not device or signed package%n",pass,pass);
    }
}
