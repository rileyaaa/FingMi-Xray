"""Owned, local-only type-4 subtitle fixtures; ordinary catalogue media only."""
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

MEDIA = ('/atlas-sub-ep01.mp4', '/atlas-sub-ep02.mp4')
SRT = ('/atlas-sub-ep01.srt', '/atlas-sub-ep02.srt')
FLAGS = 'AtlasFixture'
MIME = 'application/x-subrip'
TITLE = ('Atlas Episode One', 'Atlas Episode Two', 'Atlas Episode Three')
UNOPENED = '/atlas-sub-unopened.mp4'
PINS=((12139,'a9f1af5206b1e762e43c4a7ab45218c8380a961bbb39cd5f1e8344c453d0dfe4'),
      (27184,'392eccb303def67baa34f631e9d7cd3ff0feb89c7e80d0fbf0c06c00055c487b'))
# Keep the original embedded-cue fixture's bands intact. This is new
# outside-file evidence for type-4 playerContent, not a substitute.
# During the old E01 cue's active band, the new video must have no glyph.
# A later valid E02 cue cannot cover up an incorrectly retained old track.
PHASES=(("SRT_E02_LEAD",16000,21500,"CUEEMPTY"),
        ("SRT_E02_ACTIVE",51000,61000,"CUEOVERLAY"),
        ("SRT_E02_TAIL",73000,80500,"CUEEMPTY"))


def cue(index):
    if type(index) is not int or index not in (0,1):
        raise ValueError("SIDECAR_EPISODE")
    # E01 has a different timing and literal caption. E02 keeps existing
    # archived fixture's colored marker frame and uses only this separate SRT.
    return (b"1\n00:00:13,000 --> 00:00:26,000\nFIRST\n\n",
            b"1\n00:00:43,000 --> 00:01:05,000\nATLAS\n\n")[index]


def attest_video(data,index):
    if type(index) is not int or index not in (0,1):
        raise ValueError("SIDECAR_EPISODE")
    count,pin=PINS[index]
    if (type(data) is not bytes or len(data)!=count or
            data[4:8]!=b"ftyp" or sha256(data).hexdigest()!=pin):
        raise ValueError("SIDECAR_VIDEO_ATTESTATION")
    return data


@dataclass(frozen=True)
class Response:
    phase: str
    mime: str
    body: bytes
    seekable: bool=False


class Fixture:
    def __init__(self,vod,origin,first_video,second_video,mkv):
        self.origin=origin
        self.vod=vod
        self.video=(attest_video(first_video,0),attest_video(second_video,1))
        self.base=vod["Fixture"](origin,self.video[0],mkv,vod["synthetic_poster"]())
        self.api=vod["API"]
        self.config=vod["CONFIG"]
        self.entry={**self.base.detail,
                    "vod_play_url":"#".join(title+"$"+origin+path for title,path in zip(TITLE,(*MEDIA,UNOPENED)))}
        self.players=tuple(vod["wire"]({"parse":0,"playUrl":"","url":origin+p,
                         "subs":[{"name":name,"url":origin+s,"lang":"eng","format":MIME}]})
                       for p,s,name in zip(MEDIA,SRT,("Atlas First SRT","Atlas Second SRT")))

    def route(self,path):
        # Do not extend this routine into a passthrough to arbitrary files.
        if type(path) is not str or len(path)>512 or not path.startswith("/") or path.startswith("//"):
            return None
        try:
            url=urlsplit(path)
            pairs=parse_qsl(url.query,keep_blank_values=True,strict_parsing=True,max_num_fields=4)
        except ValueError:
            return None
        if url.scheme or url.netloc or url.fragment or len(dict(pairs))!=len(pairs):
            return None
        query=dict(pairs)
        wire=self.vod["wire"]
        if url.path==self.config and not query:
            return Response("config","application/json",wire({"sites":[{"key":"atlas593",
                 "name":self.vod["SOURCE"],"type":4,"api":self.origin+self.api}]}))
        if url.path==self.api:
            if query=={"filter":"true"}:
                return Response("home","application/json",wire(self.base.rows))
            # SiteApi's exact Android Base64.URL_SAFE | NO_WRAP of "{}".
            if query=={"ac":"detail","t":"1","pg":"1","ext":"e30="}:
                return Response("category","application/json",wire(self.base.category))
            if query=={"ac":"detail","ids":"atlas-series"}:
                return Response("detail","application/json",wire({**self.base.rows,"list":[self.entry]}))
            for n,p in enumerate(MEDIA):
                if query=={"play":self.origin+p,"flag":FLAGS}:
                    return Response("play"+str(n+1),"application/json",self.players[n])
            return None
        if not query:
            for n,(p,s) in enumerate(zip(MEDIA,SRT)):
                if url.path==p:
                    return Response(p,"video/mp4",self.video[n],True)
                if url.path==s:
                    return Response(s,MIME,cue(n),True)
            if url.path in (self.vod["POSTER"],self.vod["CATEGORY_POSTER"]):
                got=self.base.route(path)
                return Response(*got) if got else None
        return None


