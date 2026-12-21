"""Derive this single stock ARM64 VIEW lane from the already isolated installer."""
from contextlib import contextmanager
from pathlib import Path
import re
import runpy
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import types

D=Path(__file__).resolve().parent
VIEW=runpy.run_path(str(D/"view_stock.py"))
OLD=runpy.run_path(str(D/"hosted_audio.py"))
APP,HELPER=VIEW["APP"],VIEW["MODULE"]
ABI="arm64-v8a"
CASE=VIEW["CASE"]
STEPS=VIEW["J"]["STEP"]
SCOPE=VIEW["SCOPE"]
PINS={
    "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
    "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
    "tv-ci-av1-engine-ab.py":"99907c4e03d37f52c6269643b101d0b1ac8ad439",
    "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
}
def need(ok,label):
    if not ok:raise ValueError(label)

@contextmanager
def reverse(tv,port):
    need(type(port) is int and 1024<=port<=65535,"P06_VIEW_REVERSE_PORT")
    adb=tv["adb"]
    key=f"tcp:{port}"
    def matches():
        raw=adb("reverse","--list",timeout=4)
        need(type(raw) is str and raw.isascii() and len(raw)<=400,"P06_VIEW_REVERSE_FORMAT")
        return [tuple(row.split()) for row in raw.splitlines() if row.strip()]
    def ours(rows):
        return len(rows)==1 and len(rows[0]) in (2,3) and rows[0][-2:]==(key,key)
    need(matches()==[],"P06_VIEW_REVERSE_OCCUPIED")
    # The unchanged scoped Loopback owner already retains the successful
    # create acknowledgement if the action straddles the active cutoff.
    adb("reverse","--no-rebind",key,key,timeout=6)
    try:
        need(ours(matches()),"P06_VIEW_REVERSE_UNWITNESSED")
        yield
    finally:
        current=matches()
        if ours(current):adb("reverse","--remove",key,timeout=7)
        need(matches()==[],"P06_VIEW_REVERSE_CLEANUP")

def run(tv,_proof,controls,report,*,scope,apk_sha,helper_sha,base,base_mp4,deadline,version,confirmed_isolated):
    need(scope==SCOPE and version==VIEW["VERSION"] and confirmed_isolated is True,"P06_VIEW_ENTRY_SCOPE")
    b=Path(base)
    for path,pin in PINS.items():OLD["source"](b/path,100000,pin)
    vod,codec,engine,observe=(runpy.run_path(str(b/x)) for x in PINS)
    q=tv["REPORT"]
    with TemporaryDirectory(prefix="view-audio-formats-only-") as f:
        p=Path(f)/"synthetic.mkv"
        proc=sp.run([sys.executable,"-I","-B",str(D/"make-bounded.py"),str(p)],
                    stdin=sp.DEVNULL,capture_output=True,timeout=45,check=False,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        need(proc.returncode==0 and len(proc.stdout)<=512 and p.is_file() and not p.is_symlink()
             and VIEW["M"]["A"]["MIN_SIZE"]<=p.stat().st_size<=VIEW["M"]["A"]["MAX_SIZE"],"P06_VIEW_FIXTURE_GENERATION")
        s=proc.stdout.decode("ascii").splitlines()
        pin=re.fullmatch(r"P06_STOCK_LIMIT_MEDIA ([0-9]{5,8}) ([0-9a-f]{64})",s[1]) if len(s)==2 else None
        need(pin and s[0]=="P06_STOCK_LIMIT_AUDIO 56/56 marker channel-times, 8/8 wrong six-channel controls, 3/3 silence",
             "P06_VIEW_GENERATION_RECEIPT")
        return VIEW["view_once"](tv,vod,engine,codec,controls,report,scope=scope,ci=q,apk_sha=apk_sha,
                                 helper_sha=helper_sha,media=p.read_bytes(),size=int(pin[1]),sha=pin[2],deadline=deadline,
                                 observe=observe,reverse=reverse)

def load(base):
    base=Path(base)
    source=base/"p05-visual/hosted.py"
    template=base/"p05-tv-aspect/hosted-aspect.py"
    OLD["source"](template,10000,OLD["PIN"])
    project=runpy.run_path(str(template))
    s=project["project"](OLD["source"](source,24000,project["PIN"]))
    edits={
        "P05_ASPECT_VERSION":"P06_VIEW_AUDIO_VERSION", "P05_ASPECT_STEPS":"P06_VIEW_AUDIO_STEPS",
        "ACTIVE=475.":"ACTIVE=420.",
        "P05_OWNED_ASPECT_COMPLETE":"P06_VIEW_AUDIO_COMPLETE",
        'r"P05_[A-Z0-9_]{1,72}"':'r"(?:P05|P06)_[A-Z0-9_]{1,72}"',
        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO"))':
        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","ENGINE_SETTING","ENGINE_CHECK_EXO","AUDIO"))',
    }
    for a,b in edits.items():
        need(s.count(a)==1,"P06_VIEW_HOSTED_TEMPLATE_CHANGED")
        s=s.replace(a,b,1)
    mode=types.ModuleType("p06_view_private_owned_stock")
    mode.__dict__.update(__file__=str(source),SCALE={k:globals()[k] for k in ("run","SCOPE","ABI","CASE","STEPS","APP","HELPER")})
    need(mode.__name__ not in sys.modules,"P06_VIEW_MULTIPLE_HOSTED_SCOPE")
    sys.modules[mode.__name__]=mode
    try:exec(compile(s,str(source),"exec"),mode.__dict__)
    finally:del sys.modules[mode.__name__]
    return mode.__dict__
