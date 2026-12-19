"""Synthetic Type-4 list-refresh fixture, deliberately holding only the first resolver."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Event,Lock,Thread
from pathlib import Path
import json,runpy,time

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent/"v10-auto"
F=runpy.run_path(str(SOURCE/"type4-fixture.py"))
FIRST,SECOND,THIRD=F["CLIP"]
class Refused(ValueError):pass
def need(ok,label):
    if not ok:raise Refused("V10_REDRAW_"+label)

class Timeline(F["Receipt"]):
    def __init__(self):
        super().__init__()
        self.once_started=Event()
        self.bounded_release=Event()
        self.guard=Lock()
        self.first_at=None
        self.released_at=None
        self.third_at=None
        self.third_request=False
        self.duplicate=False
        self.early=False
        self.time_out=False
    def open_first(self):
        with self.guard:
            if self.first_at is not None:
                self.duplicate=True
                return False
            self.first_at=self.clock()
            self.once_started.set()
        if not self.bounded_release.wait(11.0):
            with self.guard:self.time_out=True
            return False
        with self.guard:
            return self.released_at is not None and not self.duplicate
    def baseline_then_release(self):
        with self.guard:
            need(self.first_at is not None and self.released_at is None and not self.time_out and
                 not self.duplicate and self.clock()-self.first_at<10.0,"RESOLVER_HOLD_EXPIRED")
            self.released_at=self.clock()
            self.bounded_release.set()
            return self.released_at
    def select_third(self):
        with self.guard:
            need(self.released_at is not None and not self.third_request and self.third_at is None and not self.early
                 and not self.duplicate and not self.time_out,"UNEXPECTED_THIRD")
            self.third_at=self.clock()
            return self.third_at
    def observe_third(self):
        with self.guard:
            if self.third_request:
                self.duplicate=True
                return False
            self.third_request=True
            if self.third_at is None:
                self.early=True
                return False
            return True
    def healthy(self):
        with self.guard:return not self.early and not self.duplicate and not self.time_out
    def abandon(self):
        # Early cancellation releases the worker, not the expanded body.
        self.bounded_release.set()

class Dynamic(F["Fixture"]):
    def __init__(self,vod,origin,video,journal):
        super().__init__(vod,origin,video)
        self.j=journal
        base=self.detail["list"][0]
        self.expanded=dict(base)
        one=base["vod_play_url"].split("#")
        need(len(one)==3,"BASE_LABELS")
        self.detail={**self.detail,"list":[{**base,"vod_play_url":one[0]}]}
    def route(self,value):
        pair=super().route(value)
        if pair is None:return None
        kind,mime,body,ranges=pair
        if kind=="play-1":
            if not self.j.open_first():return None
            data=json.loads(body)
            data["skips"]=[]
            data["list"]=[self.expanded]
            return kind,mime,self.wire(data),ranges
        if kind=="play-3" and not self.j.observe_third():return None
        # Episode two isn't selected in this journey. A request is not
        # an acceptable substitute for an exact key on the expanded third.
        if kind=="play-2":
            with self.j.guard:self.j.early=True
            return None
        return pair

@contextmanager
def run(vod,folder=SOURCE):
    videos=F["clips"](folder)
    with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as s:
        host,port=s.server_address
        need(host=="127.0.0.1","SERVER_SCOPE")
        name=f"http://{host}:{port}"
        journal=Timeline()
        s.fixture=Dynamic(vod,name,videos,journal);s.journal=journal
        thread=Thread(target=s.serve_forever,args=(.05,),daemon=True)
        thread.start()
        try:yield name,journal
        finally:
            journal.abandon()
            s.shutdown();thread.join(1)
            need(not thread.is_alive(),"SERVER_CLEANUP")
