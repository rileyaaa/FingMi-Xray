"""Plain loopback AV1/AVC evidence. No format policy, clock or external route changes."""
from dataclasses import dataclass,field
import threading
import time


class ByteCoverage:
    """Counts only new completed response body spans for one enrolled asset."""
    def __init__(self,kind,size,*,clock=time.monotonic):
        if type(kind) is not str or not kind.startswith("/") or not kind.endswith(".mkv") or type(size) is not int or not 32<=size<=65536:
            raise ValueError("FORMAT_ASSET_SCOPE")
        self.kind,self.size,self.clock=kind,size,clock
        self.lock=threading.Lock()
        self.fence=None
        self.before=False
        self.starts=0
        self.parts=[]
        self.fail=False

    def start(self,kind,at):
        if kind!=self.kind:return
        with self.lock:
            if self.fence is None or at<=self.fence:
                self.before=True
            else:
                self.starts+=1

    def arm(self):
        with self.lock:
            if self.fence is not None or self.before:
                raise ValueError("FORMAT_ASSET_ALREADY_REQUESTED")
            self.fence=self.clock()
            return self.fence

    def collect(self,kind,at,start,end,size):
        if kind!=self.kind:return
        with self.lock:
            if self.fence is None or at<=self.fence or self.before or self.starts==0:
                return
            if type(start) is not int or type(end) is not int or type(size) is not int or size!=self.size or not 0<=start<end<=size:
                self.fail=True
                return
            # Coalesce overlapping/adjacent ranges under one accountant.
            ranges=[]
            for low,high in sorted((*self.parts,(start,end))):
                if ranges and low<=ranges[-1][1]:
                    ranges[-1]=(ranges[-1][0],max(high,ranges[-1][1]))
                else:ranges.append((low,high))
            if len(ranges)>64:
                self.fail=True
                return
            self.parts=ranges

    def phase(self):
        with self.lock:
            if self.fail or self.before:return "FORMAT_WRONG_REQUEST_SCOPE"
            if not self.starts:return "FORMAT_NO_MEDIA_GET"
            if not self.parts:return "FORMAT_NO_COMPLETED_MEDIA_BODY"
            return "FORMAT_ALL_AUTHORED_BYTES" if self.parts==[(0,self.size)] else "FORMAT_PARTIAL_AUTHORED_BYTES"


class Observation:
    def __init__(self,base,asset,size):
        self.base=base
        self.asset=ByteCoverage(asset,size,clock=base.clock)
        self.clock=base.clock
    def __getattr__(self,attr):return getattr(self.base,attr)
    def start_media(self,kind,at):
        self.asset.start(kind,at)
        self.base.start_media(kind,at)
    def complete_span(self,kind,at,low,end,size):
        self.asset.collect(kind,at,low,end,size)


@dataclass
class PlaybackObservation:
    """Observed phase is classification only; never promotes startup evidence."""
    pid:int
    marks:set=field(default_factory=set)

    def observed(self,body,media,exact_episode):
        if body not in {"FORMAT_NO_MEDIA_GET","FORMAT_NO_COMPLETED_MEDIA_BODY","FORMAT_PARTIAL_AUTHORED_BYTES",
                        "FORMAT_ALL_AUTHORED_BYTES","FORMAT_WRONG_REQUEST_SCOPE"}:
            raise ValueError("FORMAT_BODY_PHASE")
        if media is not None and isinstance(media.owner,tuple) and len(media.owner)==3 and media.owner[0]==self.pid and media.owner[2]==0 and media.active is True:
            if media.status=="PLAYING":
                self.marks.add("OWNED_PLAYING")
                if media.title=="TITLE_MATCH":self.marks.add("TITLE_MATCH")
                if (exact_episode and media.title=="TITLE_MATCH" and media.record_tag and
                        type(media.position) is int and media.position>=0 and media.speed==1 and
                        type(media.updated) is int and media.updated>0):
                    if body=="FORMAT_ALL_AUTHORED_BYTES":return "EXACT_INITIAL_STARTUP_WITNESSED"
                    self.marks.add("OWNED_EXACT_EPISODE")
            elif media.status=="BUFFERING":
                self.marks.add("BUFFERING")
        return None

    def summary(self,body):
        if body!="FORMAT_ALL_AUTHORED_BYTES":return body
        if "OWNED_EXACT_EPISODE" in self.marks:return "FORMAT_BODY_AND_EPISODE_NOT_SIMULTANEOUS"
        if "TITLE_MATCH" in self.marks:return "FORMAT_BODY_TITLE_BUT_NO_EXACT_OWNED_EPISODE"
        if "OWNED_PLAYING" in self.marks:return "FORMAT_BODY_PLAYING_BUT_NO_OWNED_TITLE"
        if "BUFFERING" in self.marks:return "FORMAT_BODY_AND_ONLY_OWNED_BUFFERING_WITNESSED"
        return "FORMAT_BODY_WITHOUT_OWNED_PLAYING"
