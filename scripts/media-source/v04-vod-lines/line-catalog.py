"""Normal TV VOD fixture and body ledger. Synthetic IPv4 loopback only."""
from contextlib import contextmanager
from pathlib import Path
from threading import Lock,Thread
import hashlib,http.server,os,runpy,stat,time

APP_VOD_BLOB="b19c2649afbb11804241f8d5191d5e21d24626e8"
SEED_LOADER="86851c2f0dbba0def1d5a9cfa79d3936b5ca320b"
SEED_SHA="76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f"
PATHS=("/atlas-v04-primary.mp4","/atlas-v04-alternate.mp4","/atlas-v04-unavailable.mp4","/atlas-v04-reserve.mp4")
LABELS=("AtlasPrimary","AtlasAlternate","AtlasUnavailable","AtlasReserve")
FAULT=PATHS[2]
GOOD=(PATHS[0],PATHS[1],PATHS[3])
LIMIT=6*1024*1024
# Declared original generated 320x180/8fps H.264 and AAC. No other files in the seal.
SEALED=(
    ("atlas-v04-line-0.mp4",331385,"8664c7c5303d041c6bd0f5b52b668b5b286686d5174d3d42a98950a0c5a8c0d4"),
    ("atlas-v04-line-1.mp4",331317,"937e7cd970d76d590a09e961c69c697173865129712e7c88e62ef0ee1381a44e"),
    ("atlas-v04-line-2.mp4",331788,"1da21e7a5f1af966bb522c94dd5bca4cf7032011492b205dcf5e847405cf6764"),
)

class NotWitnessed(ValueError):pass

def require(value,code):
    if not value:raise NotWitnessed(code)

def proof(base):
    source=Path(base)/"tv-ci-vod.py"
    require(source.is_file() and not source.is_symlink() and source.stat().st_size<=64000,"V04_BASE_INPUT")
    data=source.read_bytes()
    require(hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==APP_VOD_BLOB,"V04_BASE_PIN")
    return runpy.run_path(str(source))

def stock_seed(base):
    base=Path(base)
    loader=base/"tv-ci-format-pin.py"
    require(loader.is_file() and not loader.is_symlink() and loader.stat().st_size<=65000,"V04_STAGE_SEED_LOADER")
    raw=loader.read_bytes()
    require(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==SEED_LOADER,"V04_STAGE_SEED_LOADER_PIN")
    seed=runpy.run_path(str(loader))["load"](base/"fixtures","H264")
    require(len(seed)==16654 and hashlib.sha256(seed).hexdigest()==SEED_SHA,"V04_STAGE_SEED_PIN")
    return seed


def sealed_media(directory=None):
    directory=Path(__file__).resolve().parent/"sealed" if directory is None else Path(directory)
    try:
        require(directory.is_dir() and not directory.is_symlink() and directory.resolve()==directory.absolute(),
                "V04_SEALED_DIRECTORY")
        require({p.name for p in directory.iterdir()}=={f for f,*_ in SEALED},"V04_SEALED_FILE_SET")
        output={}
        for route,(name,size,digest) in zip(GOOD,SEALED,strict=True):
            leaf=directory/name
            require(stat.S_ISREG(leaf.lstat().st_mode),"V04_SEALED_FILE_TYPE")
            fd=os.open(leaf,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,"rb") as stream:
                st=os.fstat(stream.fileno())
                require(stat.S_ISREG(st.st_mode) and st.st_size==size and st.st_nlink==1,"V04_SEALED_FILE_TYPE")
                raw=stream.read(size+1)
            require(len(raw)==size and hashlib.sha256(raw).hexdigest()==digest,"V04_SEALED_DIGEST")
            output[route]=raw
        pin_bodies(output)
        return output
    except OSError:
        raise NotWitnessed("V04_SEALED_INPUT") from None


