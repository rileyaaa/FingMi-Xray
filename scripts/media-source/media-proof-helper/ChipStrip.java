package org.fingmi593.wholeproof;
import java.util.*;
/** Test-only window/scroll decision; no device or system service access. */
final class ChipStrip {
 record Seen(boolean foreground, boolean fullscreen, boolean panel, boolean strip,
             boolean target, boolean freshUnique, boolean right, boolean left, String fingerprint) {}
 enum Result {READY, SHOW_PANEL, RIGHT, LEFT, WAIT, NO_TARGET, WRONG_SURFACE, PRESS_UNSAFE, SCROLL_UNCONFIRMED, FINISHED}
 static final class Plan {
   // Acknowledged accessibility scrolls can still be animating on the next
   // poll. Leave time for a 500 ms viewport update and a stable follow-up.
   private static final long CONFIRM_MS=750;
   private String beforeScroll, shifted;
   private long acknowledgedAt;
   private boolean menu, leftPhase;
   private int rightMoves,leftMoves,idle;
   boolean awaitingScroll() {return beforeScroll!=null;}
   void acceptedScroll(Result direction,String viewport,long uptime) {
     if(awaitingScroll()||viewport==null||viewport.isEmpty()||
             (direction!=Result.RIGHT&&direction!=Result.LEFT))throw new IllegalStateException();
     if(direction==Result.RIGHT)rightMoves++;
     else leftMoves++;
     beforeScroll=viewport;
     shifted=null;
     acknowledgedAt=uptime;
   }
   Result next(Seen s,long uptime) {
     if(!s.foreground())return Result.WRONG_SURFACE;
     if(awaitingScroll()) {
       if(!s.panel()||!s.strip())return Result.WRONG_SURFACE;
       if(uptime<acknowledgedAt||uptime-acknowledgedAt>=CONFIRM_MS)return Result.SCROLL_UNCONFIRMED;
       String viewport=s.fingerprint();
       if(viewport==null||viewport.isEmpty()||beforeScroll.equals(viewport)) {
         shifted=null;
         return Result.WAIT;
       }
       // A newly revealed chip still goes through the caller's second fresh
       // handle check. Otherwise wait for a stable viewport before scrolling again.
       if(!s.target()&&!viewport.equals(shifted)) {
         shifted=viewport;
         return Result.WAIT;
       }
       beforeScroll=shifted=null;
     }
     if(!s.panel()) {
       if(!s.fullscreen())return Result.WRONG_SURFACE;
       if(menu){return ++idle<5?Result.WAIT:Result.NO_TARGET;}
       menu=true;return Result.SHOW_PANEL;
     }
     if(!s.strip())return ++idle<5?Result.WAIT:Result.WRONG_SURFACE;
     if(s.target())return s.freshUnique()?Result.READY:Result.PRESS_UNSAFE;
     if(s.fingerprint()==null||s.fingerprint().isEmpty())return ++idle<5?Result.WAIT:Result.WRONG_SURFACE;
     idle=0;
     if(!leftPhase&&s.right()&&rightMoves<4)return Result.RIGHT;
     leftPhase=true;
     if(s.left()&&leftMoves<4)return Result.LEFT;
     return Result.NO_TARGET;
   }
 }
}
