package org.fingmi593.l05proof;

import java.util.ArrayList;
import java.util.List;
import static org.fingmi593.l05proof.L05Facts.*;

final class FactsTest {
    static int tests;
    static final int W=4, ACTION=CLICK|ON|ENABLED, CH=ACTION|LONG;
    static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);tests++;}
    static Node node(String id,String text,int parent,int bits){return new Node(id,text,parent,W,bits);}
    static ArrayList<Node> north(){
        return new ArrayList<>(List.of(
            node("","",-1,0),node("video","",0,ON|ENABLED),node("player","",1,0),
            node("recycler","",0,0),node("group","",3,0),
            node("","",4,ACTION),node("name","K",5,0),
            node("","",4,ACTION|SELECTED),node("name","N",7,0),
            node("","",4,ACTION),node("name","S",9,0),
            node("channel","",3,0),
            node("","",11,CH|FOCUS|SELECTED),node("name","T",12,0),node("number","11",12,0),
            node("","",11,CH),node("name","A",15,0),node("number","12",15,0)));
    }
    static Observation observe(List<Node> n){return L05Facts.observe(new Frame(W,n));}
    static void falseDrawer(int edit,Node n,String why){
        var all=north();all.set(edit,n);check(observe(all)==null,why);
    }
    public static void main(String[] args){
        var good=observe(north());
        check(good!=null&&good.wire().equals("DRAWER,T11,N,7,3,1"),"normal live row shape");
        falseDrawer(13,node("name","?",12,0),"unknown station");
        falseDrawer(14,node("number","21",12,0),"same label wrong number");
        falseDrawer(14,node("number","11",15,0),"same label different owner");
        falseDrawer(13,new Node("name","T",12,W+1,0),"foreign window");
        falseDrawer(9,node("","",4,ACTION|FOCUS),"two input focuses");
        falseDrawer(9,node("","",4,ACTION|SELECTED),"two selected groups");
        falseDrawer(12,node("","",11,ACTION|FOCUS|SELECTED),"long target is not long-clickable");
        falseDrawer(12,node("","",11,CH|SELECTED),"focus absent");
        falseDrawer(13,node("name","T",13,0),"own parent cycle");
        var mixed=north();mixed.add(node("epgData","",3,0));
        check(observe(mixed)==null,"guide may not be confused with channel drawer");
        var full=List.of(node("","",-1,0),node("video","",0,ON|FOCUS|ENABLED),node("player","",1,0));
        check("FULL".equals(observe(full).state()),"normal fullscreen");
        var rail=List.of(node("","",-1,0),node("video","",0,0),node("player","",1,0),
            node("control","",1,0),node("config","",3,ACTION|FOCUS),node("home","",3,ACTION),node("player","",3,ACTION));
        check(observe(rail)!=null&&observe(rail).focus().equals("CONFIG"),"player and player setting may share id");
        var chooser=new ArrayList<>(List.of(node("","",-1,0),node("recycler","",0,0),node("","",1,0),
            node("text","PA",2,ACTION|FOCUS),node("","",1,0),node("text","PB",4,ACTION)));
        check(observe(chooser)!=null&&observe(chooser).wire().equals("SOURCE,PA,X,3,0,0"),"owned two fixture sources");
        chooser.set(5,node("text","PA",4,ACTION));
        check(observe(chooser)==null,"duplicate provider may not activate");
        check(label("user URL") .equals("?")&&finiteId("unknown") .equals(""),"not emitting unknown content");
        System.out.println("L05_JAVA_OWNED_ROLE_SHAPES "+tests+"/"+tests+" host fixture; Android NOT_RUN");
    }
}
