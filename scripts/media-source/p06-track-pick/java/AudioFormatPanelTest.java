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
    static AudioFormatPanel.Probe sequence(long end,int[] counts,AudioFormatPanel.Probe... p){
        long[] t={0};
        return AudioFormatPanel.settled(()->{
            int next=Math.min(counts[0]++,p.length-1);
            return p[next];
        },()->t[0],()->{counts[1]++;t[0]+=170;},end);
    }
    static void acquisition(){
        var awaiting=panel("owner",0,-1);
        var normal=panel("owner",0,0);
        var pending=AudioFormatPanel.waiting(awaiting);
        var ready=AudioFormatPanel.ready(normal);
        var issue=AudioFormatPanel.Fault.ROOT_FOREIGN;
        var nullRoot=AudioFormatPanel.no(AudioFormatPanel.Fault.ROOT_MISSING);
        var result=new int[]{0,0};
        // The exact legacy plan always rejected the first no-focus snapshot.
        verifyRead(awaiting,-1,AudioFormatPanel.Decision.DECLINE);
        check(sequence(2100,result,pending,pending,ready).equals(ready));
        check(result[0]==5&&result[1]==3);
        result=new int[]{0,0};
        check(sequence(2100,result,AudioFormatPanel.no(issue),ready).fault()==issue);
        check(result[0]==1&&result[1]==0);
        result=new int[]{0,0};
        check(sequence(2100,result,nullRoot,nullRoot,ready).equals(ready));
        check(result[0]==5&&result[1]==3);
        result=new int[]{0,0};
        check(sequence(2100,result,nullRoot).fault()==AudioFormatPanel.Fault.ROOT_MISSING);
        check(result[0]==3&&result[1]==2);
        result=new int[]{0,0};
        check(sequence(2100,result,nullRoot,AudioFormatPanel.no(issue),ready).fault()==issue);
        check(result[0]==2&&result[1]==1);
        check(sequence(2100,new int[2],ready,nullRoot,ready).fault()==AudioFormatPanel.Fault.ROOT_MISSING);
        check(sequence(2100,new int[2],pending,nullRoot,ready).fault()==AudioFormatPanel.Fault.ROOT_MISSING);
        check(sequence(340,new int[2],nullRoot,nullRoot,ready).fault()==AudioFormatPanel.Fault.DEADLINE);
        check(sequence(2100,new int[2],pending,AudioFormatPanel.ready(panel("foreign",0,0))).fault()
                ==AudioFormatPanel.Fault.UNSTABLE);
        check(sequence(2100,new int[2],pending,AudioFormatPanel.ready(panel("owner",1,1))).fault()
                ==AudioFormatPanel.Fault.UNSTABLE);
        var replacement=changed(normal,0,new AudioFormatPanel.Cell("not-the-same-row",0,20,55,true,true));
        check(sequence(2100,new int[2],pending,AudioFormatPanel.ready(replacement)).fault()
                ==AudioFormatPanel.Fault.UNSTABLE);
        check(sequence(600,new int[2],pending).fault()==AudioFormatPanel.Fault.DEADLINE);
        check(sequence(2100,new int[2],pending).fault()==AudioFormatPanel.Fault.FOCUS_PENDING);
        check(sequence(2100,new int[2],ready,AudioFormatPanel.ready(panel("owner",0,1))).fault()
                ==AudioFormatPanel.Fault.UNSTABLE);
        check(sequence(170,new int[2],pending,ready).fault()==AudioFormatPanel.Fault.DEADLINE);
        check(sequence(2100,new int[2],pending,AudioFormatPanel.no(AudioFormatPanel.Fault.LABEL),ready).fault()
                ==AudioFormatPanel.Fault.LABEL);
        var late=new long[]{0};
        check(AudioFormatPanel.settled(()->{late[0]+=240;return ready;},
                  ()->late[0],()->late[0]+=170,420).fault()==AudioFormatPanel.Fault.DEADLINE);
    }
    public static void main(String[] args){
        acquisition();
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