class Journal:
    def __init__(self,prior,media,clock=time.monotonic):
        self.base=prior
        self.values={k:len(v) for k,v in media.items()}
        self.clock=clock
        self.lock=Lock()
        self.gates={}
        self.pending={}
        self.started={}
        self.ranges={}
        self.errors=0
        self.reject=None
        self.contaminated=False

    def __getattr__(self,name):
        return getattr(self.base,name)

    def arm(self,route):
        with self.lock:
            # The initial catalog may naturally begin the primary. Reserve can
            # only arm from the known unavailable response, never an extra key.
            require(route in PATHS[:3] and route not in self.gates and route not in self.started
                    and not self.contaminated and tuple(self.gates)==PATHS[:PATHS.index(route)],
                    "V04_WRONG_PHASE_OR_EARLY_REQUEST")
            require(route==PATHS[0] or self._covered(PATHS[PATHS.index(route)-1]),"V04_PREVIOUS_PHASE_NOT_WITNESSED")
            self.gates[route]=self.clock()

    def start_media(self,kind,begin):
        if kind not in self.values:
            self.base.start_media(kind,begin);return
        with self.lock:
            self.started.setdefault(kind,begin)
            if kind not in self.gates or begin<self.gates[kind] or kind!=next(reversed(self.gates)):
                self.contaminated=True;return
            spans=self.pending.setdefault(kind,set())
            if len(spans)>=24:self.contaminated=True;return
            spans.add(begin)

    def complete_span(self,kind,begin,lo,hi,total):
        if kind not in self.values:return
        with self.lock:
            active=self.pending.get(kind,set())
            if begin not in active or total!=self.values[kind] or not 0<=lo<hi<=total:
                self.contaminated=True;return
            active.remove(begin)
            ranges=self.ranges.setdefault(kind,[])
            ranges.append((lo,hi)); merged=[]
            for start,finish in sorted(ranges):
                if merged and start<=merged[-1][1]:
                    merged[-1]=(merged[-1][0],max(merged[-1][1],finish))
                else:merged.append((start,finish))
            if len(merged)>=40:self.contaminated=True;return
            self.ranges[kind]=merged

    def fault(self,stamp,write):
        with self.lock:
            # Header delivery is ordered with reserve admission even if Android
            # issues its next request immediately on another HTTP worker.
            write()
            self.errors+=1
            self.started.setdefault(FAULT,stamp)
            if FAULT not in self.gates or stamp< self.gates[FAULT] or self.errors>12:
                self.contaminated=True;return
            if self.reject is None:
                self.reject=self.clock()
                self.gates[GOOD[2]]=self.reject

    def _covered(self,kind):
        return (not self.contaminated and kind in self.gates and
                self.ranges.get(kind)==[(0,self.values.get(kind))])

    def covered(self,kind):
        with self.lock:return self._covered(kind)

    def started_payload(self,kind):
        with self.lock:return kind in self.started and kind in self.values

    def fallback(self):
        with self.lock:
            return self.reject is not None and self.errors>=1 and self._covered(GOOD[2])

def pin_bodies(media):
    require(type(media) is dict and tuple(media)==GOOD,"V04_TV_MEDIA_SCOPE")
    require(all(type(v) is bytes and 1024<=len(v)<=LIMIT and v[4:8]==b"ftyp" for v in media.values()),
            "V04_TV_MEDIA_TYPE")
    require(len({hashlib.sha256(data).digest() for data in media.values()})==3,"V04_TV_MEDIA_VARIATION")

@contextmanager
def catalog(base,media,seed_mkv,*,adb=None):
    pin_bodies(media)
    vod=proof(base)
    class Handler(vod["Handler"]):
        timeout=3
        def serve(self,body):
            if self.path!=FAULT:
                return super().serve(body)
            begin=time.monotonic()
            def answer():
                self.send_response(404)
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Length","0")
                self.end_headers()
                self.wfile.flush()
            # HEAD and unrelated range probes are not a witnessed failed GET.
            params=self.headers.get_all("Range",[])
            if body and (not params or params==["bytes=0-"]):
                return self.server.journal.fault(begin,answer)
            answer()
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as s:
        origin=f"http://127.0.0.1:{s.server_port}"
        fixture=vod["Fixture"](origin,media[GOOD[0]],seed_mkv,vod["synthetic_poster"]())
        for extra in vod["MEDIA"]:fixture.media.pop(extra)
        fixture.media.update(media)
        fixture.detail["vod_play_from"]="$$$".join(LABELS)
        fixture.detail["vod_play_url"]="$$$".join(
            ("#".join([vod["EPISODES"][0]+"$"+origin+path,
                       *(label+"$"+origin+path+"?alternate-episode="+str(i)
                         for i,label in enumerate(vod["EPISODES"][1:],2))])) for path in PATHS)
        s.fixture=fixture
        journal=s.journal=Journal(vod["Journal"](),media)
        port=f"tcp:{s.server_port}"
        thread=Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        def current():
            raw=adb("reverse","--list",timeout=4)
            rows=[line.split() for line in raw.splitlines()]
            return [x[-1] for x in rows if len(x)>=2 and x[-2]==port]
        if adb is not None:require(current()==[],"V04_REVERSE_PREEXISTING")
        try:
            if adb is not None:
                adb("reverse","--no-rebind",port,port,timeout=5)
                require(current()==[port],"V04_REVERSE_ACK")
            thread.start()
            try:yield origin,journal
            finally:
                s.shutdown();thread.join(3)
        finally:
            if adb is not None:
                owner=current()
                if owner==[port]:
                    adb("reverse","--remove",port,timeout=5,check=False)
                    require(current()==[],"V04_REVERSE_CLEANUP")
                else:
                    require(owner==[],"V04_REVERSE_OWNER")
