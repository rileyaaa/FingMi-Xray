package org.fingmi593.wholeproof;
import java.util.ArrayList;
import java.util.List;
class FlagStripHost{
    static final FlagStrip.Area window=new FlagStrip.Area(0,0,1280,640), row=new FlagStrip.Area(32,300,800,355);
    static int n;
    static List<FlagStrip.Cell> cells(int select,int focus,int zoom){
        var list=new ArrayList<FlagStrip.Cell>();
        for(int i=0;i<4;i++){
            var a=new FlagStrip.Area(42+i*172-(i==focus?zoom:0),304,188+i*172+(i==focus?zoom:0),351);
            list.add(new FlagStrip.Cell(FlagStrip.LABELS.get(i),a,i==select,i==focus,true));
        }
        return list;
    }
    static FlagStrip.Shape parse(List<FlagStrip.Cell> a){return FlagStrip.accept(row,window,a);}
    static List<FlagStrip.Cell> change(int i,FlagStrip.Cell c){var a=cells(0,0,0);a.set(i,c);return a;}
    static FlagStrip.Cell cell(int i){return cells(0,0,0).get(i);}
    static void yes(boolean v){if(!v)throw new AssertionError("case "+(n+1));n++;}
    public static void main(String[] args){
        var a=parse(cells(0,0,0));var b=parse(cells(1,1,4));var c=parse(cells(2,2,0));var d=parse(cells(3,3,0));
        yes(a.wire().equals("V04_LINE_STRIP_READY;1;1"));
        yes(parse(cells(0,-1,0)).wire().equals("V04_LINE_STRIP_READY;1;0"));
        yes(a.movedRightTo(b,1)&&b.movedRightTo(c,2)&&c.movedRightTo(d,3));
        yes(!a.movedRightTo(c,2)&&!a.movedRightTo(parse(cells(0,1,0)),1));
        yes(!a.movedRightTo(parse(cells(1,0,0)),1)&&!a.movedRightTo(null,1));
        var shifted=new FlagStrip.Area(30,300,800,355);
        yes(!a.movedRightTo(FlagStrip.accept(shifted,window,cells(1,1,0)),1));
        var x=cell(1);
        yes(parse(change(1,new FlagStrip.Cell("AtlasPrimary",x.area(),false,false,true)))==null);
        yes(parse(change(1,new FlagStrip.Cell(x.label(),x.area(),true,false,true)))==null);
        yes(parse(change(1,new FlagStrip.Cell(x.label(),x.area(),false,true,true)))==null);
        yes(parse(change(1,new FlagStrip.Cell(x.label(),x.area(),false,false,false)))==null);
        yes(parse(change(1,new FlagStrip.Cell(x.label(),cell(0).area(),false,false,true)))==null);
        yes(parse(change(1,new FlagStrip.Cell(x.label(),new FlagStrip.Area(200,270,300,301),false,false,true)))==null);
        yes(parse(cells(-1,0,0))==null);
        yes(parse(cells(0,0,0).subList(0,3))==null);
        yes(FlagStrip.accept(new FlagStrip.Area(0,0,4097,640),window,cells(0,0,0))==null);
        System.out.println("V04_EXACT_FLAG_STRIP_GEOMETRY "+n+"/"+n);
    }
}
