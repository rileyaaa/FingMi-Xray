"""Temporal witness for a known programme drawer with a normal 5s UI lifetime."""
from dataclasses import dataclass
import math

HIDE_SECONDS=5.0
# The command/key was delivered sometime between these host monotonic
# stamps. Use the earliest possible expiry for a positive panel observation.
READ_MARGIN=.18
MIN_READ=1.0

@dataclass(frozen=True)
class Drawer:
    started:float
    acknowledged:float

    @classmethod
    def checked(cls,start,ack):
        values=(start,ack)
        if (not all(type(n) in (float,int) and math.isfinite(n) for n in values) or
                not 0.0<start<=ack<=start+2.0):
            return None
        return cls(start,ack)

    def earlier_expiry(self):return self.started+HIDE_SECONDS
    def guaranteed_expiry(self):return self.acknowledged+HIDE_SECONDS
    def read_time(self,now):
        remaining=self.earlier_expiry()-now-READ_MARGIN
        return min(remaining,4.) if remaining>=MIN_READ else None

def observe_late(*,window,before,unblock,wait_old,read_rows,read_player,clock,need):
    # The B timeline pair was sampled *before* opening the B guide so
    # the normal 5s timeout is not spent on preconditions. Panel proof
    # always comes from two stable UI nodes returned inside read_rows.
    now=clock()
    need(isinstance(window,Drawer) and before[-1].at<=window.started and
         window.acknowledged<=now and window.read_time(now) is not None,
         "GUIDE_LATE_B_PRE_RELEASE_PANEL_BUDGET")
    release=now
    unblock()
    observed=wait_old(release)
    need(observed is not None,"GUIDE_LATE_OLD_RESPONSE_OR_CANCEL_UNWITNESSED")
    expiry=window.earlier_expiry()
    now=clock()
    # Never use a cached, late or newly reopened programme snapshot to
    # credit an uninterrupted before/after observation.
    budget=window.read_time(now)
    if budget is None:
        expired=now>=window.guaranteed_expiry() and read_player()
        need(False,"GUIDE_LATE_B_AFTER_DRAWER_WINDOW_CLOSED" if expired
             else "GUIDE_LATE_B_AFTER_PANEL_BUDGET")
    sample=read_rows(budget)
    after=clock()
    if not sample or after>=expiry:
        expired=after>=window.guaranteed_expiry() and read_player()
        need(False,"GUIDE_LATE_B_AFTER_DRAWER_WINDOW_CLOSED" if expired
             else "GUIDE_LATE_B_AFTER_PROGRAMME_UNWITNESSED")
    return release,after

def await_normal_close(drawer,after,*,read_player,wait_hidden,clock,need):
    # Let the product's normal timer close this panel. Calling Back while its
    # visibility can change would conflate panel dismissal with app exit.
    need(after<=clock(),"GUIDE_LATE_B_EXIT_CLOCK")
    def naturally_hidden():
        return clock()>=drawer.guaranteed_expiry() and read_player()
    need(wait_hidden(naturally_hidden),"GUIDE_LATE_B_EXIT_PLAYER_UNWITNESSED")
