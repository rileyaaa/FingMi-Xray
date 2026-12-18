package org.fingmi593.wholeproof;
import java.util.List;
import static org.fingmi593.wholeproof.GuideRows.*;
final class GuideRowsTest {
    static int observations;
    static void expect(boolean okay) {if(!okay)throw new AssertionError("Guide index "+observations);observations++;}
    static GuideRows.GuideRow row(int at,String name,String time){
        return new GuideRows.GuideRow(name,time,new Box(0,at,300,at+30),new Box(0,at,90,at+10),new Box(1,at+10,90,at+20));
    }
    public static void main(String[] args){
        var pane=new Box(0,0,300,70);
        var current=row(0,"Atlas One Current","23:30 ~ 00:20");
        var next=row(30,"Atlas One Next","00:20 ~ 01:20");
        expect(exact(pane,List.of(current,next)));
        expect(!exact(pane,List.of(next,current)));
        expect(!exact(pane,List.of(current,current,next)));
        expect(!exact(pane,List.of(current,current)));
        expect(!exact(pane,List.of(current,row(30,"Atlas Two Next","00:20 ~ 01:20"))));
        expect(!exact(pane,List.of(current,row(100,"Atlas One Next","00:20 ~ 01:20"))));
        expect(!exact(pane,List.of(current,row(10,"Atlas One Next","00:20 ~ 01:20"))));
        expect(!exact(pane,List.of(current,row(30,"Atlas One Next","24:20 ~ 01:20"))));
        expect(!exact(pane,List.of(current,row(30,"Atlas One Next","00:20"))));
        expect(!exact(new Box(0,0,0,70),List.of(current,next)));
        System.out.println("LIVE_GUIDE_SHAPE_HOST "+observations+"/10 exact ownership shapes, not Android");
    }
}
