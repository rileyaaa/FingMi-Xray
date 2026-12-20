"""Reusable authored TV history input for a disposable Android test only."""
from dataclasses import dataclass,field
from pathlib import Path
import runpy
from urllib.parse import parse_qsl,urlsplit

ROOT=Path(__file__).resolve().parent
V=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
Q=runpy.run_path(str(ROOT/"home-history-keys.py"))
FILM=("atlas-north","atlas-south")
CLIPS=("/qa-history-north.mp4","/qa-history-south.mp4")
POSTER="/qa-history-poster.png"
SITE=Q["SITE"]
def wire(x):return V["wire"](x)

class Catalogue:
    def __init__(self,origin,clips):
        if not V["HOST"].fullmatch(origin) or int(origin.rsplit(":",1)[-1])>65535:
            raise ValueError("A04_FIXTURE_ORIGIN")
        if (type(clips) is not tuple or len(clips)!=2 or any(type(x) is not bytes or
                not 1024<=len(x)<=V["MAX_MEDIA"] or x[4:8]!=b"ftyp" for x in clips) or clips[0]==clips[1]):
            raise ValueError("A04_FIXTURE_MEDIA")
        self.media=dict(zip(CLIPS,clips,strict=True))
        self.config=wire({"sites":[{"key":"atlas593-home-history","name":SITE,"type":1,
                         "api":origin+V["API"],"searchable":0,"quickSearch":0}]})
        self.poster=V["synthetic_poster"]()
        self.category={"class":[{"type_id":"1","type_name":V["CATEGORY"]}],"page":1,"pagecount":1,"limit":12}
        self.items=[]
        for key,title,clip in zip(FILM,Q["NAMES"],CLIPS,strict=True):
            item={"vod_id":key,"vod_name":title,"vod_pic":origin+POSTER,
                  "vod_remarks":"Atlas history sample","type_id":"1","type_name":V["CATEGORY"]}
            detail={**item,"vod_content":"Synthetic local TV history sample only.",
                    "vod_play_from":"AtlasHistory",
                    "vod_play_url":"#".join(label+"$"+origin+clip for label in V["EPISODES"])}
            self.items.append((item,detail))
    def route(self,request):
        if not (type(request) is str and request.startswith("/") and not request.startswith("//") and len(request)<=350):
            return None
        try:
            url=urlsplit(request)
            q=parse_qsl(url.query,strict_parsing=True,keep_blank_values=True,max_num_fields=3)
        except ValueError:
            return None
        args=dict(q)
        if len(args)!=len(q) or url.scheme or url.netloc or url.fragment:return None
        if url.path==V["API"]:
            if not args:
                # Keep recommendations empty so they cannot masquerade as
                # the same two watched cards during the final Home proof.
                kind="home";items=[]
            elif args=={"ac":"detail","t":"1","pg":"1"}:
                kind="category";items=[x[0] for x in self.items]
            elif (key:=args.get("ids")) in FILM and args=={"ac":"detail","ids":key}:
                kind="detail-"+key
                items=[self.items[FILM.index(key)][1]]
            else:return None
            return kind,"application/json",wire({**self.category,"total":len(items),"list":items}),False
        if args:return None
        if url.path==V["CONFIG"]:return "config","application/json",self.config,False
        if url.path==POSTER:return "poster","image/png",self.poster,False
        if url.path in self.media:return url.path,"video/mp4",self.media[url.path],True
        return None

@dataclass
class Seen(V["Journal"]):
    exact:dict=field(default_factory=dict)
    def start_media(self,kind,begin):
        if kind in CLIPS:
            with self.lock:self.latest_media_start[kind]=max(begin,self.latest_media_start.get(kind,begin))
    def start_catalog(self,kind,begin):
        if kind in ("detail-"+x for x in FILM):
            with self.lock:
                self.catalog_started[kind]=min(begin,self.catalog_started.get(kind,begin))
        else:
            super().start_catalog(kind,begin)
    def complete(self,kind,begin):
        if kind in CLIPS or kind in ("detail-"+x for x in FILM):
            with self.lock:
                self.first.setdefault(kind,begin)
                self.latest[kind]=max(begin,self.latest.get(kind,begin))
            return
        super().complete(kind,begin)
    def complete_span(self,kind,begin,start,end,size):
        if kind in CLIPS and 0<=start<end<=size:
            with self.lock:
                values=self.exact.setdefault(kind,[])
                if len(values)<100:values.append((begin,start,end,size))
    def full_since(self,kind,gate):
        if kind not in CLIPS:return False
        with self.lock:
            if self.latest_media_start.get(kind,-1)<gate:return False
            spans=[(lo,hi,sz) for at,lo,hi,sz in self.exact.get(kind,[]) if at>=gate]
            current=0
            if not spans or len({s[2] for s in spans})!=1:return False
            for lo,hi,s in sorted(spans):
                if lo>current:return False
                current=max(hi,current)
            return current==s
