package org.fingmi593.wholeproof;

import java.util.List;
import java.util.Set;
import java.util.HashSet;

/** Plans at most one standard key in the known owned Leanback VOD control strip. */
final class ScaleDpad {
  // view_control_vod_action.xml 027b64f7...
  static final List<String> ORDER=List.of("next","prev","parse","player","fingmiXray","decoder","reset","replay",
      "repeat","speed","scale","text","audio","video","danmaku","edition","chapter","disc_menu","opening","ending");
  static final String TARGET="scale";
  enum Key { LEFT, RIGHT, CENTER }
  record Leaf(String id,int lo,int hi,boolean focused,boolean enabled,boolean actionable) {}
  record Row(Object root,int window,Object rowToken,int lo,int hi,List<Leaf> leaves) {
    Row {
      leaves=List.copyOf(leaves);
    }
  }
  record Move(Key key,String from,String next) {}

  static Move plan(Row row) {
    if(row==null||row.root()==null||row.window()<0||row.rowToken()==null
        ||row.lo()<0||row.hi()-row.lo()<80||row.leaves().size()>ORDER.size())return null;
    var leaves=row.leaves();
    Leaf active=null;
    int previous=-1, rightEdge=row.lo();
    Set<String> present=new HashSet<>();
    for(Leaf node:leaves){
      int ix=ORDER.indexOf(node.id());
      if(!present.add(node.id())||ix<=previous||node.lo()<rightEdge||node.hi()<=node.lo()
          ||node.hi()>row.hi())return null;
      previous=ix;rightEdge=node.hi();
      if(node.focused()){
        if(active!=null||!node.enabled()||!node.actionable())return null;
        active=node;
      }
    }
    if(active==null)return null;
    if(active.id().equals(TARGET))return new Move(Key.CENTER,TARGET,TARGET);
    boolean right=ORDER.indexOf(active.id())<ORDER.indexOf(TARGET);
    int here=leaves.indexOf(active),into=here+(right?1:-1);
    if(into<0||into>=leaves.size())return null; // an offscreen branch isn't evidence to send another key
    var next=leaves.get(into);
    if(!next.enabled()||!next.actionable()
        ||right&&ORDER.indexOf(next.id())>ORDER.indexOf(TARGET)
        ||!right&&ORDER.indexOf(next.id())<ORDER.indexOf(TARGET))return null;
    return new Move(right?Key.RIGHT:Key.LEFT,active.id(),next.id());
  }

  /** Two identical immediately observed frames authorize one key; not an input sender. */
  static Move before(Row one,Row two) {
    return one!=null&&one.equals(two)?plan(two):null;
  }

  static boolean advanced(Row before,Row one,Row two,Move sent) {
    if(sent==null||sent.key()==Key.CENTER||before==null||one==null||!one.equals(two)
        ||!before.root().equals(two.root())||before.window()!=two.window()
        ||!before.rowToken().equals(two.rowToken())||before.lo()!=two.lo()||before.hi()!=two.hi()
        ||!sent.equals(plan(before)))return false;
    return two.leaves().stream().filter(Leaf::focused).count()==1
        &&two.leaves().stream().anyMatch(l->l.focused()&&l.enabled()&&l.actionable()
               &&l.id().equals(sent.next())&&l.lo()>=two.lo()&&l.hi()<=two.hi())
        &&plan(two)!=null;
  }
}
