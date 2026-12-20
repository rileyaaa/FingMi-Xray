"""Real existing stock catalog/HTTP body, synthetic data and fake ADB transport."""
from pathlib import Path
import hashlib, runpy, sys, time
from urllib.request import build_opener,ProxyHandler,Request
from urllib.error import HTTPError

here=Path(__file__).resolve().parent
ref=Path(sys.argv[1]).resolve(strict=True)
PINS={"tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
      "tv-ci-format-start.py":"a2a5ba8ff17d12755bda3fc52d297045a5d8a062",
      "tv-ci-format-pair.py":"e514a909841cfcfc7b83abc927316fcb6bad22c7"}

def pin(path,sha):
    body=path.read_bytes()
    assert hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()==sha,path.name
    return runpy.run_path(str(path))

fmt,obs,vod=(pin(ref/k,PINS[k]) for k in ("tv-ci-format-pair.py","tv-ci-format-start.py","tv-ci-vod.py"))
owned={}
def adb(*args,**kw):
    if args==("reverse","--list"):return "\n".join(f"(reverse) {a} {b}" for a,b in owned.items())
    if args[:2]==("reverse","--no-rebind"):
        a,b=args[2:];assert a==b and a not in owned;owned[a]=b
    elif args[:2]==("reverse","--remove"):
        [a]=args[2:];assert a in owned;del owned[a]
    else:raise AssertionError("not actual reverse command")
    return ""
def require(cond,why):
    if not cond:raise AssertionError(why)
net=build_opener(ProxyHandler({}))
def request(url,method="GET",headers=None):
    with net.open(Request(url,method=method,headers=headers or {}),timeout=2) as reply:
        return reply.status,reply.read()
def wait_phase(journal,expected):
    end=time.monotonic()+1
    while journal.asset.phase()!=expected and time.monotonic()<end:time.sleep(.01)
    assert journal.asset.phase()==expected,(journal.asset.phase(),expected)

mp4=(ref/"P05-alternate.mp4").read_bytes()
assert 10_000<len(mp4)<25_000 and mp4[4:8]==b"ftyp"
data=(here/"atlas-scale-long.mkv").read_bytes()
assert len(data)==31018 and hashlib.sha256(data).hexdigest()=="a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37"
with fmt["catalog"](dict(require=require,adb=adb),vod,mp4,data,obs["Observation"]) as (origin,journal):
    assert origin.startswith("http://127.0.0.1:") and len(owned)==1
    url=origin+vod["MEDIA"][1]
    journal.asset.arm()
    assert request(url,"HEAD")[1]==b""
    assert journal.asset.phase()!="FORMAT_ALL_AUTHORED_BYTES"
    status,prefix=request(url,headers={"Range":"bytes=0-15499"})
    assert status==206 and prefix==data[:15500]
    wait_phase(journal,"FORMAT_PARTIAL_AUTHORED_BYTES")
    assert request(url,headers={"Range":"bytes=15500-"})==(206,data[15500:])
    wait_phase(journal,"FORMAT_ALL_AUTHORED_BYTES")
assert not owned
with fmt["catalog"](dict(require=require,adb=adb),vod,mp4,data,obs["Observation"]) as (origin,journal):
    assert request(origin+vod["MEDIA"][1])==(200,data)
    try:journal.asset.arm()
    except ValueError as e:assert str(e)=="FORMAT_ASSET_ALREADY_REQUESTED"
    else:raise AssertionError("premature media request")
    assert journal.asset.phase()=="FORMAT_WRONG_REQUEST_SCOPE"
assert not owned
print("P05_SCALE_EXACT_STOCK_CATALOG 6/6 actual 127.0.0.1 GET/HEAD/ranges and normal cleanup; no actual guest")
