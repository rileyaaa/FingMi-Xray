"""Bounded V09 detail-only experiment using an ordinary, finite unavailable-media response."""
from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from http.server import ThreadingHTTPServer
from dataclasses import dataclass,field
import threading

P=Path(__file__).resolve().parent
BASE=P
A=run_path(str(BASE/"detail-tail.py"))
WIRE=A["WIRE"]; F=A["F"]; O=A["OLD"]; need=A["need"]
STEPS=("V09_OWNED_FIELDS_AFTER_FINITE_MEDIA_RESPONSE","V09_OWNED_SYNOPSIS_AND_RELEASE")

@dataclass
class Ledger(A["Ledger"]):
    missing: list = field(default_factory=list)
    def finite(self):
        with self.lock:
            if self.fault:raise ValueError(self.fault)
            return (self.hold_detail is False and self.release_at is None and not self.media and
                    self.selection is not None and 1<=len(self.missing)<=6 and
                    all(self.selection<=self.done.get("detail",-1)<=start<=end<=self.clock()
                        for start,end in self.missing))
    def before(self,a,b):
        with self.lock:
            return self.finite() and any(end<=a<b for _,end in self.missing) and self.ordered("detail",a,b)

class FirstUnavailable(A["Server"]):
    def route(self,head=False):
        if self.path in A["CLIPS"][1:]:
            # An unexpected next episode is not equivalent to the owned
            # first-clip error. Keep the usual finite HTTP response, but
            # never let its request precede a positive detail receipt.
            self.server.j.mark_fault("V09_DETAIL_COMPETING_EPISODE")
        return super().route(head=head)

    def clip(self,j,start,head):
        # Reuses exact ordinary package route, input limits, request ordering,
        # and selected first episode authorization. No body is held or released.
        if head:
            self.output(404,b"",head=True)
            return
        with j.lock:
            if len(j.missing)>=6:
                j.mark_fault("V09_DETAIL_FINITE_REQUEST_BOUND")
                self.output(409,b"");return
            if self.output(404,b""):
                j.missing.append((start,j.clock()))
            else:j.mark_fault("V09_DETAIL_FINITE_CLOSED")

@contextmanager
def fixture(poster):
    need(type(poster) is bytes and poster.startswith(b"\x89PNG\r\n\x1a\n") and len(poster)<=4096,
         "V09_DETAIL_FINITE_POSTER_PIN")
    with ThreadingHTTPServer(("127.0.0.1",0),FirstUnavailable) as s:
        s.j=Ledger(); s.poster=poster
        t=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True);t.start()
        try:yield "http://127.0.0.1:"+str(s.server_port),s.j
        finally:
            s.j.retire()
            s.shutdown()
            t.join(1)
            need(not t.is_alive(),"V09_DETAIL_FINITE_SERVER_CLEANUP")

def trial(d,j,stopped,emit):
    need(type(j) is Ledger and j.hold_detail is False and callable(stopped) and callable(emit),
         "V09_DETAIL_FINITE_SCOPE")
    search,collect,video=A["select_owned_video"](d,j)
    target=("VideoActivity",video)
    d.until(j.finite,"V09_DETAIL_FINITE_GET_NOT_WITNESSED",12)
    need(d.token()==target,"V09_DETAIL_FINITE_OWNER_CHANGED")
    title,_,episodes=F["DETAILS"]["south"]
    first,last=d.pair(lambda:O["detail"](d),win=video,stage="DETAIL",
                      data=(title,F["SITES"][1],O["ACTOR"],O["DIRECTOR"],episodes))
    need(j.before(first.at,last.at) and d.token()==target,"V09_DETAIL_FINITE_ORDER_OR_OWNER")
    emit(STEPS[0])
    need(d.synopsis("south",video) is True and d.token()==target and j.finite(),
         "V09_DETAIL_FINITE_SYNOPSIS_OWNER")
    home=A["finish_owned_video"](d,j,search,collect,video,stopped)
    # An outer runner still has to verify stock cleanup; no playable clip fact here.
    return home,STEPS[-1]
