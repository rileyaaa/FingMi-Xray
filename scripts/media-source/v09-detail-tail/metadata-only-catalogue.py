"""Normal catalogue detail for a listed title whose provider advertises no playable episode."""
from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qsl
from dataclasses import dataclass
import threading

D=Path(__file__).resolve().parent
A=run_path(str(D/"detail-tail.py"))
F,O,W=A["F"],A["OLD"],A["WIRE"]
N=O["N"]
TITLE,DESCRIPTION,EPISODES=F["DETAILS"]["south"]
DATA=(TITLE,F["SITES"][1],O["ACTOR"],O["DIRECTOR"],"CATALOGUE_NO_EPISODES")
STEPS=("V09_METADATA_ONLY_OWNED_FIELDS","V09_METADATA_ONLY_SYNOPSIS_AND_RELEASE")

def need(ok,reason):
    if not ok:raise ValueError("V09_METADATA_ONLY_"+reason)

@dataclass
class Ledger(A["Ledger"]):
    exact_body:bool=False

    def no_play(self):
        with self.lock:
            if self.fault is not None:raise ValueError(self.fault)
            return (self.exact_body and self.selection is not None and
                    self.selection<=self.start.get("detail",-1)<=self.done.get("detail",-1)<=self.clock()
                    and not self.media and not self.media_attempts and self.release_at is None and not self.hold_detail)

class Unlisted(A["Server"]):
    def route(self,head=False):
        try:url=urlsplit(self.path)
        except ValueError:return super().route(head=head)
        if self.path in A["CLIPS"] or url.path.endswith(".mp4"):
            # No actual media URL exists in the record. A request is a failure,
            # never the expected empty/404 condition of the earlier run.
            self.server.j.mark_fault("V09_METADATA_ONLY_UNEXPECTED_MEDIA")
            return self.output(404,b"",head=head)
        return super().route(head=head)

    def output(self,code,body,mime="application/json",*,headers=None,head=False):
        url=urlsplit(self.path)
        if code==200 and not head and url.path=="/v09/1":
            try:fields=parse_qsl(url.query,strict_parsing=True,keep_blank_values=True,max_num_fields=4)
            except ValueError:fields=()
            if len(fields)==2 and dict(fields)==A["DETAIL"]:
                j=self.server.j
                with j.lock:
                    need(not j.exact_body and j.selection is not None and
                         j.start.get("detail",0)>=j.selection,"DETAIL_BOUNDARY")
                    card=F["card"](f"http://127.0.0.1:{self.server.server_port}",F["SAME_TITLE"],1,kind="south")
                    for key in ("vod_play_url","vod_play_from","vod_play_server","vod_play_note"):
                        card.pop(key,None)
                    card.update(vod_actor=O["ACTOR"],vod_director=O["DIRECTOR"])
                    j.exact_body=super().output(code,F["bytes_of"](F["rows"](card)),mime,headers=headers,head=head)
                    return j.exact_body
        return super().output(code,body,mime,headers=headers,head=head)

@contextmanager
def fixture(poster):
    need(type(poster) is bytes and poster.startswith(b"\x89PNG\r\n\x1a\n") and len(poster)<=4096,"POSTER")
    with ThreadingHTTPServer(("127.0.0.1",0),Unlisted) as s:
        s.j=Ledger();s.poster=poster
        t=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True);t.start()
        try:yield "http://127.0.0.1:"+str(s.server_port),s.j
        finally:
            s.j.retire();s.shutdown();t.join(1)
            need(not t.is_alive(),"SERVER_CLEANUP")

def fields(d):
    read=d.snap("VideoActivity")
    if read is None:return None
    win,nodes=read
    name,site,content=(N["resource"](nodes,n) for n in ("name","site","content"))
    if any(n is None for n in (name,site,content)) or N["named"](name)!=TITLE or not (
        N["seen_site"](N["named"](site),F["SITES"][1]) and N["focusable"](content)):
        return None
    if not O["field"](nodes,"actor",O["ACTOR"],("Actor: ","演員：","演员：")) or not O["field"](
        nodes,"director",O["DIRECTOR"],("Director: ","導演：","导演：")):
        return None
    lists=[n for n in nodes if N["ident"](n) in ("flag","episode") and N["shown"](n)]
    if (len(lists)>2 or len({N["ident"](n) for n in lists})!=len(lists)
            or any(N["ident"](v) in ("text","name") and N["shown"](v) and N["named"](v)
                   for p in lists for v in N["children"](p))):
        return None
    return win,DATA

def trial(d,j,stopped,emit):
    need(type(j) is Ledger and callable(stopped) and callable(emit),"SCOPE")
    search,collect,video=A["select_owned_video"](d,j)
    target=("VideoActivity",video)
    need(j.no_play() and d.token()==target,"DETAIL_NO_PLAY_ORDER")
    first,last=d.pair(lambda:fields(d),win=video,stage="DETAIL",data=DATA)
    need(j.no_play() and j.ordered("detail",first.at,last.at) and d.token()==target,"DETAIL_NO_PLAY_WINDOW")
    emit(STEPS[0])
    need(d.synopsis("south",video) is True and d.token()==target and j.no_play(),"SYNOPSIS_OWNER")
    home=A["finish_owned_video"](d,j,search,collect,video,stopped)
    need(j.no_play(),"EXIT_NO_PLAY")
    return home,STEPS[-1]
