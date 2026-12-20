package org.fingmi593.audiofocus;

import android.graphics.Rect;
import java.util.ArrayList;
import java.util.List;

/** Local JVM checks of the production candidate's pure UI projection. */
public final class FocusUiCases {
    private static final Rect SCREEN=new Rect(0,0,1920,1080);
    private static FocusUi.Node n(String role,String text,int parent,boolean focus,boolean c,Rect b) {
        return new FocusUi.Node(role,text,parent,focus,c,b);
    }
    private static FocusUi.Node rectangle(String role,String text,int p,boolean f,boolean c,int l,int t,int r,int b){
        return n(role,text,p,f,c,new Rect(l,t,r,b));
    }
    private static List<FocusUi.Node> detail(int mode) {
        return List.of(n("", "",-1,false,false,SCREEN),
                  rectangle("video","",0,mode==0,true,12,15,680,405),
                  rectangle("player","",1,false,false,12,15,680,405),
                  rectangle("name","TITLE",0,false,false,710,18,900,55),
                  rectangle("flag","",0,false,false,13,412,1800,448),
                  rectangle("","",4,mode==1,true,15,415,500,442),
                  rectangle("text","LINE",5,false,false,20,420,420,440),
                  rectangle("episode","",0,false,false,13,482,1800,519),
                  rectangle("","",7,mode==2,true,15,485,510,514),
                  rectangle("text",mode==3?"OTHER":"EP",8,false,false,17,490,411,510));
    }
    private static List<FocusUi.Node> full(int mode) {
        ArrayList<FocusUi.Node> a=new ArrayList<>(List.of(n("","",-1,false,false,SCREEN),
              n("video","",0,mode==0,true,SCREEN),n("player","",1,false,false,SCREEN)));
        if(mode!=0) {
            a.add(rectangle("control","",1,false,false,0,870,1920,1079));
            a.add(rectangle("action","",3,false,false,0,980,1809,1045));
            a.add(rectangle("player",mode==2?"":"EXO",mode==3?0:4,true,true,160,982,245,1040));
            a.add(rectangle("video","",mode==4?0:4,false,true,270,982,350,1040));
            if(mode==5)a.add(rectangle("player","EXO",4,false,true,360,982,402,1040));
            if(mode==6)a.add(rectangle("","",3,true,true,360,982,402,1040));
        }
        return a;
    }
    private static void check(List<FocusUi.Node> nodes,String expected){
        String actual=FocusUi.form(nodes,SCREEN);
        if(expected==null?actual!=null:!expected.equals(actual))throw new AssertionError(actual+" != "+expected);
    }
    public static void main(String[] args){
        check(detail(0),"PREVIEW");check(detail(1),"LINE");check(detail(2),"EPISODE");check(detail(3),null);
        check(full(0),"FULL");check(full(1),"RAIL_EXO");check(full(2),"RAIL_OTHER");check(full(3),null);
        check(full(4),null);check(full(5),null);check(full(6),null);
        System.out.println("P06_EXACT_JAVA_STOCK_SHAPES 11/11; no Android");
    }
}
