package org.fingmi593.wholeproof;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

final class ScaleDpadHost {
  static int checks;
  static ScaleDpad.Row frame(String focus,String...ids){
    var result=new ArrayList<ScaleDpad.Leaf>();
    for(int i=0;i<ids.length;i++)
      result.add(new ScaleDpad.Leaf(ids[i],i*90, i*90+75,ids[i].equals(focus),true,true));
    return new ScaleDpad.Row("wnd00:root",1,"strip:143",0,900,result);
  }
  static ScaleDpad.Row alter(ScaleDpad.Row f,Object root,int wnd,Object row,int lo,int hi,List<ScaleDpad.Leaf> leaves){
    return new ScaleDpad.Row(root,wnd,row,lo,hi,leaves);
  }
  static void check(boolean ok){if(!ok)throw new AssertionError("#"+checks);checks++;}
  public static void main(String[] a){
    var f=frame("replay","replay","repeat","speed","scale","text","audio","video");
    var m=ScaleDpad.before(f,f);
    check(m.key()==ScaleDpad.Key.RIGHT&&m.next().equals("repeat"));
    var second=frame("repeat","replay","repeat","speed","scale","text","audio","video");
    check(ScaleDpad.advanced(f,second,second,m));
    var scrolled=frame("repeat","reset","replay","repeat","speed","scale","text","audio","video");
    check(ScaleDpad.advanced(f,scrolled,scrolled,m));
    var forth=frame("scale","speed","scale","text");
    check(ScaleDpad.before(forth,forth).key()==ScaleDpad.Key.CENTER);
    var back=frame("text","speed","scale","text","audio");
    check(ScaleDpad.plan(back).key()==ScaleDpad.Key.LEFT&&ScaleDpad.plan(back).next().equals("scale"));
    var onscreen=frame("replay","player","decoder","replay","repeat","speed");
    check(ScaleDpad.plan(onscreen).next().equals("repeat"));
    check(!ScaleDpad.advanced(f,forth,forth,m));
    check(!ScaleDpad.advanced(f,second,scrolled,m));
    check(!ScaleDpad.advanced(f,f,f,m));
    check(!ScaleDpad.advanced(f,second,second,ScaleDpad.plan(forth)));
    for(var wrong:List.of(
        frame("speed","reset","replay","repeat","speed"),
        frame("scale","player","scale","unverified_future"),frame("bad","player","speed","scale"),
        frame("text","player","text","audio"),frame("scale","audio","scale"),
        frame("text","scale","text","text","audio"), frame("scale","video","scale"),
        alter(second,"other",1,"strip:143",0,900,second.leaves()),
        alter(second,second.root(),42,second.rowToken(),0,900,second.leaves()),
        alter(second,second.root(),1,"new strip",0,900,second.leaves()),
        alter(second,second.root(),1,second.rowToken(),0,901,second.leaves())
    )){
      check(!ScaleDpad.advanced(f,wrong,wrong,m));
      check(ScaleDpad.before(f,wrong)==null);
    }
    var dis=new ScaleDpad.Leaf("scale",90,150,true,false,true);
    var no=alter(forth,forth.root(),1,forth.rowToken(),0,900,List.of(forth.leaves().get(0),dis,forth.leaves().get(2)));
    check(ScaleDpad.before(no,no)==null);
    var collision=new ScaleDpad.Leaf("scale",40,150,true,true,true);
    no=alter(forth,forth.root(),1,forth.rowToken(),0,900,List.of(forth.leaves().get(0),collision,forth.leaves().get(2)));
    check(ScaleDpad.before(no,no)==null);
    check(ScaleDpad.before(forth,second)==null);
    System.out.println("P05_SCALE_DPAD_HOST "+checks+"/"+checks+"; exact control role/focus/owner, no Android keys");
  }
}
