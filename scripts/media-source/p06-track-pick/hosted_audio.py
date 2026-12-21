"""Explicit single normal track-picker workflow actor; no native/physical sound assertions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,re,runpy,subprocess as sp,sys,time,types
D=Path(__file__).resolve().parent
PIN="d87acae1bb3cc910c375bea54ba91f516437e46e"
SCOPE="tv-p06-track-pick"
ABI="arm64-v8a"
CASE="P06_EXO_NORMAL_TRACK_CHOOSER"
R=runpy.run_path(str(D/"stock_runtime.py"))
STEPS=R["J"]["STEP"]
APP,HELPER=R["PKG"],R["MODULE"]
SHA=re.compile(r"[0-9a-f]{64}")
PINS={"tv-ci-format-pair.py":"e514a909841cfcfc7b83abc927316fcb6bad22c7",
 "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
 "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
 "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
 "tv-ci-av1-engine-ab.py":"99907c4e03d37f52c6269643b101d0b1ac8ad439",
 "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362"}
def need(ok,why):
    if not ok:raise ValueError(why)
def source(p,limit,sha):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=limit,"P06_AUDIO_SOURCE_UNWITNESSED")
    data=p.read_bytes()
    need(hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==sha,"P06_AUDIO_SOURCE_PIN")
    return data
def run(tv,proof,controls,report,*,scope,apk_sha,helper_sha,base,base_mp4,deadline,version,confirmed_isolated):
    rs=tv["REPORT"]
    state=rs.load()
    row=state.get("tests",{}).get(ABI,{})
    need(scope==SCOPE and confirmed_isolated is True and version==state.get("v")==80 and
         rs.who.get("attempt")=="1" and state.get("identity")==rs.who and state.get("phase")=="ANDROID_READY" and
         set(state.get("tests",()))=={ABI} and row.get("apk_sha256")==apk_sha and
         row.get("install")=="VERIFIED" and row.get("cases",{}).get(CASE)=="STARTED" and
         type(deadline) is float and 240<=deadline-time.monotonic()<=1120 and
         SHA.fullmatch(apk_sha) and SHA.fullmatch(helper_sha),"P06_AUDIO_ENTRY_SCOPE")
    stock=Path(base)
    for leaf,pin in PINS.items():source(stock/leaf,100000,pin)
    o,v,f,c,e,q=[runpy.run_path(str(stock/name)) for name in
        ("p05-visual/observe.py","tv-ci-vod.py","tv-ci-format-pair.py","tv-ci-vod-codec.py",
         "tv-ci-av1-engine-ab.py","v06-profile/session-release.py")]
    with TemporaryDirectory(prefix="audio-formats-only-") as tmp:
        target=Path(tmp)/"synthetic.mkv"
        done=sp.run([sys.executable,"-I","-B",str(D/"make-bounded.py"),str(target)],stdin=sp.DEVNULL,
                    capture_output=True,timeout=45,check=False,
                    env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        need(done.returncode==0 and len(done.stdout)<=512 and target.is_file() and not target.is_symlink()
             and R["A"]["MIN_SIZE"]<=target.stat().st_size<=R["A"]["MAX_SIZE"],"P06_AUDIO_MARKER_FIXTURE_UNWITNESSED")
        rows=done.stdout.decode("ascii",errors="replace").splitlines()
        m=re.fullmatch(r"P06_STOCK_LIMIT_MEDIA ([0-9]{5,8}) ([0-9a-f]{64})",rows[1]) if len(rows)==2 else None
        need(m and rows[0].startswith("P06_STOCK_LIMIT_AUDIO 56/56"),"P06_AUDIO_GENERATION_RECEIPT_UNWITNESSED")
        blob=target.read_bytes()
        return R["stock_once"](tv,v,f,proof,c,e,q,controls,report,mp4=base_mp4,media=blob,
            size=int(m[1]),sha=m[2],deadline=deadline,expected_app_sha=apk_sha,
            expected_helper_sha=helper_sha,observe=o)
def load(base):
    base=Path(base)
    aspect=base/"p05-tv-aspect/hosted-aspect.py"
    source(aspect,10000,PIN)
    template=runpy.run_path(str(aspect))
    old=base/"p05-visual/hosted.py"
    text=template["project"](source(old,24000,template["PIN"]))
    pairs={
        'P05_ASPECT_VERSION':'P06_TRACK_PICK_VERSION',
        'P05_ASPECT_STEPS':'P06_TRACK_PICK_STEPS',
        'ACTIVE=475.':'ACTIVE=420.',
        'P05_OWNED_ASPECT_COMPLETE':'P06_NORMAL_TRACK_PICK_COMPLETE',
        'r"P05_[A-Z0-9_]{1,72}"':'r"(?:P05|P06)_[A-Z0-9_]{1,72}"',

        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO"))':
        'TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_EXO","AUDIO"))',
    }
    for a,b in pairs.items():
        need(text.count(a)==1,"P06_AUDIO_OWNED_ROUTE_ANCHOR")
        text=text.replace(a,b,1)
    m=types.ModuleType("p06_track_pick_private_host")
    m.__dict__.update(__file__=str(old),SCALE={k:globals()[k] for k in ("run","SCOPE","ABI","CASE","STEPS","APP","HELPER")})
    need(m.__name__ not in sys.modules,"P06_AUDIO_HOST_ALREADY_ENTERED")
    sys.modules[m.__name__]=m
    try:exec(compile(text,str(old),"exec"),m.__dict__)
    finally:del sys.modules[m.__name__]
    return m.__dict__
