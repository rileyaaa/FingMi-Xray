package org.fingmi593.wholeproof;
import java.util.*;
/** Test-only window/scroll decision; no device or system service access. */
final class ChipStrip {
 record Seen(boolean foreground, boolean fullscreen, boolean panel, boolean strip,
             boolean target, boolean freshUnique, boolean right, boolean left, String fingerprint) {}
 enum Result {READY, SHOW_PANEL, RIGHT, LEFT, WAIT, NO_TARGET, WRONG_SURFACE, PRESS_UNSAFE, FINISHED}
 static final class Plan {
   String prior;
   boolean menu;
   boolean leftPhase;
   int rightMoves,leftMoves,idle;
   Result next(Seen s) {
     if(!s.foreground())return Result.WRONG_SURFACE;
     if(!s.panel()) {
       if(!s.fullscreen())return Result.WRONG_SURFACE;
       if(menu){return ++idle<5?Result.WAIT:Result.NO_TARGET;}
       menu=true;return Result.SHOW_PANEL;
     }
     if(!s.strip())return ++idle<5?Result.WAIT:Result.WRONG_SURFACE;
     if(s.target())return s.freshUnique()?Result.READY:Result.PRESS_UNSAFE;
     if(s.fingerprint()==null||s.fingerprint().isEmpty())return ++idle<5?Result.WAIT:Result.WRONG_SURFACE;
     if(s.fingerprint().equals(prior)&&++idle<2)return Result.WAIT;
     if(s.fingerprint().equals(prior))leftPhase=true;
     idle=0;
     prior=s.fingerprint();
     if(!leftPhase && s.right() && rightMoves<4){rightMoves++;return Result.RIGHT;}
     leftPhase=true;
     if(s.left()&&leftMoves<4){leftMoves++;return Result.LEFT;}
     return Result.NO_TARGET;
   }
 }
}
