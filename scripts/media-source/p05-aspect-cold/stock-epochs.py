"""Local-only P05 catalogue and media journal across one owned cold launcher."""
from pathlib import Path
import ast,hashlib,re,runpy,threading,time

D=Path(__file__).resolve().parent
VOD="b19c2649afbb11804241f8d5191d5e21d24626e8"
FORMAT="a2a5ba8ff17d12755bda3fc52d297045a5d8a062"
SCOPE="tv-p05-aspect-present"
CASE="P05_ASPECT_COLD_PERSISTENCE"
ASSET="/atlas-ep02.mkv"

def require(ok,why):
    if not ok:raise ValueError(why)

def public_source(path,blob):
    require(path.is_file() and not path.is_symlink() and 1<=path.stat().st_size<=120000,
            "P05_EPOCH_PIN")
    raw=path.read_bytes()
    require(hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()==blob,
            "P05_EPOCH_PIN")
    return raw.decode()

class Epochs:
    def __init__(self,vod,fmt,scope,pid,*,now=time.monotonic):
        require(type(scope) is tuple and len(scope)==6 and
                scope[:5]==(SCOPE,CASE,"arm64-v8a",30,"1")
                and isinstance(scope[-1],str) and re.fullmatch(r"[0-9a-f]{64}",scope[-1]) is not None
                and type(pid) is int and pid>0,"P05_EPOCH_CERTAIN_SCOPE")
        self.lock=threading.RLock()
        self.pid,self.scope=pid,scope
        self.factory=lambda:fmt["Observation"](vod["Journal"](clock=now),ASSET,31018)
        self.before=None
        self.current=self.factory()

    def pin_request(self):
        # Capture a reference only; never keep the mutex while the client
        # reads, and never move an in-flight body to a different generation.
        with self.lock:return self.current

    def advance(self,prior,successor,*,released,launcher,installed_sha):
        with self.lock:
            require(self.before is None and prior==self.pid and type(successor) is int and
                    successor>0 and successor!=prior and released is True and launcher is True
                    and installed_sha==self.scope[-1] and self.current.asset.phase()=="FORMAT_ALL_AUTHORED_BYTES",
                    "P05_EPOCH_ROLLOVER_UNWITNESSED")
            self.before=self.current
            self.current=self.factory()
            self.pid=successor
            return self.current

def assemble(vod_path,format_path):
    code=public_source(vod_path,VOD)
    public_source(format_path,FORMAT)
    vod=runpy.run_path(str(vod_path));fmt=runpy.run_path(str(format_path))
    obj=next(n for n in ast.parse(code).body if isinstance(n,ast.ClassDef) and n.name=="Handler")
    handler=ast.get_source_segment(code,obj)
    anchor="    def serve(self, body):\n"
    require(handler.count("self.server.journal")==6 and handler.count(anchor)==1,"P05_EPOCH_STOCK_HANDLER")
    private=handler.replace("self.server.journal","journal").replace(
        anchor,anchor+"        epoch=self.server.journal\n        if type(epoch) is not Epochs:\n"
                       "            self.send_error(409);return\n        journal=epoch.pin_request()\n",1)
    env={**vod,"Epochs":Epochs}
    exec(compile(private,str(vod_path),"exec"),env)
    return vod,fmt,env["Handler"]