class EpisodeGate:
    """Near a normal TV key, count exact complete new play/body/SRT evidence.

    Server callbacks take starts prior to sending bytes and finishes only
    after real flush. The caller still needs exact stock UI/session, cue
    milestones and remote Back/stop; raw HTTP alone is never a case pass.
    """
    def __init__(self):
        self.lock=Lock()
        self.start_order=[]
        self.completes=set()
        self.spans={}
        self.armed=False
        self.acked=False
        self.bad=False

    def warm_first(self):
        with self.lock:
            return bool(set(("play1",MEDIA[0],SRT[0]))<=self.completes) and not self.bad

    def arm(self,exact_owned_first,exact_next_focus,*,preload_off):
        with self.lock:
            if (self.armed or self.bad or preload_off is not True or exact_owned_first is not True or exact_next_focus is not True or
                    not {"play1",MEDIA[0],SRT[0]}<=self.completes):
                return False
            self.armed=True
            self.completes.clear()
            self.spans.clear()
            return True

    def key_ack(self,status):
        with self.lock:
            if not self.armed or self.acked or status is not True:
                self.bad=True
                return False
            self.acked=True
            return True

    def started(self,phase):
        with self.lock:
            if phase not in ("play1","play2",*MEDIA,*SRT):
                return None
            second=phase in ("play2",MEDIA[1],SRT[1])
            if second!=self.armed or (phase in (MEDIA[int(second)],SRT[int(second)]) and
                                      "play"+str(int(second)+1) not in self.completes):
                self.bad=True
            # Object identity prevents stale/out-of-turn completion.
            ticket=object()
            self.start_order.append((ticket,phase,self.armed))
            if len(self.start_order)>96:
                self.bad=True
                self.start_order.pop(0)
            return ticket

    def completed(self,ticket,*,full=False,span=None):
        with self.lock:
            if ticket is None:
                return
            for i,(active,phase,after) in enumerate(self.start_order):
                if active is ticket:
                    self.start_order.pop(i)
                    if after!=self.armed:
                        self.bad=True
                    elif full is True and span is None:
                        self.completes.add(phase)
                    elif span is not None:
                        low,high,total=span
                        expected=(PINS[MEDIA.index(phase)][0] if phase in MEDIA else
                                  len(cue(SRT.index(phase))) if phase in SRT else 0)
                        if not (type(low) is type(high) is type(total) is int and
                                0<=low<high<=total==expected and full is False):
                            self.bad=True
                            return
                        parts=self.spans.setdefault(phase,[])
                        if len(parts)>=96:
                            self.bad=True
                            return
                        parts.append((low,high))
                        merged=[]
                        for a,b in sorted(parts):
                            if merged and a<=merged[-1][1]:
                                x,y=merged[-1]
                                merged[-1]=(x,max(y,b))
                            else:
                                merged.append((a,b))
                        self.spans[phase]=merged
                        if merged==[(0,total)]:
                            self.completes.add(phase)
                    return
            self.bad=True

    def delivered_second(self):
        with self.lock:
            return (self.armed and self.acked and not self.bad and
                    {"play2",MEDIA[1],SRT[1]}<=self.completes)

    def final(self,*,title_advance,lead,active,tail,normal_release):
        with self.lock:
            return (self.armed and self.acked and not self.bad and
                    {"play2",MEDIA[1],SRT[1]}<=self.completes and
                    all(b is True for b in (title_advance,lead,active,tail,normal_release)))


def owned_handler(vod):
    # Base Handler bounds range handling, no prints, and counts only an
    # acknowledged real body after the socket write. Keep a thread-local
    # ticket rather than letting concurrent requests share a clock key.
    from threading import local
    from types import SimpleNamespace

    class Extension(vod["Journal"]):
        def __init__(self,episode):
            super().__init__()
            self.episode=episode
            self.tls=local()

        def start_media(self,phase,begin):
            super().start_media(phase,begin)
            ticket=self.episode.started(phase)
            self.tls.pending=(ticket,phase)

        def complete(self,phase,begin):
            super().complete(phase,begin)
            if phase not in (*MEDIA,*SRT):
                pending=getattr(self.tls,"pending",(None,None))
                if pending[1]==phase:
                    self.episode.completed(pending[0],full=True)

        def complete_span(self,phase,begin,low,high,total):
            if phase not in (*MEDIA,*SRT):
                return
            pending=getattr(self.tls,"pending",(None,None))
            if pending[1]==phase:
                self.episode.completed(pending[0],span=(low,high,total))

    class Wire(vod["Handler"]):
        def serve(self,body):
            # The tested HTTP handler snapshots its Route dict once; the
            # adapter is local to this request's handler, not global state.
            self.server.journal.tls.pending=(None,None)
            return super().serve(body)

    def bind(server,fixture,episode):
        def tuple_route(path):
            reply=fixture.route(path)
            return None if reply is None else (reply.phase,reply.mime,reply.body,reply.seekable)
        server.fixture=SimpleNamespace(route=tuple_route)
        server.journal=Extension(episode)
        return server.journal
    return Wire,bind
