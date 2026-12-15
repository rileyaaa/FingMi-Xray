package org.fingmi593.wholeproof;
import java.util.List;
/** Pure hard gate for the helper, not production. An active/focused outside overlay blocks all clicks. */
final class ForegroundWindow {
  record Candidate<T>(int id, int layer, boolean engaged, boolean app, boolean target, T root) {}
  record Ready<T>(T root, String status, int id) {}
  static <T> Ready<T> pick(T activeRoot, int activeId, boolean rootOwned, List<Candidate<T>> windows){
    Candidate<T> found=null;
    for(Candidate<T> w:windows){
      if(!w.app()||!w.target()||!w.engaged()||w.root()==null)continue;
      if(found!=null)return new Ready<>(null,"TARGET_WINDOW_AMBIGUOUS",-1);
      found=w;
    }
    if(found==null)return new Ready<>(null,rootOwned?"TARGET_ROOT_UNCORROBORATED":"NO_ACTIVE_TARGET",-1);
    for(Candidate<T> w:windows){
      if(w.id()==found.id())continue;
      if(w.engaged() && w.layer()>=found.layer() && (!w.target()||w.root()==null||!w.app()))
        return new Ready<>(null,"FOREGROUND_OCCLUDED",-1);
    }
    if(activeRoot!=null&&(!rootOwned||activeId!=found.id()))
      return new Ready<>(null,"ACTIVE_ROOT_MISMATCH",-1);
    return new Ready<>(activeRoot!=null?activeRoot:found.root(),activeRoot!=null?"ACTIVE_TARGET":"TARGET_WINDOW_FALLBACK",found.id());
  }
}
